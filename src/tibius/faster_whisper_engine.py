"""Speech recognition with faster-whisper on the CPU."""

import wave
from pathlib import Path

import numpy as np

from tibius.engines import Segment
from tibius.errors import TibiusError


class FasterWhisperTranscriber:
    name = "faster-whisper"

    def __init__(self, model: str):
        self.model = model

    def transcribe(self, audio: Path) -> list[Segment]:
        with wave.open(str(audio), "rb") as wav:
            samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)
        # samples instead of the path: the library's own reader breaks with recent PyAV
        heard, _ = self._load_model().transcribe(
            samples.astype(np.float32) / 32768,
            language="pt",
            vad_filter=True,
            condition_on_previous_text=False,
        )
        return [
            Segment(segment.start, segment.end, segment.text.strip())
            for segment in heard
            if segment.text.strip()
        ]

    def _load_model(self):
        # slow to import, and not needed when the transcription is already done
        from faster_whisper import WhisperModel

        def load(local_only: bool) -> WhisperModel:
            return WhisperModel(
                self.model,
                device="cpu",
                compute_type="int8",
                local_files_only=local_only,
            )

        try:
            return load(local_only=True)
        except (OSError, RuntimeError, ValueError):
            pass  # not downloaded yet, or only in part
        try:
            return load(local_only=False)
        except (OSError, RuntimeError, ValueError) as error:
            raise TibiusError(
                f'Não foi possível carregar o modelo "{self.model}". Confira o nome e, '
                f"no primeiro uso, a conexão com a internet. Detalhe: {error}"
            ) from error
