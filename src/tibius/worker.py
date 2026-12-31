"""The process that does the work of one item, and the handle the queue has on it.

The engines run in it or are launched by it, so ending it with everything it launched
frees the GPU whatever the engine is.
"""

import json
import os
import pickle
import subprocess
import sys
from collections.abc import Iterator, Sequence
from typing import TYPE_CHECKING, Any

from tibius.errors import TibiusError
from tibius.processes import ProcessGroup

if TYPE_CHECKING:
    from tibius.core import Core, Job


class Worker:
    """Starts processing the jobs, in order, in another process."""

    def __init__(self, core: "Core", jobs: Sequence["Job"]):
        self._group = ProcessGroup()
        self._process = subprocess.Popen(
            [sys.executable, "-P", "-m", "tibius.worker"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            # apart from the console of the tool: a Ctrl+C there is for the tool to handle
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            # The process waits for the work before doing anything, so nothing it
            # launches escapes the group. It tells its own id because, in a virtual
            # environment, the one started here is only a launcher.
            greeting = self._process.stdout.readline()
            if not greeting:
                raise TibiusError(
                    "Não foi possível iniciar o processo que faz a transcrição."
                )
            self._group.add(int(greeting))
            pickle.dump(sys.path, self._process.stdin)
            pickle.dump((core, tuple(jobs)), self._process.stdin)
            self._process.stdin.flush()
        except BaseException:
            self.end()
            raise

    def messages(self) -> Iterator[dict[str, Any]]:
        """What the process reports, until it ends or is ended."""
        for line in self._process.stdout:
            if line.endswith(b"\n"):  # otherwise it was ended while writing
                yield json.loads(line)

    def end(self) -> None:
        """End the process and all that it launched. Nothing is left on return."""
        self._group.end()
        self._process.kill()
        self._process.wait()

    def exit_code(self) -> int:
        """Only for when `messages` has finished."""
        return self._process.wait()


def main() -> None:
    commands, reports = _take_over_streams()
    reports.write(f"{os.getpid()}\n".encode())
    try:
        sys.path[:] = pickle.load(commands)
    except EOFError:
        return  # the tool ended or gave up before handing over the work

    def report(**message: Any) -> None:
        reports.write(json.dumps(message).encode("ascii") + b"\n")

    try:
        core, jobs = pickle.load(commands)
        for position, job in enumerate(jobs):
            core.run(
                job,
                on_stage=lambda stage, position=position: report(
                    stage=stage, current=position
                ),
            )
        report(error=None)
    except TibiusError as error:
        report(error=str(error))
    except OSError as error:
        report(error=f"Falha ao ler ou gravar um arquivo: {error}")
    except Exception as error:
        kind = type(error).__name__
        report(error=f"Falha inesperada ao processar: {kind}: {error}")
        raise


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
