"""The process that does the work of one item, and the handle the queue has on it.

The engines run in it or are launched by it, so ending it with everything it launched
frees the GPU whatever the engine is.
"""

import faulthandler
import json
import logging
import os
import pickle
import subprocess
import sys
import threading
from collections.abc import Iterator, Sequence
from datetime import datetime
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any

from tibius.errors import TibiusError
from tibius.processes import ProcessGroup

if TYPE_CHECKING:
    from tibius.core import Core, Job

LOG_NAME = "worker.log"
_LOG_SIZE = 1 << 20
# In seconds, and generous: loading an engine from a slow disk is not being stuck.
START_LIMIT = 300.0


class Worker:
    """Processes the jobs, in order, in another process.

    It is born without waiting for the process, which only gets the work when `messages`
    is read. Any thread can end it, at any moment.
    """

    def __init__(self, core: "Core", jobs: Sequence["Job"]):
        self._work = core, tuple(jobs)
        self._late = False
        self.log = core.work_dir / LOG_NAME
        self._group = ProcessGroup()
        try:
            with _open_log(self.log) as log:
                self._process = subprocess.Popen(
                    [sys._base_executable, "-P", "-m", "tibius.worker"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=log,
                    env=_environment(),
                    # apart from the console of the tool: a Ctrl+C there is for the tool
                    # to handle
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            try:
                # It waits for the work before doing anything, so nothing it launches
                # escapes the group.
                self._group.add(self._process.pid)
            except BaseException:
                self._process.kill()
                raise
        except BaseException:
            self._group.end()
            raise

    def messages(self) -> Iterator[dict[str, Any]]:
        """What the process reports, until it ends or is ended."""
        limit = threading.Timer(START_LIMIT, self._give_up)
        limit.daemon = True
        limit.start()
        try:
            self._hand_over_work()
            for line in self._process.stdout:
                limit.cancel()  # the first report comes before the first recording
                if line.endswith(b"\n"):  # otherwise it was ended while writing
                    yield json.loads(line)
        finally:
            limit.cancel()
        if self._late:
            raise TibiusError(
                "O processo que faz a transcrição demorou demais para começar. "
                "Feche outros programas e tente de novo."
            )

    def end(self) -> None:
        """End the process and all that it launched. Nothing is left on return."""
        self._group.end()

    def exit_code(self) -> int:
        """Only for when `messages` has finished."""
        return self._process.wait()

    def _hand_over_work(self) -> None:
        work = pickle.dumps(sys.path) + pickle.dumps(self._work)
        try:
            with self._process.stdin as commands:
                commands.write(work)
        except OSError:
            pass  # the process has ended, and the lack of reports will tell

    def _give_up(self) -> None:
        self._late = True
        self._process.kill()


def _environment() -> dict[str, str] | None:
    """What makes the base Python run as the one of the virtual environment.

    The executable of a virtual environment is only a launcher: the process started here
    would not be the one that works. `multiprocessing` avoids it in the same way.
    """
    if sys.executable == sys._base_executable:
        return None
    return os.environ | {"__PYVENV_LAUNCHER__": sys.executable}


def _open_log(path: Path) -> IO[bytes]:
    """Where the process writes the details of a failure; the oldest are let go."""
    try:
        large = path.exists() and path.stat().st_size > _LOG_SIZE
        with open(path, "wb" if large else "ab") as log:
            log.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S}\n".encode())
        return open(path, "ab")
    except OSError:
        return open(os.devnull, "wb")  # not a reason to leave the work undone


def main() -> None:
    commands, reports = _take_over_streams()
    sys.stderr.reconfigure(encoding="utf-8")
    faulthandler.enable()  # a crash of native code also leaves its details
    try:
        sys.path[:] = pickle.load(commands)
    except EOFError:
        return  # the tool ended or gave up before handing over the work

    def report(**message: Any) -> None:
        reports.write(json.dumps(message).encode("ascii") + b"\n")

    try:
        core, jobs = pickle.load(commands)
        for position, job in enumerate(jobs):
            report(stage=None, current=position)
            core.run(
                job,
                on_stage=lambda stage, position=position: report(
                    stage=stage, current=position
                ),
            )
        report(error=None)
    except TibiusError as error:
        if error.__cause__:  # what the message only sums up
            logging.getLogger(__name__).exception("A failure that was explained")
        report(error=str(error))
    except OSError as error:
        report(
            error=f"Falha ao ler ou gravar um arquivo: {error}. Verifique se há espaço "
            "no disco e se ele continua conectado."
        )
    except Exception as error:
        # written before the report, after which the tool ends this process
        logging.getLogger(__name__).exception("Unexpected failure")
        report(error=unexpected(error), detailed=True)


def unexpected(error: Exception) -> str:
    return (
        f"Falha inesperada ao processar: {type(error).__name__}: {error}. Tente de novo; "
        "se continuar, feche a ferramenta e abra-a de novo"
    )


def _take_over_streams():
    """Keep the pipes for this module: engines and their programs print to nowhere."""
    commands = os.fdopen(os.dup(0), "rb")
    reports = os.fdopen(os.dup(1), "wb", buffering=0)
    with open(os.devnull, "r+b") as nowhere:
        os.dup2(nowhere.fileno(), 0)
        os.dup2(nowhere.fileno(), 1)
    return commands, reports


if __name__ == "__main__":
    main()
