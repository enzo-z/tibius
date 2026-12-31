"""Speech recognition with whisper.cpp on the GPU, through Vulkan.

It runs as a separate program, so the GPU is free again as soon as it ends.
"""

import json
import re
import subprocess
import tempfile
from collections.abc import Iterable
from pathlib import Path

from tibius.engines import Segment, with_lost_speech
from tibius.errors import TibiusError

DEFAULT_MODEL = "large-v3-q8_0"
# The ones that scripts/build_whisper_cpp.sh leaves in the folder.
_BUILT_MODELS = ("large-v3", DEFAULT_MODEL)

_VAD_MODEL = "ggml-silero-v6.2.0.bin"
# In one hour of a real session, these left 7 s of speech without text, against 32 s with
# the 2000 and 400 ms that faster-whisper uses. In ten minutes of another one it was 2 s
# against none, and the longer silences gave a few more words in both: only the golden
# set can tell which is right.
_VAD_OPTIONS = ("-vt", "0.5", "-vspd", "250", "-vsd", "100", "-vp", "200")
# Finds what was lost: pauses are left out, or they would look like lost speech.
_LOSS_OPTIONS = ("-vt", "0.5", "-vspd", "250", "-vsd", "500", "-vp", "0")
_SPEECH_COUNT = re.compile(r"^Detected (\d+) speech segments", re.MULTILINE)
_SPEECH = re.compile(
    r"^Speech segment \d+: start = ([\d.]+), end = ([\d.]+)", re.MULTILINE
)


class WhisperCppTranscriber:
    """`folder` has the programs of whisper.cpp and the models in the ggml format."""

    name = "whisper.cpp"

    def __init__(self, folder: Path, model: str = DEFAULT_MODEL):
        self.model = model
        self.folder = folder

    def transcribe(self, audio: Path) -> list[Segment]:
        cli = self._need("whisper-cli.exe")
        detector = self._need("whisper-vad-speech-segments.exe")
        vad = self._need(_VAD_MODEL)
        model = self._need_model()

        printed = _run(
            [cli, "-m", model, "-l", "pt", "-bs", "5", "-bo", "5"]
            # no text from before as context: it is what makes errors repeat themselves
            + ["-mc", "0", "--vad", "-vm", vad, *_VAD_OPTIONS, "-oj", "-of", "-"],
            audio,
            needs_gpu=True,
        )
        found = _run([detector, "-vm", vad, *_LOSS_OPTIONS], audio)
        return with_lost_speech(_read_segments(printed), _read_speech(found))

    def _need(self, name: str) -> Path:
        path = (self.folder / name).resolve()
        if not path.is_file():
            raise TibiusError(
                f"Falta um arquivo do motor de transcrição: {path}. Rode "
                "scripts/build_whisper_cpp.sh ou indique outra pasta na variável de "
                "ambiente TIBIUS_WHISPER_CPP."
            )
        return path

    def _need_model(self) -> Path:
        name = f"ggml-{self.model}.bin"
        if self.model in _BUILT_MODELS or (self.folder / name).is_file():
            return self._need(name)
        present = sorted(
            file.stem.removeprefix("ggml-")
            for file in self.folder.glob("ggml-*.bin")
            if file.name != _VAD_MODEL
        )
        raise TibiusError(
            f'O modelo "{self.model}" não está na pasta do whisper.cpp '
            f"({self.folder}). Modelos que estão nela: "
            f"{', '.join(present) or 'nenhum'}. Escolha um deles ou use "
            "--motor faster-whisper, que baixa outros modelos no primeiro uso."
        )


def _run(command: list[Path | str], audio: Path, needs_gpu: bool = False) -> str:
    """Run on the audio and return what the program printed."""
    # from the folder of the audio, because the programs do not read every character
    # that a path can have; the text also stays there, and only while it is needed
    with (
        tempfile.TemporaryFile(dir=audio.parent) as printed,
        subprocess.Popen(
            [*command, "-f", audio.name],
            cwd=audio.parent,
            stdout=printed,
            stderr=subprocess.PIPE,
            encoding="utf-8",
            errors="replace",
        ) as program,
    ):
        try:
            last = _follow_log(program.stderr, needs_gpu)
        except BaseException:
            program.kill()
            raise
        if program.wait() != 0:
            raise TibiusError(
                "O whisper.cpp falhou. Se a memória da placa de vídeo estiver ocupada, "
                "feche jogos e outros programas e tente de novo. Detalhe: "
                f"{last or 'nenhum'} (código {program.returncode})"
            )
        printed.seek(0)
        # a word cut between two segments may leave half of a character in each
        return printed.read().decode("utf-8", errors="replace")


def _follow_log(log: Iterable[str], needs_gpu: bool) -> str:
    """Read the log to the end and return its last line."""
    last = ""
    for line in log:
        last = line.strip() or last
        if "using Vulkan" in line:
            needs_gpu = False
        # without the GPU it would go on by itself on the processor, for hours
        if needs_gpu and line.startswith("main: processing"):
            raise TibiusError(
                "O whisper.cpp não encontrou a placa de vídeo pelo Vulkan. Atualize o "
                "driver da placa e tente de novo."
            )
    return last


def _read_segments(printed: str) -> list[Segment]:
    try:
        return [
            Segment(
                heard["offsets"]["from"] / 1000,
                heard["offsets"]["to"] / 1000,
                heard["text"].strip(),
            )
            for heard in json.loads(printed, strict=False)["transcription"]
            if heard["text"].strip()
        ]
    except (ValueError, KeyError, TypeError) as error:
        raise _unreadable("whisper-cli") from error


def _read_speech(printed: str) -> list[tuple[float, float]]:
    """The program counts in hundredths of a second."""
    speech = [(float(a) / 100, float(b) / 100) for a, b in _SPEECH.findall(printed)]
    count = _SPEECH_COUNT.search(printed)
    # otherwise lost speech would pass for silence
    if count is None or int(count[1]) != len(speech):
        raise _unreadable("whisper-vad-speech-segments")
    return speech


def _unreadable(program: str) -> TibiusError:
    return TibiusError(
        f"O whisper.cpp terminou, mas a resposta do programa {program} veio vazia ou "
        "incompleta. Confira se há espaço livre no disco e tente de novo. Se repetir, "
        "monte o motor outra vez com scripts/build_whisper_cpp.sh."
    )
