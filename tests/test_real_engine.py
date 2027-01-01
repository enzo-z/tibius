"""Contract of the real engines, with synthetic speech. Runs only on Enzo's machine."""

import json
import shutil
import subprocess
import wave

import numpy as np
import pytest

from tibius.cli import build_transcriber, main
from tibius.errors import TibiusError

pytestmark = pytest.mark.gpu

# the chosen engine runs as in production; the other one, with a small model
ENGINES = [
    pytest.param([], ("whisper.cpp", "large-v3-q8_0"), id="default"),
    pytest.param(
        ["--motor", "faster-whisper", "--modelo", "tiny"],
        ("faster-whisper", "tiny"),
        id="faster-whisper",
    ),
]


def speak(path, prompt):
    """Record what these PowerShell lines put in `$prompt`, in Windows' own voice."""
    script = f"""
        Add-Type -AssemblyName System.Speech
        $voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
        $voice.SelectVoice('Microsoft Maria Desktop')
        $voice.SetOutputToWaveFile('{path}')
        $prompt = New-Object System.Speech.Synthesis.PromptBuilder
        {prompt}
        $voice.Speak($prompt)
        $voice.Dispose()
    """
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True)
    return path


@pytest.fixture(scope="module")
def speech(tmp_path_factory):
    """Twenty seconds of silence, then a sentence in Windows' Brazilian voice."""
    return speak(
        tmp_path_factory.mktemp("fala") / "Sessão 1.wav",
        """
        $prompt.AppendBreak([TimeSpan]::FromSeconds(20))
        $prompt.AppendText('Os aventureiros chegaram na cidade durante a noite.')
        $prompt.AppendBreak([TimeSpan]::FromSeconds(6))
        """,
    )


@pytest.fixture(scope="module")
def babble(tmp_path_factory):
    """Three seconds of silence, some 14 of a voice without words, and silence again.

    It is a sentence cut in pieces of 20 ms and shuffled: it still sounds like someone
    talking, but there is nothing to understand.
    """
    folder = tmp_path_factory.mktemp("balbucio")
    sentence = speak(
        folder / "frase.wav",
        """
        $prompt.AppendText('Os aventureiros chegaram na cidade durante a noite e')
        $prompt.AppendText(' procuraram uma taverna aberta perto do porto, mas todas')
        $prompt.AppendText(' as portas estavam trancadas e ninguem respondeu aos')
        $prompt.AppendText(' chamados deles.')
        """,
    )
    path = folder / "Sessão 2.wav"
    with wave.open(str(sentence), "rb") as source, wave.open(str(path), "wb") as target:
        rate = source.getframerate()
        samples = np.frombuffer(source.readframes(source.getnframes()), dtype=np.int16)
        piece = rate // 50
        pieces = samples[: samples.size // piece * piece].reshape(-1, piece)
        shuffled = pieces[np.random.default_rng(2).permutation(len(pieces))]
        target.setparams(source.getparams())
        silence = bytes(2 * 3 * rate)
        target.writeframes(silence + shuffled.tobytes() + silence)
    return path


@pytest.fixture
def transcribe(vault, real_vault, tmp_path):
    """Run the command on part of a recording; give the note and the segments."""
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"vault_real": str(real_vault)}), encoding="utf-8")

    def run(recording, arguments, start, end):
        code = main(
            [
                str(recording),
                *("--inicio", start, "--fim", end, *arguments),
                *("--vault", str(vault), "--trabalho", str(tmp_path / "trabalho")),
            ],
            config,
        )
        assert code == 0
        [note] = vault.rglob("*-Transcricao.md")
        [path] = (tmp_path / "trabalho").rglob("transcription.json")
        return note.read_text(encoding="utf-8"), json.loads(
            path.read_text(encoding="utf-8")
        )

    return run


@pytest.mark.parametrize(("arguments", "identity"), ENGINES)
def test_real_engine_goes_from_recording_to_note(
    transcribe, speech, arguments, identity
):
    text, checkpoint = transcribe(speech, arguments, "00:00:15", "00:00:28")

    assert "noite" in text
    assert "**00:00:20**" in text or "**00:00:19**" in text
    assert "inaudível" not in text
    assert (checkpoint["engine"], checkpoint["model"]) == identity
    segments = checkpoint["output"]["segments"]
    for segment in segments:
        assert 15 <= segment["start"] < segment["end"] <= 28.5
        assert segment["text"] == segment["text"].strip() != ""


@pytest.mark.parametrize(("arguments", "identity"), ENGINES)
def test_silence_gives_no_text_and_no_mark(transcribe, speech, arguments, identity):
    text, checkpoint = transcribe(speech, arguments, "00:00:02", "00:00:17")

    assert checkpoint["output"]["segments"] == []
    assert "Nenhuma fala reconhecida" in text


@pytest.mark.parametrize(("arguments", "identity"), ENGINES)
def test_a_voice_without_words_is_marked_as_lost_speech(
    transcribe, babble, arguments, identity
):
    text, checkpoint = transcribe(babble, arguments, "00:00:00", "00:00:19")

    lost = [s for s in checkpoint["output"]["segments"] if not s["text"]]
    assert lost
    assert "inaudível" in text
    # the silence before and after is not part of what was lost
    assert all(2.5 <= s["start"] < s["end"] <= 18 for s in lost)


@pytest.mark.parametrize("engine", ["whisper.cpp", "faster-whisper"])
def test_unknown_model_is_explained_in_portuguese(speech, engine):
    with pytest.raises(TibiusError, match="modelo-que-nao-existe"):
        build_transcriber(engine, "modelo-que-nao-existe").transcribe(speech)


def test_a_damaged_model_is_reported(speech, tmp_path, monkeypatch):
    for file in build_transcriber("whisper.cpp").folder.iterdir():
        if file.suffix in (".exe", ".dll") or "silero" in file.name:
            shutil.copy2(file, tmp_path)
    (tmp_path / "ggml-quebrado.bin").write_bytes(b"isto nao e um modelo")
    monkeypatch.setenv("TIBIUS_WHISPER_CPP", str(tmp_path))

    with pytest.raises(TibiusError, match="O whisper.cpp falhou"):
        build_transcriber("whisper.cpp", "quebrado").transcribe(speech)


def test_running_without_the_gpu_is_refused_instead_of_taking_all_night(
    speech, monkeypatch
):
    monkeypatch.setenv("GGML_DISABLE_VULKAN", "1")

    with pytest.raises(TibiusError, match="placa de vídeo"):
        build_transcriber("whisper.cpp").transcribe(speech)
