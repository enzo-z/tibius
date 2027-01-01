"""The terms of the campaign and how each one is written. Read from data, not code."""

import hashlib
import json
import re
import unicodedata
from dataclasses import asdict, dataclass, fields
from functools import cached_property
from pathlib import Path
from typing import Any

from tibius.errors import TibiusError

BASE_LEXICON = Path(__file__).resolve().parent / "data" / "lexicon.json"
FORMAT_VERSION = 1

# letters with their accents, plus what hyphens and apostrophes join to them
_LETTERS = r"\w[\w\u0300-\u036f]*"
_WORD = re.compile(rf"{_LETTERS}(?:[-\u2010\u2011'\u2019]{_LETTERS})*")
_SAME_SIGN = str.maketrans("\u2010\u2011\u2019", "--'")


def words_of(text: str) -> list[tuple[int, int]]:
    """Where each word starts and ends. "Belkin-Atlas" and "D'Ávila" are one word."""
    return [found.span() for found in _WORD.finditer(text)]


def key_of(name: str) -> str:
    """Two writings that differ only in case, spacing or kind of sign have one key."""
    plain = unicodedata.normalize("NFC", name).translate(_SAME_SIGN)
    return " ".join(plain.casefold().split())


@dataclass(frozen=True)
class Variant:
    """A wrong writing of the form in `lang`. An ambiguous one is also a common word."""

    text: str
    lang: str
    sources: tuple[str, ...]
    ambiguous: bool = False


@dataclass(frozen=True)
class Term:
    """A name of the campaign.

    `forms` has the canonical form in each language, "pt" and "en", or only "any" when
    the same name is used in both. `accepted` are other right names, such as a short
    one: they are recognized and stay as spoken. `ordinary_words` tells that the name is
    also ordinary speech, such as "divergência". `note` is the note of the vault about it:
    its path from there, as the file is named. A source that is a note is "vault/" and
    that path.
    """

    forms: dict[str, str]
    category: str
    sources: tuple[str, ...]
    accepted: tuple[str, ...] = ()
    variants: tuple[Variant, ...] = ()
    ordinary_words: bool = False
    note: str | None = None

    @cached_property
    def names(self) -> tuple[str, ...]:
        """The right ones."""
        return (*self.forms.values(), *self.accepted)


@dataclass(frozen=True)
class Reading:
    """What a variant may stand for."""

    form: str
    term: Term
    variant: Variant


@dataclass(frozen=True)
class Writing:
    """A way to write a name, and who writes it so."""

    text: str
    sources: tuple[str, ...]


@dataclass(frozen=True)
class Divergence:
    """Writings of what may be one name, for Enzo to decide.

    `in_use` is the one that replaces the others for now. Without it, each one stays as
    spoken.
    """

    writings: tuple[Writing, ...]
    in_use: str | None = None


@dataclass(frozen=True)
class Lexicon:
    """`divergences` are the ones found on joining the sources."""

    terms: tuple[Term, ...]
    divergences: tuple[Divergence, ...] = ()

    @classmethod
    def load(cls, path: Path = BASE_LEXICON) -> "Lexicon":
        try:
            content = json.loads(path.read_text(encoding="utf-8"))
            if content["format_version"] != FORMAT_VERSION:
                raise ValueError(f"versão {content['format_version']} desconhecida")
            lexicon = cls(tuple(_term(entry) for entry in content["terms"]))
            variants = [v.text for term in lexicon.terms for v in term.variants]
            if both := [name for name in variants if lexicon.knows(name)]:
                # the variant would never be replaced, without anyone noticing
                raise ValueError(f"nomes que estão como certos e errados: {both}")
            return lexicon
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            raise TibiusError(
                f"Não foi possível usar o léxico em {path}. Detalhe: {error}"
            ) from error

    @cached_property
    def fingerprint(self) -> str:
        """Changes whenever a term changes, but not when the file is just reformatted."""
        content = json.dumps([asdict(term) for term in self.terms], sort_keys=True)
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    @cached_property
    def longest(self) -> int:
        """How many words the longest name has."""
        names = [*self._right, *self._wrong]
        return max((len(words_of(name)) for name in names), default=1)

    def knows(self, name: str) -> bool:
        """Whether it is a right name, to be left as spoken."""
        return key_of(name) in self._right

    def readings(self, name: str) -> list[Reading]:
        """What it may stand for, if it is a variant."""
        return self._wrong.get(key_of(name), [])

    @cached_property
    def _right(self) -> set[str]:
        return {key_of(name) for term in self.terms for name in term.names}

    @cached_property
    def _wrong(self) -> dict[str, list[Reading]]:
        readings: dict[str, list[Reading]] = {}
        for term in self.terms:
            for variant in term.variants:
                reading = Reading(term.forms[variant.lang], term, variant)
                readings.setdefault(key_of(variant.text), []).append(reading)
        return readings


def _check_fields(entry: dict[str, Any], known: set[str]) -> None:
    """A field with a typing mistake would be ignored without anyone noticing."""
    if unknown := entry.keys() - known:
        raise ValueError(f"campo desconhecido {unknown} em {entry}")


def _check_names(field: str, names: Any, entry: dict[str, Any]) -> None:
    if not isinstance(names, list) or not all(
        isinstance(name, str) and name.strip() for name in names
    ):
        raise ValueError(f"{field} precisa ser uma lista de nomes em {entry}")


def _term(entry: dict[str, Any]) -> Term:
    _check_fields(entry, {field.name for field in fields(Term)})
    for variant in entry.get("variants", {}).values():
        _check_fields(variant, {"lang", "sources", "ambiguous"})
    try:
        _check_names("forms", list(entry["forms"].values()), entry)
        _check_names("accepted", entry.get("accepted", []), entry)
        _check_names("variants", list(entry.get("variants", {})), entry)
        if not entry["forms"]:
            raise ValueError(f"forms está vazio em {entry}")
        term = Term(
            forms=dict(entry["forms"]),
            category=entry["category"],
            sources=tuple(entry["sources"]),
            accepted=tuple(entry.get("accepted", ())),
            variants=tuple(
                Variant(
                    text,
                    variant["lang"],
                    tuple(variant["sources"]),
                    variant.get("ambiguous", False),
                )
                for text, variant in entry.get("variants", {}).items()
            ),
            ordinary_words=entry.get("ordinary_words", False),
            note=entry.get("note"),
        )
    except KeyError as missing:
        raise ValueError(f"falta {missing} no termo {entry}") from missing
    for variant in term.variants:
        if variant.lang not in term.forms:
            raise ValueError(
                f'a variante "{variant.text}" é do idioma "{variant.lang}", '
                "em que o termo não tem forma canônica"
            )
    return term
