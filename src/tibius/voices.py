"""Joining what was said with the voice that said it."""

from collections import defaultdict
from dataclasses import dataclass

from tibius.engines import Segment, Turn

# How a voice is given to a speech. It is recorded with the result, so that a change here
# redoes what depends on it. Raise "version" when the logic changes and not the numbers.
RULE = {
    "version": 2,
    # of all the time with a voice, the part that has to be of the one that is chosen
    "least_share": 0.6,
    # of the whole speech, the part in which that voice has to be there...
    "least_presence": 0.5,
    # ...or, if it speaks only within the speech and starts or ends together with it, as
    # when the speech was given with the pause before or after it
    "least_presence_within": 0.2,
    # seconds by which engines may disagree on the edges of a speech
    "edge": 0.5,
}
_ROUNDING = 1e-6  # seconds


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
    """The voice that is clearly the one of the segment, if there is one."""
    start, end = segment.start, segment.end
    if start >= end:  # an instant: whoever speaks around it
        start, end = start - RULE["edge"], start + RULE["edge"]
    presence: defaultdict[str, float] = defaultdict(float)
    for turn in turns:
        shared = min(end, turn.end) - max(start, turn.start)
        if shared > 0:
            presence[turn.voice] += shared
    if not presence:
        return None
    voice, longest = max(presence.items(), key=lambda item: item[1])
    # A turn that comes from before the speech or goes on after it may be of somebody
    # else, touching a speech whose own voice was not recognized.
    edge = RULE["edge"] + _ROUNDING
    within = any(
        turn.voice == voice
        and turn.start >= start - edge
        and turn.end <= end + edge
        and (turn.start <= start + edge or turn.end >= end - edge)
        for turn in turns
    )
    needed = RULE["least_presence_within" if within else "least_presence"]
    present = longest >= needed * (end - start) - _ROUNDING
    stands_out = longest >= RULE["least_share"] * sum(presence.values()) - _ROUNDING
    return voice if present and stands_out else None
