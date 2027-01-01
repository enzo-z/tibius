"""Joins the sources of the lexicon, and lists where they write a name differently.

A decision of Enzo prevails over the title of a note, which prevails over the rest.
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import replace
from functools import cache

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

# what a note is about, as far as its folder tells
_CATEGORIES = {"Characters": "character", "Lore": "lore"}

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
    found = [(names, note.path) for note in notes if (names := names_in(note.title))]
    # a term has one note, so a title equal to its form goes before the other ones
    for names, path in sorted(found, key=lambda entry: union.distance(entry[0][0])):
        union.add(names, path)
    return Lexicon(tuple(union.terms), tuple(union.divergences.values()))


def names_in(title: str) -> list[str]:
    """The names a title gives to one thing, the main one first.

    "Raven's Den (Covil dos Corvos)" has two names. What follows a comma describes, as in
    "Kord, o Stormlord", and parentheses at the beginning tell a place.
    """
    plain = unicodedata.normalize("NFC", title).replace("_", " ")
    plain = _PLACE_BEFORE.sub("", " ".join(plain.split()))
    both = _NAME_AFTER.match(plain)
    names = []
    for part in both.groups() if both else (plain,):
        name = part.partition(",")[0]
        if any(character.isalpha() for character in name):
            words = words_of(name)
            names.append(name[words[0][0] : words[-1][1]])
    return names


class _Union:
    """The terms while they are joined. A term is told by its position."""

    def __init__(self, base: Lexicon):
        self.terms = list(base.terms)
        self.divergences = {
            tuple(writing.text for writing in divergence.writings): divergence
            for divergence in base.divergences
        }

    def distance(self, name: str) -> int:
        """0 for the form of a term, 1 for another of its names and 2 for no name."""
        position = self._named(name)
        if position is None:
            return 2
        return 0 if self._lang_of(position, name) else 1

    def add(self, names: list[str], path: str) -> None:
        name, *others = names
        source = f"vault/{path}"
        position = self._place(name, path, source)
        if position is None:
            return
        for other in others:
            self._add_other(position, name, other, source)

    def _place(self, name: str, path: str, source: str) -> int | None:
        """Give the note to the term it is about, which is created if there is none.

        Returns None if Enzo decided that the title is a doubt between terms.
        """
        position = self._named(name)
        if position is not None:
            if self.terms[position].note is None:
                if lang := self._lang_of(position, name):
                    self._respell(position, lang, name, source)
                self._attach(position, path)
            return position

        misread = self._misread(name)
        only = len(misread) == 1 and not misread[0][1].ambiguous
        if self._decided(misread):
            self._make_right(name, source)  # refuses, and lists it
            if not only:
                return None
            self._attach(misread[0][0], path)
            return misread[0][0]
        if only and self.terms[misread[0][0]].note is None:
            [(position, variant)] = misread
            self._drop(position, variant)
            self._respell(position, variant.lang, name, source, same_name=False)
            self._attach(position, path)
            return position

        position = None if misread else self._alike(name)
        if position is not None:
            self._attach(position, path)
            for lang, form in self.terms[position].forms.items():
                if _same_name(form, name):
                    self._respell(position, lang, name, source)
                    return position
            self._accept(position, name, source)
            return position

        self._make_right(name, source)
        category = _CATEGORIES[path.partition("/")[0]]
        self.terms.append(Term({"any": name}, category, (source,), note=path))
        position = len(self.terms) - 1
        self._accept(position, _bare(name), source)
        self._list_similar(position, name, source)
        return position

    def _add_other(self, position: int, main: str, other: str, source: str) -> None:
        """Add the other name that a title gives. If it is of another term, it stays so."""
        if self._named(other) is not None or not self._make_right(other, source):
            return
        term = self.terms[position]
        for lang, form in term.forms.items():
            if _same_name(form, main):
                continue
            same_name = _same_name(form, other)
            if same_name or _one_letter_apart(form, other):
                self._respell(position, lang, other, source, same_name)
                return
        if term.forms == {"any": main} and _portuguese(main) != _portuguese(other):
            langs = ("pt", "en") if _portuguese(main) else ("en", "pt")
            # a term that was already known may have variants in "any"
            if not term.variants:
                forms = dict(zip(langs, (main, other), strict=True))
                self.terms[position] = replace(term, forms=forms)
        self._accept(position, other, source)
        self._list_similar(position, other, source)

    # Finding the term of a name

    def _named(self, name: str) -> int | None:
        """The term that has it as a right name, and rather as a form."""
        for names_of in (lambda term: term.forms.values(), lambda term: term.accepted):
            for position, term in enumerate(self.terms):
                if any(_key(known) == _key(name) for known in names_of(term)):
                    return position
        return None

    def _lang_of(self, position: int, name: str) -> str | None:
        """The language in which the name is the form of the term."""
        forms = self.terms[position].forms
        return next((g for g, form in forms.items() if _key(form) == _key(name)), None)

    def _misread(self, name: str) -> list[tuple[int, Variant]]:
        """The terms that have it as a variant, with or without the article."""
        keys = {_key(name), _key(_bare(name))}
        return [
            (position, variant)
            for position, term in enumerate(self.terms)
            for variant in term.variants
            if _key(variant.text) in keys
        ]

    def _alike(self, name: str) -> int | None:
        """A term without a note whose name is this one, in another spelling."""
        free = [(p, term) for p, term in enumerate(self.terms) if term.note is None]
        for same in (lambda a, b: _loose(a) == _loose(b), _same_name):
            for position, term in free:
                if any(same(known, name) for known in _names_of(term)):
                    return position
        return None

    def _decided(self, misread: list[tuple[int, Variant]]) -> bool:
        return any(
            ENZO in variant.sources or ENZO in self.terms[position].sources
            for position, variant in misread
        )

    # Changing the terms

    def _attach(self, position: int, path: str) -> None:
        if self.terms[position].note is None:
            self.terms[position] = replace(self.terms[position], note=path)

    def _drop(self, position: int, variant: Variant) -> None:
        term = self.terms[position]
        others = tuple(other for other in term.variants if other != variant)
        self.terms[position] = replace(term, variants=others)

    def _make_right(self, name: str, source: str) -> bool:
        """Let the name be right, if it was a variant, unless Enzo decided otherwise."""
        misread = self._misread(name)
        decided = self._decided(misread)
        for position, variant in misread:
            form = self.terms[position].forms[variant.lang]
            replaced = decided and len(misread) == 1 and not variant.ambiguous
            in_use = form if replaced else None
            self._list(name, source, form, variant.sources, in_use)
            if not decided:
                self._drop(position, variant)
        return not decided

    def _accept(self, position: int, name: str, source: str) -> None:
        """Add a right name. In "da Torre", the article of "A Torre" is not heard."""
        for right in (name, _bare(name)):
            if self._named(right) is None and self._make_right(right, source):
                term = self.terms[position]
                accepted = (*term.accepted, right)
                self.terms[position] = replace(term, accepted=accepted)

    def _respell(
        self, position: int, lang: str, name: str, source: str, same_name: bool = True
    ) -> None:
        """Choose between the form and how a title writes it. The article does not count.

        What is not chosen becomes a variant, if it is the `same_name` in another
        spelling; otherwise both are right.
        """
        term = self.terms[position]
        old = term.forms[lang]
        new = old[: len(old) - len(_bare(old))] + _bare(name)
        if new == old:
            return
        # "ShadycreekRun" is how a file is named, not how the name is written
        glued = "".join(_bare(old).split()) == _bare(name)
        if ENZO in term.sources or glued:
            chosen, left, sources = old, new, term.sources
        else:
            chosen, left, sources = new, old, (source,)
        self.terms[position] = replace(
            term,
            forms=term.forms | {lang: chosen},
            sources=tuple(dict.fromkeys((*sources, *term.sources))),
        )
        in_use = None
        if self._named(left) is None:
            if same_name:
                in_use = chosen
                more = {
                    "variants": (*term.variants, Variant(left, lang, sources)),
                }
            else:
                more = {"accepted": (*term.accepted, left)}
            self.terms[position] = replace(self.terms[position], **more)
        self._list(name, source, old, term.sources, in_use)

    # Listing

    def _list_similar(self, position: int, name: str, source: str) -> None:
        """A new name may be another spelling of a known one, or just look like it."""
        for other, term in enumerate(self.terms):
            if other != position:
                for known in _names_of(term):
                    if _may_be(name, known):
                        self._list(name, source, known, term.sources)
                        break

    def _list(
        self,
        name: str,
        source: str,
        other: str,
        sources: tuple[str, ...],
        in_use: str | None = None,
    ) -> None:
        writings = (Writing(name, (source,)), Writing(other, sources))
        self.divergences.setdefault((name, other), Divergence(writings, in_use))


def _names_of(term: Term) -> tuple[str, ...]:
    return (*term.forms.values(), *term.accepted)


def _bare(name: str) -> str:
    """Without the article."""
    return name[_ARTICLE.match(name).end() :]


def _portuguese(name: str) -> bool:
    return bool(_PORTUGUESE.search(name))


_key = cache(key_of)


@cache
def _loose(name: str) -> str:
    """Equal for names that differ only in article, accents, signs or doubled letters."""
    letters = unicodedata.normalize("NFKD", _bare(key_of(name)))
    return re.sub(r"(.)\1+", r"\1", "".join(filter(str.isalnum, letters)))


def _same_name(name: str, other: str) -> bool:
    """Whether they are one name in two spellings.

    A letter changed in one of several words also counts, as in "Névoa de Jasmin" and
    "Névoa de Jasmim". In a name of one word, it may well be another name.
    """
    if _loose(name) == _loose(other):
        return True
    words, others = _bare(name).split(), _bare(other).split()
    if len(words) != len(others) or len(words) == 1:
        return False
    pairs = zip(words, others, strict=True)
    changed = [(a, b) for a, b in pairs if _loose(a) != _loose(b)]
    return len(changed) == 1 and _one_letter_apart(*changed[0])


def _one_letter_apart(name: str, other: str) -> bool:
    short, long = sorted((_loose(name), _loose(other)), key=len)
    if len(short) < _COMPARABLE or len(long) - len(short) > 1:
        return False
    if re.findall(r"\d", name) != re.findall(r"\d", other):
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
