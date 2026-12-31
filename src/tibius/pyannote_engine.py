"""Separation of voices with pyannote on the CPU."""

import importlib.util
import os
import warnings
import wave
from pathlib import Path

import numpy as np

from tibius.engines import Turn
from tibius.errors import TibiusError

_PAGE = "https://huggingface.co"
_ACCEPT_TERMS = (
    "entre em {page} com a sua conta do Hugging Face e aceite os termos do modelo"
)
_CREATE_TOKEN = (
    f"crie um token de leitura em {_PAGE}/settings/tokens e guarde-o no arquivo .env do "
    "projeto, na linha HF_TOKEN=..."
)
_RUN_AGAIN = (
    "rode de novo com `uv run --env-file .env ...`. O que já foi transcrito será "
    "aproveitado, e depois do primeiro download o token não é mais necessário"
)
# One more voice than people: whoever was left out of the count is not mixed with
# somebody else. Two voices of one person can be joined later; one of two cannot be split.
_SPARE_VOICES = 1


class PyannoteDiarizer:
    name = "pyannote"

    def __init__(self, model: str = "pyannote/speaker-diarization-community-1"):
        self.model = model

    def diarize(self, audio: Path, participants: int | None) -> list[Turn]:
        pipeline = self._load_pipeline()
        import torch

        with wave.open(str(audio), "rb") as wav:
            rate = wav.getframerate()
            samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)
        waveform = torch.from_numpy(samples.astype(np.float32) / 32768)[None]
        result = pipeline(
            {"waveform": waveform, "sample_rate": rate},
            max_speakers=participants and participants + _SPARE_VOICES,
        )
        # exclusive: where people talk over each other, only the one who stands out
        return [
            Turn(stretch.start, stretch.end, voice)
            for stretch, _, voice in result.exclusive_speaker_diarization.itertracks(
                yield_label=True
            )
        ]

    def _load_pipeline(self):
        folder = self._find_model()
        if importlib.util.find_spec("pyannote") is None:
            raise TibiusError(
                "Falta instalar a separação de vozes. Rode "
                "`uv sync --extra diarizacao` na pasta do projeto e tente de novo."
            )
        # it reports the length of each audio to its authors unless told not to
        os.environ["PYANNOTE_METRICS_ENABLED"] = "false"
        from pyannote.audio import Pipeline

        # what it says of stretches too short to measure means nothing to the user
        warnings.filterwarnings("ignore", message=r"std\(\)", module="pyannote")
        pipeline = Pipeline.from_pretrained(folder)
        # On a CPU, the larger batches of the model's settings, meant for GPUs, are
        # slower and give the same turns.
        pipeline.embedding_batch_size = 1
        return pipeline

    def _find_model(self) -> str:
        """The folder of the model, downloaded only if it is not in the cache."""
        from huggingface_hub import snapshot_download

        try:
            return snapshot_download(self.model, local_files_only=True)
        except (OSError, ValueError):
            pass  # not downloaded yet, or only in part
        token = os.environ.get("HF_TOKEN")
        if not token:
            raise TibiusError(self._explain("Falta o token do Hugging Face"))
        try:
            return snapshot_download(self.model, token=token)
        except Exception as error:
            status = getattr(getattr(error, "response", None), "status_code", None)
            if status == 401:
                reason = "O Hugging Face não reconheceu o token em HF_TOKEN"
            elif status == 403:
                reason = (
                    "A conta do token em HF_TOKEN ainda não tem acesso ao modelo, porque "
                    "os termos não foram aceitos ou porque o token não permite ler "
                    "modelos com termos"
                )
            else:
                raise TibiusError(
                    "Não foi possível baixar o modelo que separa as vozes. Confira a "
                    "conexão com a internet e o espaço em disco e tente de novo. "
                    f"Detalhe: {error}"
                ) from error
            raise TibiusError(self._explain(reason)) from error

    def _explain(self, reason: str) -> str:
        page = f"{_PAGE}/{self.model}"
        return (
            f"{reason}, e sem isso não dá para baixar o modelo que separa as vozes.\n"
            f"1. No navegador, {_ACCEPT_TERMS.format(page=page)}.\n"
            f"2. Em seguida, {_CREATE_TOKEN}.\n"
            f"3. Por fim, {_RUN_AGAIN}."
        )
