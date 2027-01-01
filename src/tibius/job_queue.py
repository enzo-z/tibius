"""The queue: the transcriptions to do, processed one at a time in the background."""

import json
import logging
import msvcrt
import os
import pickle
import threading
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from types import NoneType
from typing import Any

from tibius.core import Core, Job
from tibius.errors import TibiusError
from tibius.files import write_whole
from tibius.processes import shutting_down
from tibius.recording import Excerpt, Recording
from tibius.session import Session
from tibius.worker import Worker, unexpected

_logger = logging.getLogger(__name__)

FORMAT_VERSION = 3  # 2 did not keep the session nor the choice about Claude

WAITING = "waiting"
RUNNING = "running"
DONE = "done"
FAILED = "failed"
_STATES = (WAITING, RUNNING, DONE, FAILED)


@dataclass(frozen=True)
class Item:
    """A session to transcribe: one or more recordings, in the order of the session.

    `stage` is the last one that began, in the recording `jobs[current]`; it is None when
    none has begun in that recording yet. An interrupted item keeps them while it waits,
    and a failed one tells where it failed. While running, `error` tells that the
    engine is not ending. `use_claude` is whether the text may be sent to Claude.
    """

    id: str
    jobs: tuple[Job, ...]
    session: Session
    use_claude: bool = True
    state: str = WAITING
    stage: str | None = None
    current: int | None = None
    error: str | None = None


