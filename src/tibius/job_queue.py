"""The queue: the transcriptions to do, processed one at a time in the background."""

import json
import msvcrt
import os
import pickle
import threading
import uuid
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from tibius.core import Core, Job
from tibius.errors import TibiusError
from tibius.files import write_whole
from tibius.processes import shutting_down
from tibius.recording import Excerpt, Recording
from tibius.worker import Worker

FORMAT_VERSION = 1

WAITING = "waiting"
RUNNING = "running"
DONE = "done"
FAILED = "failed"


@dataclass(frozen=True)
class Item:
    """A session to transcribe: one or more recordings, in the order of the session.

    `stage` is the last one that began, in the recording `jobs[current]`. An interrupted
    item keeps them while it waits, and a failed one tells where it failed.
    """

    id: str
    jobs: tuple[Job, ...]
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
        core.work_dir.mkdir(parents=True, exist_ok=True)
        self._path = core.work_dir / "queue.json"
        self._lock = _lock(core.work_dir / "queue.lock")
        try:
            self._items, self._paused = self._load()
        except BaseException:
            os.close(self._lock)
            raise
        self._closed = False
        self._worker: Worker | None = None
        self._changed = threading.Condition()
        self._thread = threading.Thread(target=self._process_items, daemon=True)
        self._thread.start()

    @property
    def items(self) -> tuple[Item, ...]:
        with self._changed:
            return tuple(self._items)

    @property
    def paused(self) -> bool:
        with self._changed:
            return self._paused

    def add(self, jobs: Sequence[Job]) -> Item:
        """Put a session at the end of the queue, with its recordings in this order."""
        if not jobs:
            raise TibiusError("Escolha ao menos uma gravação.")
        item = Item(uuid.uuid4().hex, tuple(jobs))
        with self._changed:
            self._items.append(item)
            self._save()
        return item

    def pause(self) -> None:
        """Stop working. On return, no process of the engines is left."""
        with self._changed:
            self._paused = True
            try:
                self._interrupt()
            finally:
                self._save()

    def resume(self) -> None:
        with self._changed:
            self._paused = False
            self._save()

    def cancel(self, item_id: str) -> None:
        """Take an item out of the queue, whatever its state. Its checkpoints stay."""
        with self._changed:
            position = self._position(item_id)
            try:
                if self._items[position].state == RUNNING:
                    self._interrupt()
            finally:
                del self._items[position]
                self._save()

    def move(self, item_id: str, position: int) -> None:
        """Move an item to a position, from 0. The one running is not interrupted."""
        with self._changed:
            item = self._items.pop(self._position(item_id))
            self._items.insert(max(position, 0), item)
            self._save()

    def requeue(self, item_id: str) -> None:
        """Let a failed or finished item run again, doing only what is missing."""
        with self._changed:
            item = self._items[self._position(item_id)]
            if item.state in (DONE, FAILED):
                self._update(item_id, state=WAITING, error=None)
                self._save()

    def close(self) -> None:
        """Stop working and leave the queue as it is, to go on when it is opened again."""
        with self._changed:
            if self._closed:
                return
            self._closed = True
            try:
                self._interrupt()
            finally:
                self._changed.notify_all()
                self._save_if_possible()
                os.close(self._lock)
        self._thread.join()

    def _process_items(self) -> None:
        while started := self._start_next():
            item_id, worker = started
            error = self._follow(item_id, worker)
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
                try:
                    self._worker = Worker(self._core, item.jobs)
                except (TibiusError, OSError) as error:
                    self._finish(item.id, str(error))
                    continue
                self._update(item.id, state=RUNNING)
                self._save_if_possible()
                return item.id, self._worker
            return None

    def _follow(self, item_id: str, worker: Worker) -> str | None:
        """Record the progress until the work ends, and return why it failed, if so."""
        error = "O processo que fazia a transcrição parou sozinho"
        finished = False
        for message in worker.messages():
            if "error" in message:
                error, finished = message["error"], True
                break
            with self._changed:
                if self._worker is worker:
                    self._update(item_id, **message)
                    self._save_if_possible()
        if not finished:
            error += f" (código {worker.exit_code()}). Tente de novo."
        try:
            worker.end()  # an engine may have left a program behind
        except (TibiusError, OSError) as left:
            error = error or str(left)
        return error

    def _finish(self, item_id: str, error: str | None) -> None:
        if error and shutting_down():
            # Windows ended the engine, so the item did not fail
            self._update(item_id, state=WAITING)
        elif error:
            self._update(item_id, state=FAILED, error=error)
        else:
            self._update(item_id, state=DONE, stage=None, current=None)
        self._save_if_possible()

    def _interrupt(self) -> None:
        """End the work in progress, whose item goes back to waiting."""
        worker, self._worker = self._worker, None
        for item in self._items:
            if item.state == RUNNING:
                self._update(item.id, state=WAITING)
        if worker:
            worker.end()

    def _position(self, item_id: str) -> int:
        for position, item in enumerate(self._items):
            if item.id == item_id:
                return position
        raise TibiusError("Este item não está mais na fila.")

    def _update(self, item_id: str, **changes: Any) -> None:
        position = self._position(item_id)
        self._items[position] = replace(self._items[position], **changes)

    def _save(self) -> None:
        self._changed.notify_all()
        content = {
            "format_version": FORMAT_VERSION,
            "paused": self._paused,
            "items": [_to_json(item) for item in self._items],
        }
        text = json.dumps(content, ensure_ascii=False, indent=2)
        write_whole(self._path, text.encode("utf-8"))

    def _save_if_possible(self) -> None:
        """Save from the background, where there is nobody to tell of a failure.

        Going on is safe: the file keeps the last whole state, and the checkpoints tell
        what is done.
        """
        try:
            self._save()
        except OSError:
            pass

    def _load(self) -> tuple[list[Item], bool]:
        try:
            content = json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return [], False
        except ValueError:
            content = None
        try:
            if content["format_version"] != FORMAT_VERSION:
                raise ValueError(content["format_version"])
            items = [self._from_json(item) for item in content["items"]]
            return items, bool(content["paused"])
        except (KeyError, TypeError, ValueError) as error:
            raise TibiusError(
                f"Não foi possível ler a fila em {self._path}: o arquivo está danificado "
                "ou é de outra versão da ferramenta. Ele não foi alterado. Para começar "
                "uma fila nova, renomeie o arquivo; as etapas já concluídas de cada "
                "gravação serão aproveitadas."
            ) from error

    def _from_json(self, data: dict[str, Any]) -> Item:
        jobs = tuple(
            self._core.job_for(
                Recording(
                    **part["recording"] | {"path": Path(part["recording"]["path"])}
                ),
                Excerpt(**part["excerpt"]),
            )
            for part in data["recordings"]
        )
        state = WAITING if data["state"] == RUNNING else data["state"]
        return Item(
            data["id"], jobs, state, data["stage"], data["current"], data["error"]
        )


def _to_json(item: Item) -> dict[str, Any]:
    return {
        "id": item.id,
        "state": item.state,
        "stage": item.stage,
        "current": item.current,
        "error": item.error,
        "recordings": [
            {
                "recording": asdict(job.recording) | {"path": str(job.recording.path)},
                "excerpt": asdict(job.excerpt),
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
