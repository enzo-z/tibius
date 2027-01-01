"""The whisper.cpp adapter, with small programs that print what the real ones print."""

import json
import subprocess
import sys
import wave

import pytest

from tibius.cli import build_transcriber
from tibius.engines import Segment
from tibius.errors import TibiusError

CLI = "whisper-cli.exe"
DETECTOR = "whisper-vad-speech-segments.exe"
VAD = "ggml-silero-v6.2.0.bin"

# Printed by whisper.cpp v1.9.6 for synthetic speech, with other texts and times.
TRANSCRIPTION = """{
	"systeminfo": "WHISPER : VITISAI = 0 | COREML = 0 | OPENVINO = 0 | CPU : SSE3 = 1 | ",
	"model": {
		"type": "large",
		"multilingual": true,
		"vocab": 51866,
		"audio": {
			"ctx": 1500,
			"state": 1280,
			"head": 20,
			"layer": 32
		},
		"text": {
			"ctx": 448,
			"state": 1280,
			"head": 20,
			"layer": 32
		},
		"mels": 128,
		"ftype": 7
	},
	"params": {
		"model": "C:/motor/ggml-large-v3-q8_0.bin",
		"language": "pt",
		"translate": false
	},
	"result": {
		"language": "pt"
	},
	"transcription": [
		{
			"timestamps": {
				"from": "00:00:04,890",
				"to": "00:00:08,510"
			},
			"offsets": {
				"from": 4890,
				"to": 8510
			},
			"text": " A maçã caiu no chão."
		},
		{
			"timestamps": {
				"from": "00:00:09,000",
				"to": "00:00:09,200"
			},
			"offsets": {
				"from": 9000,
				"to": 9200
			},
			"text": " "
		},
		{
			"timestamps": {
				"from": "00:00:30,000",
				"to": "00:00:32,500"
			},
			"offsets": {
				"from": 30000,
				"to": 32500
			},
			"text": " Ninguém viu nada."
		}
	]
}
"""
NO_TRANSCRIPTION = TRANSCRIPTION.partition("\t\t{\n\t\t\t")[0] + "\t]\n}\n"
SPEECH = """
Detected 3 speech segments:
Speech segment 0: start = 489.00, end = 851.00
Speech segment 1: start = 1500.00, end = 1925.50
Speech segment 2: start = 3000.00, end = 3250.00
"""
NO_SPEECH = "\nDetected 0 speech segments:\n"


@pytest.fixture
def engine_folder(tmp_path, monkeypatch):
    """A folder with every file of the engine. The programs are Python scripts."""
    folder = tmp_path / "motor"
    folder.mkdir()
    for name in (VAD, "ggml-large-v3.bin", "ggml-large-v3-q8_0.bin"):
        (folder / name).touch()
    monkeypatch.setenv("TIBIUS_WHISPER_CPP", str(folder))

    class ScriptProcess(subprocess.Popen):
        def __init__(self, command, **options):
            super().__init__([sys.executable, *command], **options)

    monkeypatch.setattr(subprocess, "Popen", ScriptProcess)
    return folder


@pytest.fixture
def transcribe(engine_folder, tmp_path):
    """Transcribe with programs that end well after printing these texts."""
    audio = tmp_path / "audio.wav"
    with wave.open(str(audio), "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", ""))
        wav.writeframes(bytes(32000))

    def run(transcription: str, speech: str) -> list[Segment]:
        for name, printed, log in (
            (CLI, transcription, "whisper_backend_init_gpu: using Vulkan0 backend\n"),
            (DETECTOR, speech, ""),
        ):
            (engine_folder / name).write_text(
                "import sys\n"
                f"sys.stderr.write({log!r})\n"
                f"sys.stdout.buffer.write({printed!r}.encode())\n",
                encoding="utf-8",
            )
        return build_transcriber("whisper.cpp").transcribe(audio)

    return run


def test_what_the_programs_print_becomes_texts_and_lost_speech(transcribe):
    assert transcribe(TRANSCRIPTION, SPEECH) == [
        Segment(4.89, 8.51, "A maçã caiu no chão."),
        Segment(15.0, 19.255, ""),
        Segment(30.0, 32.5, "Ninguém viu nada."),
    ]


def test_silence_gives_no_segment(transcribe):
    assert json.loads(NO_TRANSCRIPTION)["transcription"] == []
    assert transcribe(NO_TRANSCRIPTION, NO_SPEECH) == []


@pytest.mark.parametrize(
    "printed",
    [
        pytest.param("", id="nothing"),
        pytest.param(TRANSCRIPTION[:900], id="cut short"),
        pytest.param('{"result": {"language": "pt"}}', id="no transcription"),
        pytest.param('{"transcription": [{"text": " Oi."}]}', id="no times"),
        pytest.param("[]", id="another structure"),
    ],
)
def test_an_unreadable_transcription_is_explained(transcribe, printed):
    with pytest.raises(TibiusError, match="whisper-cli"):
        transcribe(printed, SPEECH)


@pytest.mark.parametrize(
    "printed",
    [
        pytest.param("", id="nothing"),
        pytest.param(SPEECH[:120], id="cut short"),
    ],
)
def test_lost_speech_is_never_ignored_because_the_detector_failed(transcribe, printed):
    with pytest.raises(TibiusError, match="whisper-vad-speech-segments"):
        transcribe(TRANSCRIPTION, printed)


def test_a_model_that_is_not_in_the_folder_is_explained_with_what_works(
    engine_folder, tmp_path
):
    for program in (CLI, DETECTOR):
        (engine_folder / program).touch()

    with pytest.raises(TibiusError) as error:
        build_transcriber("whisper.cpp", "small").transcribe(tmp_path / "audio.wav")

    message = str(error.value)
    assert '"small"' in message
    assert "large-v3, large-v3-q8_0" in message
    assert "silero" not in message
    assert "--motor faster-whisper" in message
    # it only builds the large model, so it would not help
    assert "build_whisper_cpp" not in message


@pytest.mark.parametrize("missing", [CLI, DETECTOR, VAD, "ggml-large-v3-q8_0.bin"])
def test_a_missing_part_of_the_engine_is_explained_with_how_to_build_it(
    engine_folder, tmp_path, missing
):
    for program in (CLI, DETECTOR):
        (engine_folder / program).touch()
    (engine_folder / missing).unlink()

    with pytest.raises(TibiusError) as error:
        build_transcriber("whisper.cpp").transcribe(tmp_path / "audio.wav")

    assert str(engine_folder / missing) in str(error.value)
    assert "scripts/build_whisper_cpp.sh" in str(error.value)


def test_an_unknown_engine_is_refused():
    with pytest.raises(TibiusError, match="whisper-cpp.*whisper.cpp, faster-whisper"):
        build_transcriber("whisper-cpp")
