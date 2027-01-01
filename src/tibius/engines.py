"""Interfaces of the replaceable engines."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class Segment:
    """A stretch of speech, in seconds. Without text, it was heard but not made out."""

    start: float
    end: float
    text: str


class Transcriber(Protocol):
    """Speech recognition. `name` and `model` identify what produced a transcription."""

    name: str
    model: str

    def transcribe(self, audio: Path) -> list[Segment]:
        """Transcribe a mono 16 kHz 16-bit WAV. Times count from the start of `audio`.

        Speech that is detected but gives no text comes as a segment with empty text if
        it lasts two seconds or more; anything shorter is left out, because it cannot be
        told from the imprecision of the engines. Silence gives no segment.
        """
        ...


# Engines are imprecise about where a text starts and ends, so a short stretch of
# speech without text is more often a pause or that imprecision than something lost.
_SHORTEST_LOSS = 2.0
# Engines may also skip speech and stretch the few words they got over all of it. Nobody
# speaks slower than this, in seconds, so the rest of the speech has no text.
_LONGEST_WORD = 1.5
# A silence longer than this, in seconds, is not part of the speech around it.
_LONGEST_PAUSE = 1.0


def with_lost_speech(
    heard: list[Segment], speech: list[tuple[float, float]]
) -> list[Segment]:
    """Add a segment without text wherever there is speech that no text accounts for.

    `speech` has the intervals in which the voice detector found someone talking.
    """
    texts = sorted(heard, key=lambda segment: segment.start)
    losses = [loss for interval in speech for loss in _uncovered(*interval, texts)]
    result: list[Segment] = []
    for segment in sorted([*texts, *losses], key=lambda segment: segment.start):
        last = result[-1] if result else None
        both_lost = last and not segment.text and not last.text
        if both_lost and segment.start - last.end <= _LONGEST_PAUSE:
            result[-1] = Segment(last.start, segment.end, "")
            continue
        if last and not segment.text and segment.start < last.end:
            result[-1] = Segment(last.start, segment.start, last.text)
        result.append(segment)
    return result


def _uncovered(start: float, end: float, texts: list[Segment]) -> list[Segment]:
    losses = []
    for text in texts:
        words = len(text.text.split())
        covered = min(text.end, text.start + words * _LONGEST_WORD + _LONGEST_PAUSE)
        if covered <= start or text.start >= end:
            continue
        if text.start - start >= _SHORTEST_LOSS:
            losses.append(Segment(start, text.start, ""))
        start = max(start, covered)
    if end - start >= _SHORTEST_LOSS:
        losses.append(Segment(start, end, ""))
    return losses
