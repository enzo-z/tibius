"""Choosing recordings where they are, in a window of Windows, without copying them."""

import json
import logging
import re
import subprocess
import sys
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from tibius import audio, file_window
from tibius.errors import TibiusError
from tibius.processes import ProcessGroup
from tibius.recording import Recording, format_timestamp

_logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChosenRecording:
    """A file that was chosen: how long it is, or why it cannot be used."""

    path: Path
    duration: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class Choice:
    """A time the window was opened. While `open`, the rest is not known yet."""

    id: str
    open: bool = True
    recordings: tuple[ChosenRecording, ...] = ()
    error: str | None = None


class Chooser:
    """Opens the window in the background, one at a time, and keeps the last choice.

    `ask` shows the window and returns the chosen paths, none if it was closed.
    """

    def __init__(self, ask: Callable[[], list[Path]]):
        self._ask = ask
        self._starting = threading.Lock()
        self._choice: Choice | None = None

    @property
    def choice(self) -> Choice | None:
        return self._choice

    def open(self) -> Choice:
        """Open the window, or return the choice in progress if it is already open."""
        with self._starting:
            if self._choice is None or not self._choice.open:
                self._choice = Choice(uuid.uuid4().hex)
                threading.Thread(
                    target=self._follow, args=(self._choice.id,), daemon=True
                ).start()
            return self._choice

    def _follow(self, choice_id: str) -> None:
        recordings, error = (), None
        try:
            paths = sorted(self._ask(), key=_natural_order)
            recordings = tuple(_described(path) for path in paths)
        except TibiusError as failure:
            error = str(failure)
        except Exception as failure:
            _logger.exception("Could not choose recordings")
            error = (
                "Não foi possível escolher as gravações. Tente de novo. "
                f"Detalhe: {type(failure).__name__}: {failure}"
            )
        self._choice = Choice(choice_id, False, recordings, error)


def ask_windows() -> list[Path]:
    """Show the window and wait for it. It ends with the tool."""
    group = ProcessGroup()
    try:
        process = subprocess.Popen(
            # the launcher of a virtual environment would leave the window out of the
            # group, and the window only needs the standard library
            [sys._base_executable, "-I", file_window.__file__],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        group.add(process.pid)
        answer, _ = process.communicate()
    finally:
        group.end()
    try:
        content = json.loads(answer)
        failure = content["error"]
    except ValueError:
        failure = f"código {process.returncode}"
    if failure:
        raise TibiusError(
            "A janela de escolha de arquivos falhou. Tente de novo, escolhendo menos "
            f"arquivos de cada vez. Detalhe: {failure}"
        )
    return [Path(path) for path in content["paths"]]


def _described(path: Path) -> ChosenRecording:
    try:
        source = Recording.locate(path)
        duration = audio.read_duration(source.path)
    except TibiusError as error:
        return ChosenRecording(path, error=str(error))
    except OSError as error:
        return ChosenRecording(path, error=f"Não foi possível ler {path}: {error}")
    return ChosenRecording(path, duration=format_timestamp(duration))


def _natural_order(path: Path) -> list[tuple[int, str]]:
    """Part 2 comes before part 10."""
    pieces = re.split("([0-9]+)", path.name.casefold())
    return [(int(p), "") if p.isdigit() else (-1, p) for p in pieces]
