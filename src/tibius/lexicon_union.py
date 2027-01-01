"""Joins the sources of the lexicon, and lists where they write a name differently.

A decision of Enzo prevails over the title of a note, which prevails over the rest.
"""

import re
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import replace
from functools import cache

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
    # a term has one note: the one named as its form goes before the other ones
    found.sort(key=lambda f: (not union.form(f[1][0].text), not union.form(f[0][0])))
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
    """The terms while they are joined. A term is told by its position."""

    def __init__(self, base: Lexicon):
        self.terms = list(base.terms)
        self._found: list[tuple[Writing, Writing]] = []
        self._base = base
        self._decided = Lexicon(
            tuple(
                replace(
                    term,
                    variants=tuple(
                        variant
                        for variant in term.variants
                        if ENZO in (*variant.sources, *term.sources)
                    ),
                )
                for term in base.terms
            )
        )

    def lexicon(self) -> Lexicon:
        """The terms, and the divergences as the correction by these terms leaves them."""
        joined = Lexicon(tuple(self.terms))
        divergences: dict[tuple[str, str], Divergence] = {}
        for title, other in self._found:
            now = _corrected(title.text, joined)
            other_now = _corrected(other.text, joined)
            same = now.text == other_now.text
            in_use = now.text if same or now.sources else None
            if not same:
                # a note that came later changed what one of them is
                other = next((w for w in (now, other_now) if w.sources), other)
            pair = (_key(_bare(title.text)), _key(_bare(other.text)))
            if pair[0] != pair[1]:
                divergences.setdefault(pair, Divergence((title, other), in_use))
        return replace(joined, divergences=tuple(divergences.values()))

    def form(self, name: str) -> tuple[int, str] | None:
        """The term, and the language, in which the name is the form."""
        return self._with_form(name, _key)

    def as_decided(self, title: str) -> Writing:
        """The name in a title, with what Enzo decided about the words in it."""
        name = _corrected(" ".join(title.replace("_", " ").split()), self._decided)
        return replace(name, sources=(ENZO, *name.sources)) if name.sources else name

    def add(self, titles: list[str], names: list[Writing], note: Note) -> None:
        """Add the names a title gives to the term they are about."""
        source = f"vault/{note.path}"
        main, *others = [name.text for name in names]
        if not self._is_doubt(main):
            position = self._place(main, note, source)
            for other in others:
                if self._named(other) is None and not self._is_doubt(other):
                    self._add_other(position, main, other, source)
            if self.terms[position].note is None:
                self.terms[position] = replace(self.terms[position], note=note.path)
        for title, name in zip(titles, names, strict=True):
            if title != name.text:
                self._add_title(title, name, source)
            self._list_errors(name.text, source)

    def _is_doubt(self, name: str) -> bool:
        """Whether Enzo decided that it is a doubt. Inside a longer name, it is not."""
        report = correct([Segment(0, 0, name)], self._decided)
        return any(doubt.original == _bare(name) for doubt in report.doubts)

    def _place(self, name: str, note: Note, source: str) -> int:
        """The term that the note is about, which is created if there is none."""
        position = self._named(name)
        if position is not None:
            return position
        match self._misread(name):
            case [(position, Variant(ambiguous=False, lang=lang))] if (
                self.terms[position].note is None
            ):
                # a source had the title as an error, so the old form may be right too
                self._respell(position, lang, name, source, same_name=False)
                return position
        if same := self._same_name(name):
            self._respell(*same, name, source)
            return same[0]
        self._list_similar(name, source)
        self.terms.append(Term({"any": name}, note.category, (source,)))
        position = len(self.terms) - 1
        self._accept(position, name)
        return position

    def _add_other(self, position: int, main: str, other: str, source: str) -> None:
        """Add the other name that a title gives."""
        same = self._same_name(other)
        if same and ENZO in self.terms[same[0]].sources:
            self._respell(*same, other, source)
            return
        term = self.terms[position]
        for lang, form in term.forms.items():
            if _loose(form) == _loose(main):
                continue
            same_name = _loose(form) == _loose(other)
            if same_name or _one_letter_apart(form, other):
                self._respell(position, lang, other, source, same_name)
                return
        self._list_similar(other, source)
        # the variants of a term that was already known are in the languages it had
        if term.sources == (source,) and _portuguese(main) != _portuguese(other):
            langs = ("pt", "en") if _portuguese(main) else ("en", "pt")
            forms = dict(zip(langs, (main, other), strict=True))
            self.terms[position] = replace(term, forms=forms)
        self._accept(position, other)

    def _add_title(self, title: str, name: Writing, source: str) -> None:
        """Have the title replaced by the form of the term that its name is about."""
        right, sources = name.text, name.sources
        if form := self.form(right) or self._same_name(right):
            position, lang = form
            right = self.terms[position].forms[lang]
            sources = sources or self.terms[position].sources
            if not self._misread(title):
                self._add_variant(position, lang, title, sources)
        if sources:
            self._list(title, source, right, sources)

    # Finding the term of a name

    def _named(self, name: str) -> int | None:
        """The term that has it as a right name."""
        for position, term in enumerate(self.terms):
            if any(_key(known) == _key(name) for known in term.names):
                return position
        return None

    def _same_name(self, name: str) -> tuple[int, str] | None:
        """The term, and the language, whose form is a spelling of the name."""
        if any(variant.ambiguous for _, variant in self._misread(name)):
            return None
        return self._with_form(name, _loose)

    def _with_form(
        self, name: str, equal: Callable[[str], str]
    ) -> tuple[int, str] | None:
        for position, term in enumerate(self.terms):
            for lang, form in term.forms.items():
                if equal(form) == equal(name):
                    return position, lang
        return None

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

    def _make_right(self, name: str) -> None:
        """A right name is not a variant of any term."""
        for position, wrong in self._misread(name):
            term = self.terms[position]
            kept = tuple(variant for variant in term.variants if variant != wrong)
            self.terms[position] = replace(term, variants=kept)

    def _accept(self, position: int, name: str) -> None:
        """Add a right name. In "da Torre", the article of "A Torre" is not heard."""
        self._make_right(name)
        for right in (name, _bare(name)):
            if self._named(right) is None:
                term = self.terms[position]
                accepted = (*term.accepted, right)
                self.terms[position] = replace(term, accepted=accepted)

    def _add_variant(
        self, position: int, lang: str, text: str, sources: tuple[str, ...]
    ) -> None:
        term = self.terms[position]
        variants = (*term.variants, Variant(text, lang, sources))
        self.terms[position] = replace(term, variants=variants)

    def _respell(
        self, position: int, lang: str, name: str, source: str, same_name: bool = True
    ) -> None:
        """Choose between the form and how a title writes it. The article does not count.

        The title prevails, unless Enzo decided the form or another note wrote it. What
        is not chosen becomes a variant, if it is the `same_name` in another spelling;
        otherwise both are right.
        """
        term = self.terms[position]
        old = term.forms[lang]
        new = old[: len(old) - len(_bare(old))] + _bare(name)
        if _key(new) == _key(old):
            return
        # "ShadycreekRun" is how a file is named, not how the name is written
        glued = _glued(new) == _glued(old)
        self._make_right(new)
        if ENZO in term.sources or term.note or glued:
            chosen, left, sources = old, new, term.sources
        else:
            chosen, left, sources = new, old, (source,)
        self.terms[position] = replace(
            self.terms[position],
            forms=term.forms | {lang: chosen},
            sources=tuple(dict.fromkeys((*sources, *term.sources))),
        )
        if (same_name or glued) and self._named(left) is None:
            self._add_variant(position, lang, left, sources)
            # the variant has the article of the form
            name = new
        else:
            self._accept(position, left)
        self._list(name, source, old, term.sources)

    # Listing

    def _list_similar(self, name: str, source: str) -> None:
        """A new name may be another spelling of a known one, or just look like it."""
        for term in self.terms:
            for known in term.names:
                if _may_be(name, known):
                    self._list(name, source, known, term.sources)
                    break

    def _list_errors(self, name: str, source: str) -> None:
        """What the other sources have as wrong, and is right because it is in a title."""
        known = _corrected(name, self._base)
        if known.sources:
            self._list(name, source, known.text, known.sources)
        for doubt in correct([Segment(0, 0, name)], self._base).doubts:
            for form in doubt.options:
                self._list(name, source, form, doubt.sources)

    def _list(self, name: str, source: str, other: str, sources: Iterable[str]) -> None:
        writings = (
            Writing(name, (source,)),
            Writing(other, tuple(dict.fromkeys(sources))),
        )
        if writings[0].sources != writings[1].sources:
            self._found.append(writings)


