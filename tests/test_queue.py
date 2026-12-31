"""The queue, through the interface the page will use. Only the speech engine is fake.

Each item runs in a process of its own, so the engine double leaves its trail on disk.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from support import (
    DyingTranscriber,
    ObservedTranscriber,
    ToneTranscriber,
    is_running,
    wait_until,
)

from tibius.errors import TibiusError
from tibius.job_queue import DONE, FAILED, RUNNING, WAITING, Queue


@pytest.fixture
def open_queue(make_core):
    """Open the queue as the tool does when it starts, and close it with the test."""
    opened = []

    def build(transcriber=None):
        core = make_core(transcriber)
        queue = Queue(core)
        opened.append(queue)
        return core, queue

    yield build
    for queue in opened:
        queue.close()


@pytest.fixture
def engine(tmp_path):
    return ObservedTranscriber(tmp_path / "motor.log", tmp_path / "segurar")


@pytest.fixture
def make_session(recording, tmp_path):
    def build(name: str) -> Path:
        return Path(shutil.copy2(recording, tmp_path / f"{name}.mp4"))

    return build


def log_of(engine) -> list[str]:
    if not engine.log.exists():
        return []
    return engine.log.read_text(encoding="utf-8").splitlines()


def excerpt_of(core, recording):
    return core.prepare(recording, start="00:00:30", end="00:00:45")


def states(queue) -> list[str]:
    return [item.state for item in queue.items]


def test_items_run_in_order_and_one_at_a_time(open_queue, engine, make_session):
    core, queue = open_queue(engine)

    for name in ("Sessão 1", "Sessão 2", "Sessão 3"):
        queue.add([excerpt_of(core, make_session(name))])
    wait_until(lambda: states(queue) == [DONE, DONE, DONE])

    assert log_of(engine) == [
        "início Sessão 1",
        "fim Sessão 1",
        "início Sessão 2",
        "fim Sessão 2",
        "início Sessão 3",
        "fim Sessão 3",
    ]
    [job] = queue.items[1].jobs
    text = core.publish(job).read_text(encoding="utf-8")
    assert "**00:00:37** fala número 1" in text


def test_a_session_with_several_recordings_is_one_item_in_the_given_order(
    open_queue, engine, make_session
):
    core, queue = open_queue(engine)
    parts = [make_session(name) for name in ("p2 antes", "p1 depois")]

    queue.add([excerpt_of(core, part) for part in parts])
    wait_until(lambda: states(queue) == [DONE])

    [item] = queue.items
    assert [job.recording.path for job in item.jobs] == parts
    assert log_of(engine) == [
        "início p2 antes",
        "fim p2 antes",
        "início p1 depois",
        "fim p1 depois",
    ]
    for job in item.jobs:
        assert "fala número 2" in core.publish(job).read_text(encoding="utf-8")


def test_a_recording_added_without_an_excerpt_is_transcribed_whole(
    open_queue, make_session
):
    core, queue = open_queue()

    job = core.prepare(make_session("Sessão 1"))
    queue.add([job])
    wait_until(lambda: states(queue) == [DONE])

    text = core.publish(job).read_text(encoding="utf-8")
    # the sound of this file goes a little past one minute, and none of it is left out
    assert "(00:00:00 a 00:01:01)" in text
    assert "**00:00:10** fala número 1" in text
    assert "**00:00:41** fala número 3" in text


def test_a_failed_item_says_why_and_the_next_one_runs(open_queue, engine, make_session):
    core, queue = open_queue(engine)
    queue.pause()
    lost = make_session("Sessão 1")
    queue.add([excerpt_of(core, lost)])
    queue.add([excerpt_of(core, make_session("Sessão 2"))])
    lost.unlink()

    queue.resume()
    wait_until(lambda: states(queue) == [FAILED, DONE])

    failed, done = queue.items
    assert failed.error == f"Gravação não encontrada: {lost}"
    assert failed.stage == "extraction"
    assert (done.stage, done.current, done.error) == (None, None, None)
    assert log_of(engine) == ["início Sessão 2", "fim Sessão 2"]


@pytest.mark.parametrize(
    ("transcriber", "message"),
    [
        (ToneTranscriber(failure=TibiusError("Falta o modelo.")), "Falta o modelo."),
        (
            ToneTranscriber(failure=RuntimeError("boom")),
            "Falha inesperada ao processar: RuntimeError: boom",
        ),
        (
            ToneTranscriber(failure=OSError("disco cheio")),
            "Falha ao ler ou gravar um arquivo: disco cheio",
        ),
        (DyingTranscriber(), "O processo que fazia a transcrição parou sozinho"),
    ],
)
def test_every_kind_of_engine_failure_is_explained_in_portuguese(
    open_queue, make_session, transcriber, message
):
    core, queue = open_queue(transcriber)

    queue.add([excerpt_of(core, make_session("Sessão 1"))])
    wait_until(lambda: states(queue) == [FAILED])

    [item] = queue.items
    assert message in item.error
    assert item.stage == "transcription"


def test_a_recording_changed_while_waiting_is_not_transcribed_as_if_it_were_the_same(
    open_queue, engine, make_session
):
    core, queue = open_queue(engine)
    queue.pause()
    recording = make_session("Sessão 1")
    queue.add([excerpt_of(core, recording)])
    with open(recording, "ab") as file:
        file.write(b"mais")

    queue.resume()
    wait_until(lambda: states(queue) == [FAILED])

    assert "mudou depois de ser escolhida" in queue.items[0].error
    assert log_of(engine) == []


def test_an_item_needs_a_recording(open_queue):
    _, queue = open_queue()

    with pytest.raises(TibiusError, match="ao menos uma gravação"):
        queue.add([])
    assert queue.items == ()


def engine_processes(engine, launch: int = 1) -> list[int]:
    """The engine and the program it launched, the given time it had to hold."""

    def launches():
        return [line for line in log_of(engine) if line.startswith("processos")]

    wait_until(lambda: len(launches()) >= launch)
    processes = [int(process_id) for process_id in launches()[launch - 1].split()[1:]]
    assert len(processes) == 2
    assert all(is_running(process_id) for process_id in processes)
    return processes


def test_pausing_leaves_no_engine_process_and_resuming_reuses_what_was_done(
    open_queue, engine, make_session
):
    core, queue = open_queue(engine)
    done = excerpt_of(core, make_session("p1"))
    core.run(done)
    engine.log.unlink()
    engine.hold.touch()
    interrupted = excerpt_of(core, make_session("p2"))
    queue.add([done, interrupted])
    processes = engine_processes(engine)
    [item] = queue.items
    assert (item.state, item.stage, item.current) == (RUNNING, "transcription", 1)
    queue.requeue(item.id)  # only for what has ended: this one goes on
    assert states(queue) == [RUNNING]

    queue.pause()

    assert not any(is_running(process_id) for process_id in processes)
    [item] = queue.items
    assert (item.state, item.stage, item.current) == (WAITING, "transcription", 1)
    assert item.error is None

    extracted = interrupted.audio.stat().st_mtime_ns
    engine.hold.unlink()
    engine.log.unlink()
    queue.resume()
    wait_until(lambda: states(queue) == [DONE])

    assert log_of(engine) == ["início p2", "fim p2"]
    assert interrupted.audio.stat().st_mtime_ns == extracted
    assert "fala número 2" in core.publish(interrupted).read_text(encoding="utf-8")


def test_nothing_starts_while_the_queue_is_paused(open_queue, engine, make_session):
    core, queue = open_queue(engine)
    engine.hold.touch()
    queue.add([excerpt_of(core, make_session("Sessão 1"))])
    engine_processes(engine)
    queue.pause()
    engine.log.unlink()

    queue.add([excerpt_of(core, make_session("Sessão 2"))])
    queue.cancel(queue.items[0].id)
    # reopening shows what was kept, and gives the background work a chance to go wrong
    queue.close()
    _, reopened = open_queue(engine)

    assert reopened.paused
    assert states(reopened) == [WAITING]
    assert log_of(engine) == []


def test_canceling_the_running_item_ends_its_engine_and_the_next_one_runs(
    open_queue, engine, make_session
):
    core, queue = open_queue(engine)
    engine.hold.touch()
    running = queue.add([excerpt_of(core, make_session("Sessão 1"))])
    following = queue.add([excerpt_of(core, make_session("Sessão 2"))])
    canceled = engine_processes(engine)

    queue.cancel(running.id)

    assert not any(is_running(process_id) for process_id in canceled)
    assert [item.id for item in queue.items] == [following.id]
    leftover = engine_processes(engine, launch=2)
    engine.hold.unlink()
    wait_until(lambda: states(queue) == [DONE])
    assert log_of(engine)[-1] == "fim Sessão 2"
    assert "fim Sessão 1" not in log_of(engine)
    # the program this engine launched was still running when the item finished
    assert not any(is_running(process_id) for process_id in leftover)


def test_waiting_items_run_in_their_new_order_and_canceled_ones_do_not(
    open_queue, engine, make_session
):
    core, queue = open_queue(engine)
    queue.pause()
    first, second, third, fourth = (
        queue.add([excerpt_of(core, make_session(f"Sessão {number}"))])
        for number in (1, 2, 3, 4)
    )

    queue.move(fourth.id, 0)
    queue.move(first.id, 2)
    queue.cancel(second.id)
    assert [item.id for item in queue.items] == [fourth.id, first.id, third.id]
    queue.resume()
    wait_until(lambda: states(queue) == [DONE, DONE, DONE])

    assert log_of(engine) == [
        "início Sessão 4",
        "fim Sessão 4",
        "início Sessão 1",
        "fim Sessão 1",
        "início Sessão 3",
        "fim Sessão 3",
    ]
    with pytest.raises(TibiusError, match="não está mais na fila"):
        queue.move(second.id, 0)


def test_a_failed_item_can_run_again_from_where_it_failed(
    open_queue, engine, make_session
):
    engine.failure = TibiusError("Feche o jogo e tente de novo.")
    core, queue = open_queue(engine)
    job = excerpt_of(core, make_session("Sessão 1"))
    item = queue.add([job])
    wait_until(lambda: states(queue) == [FAILED])
    extracted = job.audio.stat().st_mtime_ns

    engine.failure = None
    queue.requeue(item.id)
    wait_until(lambda: states(queue) == [DONE])

    assert queue.items[0].error is None
    assert job.audio.stat().st_mtime_ns == extracted


def test_closing_ends_the_engine_and_reopening_goes_on_by_itself(
    open_queue, engine, make_session
):
    core, queue = open_queue(engine)
    engine.hold.touch()
    # an item in each state: failed, running and waiting
    lost = make_session("Sessão 1")
    queue.pause()
    queue.add([excerpt_of(core, lost)])
    lost.unlink()
    parts = [excerpt_of(core, make_session(name)) for name in ("p3", "p4")]
    queue.add(parts)
    queue.add([excerpt_of(core, make_session("Sessão 5"))])
    queue.resume()
    processes = engine_processes(engine)
    assert states(queue) == [FAILED, RUNNING, WAITING]
    ids = [item.id for item in queue.items]

    queue.close()

    assert not any(is_running(process_id) for process_id in processes)
    engine.hold.unlink()
    engine.log.unlink()
    _, reopened = open_queue(engine)
    wait_until(lambda: states(reopened) == [FAILED, DONE, DONE])
    assert [item.id for item in reopened.items] == ids
    assert "Gravação não encontrada" in reopened.items[0].error
    assert list(reopened.items[1].jobs) == parts
    assert log_of(engine)[0::2] == ["início p3", "início p4", "início Sessão 5"]


def test_reopening_shows_the_new_order_and_where_each_item_stopped(
    open_queue, engine, make_session
):
    core, queue = open_queue(engine)
    engine.hold.touch()
    ids = [
        queue.add([excerpt_of(core, make_session(name))]).id
        for name in ("Sessão 1", "Sessão 2", "Sessão 3")
    ]
    engine_processes(engine)
    queue.pause()
    queue.move(ids[2], -1)  # before the first is still the first
    # on disk at once, not only when closing: the tool may be killed
    file = core.work_dir / "queue.json"
    kept = json.loads(file.read_text(encoding="utf-8"))["items"]
    assert [item["id"] for item in kept] == [ids[2], ids[0], ids[1]]
    queue.close()

    _, reopened = open_queue(engine)

    assert [(item.id, item.stage, item.current) for item in reopened.items] == [
        (ids[2], None, None),
        (ids[0], "transcription", 0),
        (ids[1], None, None),
    ]


TOOL = """
import sys, time
from pathlib import Path
from support import ObservedTranscriber
from tibius.core import Core
from tibius.job_queue import Queue
from tibius.publisher import Publisher
work, vault, real_vault, log, hold, *recordings = map(Path, sys.argv[1:])
core = Core(work, Publisher(vault, real_vault), ObservedTranscriber(log, hold))
queue = Queue(core)
for recording in recordings:
    queue.add([core.prepare(recording, "00:00:30", "00:00:45")])