class Queue:
    """Keeps the items and their states on disk and processes them in order.

    It starts working as soon as it is opened, unless it was left paused. Only one can
    be open on a work folder. An item that was running when the tool ended goes back to
    waiting, and its completed stages are reused.
    """

    def __init__(self, core: Core):
        pickle.dumps(core)  # it goes to another process; better to find out here
        self._core = core
        self._path = core.work_dir / "queue.json"
        try:
            core.work_dir.mkdir(parents=True, exist_ok=True)
            self._lock: int | None = _lock(core.work_dir / "queue.lock")
            try:
                self._items, self._paused = self._load()
            except BaseException:
                os.close(self._lock)
                raise
        except OSError as error:
            raise TibiusError(
                f"Não foi possível abrir a fila em {core.work_dir}. Verifique se a pasta "
                f"existe e se você pode gravar nela. Detalhe: {error}"
            ) from error
        self._closed = False
        # The one item running has a worker, which is only let go when no process of it
        # is left. Until then nothing else starts.
        self._worker: Worker | None = None
        self._interrupted = False
        self._changed = threading.Condition()
        self._thread = threading.Thread(target=self._process_items, daemon=True)
        self._thread.start()

    # Neither waits for the lock: ending an engine may take a while, and the interface
    # goes on showing the queue meanwhile.

    @property
    def items(self) -> tuple[Item, ...]:
        return self._items

    @property
    def paused(self) -> bool:
        """Whether nothing new will start. What was running may still be ending."""
        return self._paused

    # A change that cannot be written to disk is refused whole, except for the pause.

    def add(
        self,
        jobs: Sequence[Job],
        session: Session,
        use_claude: bool = True,
        item_id: str | None = None,
    ) -> Item:
        """Put a session at the end of the queue, with its recordings in this order.

        With an `item_id` that is already there, returns that item and adds nothing.
        """
        if not jobs:
            raise TibiusError("Escolha ao menos uma gravação.")
        item = Item(item_id or uuid.uuid4().hex, tuple(jobs), session, use_claude)
        with self._changing():
            for known in self._items:
                if known.id == item.id:
                    return known
            _refuse_conflicts([job for i in (*self._items, item) for job in i.jobs])
            _refuse_repetition(jobs)
            self._commit((*self._items, item), self._paused)
        return item

    def pause(self) -> None:
        """Stop working. On return, no process of the engines is left.

        The GPU is freed even if the pause cannot be written; it then lasts until the
        tool ends, and the error says so.
        """
        with self._changing():
            self._paused = True
            try:
                self._interrupt()
            except TibiusError:
                self._save_if_possible()
                raise
            try:
                self._write(self._items, True)
            except (OSError, ValueError) as error:
                raise TibiusError(
                    "A fila está pausada e a placa de vídeo está livre, mas não foi "
                    f"possível gravar a pausa em {self._path}: se a ferramenta for "
                    "fechada, a fila volta a trabalhar quando ela abrir. Verifique o "
                    f"espaço em disco e pause de novo. Detalhe: {error}"
                ) from error

    def resume(self) -> None:
        with self._changing():
            self._commit(self._items, False)

    def cancel(self, item_id: str) -> None:
        """Take an item out of the queue, whatever its state. Its checkpoints stay."""
        with self._changing():
            item = self._items[self._position(item_id)]
            others = tuple(other for other in self._items if other.id != item_id)
            # written first: if it cannot be, the engine is not disturbed
            self._write_or_refuse(others, self._paused)
            if item.state == RUNNING:
                try:
                    self._interrupt()
                except BaseException:
                    self._save_if_possible()  # it is still there
                    raise
            self._items = others

    def move(self, item_id: str, position: int) -> None:
        """Move an item to a position, from 0. The one running is not interrupted."""
        with self._changing():
            items = list(self._items)
            item = items.pop(self._position(item_id))
            items.insert(min(max(position, 0), len(items)), item)
            self._commit(tuple(items), self._paused)

    def requeue(self, item_id: str) -> None:
        """Let a failed or finished item run again, doing only what is missing."""
        with self._changing():
            if self._items[self._position(item_id)].state in (DONE, FAILED):
                items = self._with(item_id, state=WAITING, error=None)
                self._commit(items, self._paused)

    def close(self) -> None:
        """Stop working and leave the queue as it is, to go on when it is opened again.

        If an engine does not end, the queue stays locked, so that no other works beside
        it. Closing again tries again, and the end of the tool also unlocks it.
        """
        with self._changed:
            if self._lock is None:
                return
            self._closed = True
            self._changed.notify_all()
            try:
                self._interrupt()
            finally:
                self._save_if_possible()
            os.close(self._lock)
            self._lock = None
        self._thread.join()

    def _process_items(self) -> None:
        while started := self._start_next():
            item_id, worker = started
            error = self._follow(item_id, worker)
            if not self._end(item_id, worker):
                continue
            with self._changed:
                if self._worker is worker:  # not paused, canceled or closed meanwhile
                    self._worker = None
                    self._finish(item_id, error)

    def _start_next(self) -> tuple[str, Worker] | None:
        """Wait for something to do and start it, or return None when closed."""
        with self._changed:
            while not self._closed:
                item = next((i for i in self._items if i.state == WAITING), None)
                if self._paused or item is None:
                    self._changed.wait()
                    continue
                if shutting_down():
                    # the engine would be ended too; but a shutdown can be given up
                    self._changed.wait(timeout=1)
                    continue
                self._items = self._with(item.id, stage=None, current=None)
                self._interrupted = False
                try:
                    self._worker = Worker(self._core, item.jobs)
                except Exception as error:
                    _logger.exception("Could not start an item")
                    self._finish(
                        item.id,
                        "Não foi possível iniciar o processo que faz a transcrição. "
                        "Feche outros programas e tente de novo. "
                        f"Detalhe: {type(error).__name__}: {error}",
                    )
                    continue
                self._items = self._with(item.id, state=RUNNING, error=None)
                self._save_if_possible()
                return item.id, self._worker
            return None

    def _follow(self, item_id: str, worker: Worker) -> str | None:
        """Record the progress until the work stops, and return why it failed, if so."""
        try:
            for message in worker.messages():
                if "error" in message:
                    if "detailed" in message:
                        return f"{message['error']}. Detalhes em {worker.log}"
                    return message["error"]
                with self._changed:
                    if self._worker is worker:
                        self._items = self._with(item_id, **message)
                        self._save_if_possible()
            return (
                "O processo que fazia a transcrição parou sozinho (código "
                f"{worker.exit_code()}). Tente de novo. Detalhes em {worker.log}"
            )
        except TibiusError as error:
            return str(error)
        except Exception as error:
            _logger.exception("Could not follow an item")
            return unexpected(error)

    def _end(self, item_id: str, worker: Worker) -> bool:
        """Wait until nothing is left of the work: an engine may leave a program behind.

        Returns False when the queue was closed without achieving it.
        """
        while True:
            try:
                worker.end()
                return True
            except TibiusError as error:
                with self._changed:
                    if self._closed:
                        return False
                    if self._worker is worker:
                        self._items = self._with(item_id, error=str(error))
                    self._changed.wait(timeout=1)

    def _finish(self, item_id: str, error: str | None) -> None:
        if error is None:
            changes = {"state": DONE, "stage": None, "current": None, "error": None}
        elif self._interrupted or shutting_down():
            # the engine was ended by the user or by Windows, so the item did not fail
            changes = {"state": WAITING, "error": None}
        else:
            changes = {"state": FAILED, "error": error}
        self._items = self._with(item_id, **changes)
        self._save_if_possible()

    def _interrupt(self) -> None:
        """End the work in progress, whose item goes back to waiting.

        If it does not end, the item goes on as the one running.
        """
        if self._worker is None:
            return
        self._interrupted = True
        self._worker.end()
        self._worker = None
        for item in self._items:
            if item.state == RUNNING:
                self._items = self._with(item.id, state=WAITING, error=None)

    @contextmanager
    def _changing(self) -> Iterator[None]:
        """What every change asked by the user has in common."""
        with self._changed:
            if self._closed:  # the file may already belong to another queue
                raise TibiusError("A fila foi fechada. Abra a ferramenta de novo.")
            try:
                yield
            finally:
                self._changed.notify_all()

    def _position(self, item_id: str) -> int:
        for position, item in enumerate(self._items):
            if item.id == item_id:
                return position
        raise TibiusError("Este item não está mais na fila.")

    def _with(self, item_id: str, **changes: Any) -> tuple[Item, ...]:
        """The items, with changes in one of them."""
        items = list(self._items)
        position = self._position(item_id)
        items[position] = replace(items[position], **changes)
        return tuple(items)

    def _commit(self, items: tuple[Item, ...], paused: bool) -> None:
        self._write_or_refuse(items, paused)
        self._items, self._paused = items, paused

    def _write_or_refuse(self, items: tuple[Item, ...], paused: bool) -> None:
        try:
            self._write(items, paused)
        except (OSError, ValueError) as error:
            raise TibiusError(
                f"Não foi possível gravar a fila em {self._path}, e ela ficou como "
                "estava. Verifique o espaço em disco e se outro programa está usando o "
                f"arquivo, e tente de novo. Detalhe: {error}"
            ) from error

    def _write(self, items: tuple[Item, ...], paused: bool) -> None:
        content = {
            "format_version": FORMAT_VERSION,
            "paused": paused,
            "items": [_to_json(item) for item in items],
        }
        text = json.dumps(content, ensure_ascii=False, indent=2)
        write_whole(self._path, text.encode("utf-8"))

    def _save_if_possible(self) -> None:
        """Save from the background, where there is nobody to tell of a failure.

        Going on is safe: the file keeps the last whole state, and the checkpoints tell
        what is done.
        """
        try:
            self._write(self._items, self._paused)
        except (OSError, ValueError):
            _logger.warning("Could not write %s", self._path, exc_info=True)

    def _load(self) -> tuple[tuple[Item, ...], bool]:
        try:
            content = json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return (), False
        except ValueError:
            content = None
        try:
            if content["format_version"] != FORMAT_VERSION:
                raise ValueError(content["format_version"])
            items = tuple(self._from_json(item) for item in content["items"])
            return items, _typed(content["paused"], bool)
        except (KeyError, TypeError, ValueError, TibiusError) as error:
            raise TibiusError(
                f"Não foi possível ler a fila em {self._path}: o arquivo está danificado "
                "ou é de outra versão da ferramenta. Ele não foi alterado. Para começar "
                "uma fila nova, renomeie o arquivo; as etapas já concluídas de cada "
                "gravação serão aproveitadas."
            ) from error

    def _from_json(self, data: dict[str, Any]) -> Item:
        jobs = tuple(self._job_from_json(part) for part in data["recordings"])
        state, current = data["state"], _typed(data["current"], int, NoneType)
        if state not in _STATES:
            raise ValueError(state)
        if not jobs or (current is not None and not 0 <= current < len(jobs)):
            raise ValueError(current)
        return Item(
            _typed(data["id"], str),
            jobs,
            _session_from_json(data["session"]),
            _typed(data["use_claude"], bool),
            WAITING if state == RUNNING else state,
            _typed(data["stage"], str, NoneType),
            current,
            None if state == RUNNING else _typed(data["error"], str, NoneType),
        )

    def _job_from_json(self, data: dict[str, Any]) -> Job:
        return self._core.job_for(
            Recording(**data["recording"] | {"path": Path(data["recording"]["path"])}),
            Excerpt(
                _typed(data["excerpt"]["start"], int),
                _typed(data["excerpt"]["end"], int),
            ),
            _typed(data["participants"], int, NoneType),
        )


