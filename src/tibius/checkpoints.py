"""Stage results on disk, each with the record of what produced it."""

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from tibius.files import digest, write_whole
from tibius.recording import Excerpt, Recording

FORMAT_VERSION = 1


@dataclass(frozen=True)
class Origin:
    """What produces a stage: the engine, its model and what it reads from.

    `after` is the stage it reads from, or several of them. `settings` is anything else
    that changes the result.
    """

    engine: str
    model: str | None = None
    after: str | tuple[str, ...] | None = None
    settings: dict[str, Any] | None = None


class Checkpoints:
    """The checkpoints of one excerpt.

    A checkpoint is only good for the origin that produced it. The origin includes the
    content of the previous checkpoint, so redoing a stage also redoes the ones after it,
    and stages that read from the same one do not affect each other.
    """

    def __init__(self, folder: Path, recording: Recording, excerpt: Excerpt):
        self._folder = folder
        self._recording = asdict(recording) | {"path": str(recording.path)}
        self._excerpt = asdict(excerpt)

    def load(self, stage: str, origin: Origin) -> Any | None:
        """The output of a completed stage, or None if it has to be done."""
        checkpoint = self._read(stage)
        output = checkpoint.pop("output", None)
        expected = self._header(stage, origin)
        return output if _comparable(checkpoint) == _comparable(expected) else None

    def load_outdated(self, stage: str) -> Any | None:
        """The last output of a stage, whatever produced it."""
        return self._read(stage).get("output")

    def save(self, stage: str, origin: Origin, output: Any) -> None:
        checkpoint = self._header(stage, origin) | {"output": output}
        text = json.dumps(checkpoint, ensure_ascii=False, indent=2)
        write_whole(self._path(stage), text.encode("utf-8"))

    def _header(self, stage: str, origin: Origin) -> dict[str, Any]:
        header = {
            "format_version": FORMAT_VERSION,
            "stage": stage,
            "recording": self._recording,
            "excerpt": self._excerpt,
            "engine": origin.engine,
            "model": origin.model,
            "input": self._input(origin.after),
        }
        return header | ({"settings": origin.settings} if origin.settings else {})

    def _input(self, after: str | tuple[str, ...] | None) -> str | dict | None:
        if isinstance(after, tuple):
            return {stage: digest(self._path(stage)) for stage in after}
        return after and digest(self._path(after))

    def _read(self, stage: str) -> dict[str, Any]:
        try:
            checkpoint = json.loads(self._path(stage).read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return {}
        return checkpoint if isinstance(checkpoint, dict) else {}

    def _path(self, stage: str) -> Path:
        return self._folder / f"{stage}.json"


def _comparable(header: dict[str, Any]) -> dict[str, Any]:
    """The header without the case in which the path was typed: Windows ignores it."""
    match header:
        case {"recording": {"path": str(path)} as recording}:
            same_case = recording | {"path": os.path.normcase(path)}
            return header | {"recording": same_case}
    return header
