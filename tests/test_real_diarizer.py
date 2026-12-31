"""Contract of the real diarization engine, with synthetic voices. Only on this machine."""

import pickle
import socket
import subprocess
import time
from itertools import groupby

import pytest

from tibius.audio import extract_excerpt
from tibius.engines import Segment
from tibius.faster_whisper_engine import FasterWhisperTranscriber
from tibius.pyannote_engine import PyannoteDiarizer
from tibius.recording import Excerpt
from tibius.voices import join_voices

pytestmark = pytest.mark.gpu

SPEECHES = [
    (
        "Maria",
        "Os aventureiros chegaram na cidade durante a noite e procuraram abrigo.",
    ),
    ("David", "We should look for the old tower before the guards wake up again."),
    ("Maria", "A taverna estava cheia de marinheiros cantando canções muito antigas."),
    ("David", "I will open the door slowly and take a look at what is inside."),
]


@pytest.fixture(scope="module")
def conversation(tmp_path_factory):
    """Two Windows voices taking turns after ten seconds of silence, two seconds apart."""
    folder = tmp_path_factory.mktemp("conversa")
    lines = "\n".join(
        f"$prompt.StartVoice('Microsoft {voice} Desktop'); $prompt.AppendText('{text}'); "
        "$prompt.EndVoice(); $prompt.AppendBreak([TimeSpan]::FromSeconds(2))"
        for voice, text in SPEECHES
    )
    script = f"""
        Add-Type -AssemblyName System.Speech
        $synthesizer = New-Object System.Speech.Synthesis.SpeechSynthesizer
        $synthesizer.SetOutputToWaveFile('{folder / "original.wav"}')
        $prompt = New-Object System.Speech.Synthesis.PromptBuilder
        $prompt.AppendBreak([TimeSpan]::FromSeconds(10))
        {lines}
        $synthesizer.Speak($prompt)
        $synthesizer.Dispose()
    """
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True)
    extract_excerpt(folder / "original.wav", Excerpt(0, 34), folder / "audio.wav")
    return folder / "audio.wav"


# fewer, as many and more people than the voices there are
@pytest.mark.parametrize("participants", [None, 1, 2, 6])
def test_two_people_are_two_voices_whatever_the_number_expected(
    conversation, participants
):
    diarizer = pickle.loads(pickle.dumps(PyannoteDiarizer()))  # the queue sends it so

    turns = sorted(
        diarizer.diarize(conversation, participants), key=lambda turn: turn.start
    )

    in_order = [turns[0].voice]
    for turn in turns:
        if turn.voice != in_order[-1]:
            in_order.append(turn.voice)
    first, second = in_order[:2]
    assert in_order == [first, second, first, second]
    assert 9 <= turns[0].start <= 11  # the silence at the beginning
    for turn, following in zip(turns, [*turns[1:], None], strict=True):
        assert type(turn.start) is type(turn.end) is float
        assert turn.start < turn.end <= 34
        assert following is None or turn.end <= following.start  # one voice at a time


def test_silence_has_no_voice(conversation, tmp_path):
    extract_excerpt(conversation, Excerpt(0, 8), tmp_path / "silencio.wav")

    assert PyannoteDiarizer().diarize(tmp_path / "silencio.wav", 5) == []


def test_nothing_is_sent_out_of_the_machine(conversation, monkeypatch):
    """The library reports the length of what it processes unless told not to."""
    contacted = []
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, *_, **__: contacted.append(host) or [],
    )

    PyannoteDiarizer().diarize(conversation, 2)
    time.sleep(2)  # the report would be sent from another thread, a little later

    assert contacted == []


def test_speeches_of_one_person_alone_are_not_left_without_a_voice(conversation):
    """Both engines are real, and they place the edges of a speech differently."""
    segments = FasterWhisperTranscriber("tiny").transcribe(conversation)
    turns = PyannoteDiarizer().diarize(conversation, 2)

    for shift in (-0.3, 0, 0.3):
        moved = [Segment(s.start + shift, s.end + shift, s.text) for s in segments]
        voices = [speech.voice for speech in join_voices(moved, turns)]
        assert [voice for voice, _ in groupby(voices)] == [1, 2, 1, 2]
