"""The queue, through the interface the page will use. Only the speech engine is fake.

Each item runs in a process of its own, so the engine double leaves its trail on disk.
"""

import json
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from support import (
    DyingTranscriber,
    ObservedTranscriber,
    ToneDiarizer,
    ToneTranscriber,
    WindowsDouble,
    is_running,
    wait_until,
)

from tibius import processes, worker
from tibius.errors import TibiusError
from tibius.job_queue import DONE, FAILED, RUNNING, WAITING, Queue
from tibius.recording import Excerpt
from tibius.session import Session

SESSION = Session(37, present=("Ana", "Beto"))


@pytest.fixture
def open_queue(make_core):
    """Open the queue as the tool does when it starts, and close it with the test."""
    opened = []

    def build(transcriber=None, diarizer=None):
        core = make_core(transcriber, diarizer)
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


def excerpt_of(core, recording, participants=None):
    return core.prepare(recording, "00:00:30", "00:00:45", participants)


def states(queue) -> list[str]:
    return [item.state for item in queue.items]


def test_items_run_in_order_and_one_at_a_time(open_queue, engine, make_session):
    core, queue = open_queue(engine)

    for name in ("Sessão 1", "Sessão 2", "Sessão 3"):
        queue.add([excerpt_of(core, make_session(name))], SESSION)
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

    queue.add([excerpt_of(core, part) for part in parts], SESSION)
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
    queue.add([job], SESSION)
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
    queue.add([excerpt_of(core, lost)], SESSION)
    queue.add([excerpt_of(core, make_session("Sessão 2"))], SESSION)
    lost.unlink()

    queue.resume()
    wait_until(lambda: states(queue) == [FAILED, DONE])

    failed, done = queue.items
    assert f"Gravação não encontrada: {lost}" in failed.error
    assert "Verifique se o disco está conectado" in failed.error
    assert failed.stage == "extraction"
    assert (done.stage, done.current, done.error) == (None, None, None)
    assert log_of(engine) == ["início Sessão 2", "fim Sessão 2"]