def _refuse_conflicts(jobs: Sequence[Job]) -> None:
    """The same excerpt has one folder, whose voices are of one number of participants.

    With two, each would undo what the other did, and only the last could be published.
    """
    told: dict[Path, int | None] = {}
    for job in jobs:
        if told.setdefault(job.folder, job.participants) != job.participants:
            raise TibiusError(
                f"Este trecho de {job.recording.path.name} já está na fila com outro "
                "número de participantes. Para trocar o número, cancele o item que está "
                "na fila e adicione o trecho de novo; a transcrição será aproveitada."
            )


def _refuse_repetition(jobs: Sequence[Job]) -> None:
    folders = set()
    for job in jobs:
        if job.folder in folders:
            raise TibiusError(
                f"A gravação {job.recording.path.name} está repetida. Deixe só uma."
            )
        folders.add(job.folder)


def _session_from_json(data: dict[str, Any]) -> Session:
    people = (_typed(data[group], list) for group in ("present", "absent", "guests"))
    names = (tuple(_typed(name, str) for name in group) for group in people)
    return Session(_typed(data["number"], int), *names)


def _typed(value: Any, *types: type) -> Any:
    if type(value) not in types:
        raise TypeError(value)
    return value


def _to_json(item: Item) -> dict[str, Any]:
    return {
        "id": item.id,
        "session": asdict(item.session),
        "use_claude": item.use_claude,
        "state": item.state,
        "stage": item.stage,
        "current": item.current,
        "error": item.error,
        "recordings": [
            {
                "recording": asdict(job.recording) | {"path": str(job.recording.path)},
                "excerpt": asdict(job.excerpt),
                "participants": job.participants,
            }
            for job in item.jobs
        ],
    }


def _lock(path: Path) -> int:
    """Hold the file while the tool is open. Windows lets go of it if the tool dies."""
    file = os.open(path, os.O_RDWR | os.O_CREAT)
    try:
        msvcrt.locking(file, msvcrt.LK_NBLCK, 1)
    except OSError as error:
        os.close(file)
        raise TibiusError(
            "A ferramenta já está aberta. Use a janela que está aberta ou feche-a antes."
        ) from error
    return file
