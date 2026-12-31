"""Interfaces of the replaceable engines."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class Segment:
    """A stretch of recognized speech, in seconds."""

    start: float
    end: float
    text: str


class Transcriber(Protocol):
    """Speech recognition. `name` and `model` identify what produced a transcription."""

    name: str
    model: str

    def transcribe(self, audio: Path) -> list[Segment]:
        """Transcribe a mono 16 kHz 16-bit WAV. Times count from the start of `audio`."""
        ...
