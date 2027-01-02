"""What was chosen in the file window: its order, and the files that cannot be used."""

import subprocess
import threading
import wave
from pathlib import Path

import pytest
from support import wait_until

from tibius import audio, file_window
from tibius.choosing import Chooser, ask_windows
from tibius.errors import TibiusError


def choose(*paths):
    chooser = Chooser(lambda: list(paths))
    chooser.open()
    wait_until(lambda: not chooser.choice.open)
    return chooser.choice


def test_a_digit_that_is_not_a_number_does_not_spoil_the_choice(tmp_path):
    names = ["parte 10.mp4", "parte 3²4.mp4", "parte 2.mp4"]

    choice = choose(*(tmp_path / name for name in names))

    assert choice.error is None
    order = [one.path.name for one in choice.recordings]
    assert order.index("parte 2.mp4") < order.index("parte 10.mp4")
    assert len(order) == 3


def test_a_name_windows_accepts_but_nothing_else_does_is_explained(recording):
    strange = recording.rename(recording.with_name("sess\ud800ao 1.mp4"))

    [one] = choose(strange).recordings

    assert "Renomeie o arquivo" in one.error


def test_a_recording_that_lasts_nothing_is_refused_when_chosen(tmp_path):
    empty = tmp_path / "Session-37.wav"
    with wave.open(str(empty), "wb") as wav:
        wav.setparams((1, 2, 8000, 0, "NONE", ""))

    [one] = choose(empty).recordings

    assert one.duration is None
    assert "não tem som" in one.error


def test_a_disk_that_fails_says_what_to_check(recording, monkeypatch):
    def fail(path):
        raise OSError("dispositivo não está pronto")

    monkeypatch.setattr(audio, "read_duration", fail)

    [one] = choose(recording).recordings

    assert "dispositivo não está pronto" in one.error
    assert "Verifique se o disco está conectado" in one.error


def test_reading_that_does_not_end_can_be_given_up(recording, monkeypatch):
    stuck = recording.with_name("z presa.mp4")
    stuck.write_bytes(b"")
    release, ended = threading.Event(), threading.Event()
    read = audio.read_duration

    def read_or_hang(path):
        if path != stuck:
            return read(path)
        release.wait(30)
        ended.set()
        return 99.0

    monkeypatch.setattr(audio, "read_duration", read_or_hang)
    chooser = Chooser(lambda: [stuck, recording])
    started = chooser.open()
    wait_until(lambda: chooser.choice.recordings[:1] and chooser.choice.reading)
    wait_until(lambda: chooser.choice.recordings[0].duration)

    chooser.give_up("outra escolha")
    assert chooser.choice.open
    chooser.give_up(started.id)

    given_up = chooser.choice
    assert not given_up.open
    good, bad = given_up.recordings
    assert (good.path, good.duration) == (recording, "00:01:00")
    assert (bad.path, bad.duration) == (stuck, None)
    assert "disco" in bad.error

    # another choice works, and the late answer of the first one does not touch it
    assert chooser.open().id != started.id
    release.set()
    assert ended.wait(30)
    wait_until(lambda: not chooser.choice.open)
    assert [one.duration for one in chooser.choice.recordings] == [
        "00:01:00",
        "00:01:39",
    ]
    assert given_up.recordings[1].duration is None


def test_the_window_still_open_is_not_given_up(recording):
    closed = threading.Event()
    chooser = Chooser(lambda: closed.wait(30) and [recording])
    started = chooser.open()

    chooser.give_up(started.id)

    assert chooser.choice.open
    closed.set()
    wait_until(lambda: not chooser.choice.open)
    assert chooser.choice.recordings[0].duration == "00:01:00"


@pytest.fixture
def window_program(tmp_path, monkeypatch):
    """Another program in the place of the window, run by the real `ask_windows`."""

    def put(source: str) -> None:
        program = tmp_path / "janela.py"
        program.write_text(source, encoding="utf-8")
        monkeypatch.setattr(file_window, "__file__", str(program))

    return put


def test_the_window_runs_apart_and_gives_the_paths(window_program):
    window_program("""print('{"paths": ["D:/Sess\\\\u00e3o 1.mp4"], "error": 0}')""")

    assert ask_windows() == [Path("D:/Sessão 1.mp4")]


@pytest.mark.parametrize(
    ("source", "detail"),
    [
        ("import os; os._exit(7)", "código 7"),  # an extension of Explorer crashed
        ("""print('{"paths": [], "error": 12291}')""", "12291"),  # too many files
    ],
)
def test_a_window_that_fails_is_explained_and_leaves_nothing_running(
    window_program, monkeypatch, source, detail
):
    window_program(source)
    started = []
    launch = subprocess.Popen

    def remember(*arguments, **options):
        started.append(launch(*arguments, **options))
        return started[-1]

    monkeypatch.setattr(subprocess, "Popen", remember)

    with pytest.raises(TibiusError, match="escolhendo menos arquivos") as failure:
        ask_windows()

    assert detail in str(failure.value)
    assert started[0].poll() is not None
