"""Choosing recordings where they are, in a window of Windows, without copying them."""

import json
import logging
import re
import subprocess
import sys
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from tibius import audio, file_window
from tibius.errors import TibiusError
from tibius.processes import ProcessGroup
from tibius.recording import Recording, format_timestamp

_logger = logging.getLogger(__name__)

_NOT_READ = (
    "A leitura desta gravação não terminou. Verifique se o disco está conectado e "
    "funcionando e escolha-a de novo."
)


@dataclass(frozen=True)
class ChosenRecording:
    """A file that was chosen: how long it is, or why it cannot be used."""

    path: Path
    duration: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class Choice:
    """A time the window was opened. While `open`, the rest is not known yet.

    It is `reading` from when the window closes until every recording was read.
    """

    id: str
    open: bool = True
    reading: bool = False
    recordings: tuple[ChosenRecording, ...] = ()
    error: str | None = None


class Chooser:
    """Opens the window in the background, one at a time, and keeps the last choice.

    `ask` shows the window and returns the chosen paths, none if it was closed.
    """

    def __init__(self, ask: Callable[[], list[Path]]):
        self._ask = ask
        self._changing = threading.Lock()
        self._choice: Choice | None = None

    @property
    def choice(self) -> Choice | None:
        return self._choice

    def open(self) -> Choice:
        """Open the window, or return the choice in progress if it is already open."""
        with self._changing:
            if self._choice is None or not self._choice.open:
                self._choice = Choice(uuid.uuid4().hex)
                threading.Thread(
                    target=self._follow, args=(self._choice.id,), daemon=True
                ).start()
            return self._choice

    def give_up(self, choice_id: str) -> None:
        """Stop waiting for the recordings still being read, and keep the others.

        A disk that does not answer holds whoever reads it, and nothing can interrupt
        that; it is left behind. The window itself is for the user to close.
        """
        if self._choice and self._choice.reading:
            self._change(choice_id, open=False, reading=False)

    def _follow(self, choice_id: str) -> None:
        try:
            paths = sorted(self._ask(), key=_natural_order)
            recordings = [ChosenRecording(path, error=_NOT_READ) for path in paths]
            self._change(choice_id, reading=True, recordings=tuple(recordings))
            for position, path in enumerate(paths):
                recordings[position] = _described(path)
                self._change(choice_id, recordings=tuple(recordings))
            error = None
        except TibiusError as failure:
            error = str(failure)
        except Exception as failure:
            _logger.exception("Could not choose recordings")
            error = (
                "Não foi possível escolher as gravações. Tente de novo. "
                f"Detalhe: {type(failure).__name__}: {failure}"
            )
        self._change(choice_id, open=False, reading=False, error=error)

    def _change(self, choice_id: str, **changes: Any) -> None:
        """Nothing changes in a choice that has ended or gave place to another."""
        with self._changing:
            if self._choice.id == choice_id and self._choice.open:
                self._choice = replace(self._choice, **changes)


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
        str(path).encode("utf-8")  # Windows accepts names that nothing else can write
        source = Recording.locate(path)
        duration = audio.read_duration(source.path)
    except TibiusError as error:
        return ChosenRecording(path, error=str(error))
    except OSError as error:
        return ChosenRecording(
            path,
            error=f"Não foi possível ler {path}. Verifique se o disco está conectado e "
            f"se você pode abrir o arquivo, e escolha-o de novo. Detalhe: {error}",
        )
    except UnicodeError:
        return ChosenRecording(
            path,
            error="O nome deste arquivo, ou o de uma pasta dele, tem um caractere "
            "inválido. Renomeie o arquivo ou a pasta e escolha-o de novo.",
        )
    return ChosenRecording(path, duration=format_timestamp(duration))


def _natural_order(path: Path) -> list[tuple[int, str]]:
    """Part 2 comes before part 10."""
    pieces = re.split("([0-9]+)", path.name.casefold())
    # the numbers are every second piece; other characters also count as digits in Python
    return [(int(p), "") if n % 2 else (-1, p) for n, p in enumerate(pieces)]
