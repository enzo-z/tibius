"""Joining what was said with the voice that said it."""

from collections import defaultdict
from dataclasses import dataclass

from tibius.engines import Segment, Turn

# The voice must be there for at least this part of the speech. Engines place the edges
# of a speech imprecisely, so it often touches a bit of the turn of somebody else.
_LEAST_PRESENCE = 0.2


@dataclass(frozen=True)
class Speech:
    """A speech and the number of its voice, or None when it could not be identified.

    Voices are numbered from 1, in the order in which they first speak. The numbers only
    mean something within one transcribed excerpt.
    """

    start: float
    end: float
    text: str
    voice: int | None


def join_voices(segments: list[Segment], turns: list[Turn]) -> list[Speech]:
    numbers: dict[str, int] = {}
    speeches = []
    for segment in segments:
        voice = _voice_of(segment, turns)
        if voice is not None:
            numbers.setdefault(voice, len(numbers) + 1)
        speeches.append(
            Speech(segment.start, segment.end, segment.text, numbers.get(voice))
        )
    return speeches


def _voice_of(segment: Segment, turns: list[Turn]) -> str | None:
    """The voice that speaks for most of the segment, if there is one."""
    presence: defaultdict[str, float] = defaultdict(float)
    for turn in turns:
        shared = min(segment.end, turn.end) - max(segment.start, turn.start)
        if shared > 0:
            presence[turn.voice] += shared
    if not presence:
        return None
    voice, longest = max(presence.items(), key=lambda item: item[1])
    enough = longest >= _LEAST_PRESENCE * (segment.end - segment.start)
    majority = longest > sum(presence.values()) / 2
    return voice if enough and majority else None
