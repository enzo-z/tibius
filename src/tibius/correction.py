"""Replaces the variants of the lexicon, whole words only, and reports each change."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from tibius.lexicon import Lexicon, Reading, words_of

# part of what produced a correction: raise it when the rules below change
RULE_VERSION = 1

# their names are ordinary words too, so they only have a capital if spoken text had one
_ORDINARY_WORDS = {"rule", "spell"}


class Spoken(Protocol):
    start: float
    text: str


@dataclass(frozen=True)
class Replacement:
    """A variant that was replaced.

    `start` and `end` count characters in the raw text of the segment, and `time` is
    the second of the recording where the segment starts. `sources` is who says that
    `original` stands for `result`: old dictionaries or "enzo".
    """

    segment: int
    time: float
    start: int
    end: int
    original: str
    result: str
    sources: list[str]


@dataclass(frozen=True)
class Doubt:
    """An ambiguous variant, left as it was, and the forms it may stand for."""

    segment: int
    time: float
    start: int
    end: int
    original: str
    options: list[str]
    sources: list[str]


@dataclass(frozen=True)
class Correction:
    """The corrected text of each segment and the report of how it came to be."""

    texts: list[str]
    replacements: list[Replacement]
    doubts: list[Doubt]

    @classmethod
    def from_dict(cls, content: dict[str, Any]) -> "Correction":
        return cls(
            content["texts"],
            [Replacement(**entry) for entry in content["replacements"]],
            [Doubt(**entry) for entry in content["doubts"]],
        )


def correct(segments: Sequence[Spoken], lexicon: Lexicon) -> Correction:
    correction = Correction([], [], [])
    for position, segment in enumerate(segments):
        text, done = segment.text, 0
        pieces = []
        for start, end, readings in _variants_in(text, lexicon):
            original = text[start:end]
            place = (position, segment.start, start, end, original)
            options = list(dict.fromkeys(_written(original, r) for r in readings))
            sources = list(
                dict.fromkeys(s for r in readings for s in r.variant.sources)
            )
            if len(options) > 1 or any(r.variant.ambiguous for r in readings):
                correction.doubts.append(Doubt(*place, options, sources))
                continue
            [result] = options
            correction.replacements.append(Replacement(*place, result, sources))
            pieces += [text[done:start], result]
            done = end
        correction.texts.append("".join([*pieces, text[done:]]))
    return correction


def _variants_in(text: str, lexicon: Lexicon) -> list[tuple[int, int, list[Reading]]]:
    """Where the variants are. The longest name wins, so right names are not split."""
    words = words_of(text)
    found = []
    first = 0
    while first < len(words):
        start = words[first][0]
        size, end, readings = _name_at(
            text, words[first : first + lexicon.longest], lexicon
        )
        if readings:
            found.append((start, end, readings))
        first += size
    return found


def _name_at(
    text: str, words: list[tuple[int, int]], lexicon: Lexicon
) -> tuple[int, int, list[Reading]]:
    """The size in words of the name these words start with, its end and its readings."""
    start = words[0][0]
    for size in range(len(words), 0, -1):
        end = words[size - 1][1]
        # "Belkin's" is Belkin, unless the possessive is part of the name
        owner = end - 2 if text[start:end].endswith(("'s", "\u2019s")) else end
        for stop in (end, owner):
            name = text[start:stop]
            if lexicon.knows(name):
                return size, stop, []
            if readings := lexicon.readings(name):
                return size, stop, readings
    return 1, words[0][1], []


def _written(original: str, reading: Reading) -> str:
    if reading.term.category in _ORDINARY_WORDS and original.islower():
        return reading.form.lower()
    return reading.form