time.sleep(600)
"""


def test_a_tool_killed_at_work_takes_the_engine_with_it_and_loses_nothing(
    open_queue, engine, make_session, tmp_path, vault, real_vault
):
    engine.hold.touch()
    recordings = [make_session("Sessão 1"), make_session("Sessão 2")]
    folders = [tmp_path / "trabalho", vault, real_vault, engine.log, engine.hold]
    tool = subprocess.Popen(
        [sys.executable, "-c", TOOL, *map(str, folders + recordings)],
        env=os.environ | {"PYTHONPATH": str(Path(__file__).parent)},
    )
    try:
        processes = engine_processes(engine)
        file = tmp_path / "trabalho" / "queue.json"
        wait_until(lambda: file.read_text(encoding="utf-8").count('"id"') == 2)
    finally:
        # the whole tree would take the engine too, which is what is being tested
        subprocess.run(["taskkill", "/F", "/PID", str(tool.pid)], check=True)
        tool.wait()

    wait_until(lambda: not any(is_running(process_id) for process_id in processes))
    [extracted] = (tmp_path / "trabalho").glob("Sessão 1-*/audio.wav")
    before = extracted.stat().st_mtime_ns
    engine.hold.unlink()
    engine.log.unlink()
    _, queue = open_queue(engine)
    wait_until(lambda: states(queue) == [DONE, DONE])
    assert log_of(engine)[0::2] == ["início Sessão 1", "início Sessão 2"]
    assert extracted.stat().st_mtime_ns == before


def test_a_queue_write_cut_short_keeps_the_last_whole_queue(
    open_queue, make_session, monkeypatch
):
    core, queue = open_queue()
    queue.pause()
    kept = queue.add([excerpt_of(core, make_session("Sessão 1"))])

    def die(source, target):
        # what a power cut leaves: part of the new content, without the final name
        with open(source, "r+b") as file:
            file.truncate(20)
        raise OSError("sem energia")

    monkeypatch.setattr(os, "replace", die)
    with pytest.raises(OSError, match="sem energia"):
        queue.add([excerpt_of(core, make_session("Sessão 2"))])
    queue.close()
    monkeypatch.undo()

    _, reopened = open_queue()
    assert [item.id for item in reopened.items] == [kept.id]
    assert reopened.paused


@pytest.mark.parametrize(
    "content", ["", '{"format_version": 1, "it', "[]", '{"format_version": 99}']
)
def test_a_queue_that_cannot_be_read_is_refused_and_left_alone(
    open_queue, tmp_path, content
):
    file = tmp_path / "trabalho" / "queue.json"
    file.parent.mkdir()
    file.write_text(content, encoding="utf-8")

    for _ in range(2):  # a refusal does not leave the folder locked
        with pytest.raises(TibiusError, match="renomeie o arquivo"):
            open_queue()

    assert file.read_text(encoding="utf-8") == content


def test_the_queue_file_has_what_is_needed_to_go_on(open_queue, make_session, tmp_path):
    """The format of the file: a change here needs another FORMAT_VERSION."""
    core, queue = open_queue()
    queue.pause()
    recording = make_session("Sessão 1")
    item = queue.add([excerpt_of(core, recording)])

    file = tmp_path / "trabalho" / "queue.json"
    assert json.loads(file.read_text(encoding="utf-8")) == {
        "format_version": 1,
        "paused": True,
        "items": [
            {
                "id": item.id,
                "state": "waiting",
                "stage": None,
                "current": None,
                "error": None,
                "recordings": [
                    {
                        "recording": {
                            "path": str(recording),
                            "size": recording.stat().st_size,
                            "modified_ns": recording.stat().st_mtime_ns,
                        },
                        "excerpt": {"start": 30, "end": 45},
                    }
                ],
            }
        ],
    }


def test_only_one_tool_at_a_time_uses_the_queue(open_queue):
    _, queue = open_queue()

    with pytest.raises(TibiusError, match="já está aberta"):
        open_queue()

    queue.close()
    open_queue()


def test_an_engine_ended_by_windows_shutting_down_is_not_a_failure(
    open_queue, engine, make_session, monkeypatch
):
    core, queue = open_queue(engine)
    engine.hold.touch()
    queue.add([excerpt_of(core, make_session("Sessão 1"))])
    queue.add([excerpt_of(core, make_session("Sessão 2"))])
    [process, _] = engine_processes(engine)
    shutting_down = True
    monkeypatch.setattr("tibius.job_queue.shutting_down", lambda: shutting_down)

    subprocess.run(["taskkill", "/F", "/PID", str(process)], check=True)
    wait_until(lambda: states(queue) == [WAITING, WAITING])
    file = core.work_dir / "queue.json"
    kept = json.loads(file.read_text(encoding="utf-8"))
    assert [item["error"] for item in kept["items"]] == [None, None]

    # another program can stop Windows from shutting down; the night is not lost
    engine.hold.unlink()
    shutting_down = False
    wait_until(lambda: states(queue) == [DONE, DONE])
