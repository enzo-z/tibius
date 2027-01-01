"""Joins the sources of the lexicon, and lists where they write a name differently.

A decision of Enzo prevails over the title of a note, which prevails over the rest.
"""

import re
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import replace
from functools import cache
from os.path import commonprefix

from tibius.correction import correct
from tibius.engines import Segment
from tibius.lexicon import (
    Divergence,
    Lexicon,
    Term,
    Variant,
    Writing,
    key_of,
    words_of,
)
from tibius.vault_notes import Note

ENZO = "enzo"

_ARTICLE = re.compile(r"(?:(?:o|a|os|as|the)\s+)?", re.IGNORECASE)
_PORTUGUESE = re.compile(
    r"\b(?:o|a|os|as|e|de|do|da|dos|das)\b|[áàâãéêíóôõúç]", re.IGNORECASE
)
_PLACE_BEFORE = re.compile(r"^\([^()]*\)\s*(?=\S)")
_NAME_AFTER = re.compile(r"^(.*\S)\s*\(([^()]+)\)$")
_Key = Callable[[str], str]
_Found = tuple[int, str]
# with fewer letters, too many different names are one letter apart
_COMPARABLE = 5


def with_notes(base: Lexicon, notes: Iterable[Note]) -> Lexicon:
    """The lexicon with a term for each note, which may be one it already had."""
    union = _Union(base)
    found = [
        (titles, [union.as_decided(title) for title in titles], note)
        for note in notes
        if (titles := names_in(note.title))
    ]
    union.titled = {_glued(_bare(name.text)) for _, names, _ in found for name in names}
    # a term has one note: the one named as its form goes before the other ones
    found.sort(key=lambda f: union.rank(f[0][0], f[1][0].text))
    for titles, names, note in found:
        union.add(titles, names, note)
    return union.lexicon()


def names_in(title: str) -> list[str]:
    """The names a title gives to one thing, the main one first, as they are written.

    "Raven's Den (Covil dos Corvos)" has two names. What follows a comma describes, as in
    "Kord, o Stormlord", and parentheses at the beginning tell a place.
    """
    plain = " ".join(unicodedata.normalize("NFC", title).split())
    plain = _PLACE_BEFORE.sub("", plain)
    both = _NAME_AFTER.match(plain)
    names = []
    for part in both.groups() if both else (plain,):
        name = part.partition(",")[0]
        if any(character.isalpha() for character in name):
            words = words_of(name)
            names.append(name[words[0][0] : words[-1][1]].strip("_"))
    return names