@pytest.mark.parametrize(
    ("transcriber", "message"),
    [
        (ToneTranscriber(failure=TibiusError("Falta o modelo.")), "Falta o modelo."),
        (
            ToneTranscriber(failure=RuntimeError("boom")),
            "Falha inesperada ao processar: RuntimeError: boom. Tente de novo",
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

    queue.add([excerpt_of(core, make_session("Sessão 1"))], SESSION)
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
    queue.add([excerpt_of(core, recording)], SESSION)
    with open(recording, "ab") as file:
        file.write(b"mais")

    queue.resume()
    wait_until(lambda: states(queue) == [FAILED])

    error = queue.items[0].error
    assert "mudou depois de ser escolhida" in error
    # trying again compares with the same old recording, so that is not the advice
    assert "prepare a transcrição de novo" in error
    assert log_of(engine) == []


def test_a_request_that_is_already_in_the_queue_makes_no_other_item(
    open_queue, make_session
):
    core, queue = open_queue()
    queue.pause()
    jobs = [excerpt_of(core, make_session("Sessão 1"))]

    first = queue.add(jobs, SESSION, item_id="a")
    again = queue.add(jobs, SESSION, item_id="a")

    assert again == first
    assert [item.id for item in queue.items] == ["a"]


def test_an_item_needs_a_recording(open_queue):
    _, queue = open_queue()

    with pytest.raises(TibiusError, match="ao menos uma gravação"):
        queue.add([], SESSION)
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
    queue.add([done, interrupted], SESSION)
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
    queue.add([excerpt_of(core, make_session("Sessão 1"))], SESSION)
    engine_processes(engine)
    queue.pause()
    engine.log.unlink()

    queue.add([excerpt_of(core, make_session("Sessão 2"))], SESSION)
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
    running = queue.add([excerpt_of(core, make_session("Sessão 1"))], SESSION)
    following = queue.add([excerpt_of(core, make_session("Sessão 2"))], SESSION)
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
        queue.add([excerpt_of(core, make_session(f"Sessão {number}"))], SESSION)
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
    item = queue.add([job], SESSION)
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
    queue.add([excerpt_of(core, lost)], SESSION)
    lost.unlink()
    parts = [excerpt_of(core, make_session(name)) for name in ("p3", "p4")]
    queue.add(parts, SESSION)
    queue.add([excerpt_of(core, make_session("Sessão 5"))], SESSION)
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
        queue.add([excerpt_of(core, make_session(name))], SESSION).id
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
from support import ObservedTranscriber, ToneDiarizer
from tibius.core import Core
from tibius.job_queue import Queue
from tibius.publisher import Publisher
from tibius.session import Session
SESSION = Session(37, present=("Ana", "Beto"))
work, vault, real_vault, log, hold, *recordings = map(Path, sys.argv[1:])
engines = ObservedTranscriber(log, hold), ToneDiarizer()
core = Core(work, Publisher(vault, real_vault), *engines)
queue = Queue(core)
for recording in recordings:
    queue.add([core.prepare(recording, "00:00:30", "00:00:45")], SESSION)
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
    kept = queue.add([excerpt_of(core, make_session("Sessão 1"))], SESSION)

    def die(source, target):
        # what a power cut leaves: part of the new content, without the final name
        with open(source, "r+b") as file:
            file.truncate(20)
        raise OSError("sem energia")

    monkeypatch.setattr(os, "replace", die)
    with pytest.raises(TibiusError, match="sem energia"):
        queue.add([excerpt_of(core, make_session("Sessão 2"))], SESSION)
    queue.close()
    monkeypatch.undo()

    _, reopened = open_queue()
    assert [item.id for item in reopened.items] == [kept.id]
    assert reopened.paused


def broken_queue(version=3, part=None, **changes) -> str:
    """A queue with one item, which would be accepted without the changes."""
    recording = {"path": "C:\\Sessão 1.mp4", "size": 1, "modified_ns": 1}
    item = {
        "id": "a",
        "session": {"number": 37, "present": ["Ana"], "absent": [], "guests": []},
        "use_claude": True,
        "state": "waiting",
        "stage": None,
        "current": None,
        "error": None,
        "recordings": [
            {
                "recording": recording,
                "excerpt": {"start": 0, "end": 9},
                "participants": None,
            }
            | (part or {})
        ],
    }
    items = [item | changes]
    return json.dumps({"format_version": version, "paused": True, "items": items})


def test_a_queue_file_with_nothing_wrong_is_accepted(open_queue, tmp_path):
    file = tmp_path / "trabalho" / "queue.json"
    file.parent.mkdir()
    file.write_text(broken_queue(), encoding="utf-8")

    _, queue = open_queue()

    assert [item.id for item in queue.items] == ["a"]


@pytest.mark.parametrize("name", ["Ana\u200b", "\u3164", "Ana\0", "...", "A" * 200])
def test_a_name_kept_before_the_rules_for_names_does_not_lose_the_queue(
    open_queue, tmp_path, name
):
    session = {"number": 37, "present": ["Ana", name], "absent": [], "guests": []}
    file = tmp_path / "trabalho" / "queue.json"
    file.parent.mkdir()
    file.write_text(broken_queue(session=session), encoding="utf-8")

    _, queue = open_queue()

    assert queue.items[0].session.present == ("Ana", name)


@pytest.mark.parametrize(
    "content",
    [
        "",
        '{"format_version": 3, "it',
        "[]",
        '{"format_version": 99}',
        broken_queue(version=2),  # did not keep the session
        '{"format_version": 3, "paused": "não", "items": []}',
        broken_queue(state="xyz"),
        broken_queue(recordings=[]),
        broken_queue(id=None),
        broken_queue(error=5),
        broken_queue(stage="transcription", current=1),  # there is no second recording
        broken_queue(part={"excerpt": {"start": "0", "end": "9"}}),
        broken_queue(part={"participants": "6"}),
        broken_queue(part={"participants": 0}),
        broken_queue(use_claude=1),
        *(
            broken_queue(session=session)
            for session in (
                None,
                {"number": 37, "present": ["Ana"], "absent": []},
                {"number": "37", "present": ["Ana"], "absent": [], "guests": []},
                {"number": 37, "present": "Ana", "absent": [], "guests": []},
                {"number": 37, "present": [1], "absent": [], "guests": []},
                {"number": 37, "present": [], "absent": ["Ana"], "guests": []},
            )
        ),
    ],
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
    session = Session(37, present=("Ana",), absent=("Beto",), guests=("Téo",))
    item = queue.add(
        [excerpt_of(core, recording, participants=5)], session, use_claude=False
    )

    file = tmp_path / "trabalho" / "queue.json"
    assert json.loads(file.read_text(encoding="utf-8")) == {
        "format_version": 3,
        "paused": True,
        "items": [
            {
                "id": item.id,
                "session": {
                    "number": 37,
                    "present": ["Ana"],
                    "absent": ["Beto"],
                    "guests": ["Téo"],
                },
                "use_claude": False,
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
                        "participants": 5,
                    }
                ],
            }
        ],
    }


def test_the_session_and_the_choice_about_claude_survive_closing_the_queue(
    open_queue, make_session
):
    core, queue = open_queue()
    queue.pause()
    session = Session(37, present=("Ana",), absent=("Beto",), guests=("Téo",))
    queue.add([excerpt_of(core, make_session("p1"))], session, use_claude=False)
    queue.add([excerpt_of(core, make_session("p2"))], SESSION)
    queue.close()

    _, reopened = open_queue()

    assert [(item.session, item.use_claude) for item in reopened.items] == [
        (session, False),
        (SESSION, True),
    ]


def test_the_same_recording_is_not_repeated_in_a_session(open_queue, make_session):
    core, queue = open_queue()
    job = excerpt_of(core, make_session("Sessão 1"))

    with pytest.raises(TibiusError, match="Sessão 1.mp4 está repetida"):
        queue.add([job, job], SESSION)
    assert queue.items == ()


def test_the_number_of_participants_survives_closing_the_queue(
    open_queue, make_session
):
    core, queue = open_queue()
    queue.pause()
    parts = [(make_session("Sessão 1"), 5), (make_session("Sessão 2"), None)]
    queue.add([excerpt_of(core, *part) for part in parts], SESSION)
    queue.close()

    _, reopened = open_queue()
    reopened.resume()
    wait_until(lambda: states(reopened) == [DONE])

    told = [
        json.loads((job.folder / "diarization.json").read_text(encoding="utf-8"))
        for job in reopened.items[0].jobs
    ]
    assert [voices["settings"]["participants"] for voices in told] == [5, None]


def test_a_finished_item_can_still_be_published_after_reopening(
    open_queue, make_session
):
    core, queue = open_queue()
    queue.add([excerpt_of(core, make_session("Sessão 1"), participants=5)], SESSION)
    wait_until(lambda: states(queue) == [DONE])
    queue.close()

    core, reopened = open_queue()

    assert states(reopened) == [DONE]
    [job] = reopened.items[0].jobs
    assert "**Voz 1**" in core.publish(job).read_text(encoding="utf-8")


def test_the_same_excerpt_is_not_queued_with_another_number_of_participants(
    open_queue, engine, make_session
):
    """Both would write in the same folder, and only the last could be published."""
    core, queue = open_queue(engine)
    recording = make_session("Sessão 1")
    with pytest.raises(TibiusError, match="outro número de participantes"):
        queue.add(
            [excerpt_of(core, recording, 4), excerpt_of(core, recording, 5)], SESSION
        )
    wrong = queue.add([excerpt_of(core, recording, participants=4)], SESSION)
    wait_until(lambda: states(queue) == [DONE])

    with pytest.raises(TibiusError, match="Sessão 1.mp4.*cancele"):
        queue.add([excerpt_of(core, recording, participants=5)], SESSION)
    assert queue.items[0].id == wrong.id
    core.publish(wrong.jobs[0])

    queue.cancel(wrong.id)
    right = queue.add([excerpt_of(core, recording, participants=5)], SESSION)
    wait_until(lambda: states(queue) == [DONE])
    core.publish(right.jobs[0])
    assert log_of(engine) == ["início Sessão 1", "fim Sessão 1"]  # the text was reused


def test_pausing_while_only_the_voices_are_missing_keeps_the_transcription(
    open_queue, engine, make_session, tmp_path
):
    hold = tmp_path / "segurar vozes"
    hold.touch()
    core, queue = open_queue(engine, ToneDiarizer(hold=hold))
    queue.add([excerpt_of(core, make_session("Sessão 1"), participants=5)], SESSION)
    wait_until(lambda: queue.items[0].stage == "diarization")

    queue.pause()
    [item] = queue.items
    assert (item.state, item.stage) == (WAITING, "diarization")
    hold.unlink()
    queue.resume()
    wait_until(lambda: states(queue) == [DONE])

    assert log_of(engine) == ["início Sessão 1", "fim Sessão 1"]
    [job] = queue.items[0].jobs
    assert "**Voz 1**" in core.publish(job).read_text(encoding="utf-8")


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
    queue.add([excerpt_of(core, make_session("Sessão 1"))], SESSION)
    queue.add([excerpt_of(core, make_session("Sessão 2"))], SESSION)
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


def queue_file(core) -> dict:
    return json.loads((core.work_dir / "queue.json").read_text(encoding="utf-8"))


@pytest.fixture
def full_disk(monkeypatch):
    """Turn on and off the failure to write any file of the tool."""
    replace = os.replace
    full = False

    def fail_when_full(source, target):
        if full:
            raise PermissionError(13, "Permission denied")
        replace(source, target)

    def switch(on: bool):
        nonlocal full
        full = on

    monkeypatch.setattr(os, "replace", fail_when_full)
    return switch


def test_what_cannot_be_written_does_not_happen(
    open_queue, engine, make_session, full_disk
):
    core, queue = open_queue(engine)
    lost = make_session("Sessão 1")
    job = excerpt_of(core, lost)
    lost.unlink()
    failed = queue.add([job], SESSION)
    wait_until(lambda: states(queue) == [FAILED])
    engine.hold.touch()
    running = queue.add([excerpt_of(core, make_session("Sessão 2"))], SESSION)
    processes = engine_processes(engine)
    before, kept = queue.items, queue_file(core)

    full_disk(True)
    for change in (
        lambda: queue.add([job], SESSION),
        lambda: queue.move(running.id, 0),
        lambda: queue.requeue(failed.id),
        lambda: queue.cancel(failed.id),
        lambda: queue.cancel(running.id),
    ):
        with pytest.raises(TibiusError, match="Não foi possível gravar a fila"):
            change()

    assert (queue.items, queue_file(core)) == (before, kept)
    assert all(is_running(process_id) for process_id in processes)


def test_a_pause_frees_the_gpu_even_if_it_cannot_be_written(
    open_queue, engine, make_session, full_disk
):
    core, queue = open_queue(engine)
    engine.hold.touch()
    queue.add([excerpt_of(core, make_session("Sessão 1"))], SESSION)
    processes = engine_processes(engine)

    full_disk(True)
    with pytest.raises(TibiusError, match="está pausada.*não foi possível gravar"):
        queue.pause()

    assert not any(is_running(process_id) for process_id in processes)
    assert (queue.paused, states(queue)) == (True, [WAITING])
    with pytest.raises(TibiusError, match="Não foi possível gravar a fila"):
        queue.resume()
    assert queue.paused

    full_disk(False)
    queue.pause()  # trying again is enough to keep it
    assert queue_file(core)["paused"] is True


def test_nothing_else_starts_while_an_engine_refuses_to_die(
    open_queue, engine, make_session, monkeypatch
):
    windows = WindowsDouble()
    monkeypatch.setattr(processes, "_kernel32", windows)
    core, queue = open_queue(engine)
    engine.hold.touch()
    item = queue.add([excerpt_of(core, make_session("Sessão 1"))], SESSION)
    engine_processes(engine)

    windows.stuck = True
    for stop in (queue.pause, queue.pause, lambda: queue.cancel(item.id)):
        with pytest.raises(TibiusError, match="não terminou"):
            stop()
    # refused, the cancellation leaves the item also on disk
    assert [kept["id"] for kept in queue_file(core)["items"]] == [item.id]
    engine.hold.unlink()
    queue.resume()
    # the user is told, instead of seeing a transcription that never advances
    wait_until(lambda: "não terminou" in (queue.items[0].error or ""))
    assert states(queue) == [RUNNING]
    assert log_of(engine).count("início Sessão 1") == 1

    windows.stuck = False
    wait_until(lambda: states(queue) == [DONE])
    assert queue.items[0].error is None
    assert log_of(engine).count("início Sessão 1") == 2


def test_a_queue_that_could_not_close_keeps_others_out_until_it_does(
    open_queue, engine, make_session, monkeypatch
):
    windows = WindowsDouble()
    monkeypatch.setattr(processes, "_kernel32", windows)
    core, queue = open_queue(engine)
    engine.hold.touch()
    queue.add([excerpt_of(core, make_session("Sessão 1"))], SESSION)
    engine_processes(engine)

    windows.stuck = True
    with pytest.raises(TibiusError, match="não terminou"):
        queue.close()
    with pytest.raises(TibiusError, match="já está aberta"):
        open_queue(engine)

    windows.stuck = False
    queue.close()
    engine.hold.unlink()
    _, reopened = open_queue(engine)
    wait_until(lambda: states(reopened) == [DONE])


def test_a_closed_queue_refuses_changes(open_queue, make_session):
    core, queue = open_queue()
    queue.pause()
    job = excerpt_of(core, make_session("Sessão 1"))
    item = queue.add([job], SESSION)
    queue.close()
    kept = queue_file(core)

    for change in (
        lambda: queue.add([job], SESSION),
        queue.pause,
        queue.resume,
        lambda: queue.move(item.id, 0),
        lambda: queue.requeue(item.id),
        lambda: queue.cancel(item.id),
    ):
        with pytest.raises(TibiusError, match="A fila foi fechada"):
            change()

    assert [item.id for item in queue.items] == [item.id]
    assert queue_file(core) == kept


def test_an_item_that_cannot_start_says_why_and_the_next_one_runs(
    open_queue, engine, make_session, monkeypatch
):
    windows = WindowsDouble()
    monkeypatch.setattr(processes, "_kernel32", windows)
    core, queue = open_queue(engine)
    jobs = [excerpt_of(core, make_session(f"Sessão {number}")) for number in (1, 2, 3)]
    start = subprocess.Popen

    def fail_once(*arguments, **options):
        monkeypatch.setattr(subprocess, "Popen", start)
        raise OSError(1455, "The paging file is too small")

    engine.failure = TibiusError("Falta o modelo.")
    item = queue.add([jobs[0]], SESSION)
    wait_until(lambda: states(queue) == [FAILED])
    monkeypatch.setattr(subprocess, "Popen", fail_once)
    queue.requeue(item.id)
    wait_until(lambda: states(queue) == [FAILED])
    assert windows.open_groups == set()

    engine.failure = threading.Lock()  # which cannot be sent to another process
    queue.add([jobs[1]], SESSION)
    wait_until(lambda: states(queue) == [FAILED, FAILED])
    engine.failure = None

    queue.add([jobs[2]], SESSION)
    wait_until(lambda: states(queue) == [FAILED, FAILED, DONE])
    no_memory, no_pickle, _ = queue.items
    assert "Não foi possível iniciar o processo" in no_memory.error
    assert "paging file" in no_memory.error
    assert no_memory.stage is None  # not where it had failed before
    assert "Falha inesperada" in no_pickle.error
    assert "lock" in no_pickle.error


def test_a_process_stuck_at_the_start_holds_neither_the_interface_nor_the_queue(
    open_queue, make_session, monkeypatch
):
    started = []
    start = subprocess.Popen

    def start_mute(command, **options):
        """A process that never answers nor reads the work it is given."""
        mute = [sys.executable, "-c", "import time; time.sleep(600)"]
        started.append(start(mute, **options))
        return started[-1]

    core, queue = open_queue()
    whole = core.prepare(make_session("Sessão 1"))
    # more work than Windows holds for a process that does not read it
    parts = [core.job_for(whole.recording, Excerpt(0, end)) for end in range(1, 200)]
    monkeypatch.setattr(subprocess, "Popen", start_mute)
    queue.add(parts, SESSION)
    wait_until(lambda: started)

    wait_until(lambda: states(queue) == [RUNNING])
    queue.pause()
    assert states(queue) == [WAITING]
    assert not is_running(started[0].pid)

    monkeypatch.setattr(worker, "START_LIMIT", 0.2)
    queue.resume()
    wait_until(lambda: states(queue) == [FAILED])
    assert "demorou demais para começar" in queue.items[0].error


def test_the_time_to_start_does_not_limit_the_work_itself(
    open_queue, engine, make_session, monkeypatch
):
    timers = []

    class HandTimer(threading.Timer):
        """Its time is up when the test says so."""

        def start(self):
            timers.append(self)

        def time_is_up(self):
            if not self.finished.is_set():
                self.function()

    monkeypatch.setattr(threading, "Timer", HandTimer)
    core, queue = open_queue(engine)
    engine.hold.touch()
    queue.add([excerpt_of(core, make_session("Sessão 1"))], SESSION)
    wait_until(lambda: queue.items[0].stage == "transcription")

    [timer] = timers
    timer.time_is_up()
    engine.hold.unlink()

    wait_until(lambda: states(queue) == [DONE])


def test_a_failure_before_any_stage_points_to_the_recording_that_failed(
    open_queue, make_session
):
    core, queue = open_queue()
    parts = [excerpt_of(core, make_session(name)) for name in ("p1", "p2")]
    core.work_dir.mkdir(exist_ok=True)
    parts[1].folder.write_text("no lugar da pasta", encoding="utf-8")

    queue.add(parts, SESSION)
    wait_until(lambda: states(queue) == [FAILED])

    [item] = queue.items
    assert (item.stage, item.current) == (None, 1)


def test_an_unexpected_failure_in_the_voices_also_leaves_its_details(
    open_queue, make_session
):
    core, queue = open_queue(diarizer=ToneDiarizer(failure=RuntimeError("boom")))

    queue.add([excerpt_of(core, make_session("Sessão 1"))], SESSION)
    wait_until(lambda: states(queue) == [FAILED])

    assert "A separação das vozes falhou" in queue.items[0].error
    text = (core.work_dir / "worker.log").read_text(encoding="utf-8")
    assert "RuntimeError: boom" in text
    assert "in diarize" in text


def test_an_unexpected_failure_leaves_its_details_in_a_file(open_queue, make_session):
    core, queue = open_queue(ToneTranscriber(failure=RuntimeError("boom")))

    queue.add([excerpt_of(core, make_session("Sessão 1"))], SESSION)
    wait_until(lambda: states(queue) == [FAILED])

    log = core.work_dir / "worker.log"
    assert f"Detalhes em {log}" in queue.items[0].error
    text = log.read_text(encoding="utf-8")
    assert "Traceback" in text
    assert "in transcribe" in text