def _corrected(text: str, lexicon: Lexicon) -> Writing:
    """What the correction makes of it, and who says so, if anything is replaced."""
    report = correct([Segment(0, 0, text)], lexicon)
    sources = [source for found in report.replacements for source in found.sources]
    return Writing(report.texts[0], tuple(dict.fromkeys(sources)))


def _bare(name: str) -> str:
    """Without the article."""
    return name[_ARTICLE.match(name).end() :]


def _portuguese(name: str) -> bool:
    return bool(_PORTUGUESE.search(name))


_key = cache(key_of)


def _glued(name: str) -> str:
    """Equal for names that differ only in case, spaces or hyphens."""
    return re.sub(r"[\s-]", "", _key(name))


@cache
def _loose(name: str) -> str:
    """Equal for two spellings of a name.

    They differ only in article, accents, signs, doubled letters, or "m" and "n" at the
    end of a word, as in "Névoa de Jasmim" and "Névoa de Jasmin". A number, as in "Otto
    II", is in digits or capital letters, so it is never taken for doubled letters.
    """
    plain = re.sub(r"m\b", "n", _bare(_key(name)))
    plain = re.sub(r"\b[ivx]+\b", lambda number: number[0].upper(), plain)
    letters = "".join(filter(str.isalnum, unicodedata.normalize("NFKD", plain)))
    return re.sub(r"([^\dIVX])\1+", r"\1", letters)


def _one_letter_apart(name: str, other: str) -> bool:
    short, long = sorted((_loose(name), _loose(other)), key=len)
    if len(short) < _COMPARABLE or len(long) - len(short) > 1:
        return False
    if re.findall(r"[\dIVX]", short) != re.findall(r"[\dIVX]", long):
        return False
    if len(short) == len(long):
        return sum(a != b for a, b in zip(short, long, strict=True)) == 1
    return any(long[:i] + long[i + 1 :] == short for i in range(len(long)))


def _may_be(name: str, known: str) -> bool:
    """Whether the new name may be the known one, or its first words, misspelled."""
    if _loose(name) == _loose(known) or _one_letter_apart(name, known):
        return True
    first = " ".join(known.split()[: len(name.split())])
    return _loose(name) == _loose(first) and _key(name) != _key(first)