class _Union:
    """The terms while they are joined. A term is told by its position.

    Every name goes first through `as_decided`. From there on, a term that Enzo decided
    is just a `_settled` one: no title writes its forms, as if it already had a note.
    """

    def __init__(self, base: Lexicon):
        self.terms = list(base.terms)
        self.titled: set[str] = set()
        self._base = base
        self._titles: list[tuple[str, Writing, str]] = []
        self._found: list[tuple[Writing, Writing]] = []
        self._settled = {p for p, term in enumerate(base.terms) if ENZO in term.sources}
        decided = []
        for term in base.terms:
            sure = ENZO in term.sources
            right = [Variant(f, g, term.sources) for g, f in term.forms.items() if sure]
            wrong = [v for v in term.variants if sure or ENZO in v.sources]
            decided.append(replace(term, variants=(*right, *wrong)))
        # a form is among the variants to be looked for in the same way
        self._decided = Lexicon(tuple(decided))

    def as_decided(self, title: str) -> Writing:
        """The name in a title as Enzo decided it, with who says so if that changed it.

        He decided the words in it, or the whole name. The title may misspell a form. A
        variant with another letter may be someone else: it only counts as a file has it.
        """
        name = _corrected(" ".join(title.replace("_", " ").split()), self._decided)
        if not self._base.knows(name.text):
            for term in self._decided.terms:
                for known in term.variants:
                    form = term.forms[known.lang]
                    if known.text == form:
                        found = _same(form, name.text)
                    else:
                        found = _glued(known.text) == _glued(name.text)
                    if found and not known.ambiguous:
                        return Writing(form, (ENZO, *known.sources))
        return replace(name, sources=(ENZO, *name.sources)) if name.sources else name

    def rank(self, title: str, name: str) -> tuple[bool, ...]:
        """Lower for a note named as a form, and then for a title without an article."""
        forms = [form for term in self._base.terms for form in term.forms.values()]
        joined = any(_glued(form) == _glued(name) for form in forms)
        return not joined, title not in forms, title != _bare(title)

    def lexicon(self) -> Lexicon:
        """The terms, and the divergences as the correction by these terms leaves them."""
        for title, name, source in self._titles:
            self._add_title(title, name, source)
        joined = Lexicon(tuple(self.terms))
        divergences: dict[tuple[str, str], Divergence] = {}
        for title, other in self._found:
            now, other_now = (_corrected(w.text, joined) for w in (title, other))
            same = now.text == other_now.text
            in_use = now.text if same or now.sources else None
            if not same:
                # a note that came later changed what one of them is
                other = next((w for w in (now, other_now) if w.sources), other)
            if _key(title.text) != _key(other.text):
                pair = (_key(title.text), _key(_bare(other.text)))
                divergences.setdefault(pair, Divergence((title, other), in_use))
        return replace(joined, divergences=tuple(divergences.values()))

    def add(self, titles: list[str], names: list[Writing], note: Note) -> None:
        """Add the names a title gives to the term they are about."""
        source = f"vault/{note.path}"
        known = [self._as_known(name.text) for name in names]
        for title, name, right in zip(titles, names, known, strict=True):
            self._list_alike(right, source)
            self._titles.append((title, Writing(right, name.sources), source))
        main, *others = known
        if not self._is_doubt(main):
            position = self._place(main, note, source)
            for other in others:
                if not self._find(other, _key) and not self._is_doubt(other):
                    self._add_other(position, main, other, source)
            term = self.terms[position]
            self.terms[position] = replace(term, note=term.note or note.path)
            self._settled.add(position)

    def _is_doubt(self, name: str) -> bool:
        """Whether Enzo decided that it is a doubt. Inside a longer name, it is not."""
        report = correct([Segment(0, 0, name)], self._decided)
        return any(doubt.original == _bare(name) for doubt in report.doubts)

    def _place(self, name: str, note: Note, source: str) -> int:
        """The term that the note is about, which is created if there is none."""
        if found := self._find(name, _key):
            return found[0]
        match self._misread(name):
            case []:
                found = self._find(name, lambda text: _same(text, name), forms=True)
            case [(position, Variant(ambiguous=False, lang=lang))]:
                found = position, self.terms[position].forms[lang]
        if found and found[0] not in self._settled:
            position = found[0]
            self._respell(*found, name, source)
        else:
            position = len(self.terms)
            self.terms.append(Term({"any": name}, note.category, (source,)))
        self._accept(position, name)
        return position

    def _add_other(self, position: int, main: str, other: str, source: str) -> None:
        """Add the other name that a title gives."""
        term = self.terms[position]
        for form in () if position in self._settled else term.forms.values():
            alike = _same(form, other) or _one_letter_apart(form, other)
            if alike and not _same(form, main):
                self._respell(position, form, other, source)
                break
        main_is_pt, other_is_pt = (bool(_PORTUGUESE.search(n)) for n in (main, other))
        # the variants of a term that was already known are in the languages it had
        if term.sources == (source,) and main_is_pt != other_is_pt:
            langs = ("pt", "en") if main_is_pt else ("en", "pt")
            forms = dict(zip(langs, (main, other), strict=True))
            self.terms[position] = replace(term, forms=forms)
        self._accept(position, other)

    def _add_title(self, title: str, name: Writing, source: str) -> None:
        """Have the title replaced by the form, if that is what its name is."""
        right, sources = name.text, name.sources
        if found := self._find(right, _key):
            term = self.terms[found[0]]
            sources = sources or term.sources
            for lang, form in term.forms.items():
                if _key(_bare(form)) == _key(_bare(right)):
                    title, right = _with_article_of(form, title), form
                    self._add_variant(found[0], Variant(title, lang, sources))
                    break
            else:
                if not name.sources:
                    self._accept(found[0], title)
        self._list(title, source, right, sources)

    # Finding the term of a name

    def _find(self, name: str, key: _Key, forms: bool = False) -> _Found | None:
        """The term that has a right name, or form, with the same key, and that name."""
        wanted = key(name)
        for position, term in enumerate(self.terms):
            for known in term.forms.values() if forms else term.names:
                if key(known) == wanted:
                    return position, known
        return None

    def _as_known(self, name: str) -> str:
        """The name as it is already written, if the title only joins words, as a file.

        The article stays: "O Regente" and "A Regente" may be two people.
        """
        found = (
            self._find(name, _key)
            or self._find(name, _glued)
            or self._find(name, lambda text: _glued(_bare(text)), forms=True)
        )
        return _with_article_of(name, found[1]) if found else name

    def _misread(self, name: str) -> list[tuple[int, Variant]]:
        """The terms that have it as a variant, with or without the article."""
        keys = {_key(name), _key(_bare(name))}
        return [
            (position, variant)
            for position, term in enumerate(self.terms)
            for variant in term.variants
            if _key(variant.text) in keys
        ]

    # Changing the terms

    def _forget_errors(self, *names: str) -> None:
        """No term has them as variants any longer."""
        keys = {_key(name) for name in names}
        for position, term in enumerate(self.terms):
            if any(_key(variant.text) in keys for variant in term.variants):
                kept = tuple(v for v in term.variants if _key(v.text) not in keys)
                self.terms[position] = replace(term, variants=kept)

    def _accept(self, position: int, name: str) -> None:
        """Add a right name. In "da Torre", the article of "A Torre" is not heard."""
        self._forget_errors(name, _bare(name))
        for right in (name, _bare(name)):
            if not self._find(right, _key):
                term = self.terms[position]
                self.terms[position] = replace(term, accepted=(*term.accepted, right))

    def _add_variant(self, position: int, variant: Variant) -> None:
        if not self._find(variant.text, _key):
            self._forget_errors(variant.text)
            term = self.terms[position]
            self.terms[position] = replace(term, variants=(*term.variants, variant))

    def _respell(self, position: int, old: str, name: str, source: str) -> None:
        """Write a form as in a title. The article does not count.

        The old form becomes a variant, if it is the same name in another spelling. Both
        are right if a title has the old one, or if a source had the new one as an error.
        """
        new = _with_article_of(old, name)
        if _key(new) == _key(old):
            return
        both_right = _glued(_bare(old)) in self.titled or self._misread(new)
        term = self.terms[position]
        lang = next(lang for lang, form in term.forms.items() if form == old)
        forms, sources = term.forms | {lang: new}, (source, *term.sources)
        self.terms[position] = replace(term, forms=forms, sources=sources)
        if both_right or not _same(old, new):
            self._accept(position, old)
        else:
            self._add_variant(position, Variant(old, lang, (source,)))

    # Listing

    def _list_alike(self, name: str, source: str) -> None:
        """What a name may be a misspelling of, and what other sources have it as."""
        if not self._find(name, _key):
            for position, term in enumerate(self.terms):
                if known := next((n for n in term.names if _may_be(name, n)), None):
                    if position not in self._settled and _same(name, known):
                        name = _with_article_of(known, name)
                    self._list(name, source, known, term.sources)
        right = _corrected(name, self._base)
        self._list(name, source, right.text, right.sources)
        for doubt in correct([Segment(0, 0, name)], self._base).doubts:
            for form in doubt.options:
                self._list(name, source, form, doubt.sources)

    def _list(self, name: str, source: str, other: str, sources: Iterable[str]) -> None:
        """List two writings, if another source has the second one."""
        if sources and {*sources} != {source}:
            writing = Writing(other, tuple(dict.fromkeys(sources)))
            self._found.append((Writing(name, (source,)), writing))


