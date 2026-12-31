"""Speech recognition with faster-whisper on the CPU, for when the GPU cannot be used."""

import os
import wave
from pathlib import Path

import numpy as np

from tibius.engines import Segment, with_lost_speech
from tibius.errors import TibiusError

_VAD_OPTIONS = {
    "threshold": 0.5,
    "min_speech_duration_ms": 250,
    "min_silence_duration_ms": 2000,
    "speech_pad_ms": 400,
}
# Finds what was lost: pauses are left out, or they would look like lost speech.
_LOSS_OPTIONS = _VAD_OPTIONS | {"min_silence_duration_ms": 500, "speech_pad_ms": 0}


class FasterWhisperTranscriber:
    name = "faster-whisper"

    def __init__(self, model: str = "large-v3"):
        self.model = model

    def transcribe(self, audio: Path) -> list[Segment]:
        with wave.open(str(audio), "rb") as wav:
            samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)
        samples = samples.astype(np.float32) / 32768
        # samples instead of the path: the library's own reader breaks with recent PyAV
        heard, _ = self._load_model().transcribe(
            samples,
            language="pt",
            beam_size=5,
            vad_filter=True,
            vad_parameters=_VAD_OPTIONS,
            condition_on_previous_text=False,
        )
        segments = [
            Segment(segment.start, segment.end, segment.text.strip())
            for segment in heard
            if segment.text.strip()
        ]
        return with_lost_speech(segments, self._find_speech(samples))

    def _find_speech(self, samples: np.ndarray) -> list[tuple[float, float]]:
        from faster_whisper.vad import VadOptions, get_speech_timestamps

        return [
            (found["start"] / 16000, found["end"] / 16000)
            for found in get_speech_timestamps(samples, VadOptions(**_LOSS_OPTIONS))
        ]

    def _load_model(self):
        # slow to import, and not needed when the transcription is already done
        from faster_whisper import WhisperModel

        def load(local_only: bool) -> WhisperModel:
            return WhisperModel(
                self.model,
                device="cpu",
                compute_type="int8",
                # by default it uses only four; more than this brings nothing
                cpu_threads=(os.cpu_count() or 8) * 3 // 4,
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
