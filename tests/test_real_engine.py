"""Contract of the real engine, with synthetic speech. Runs only on Enzo's machine."""

import json
import subprocess

import pytest

from tibius.cli import main
from tibius.errors import TibiusError
from tibius.faster_whisper_engine import FasterWhisperTranscriber

pytestmark = pytest.mark.gpu


@pytest.fixture(scope="module")
def speech(tmp_path_factory):
    """Twenty seconds of silence, then a sentence in Windows' Brazilian voice."""
    path = tmp_path_factory.mktemp("fala") / "Sessão 1.wav"
    script = f"""
        Add-Type -AssemblyName System.Speech
        $voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
        $voice.SelectVoice('Microsoft Maria Desktop')
        $voice.SetOutputToWaveFile('{path}')
        $prompt = New-Object System.Speech.Synthesis.PromptBuilder
        $prompt.AppendBreak([TimeSpan]::FromSeconds(20))
        $prompt.AppendText('Os aventureiros chegaram na cidade durante a noite.')
        $prompt.AppendBreak([TimeSpan]::FromSeconds(6))
        $voice.Speak($prompt)
        $voice.Dispose()
    """
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True)
    return path


def test_real_engine_goes_from_recording_to_note(speech, vault, real_vault, tmp_path):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"vault_real": str(real_vault)}), encoding="utf-8")

    code = main(
        [
            str(speech),
            *("--inicio", "00:00:15", "--fim", "00:00:28", "--modelo", "tiny"),
            *("--vault", str(vault), "--trabalho", str(tmp_path / "trabalho")),
        ],
        config,
    )

    assert code == 0
    [note] = vault.rglob("*-Transcricao.md")
    text = note.read_text(encoding="utf-8")
    assert "noite" in text
    assert "**00:00:20**" in text or "**00:00:19**" in text
    [checkpoint] = (tmp_path / "trabalho").rglob("transcription.json")
    segments = json.loads(checkpoint.read_text(encoding="utf-8"))["output"]["segments"]
    for segment in segments:
        assert 15 <= segment["start"] < segment["end"] <= 28.5
        assert segment["text"] == segment["text"].strip() != ""


def test_unknown_model_is_explained_in_portuguese(speech):
    with pytest.raises(TibiusError, match="modelo-que-nao-existe"):
        FasterWhisperTranscriber("modelo-que-nao-existe").transcribe(speech)