def _corrected(text: str, lexicon: Lexicon) -> Writing:
    """What the correction makes of it, and who says so, if anything is replaced."""
    report = correct([Segment(0, 0, text)], lexicon)
    sources = [source for found in report.replacements for source in found.sources]
    return Writing(report.texts[0], tuple(dict.fromkeys(sources)))


def _bare(name: str) -> str:
    """Without the article."""
    return name[_ARTICLE.match(name).end() :]


def _with_article_of(known: str, name: str) -> str:
    if _glued(known) == _glued(name):
        return name
    return known[: len(known) - len(_bare(known))] + _bare(name)


_key = cache(key_of)


@cache
def _glued(name: str) -> str:
    """Equal for names that differ only in case, spaces or hyphens."""
    return re.sub(r"[\s-]", "", _key(name))


@cache
def _loose(name: str, final_m: str = "n") -> str:
    """Equal for two spellings of a name.

    They differ only in article, accents, signs, doubled letters, or "m" and "n" at the
    end of a word, as in "Névoa de Jasmim" and "Névoa de Jasmin". A number, as in "Otto
    II", is in digits or capital letters, so it is never taken for doubled letters.
    """
    plain = re.sub(r"m\b", final_m, _bare(_key(name)))
    plain = re.sub(r"\b[ivx]+\b", lambda number: number[0].upper(), plain)
    letters = "".join(filter(str.isalnum, unicodedata.normalize("NFKD", plain)))
    return re.sub(r"([^\dIVX])\1+", r"\1", letters)


def _same(name: str, other: str) -> bool:
    """Whether they are two spellings of a name."""
    # in "OrdemClaret", nothing tells that the "m" is at the end of a word
    return _loose(name) == _loose(other) or _loose(name, "m") == _loose(other, "m")


def _one_letter_apart(name: str, other: str) -> bool:
    short, long = sorted((_loose(name), _loose(other)), key=len)
    if len(short) < max(_COMPARABLE, len(long) - 1):
        return False
    start = len(commonprefix([short, long]))
    changed = long[start + 1 :] in (short[start:], short[start + 1 :])
    return changed and re.findall(r"[\dIVX]", short) == re.findall(r"[\dIVX]", long)


def _may_be(name: str, known: str) -> bool:
    """Whether the new name may be the known one, or its first words, misspelled."""
    if _same(name, known) or _one_letter_apart(name, known):
        return True
    first = " ".join(known.split()[: len(name.split())])
    return _same(name, first) and _key(name) != _key(first)
