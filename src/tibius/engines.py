"""Interfaces of the replaceable engines."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol


@dataclass(frozen=True)
class Segment:
    """A stretch of recognized speech, in seconds."""

    start: float
    end: float
    text: str


@dataclass(frozen=True)
class Turn:
    """A stretch in which a voice speaks, in seconds. `voice` is the engine's own label."""

    start: float
    end: float
    voice: str


class Diarizer(Protocol):
    """Separation of voices. `name` and `model` identify what produced the turns."""

    name: str
    model: str

    def settings(self, participants: int | None) -> dict[str, Any]:
        """Whatever else changes the turns, to be recorded with them as JSON.

        Voices told apart with other settings are told apart again.
        """
        ...

    def check(self) -> None:
        """Raise a TibiusError if something the user has to provide is missing.

        It is called before any long work, so it may download the model but not load it.
        """
        ...

    def diarize(self, audio: Path, participants: int | None) -> list[Turn]:
        """Tell who speaks when in a mono 16 kHz 16-bit WAV, one voice at a time.

        Times count from the start of `audio`. `participants` is how many people were in
        the session, if known. It is a hint: not everyone speaks in every excerpt, and
        someone may have been left out of the count. Speech whose voice cannot be told
        gives no turn. It runs outside the main thread, beside the transcription.
        """
        ...


class Transcriber(Protocol):
    """Speech recognition. `name` and `model` identify what produced a transcription."""

    name: str
    model: str

    def transcribe(self, audio: Path) -> list[Segment]:
        """Transcribe a mono 16 kHz 16-bit WAV. Times count from the start of `audio`."""
        ...
