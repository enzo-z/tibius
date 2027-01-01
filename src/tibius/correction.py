"""Replaces the variants of the lexicon, whole words only, and reports each change."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from tibius.lexicon import Lexicon, Reading, words_of

# part of what produced a correction: raise it when the rules below change
RULE_VERSION = 2

# every name in them is ordinary words too; other terms say it one by one
_ORDINARY_CATEGORIES = {"rule", "spell"}
_ARTICLES = {"o", "a", "os", "as", "the"}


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
    """A variant left as it was, and the forms it may stand for.

    Either it is ambiguous, or more than one term has it as a variant.
    """

    segment: int
    time: float
    start: int
    end: int
    original: str
    options: list[str]
    sources: list[str]


@dataclass(frozen=True)
class CorrectionReport:
    """The corrected text of each segment, what was replaced and what is in doubt."""

    texts: list[str]
    replacements: list[Replacement]
    doubts: list[Doubt]

    @classmethod
    def from_dict(cls, content: dict[str, Any]) -> "CorrectionReport":
        return cls(
            content["texts"],
            [Replacement(**entry) for entry in content["replacements"]],
            [Doubt(**entry) for entry in content["doubts"]],
        )


def correct(segments: Sequence[Spoken], lexicon: Lexicon) -> CorrectionReport:
    report = CorrectionReport([], [], [])
    for position, segment in enumerate(segments):
        text, done = segment.text, 0
        pieces = []
        for start, end, readings in _variants_in(text, lexicon):
            original = text[start:end]
            place = {
                "segment": position,
                "time": segment.start,
                "start": start,
                "end": end,
                "original": original,
            }
            options = list(dict.fromkeys(_written(original, r) for r in readings))
            sources = list(
                dict.fromkeys(s for r in readings for s in r.variant.sources)
            )
            if len(options) > 1 or any(r.variant.ambiguous for r in readings):
                report.doubts.append(Doubt(**place, options=options, sources=sources))
                continue
            [result] = options
            report.replacements.append(
                Replacement(**place, result=result, sources=sources)
            )
            pieces += [text[done:start], result]
            done = end
        report.texts.append("".join([*pieces, text[done:]]))
    return report


def _variants_in(text: str, lexicon: Lexicon) -> list[tuple[int, int, list[Reading]]]:
    """Where the variants are. The longest name wins, so right names are not split.

    A right name that starts with an article does not hide a name that starts after the
    article and ends after it: in "o Starosta Fedar", "o Starosta" is not looked at.
    """
    words = words_of(text)
    found = []
    first = 0

    def name_at(position: int) -> tuple[int, int, list[Reading]]:
        return _name_at(text, words[position : position + lexicon.longest], lexicon)

    while first < len(words):
        start, article_end = words[first]
        size, end, readings = name_at(first)
        article = text[start:article_end].lower() in _ARTICLES
        if article and size > 1 and not readings and name_at(first + 1)[0] >= size:
            size = 1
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
    """The form, which only gains a capital letter if it can be nothing but a name."""
    term = reading.term
    ordinary = term.ordinary_words or term.category in _ORDINARY_CATEGORIES
    return reading.form.lower() if ordinary and original.islower() else reading.form
