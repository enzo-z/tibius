"""The recording being transcribed and the excerpt chosen from it."""

import math
import os
import re
from dataclasses import dataclass
from pathlib import Path

from tibius.errors import TibiusError

_TIMESTAMP = re.compile(r"(?:([0-9]{1,3}):)?([0-5]?[0-9]):([0-5][0-9])")


@dataclass(frozen=True)
class Recording:
    """A recording file, identified without reading it whole: it can have many GB."""

    path: Path
    size: int
    modified_ns: int

    @classmethod
    def locate(cls, path: Path) -> "Recording":
        path = Path(os.path.abspath(path))
        if not path.is_file():
            raise TibiusError(
                f"Gravação não encontrada: {path}. Verifique se o disco está conectado "
                "e se o arquivo não foi movido nem renomeado."
            )
        status = path.stat()
        return cls(path, status.st_size, status.st_mtime_ns)


class ExcerptError(TibiusError):
    """The `side` of the excerpt, `start` or `end`, is what has to be corrected."""

    def __init__(self, message: str, side: str):
        super().__init__(message)
        self.side = side


@dataclass(frozen=True)
class Excerpt:
    """An interval in whole seconds, counted from the beginning of the recording."""

    start: int
    end: int

    @classmethod
    def parse(cls, start: str | None, end: str | None, duration: float) -> "Excerpt":
        """Without a start or an end, that side goes as far as the recording does."""
        excerpt = cls(
            0 if start is None else _parse_side(start, "start"),
            # rounded up, or the last instants would be left out
            math.ceil(duration) if end is None else _parse_side(end, "end"),
        )
        if end is None and excerpt.end <= excerpt.start:
            raise ExcerptError(
                f"O trecho começa em {format_timestamp(excerpt.start)}, mas o áudio da "
                f"gravação termina em {format_timestamp(duration)}.",
                side="start",
            )
        if excerpt.end <= excerpt.start:
            raise ExcerptError(
                f"O fim do trecho ({format_timestamp(excerpt.end)}) precisa vir depois "
                f"do início ({format_timestamp(excerpt.start)}).",
                side="end",
            )
        if end is not None and excerpt.end > duration:
            raise ExcerptError(
                f"O trecho vai até {format_timestamp(excerpt.end)}, mas o áudio da "
                f"gravação termina em {format_timestamp(duration)}.",
                side="end",
            )
        return excerpt


def _parse_side(text: str, side: str) -> int:
    try:
        return parse_timestamp(text)
    except TibiusError as error:
        raise ExcerptError(str(error), side) from error


def parse_timestamp(text: str) -> int:
    match = _TIMESTAMP.fullmatch(text.strip())
    if not match:
        raise TibiusError(
            f'Minutagem inválida: "{text}". Use HH:MM:SS ou MM:SS, como 01:02:55.'
        )
    hours, minutes, seconds = (int(part or 0) for part in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def format_timestamp(seconds: float) -> str:
    whole = int(seconds)
    return f"{whole // 3600:02}:{whole % 3600 // 60:02}:{whole % 60:02}"
