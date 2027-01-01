"""Separation of voices with pyannote on the CPU."""

import importlib.util
import os
import re
import warnings
import wave
from pathlib import Path
from typing import Any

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
# All that the pipeline reads. The library that downloads does not notice, in the cache,
# that one of them is missing.
_MODEL_FILES = (
    "config.yaml",
    "embedding/pytorch_model.bin",
    "plda/plda.npz",
    "plda/xvec_transform.npz",
    "segmentation/pytorch_model.bin",
)


class PyannoteDiarizer:
    name = "pyannote"

    def __init__(self, model: str = "pyannote/speaker-diarization-community-1"):
        self.model = model

    def settings(self, participants: int | None) -> dict[str, Any]:
        # Not the size of the batches: it changes the time and not the turns.
        return {"max_voices": participants and participants + _SPARE_VOICES}

    def check(self) -> None:
        self._find_requirements()

    def diarize(self, audio: Path, participants: int | None) -> list[Turn]:
        pipeline = self._load_pipeline()
        import torch

        with wave.open(str(audio), "rb") as wav:
            rate = wav.getframerate()
            samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)
        waveform = torch.from_numpy(samples.astype(np.float32) / 32768)[None]
        result = pipeline(
            {"waveform": waveform, "sample_rate": rate},
            max_speakers=self.settings(participants)["max_voices"],
        )
        # exclusive: where people talk over each other, only the one who stands out
        return [
            Turn(stretch.start, stretch.end, voice)
            for stretch, _, voice in result.exclusive_speaker_diarization.itertracks(
                yield_label=True
            )
        ]

    def _find_requirements(self) -> Path:
        """The folder of the model, once everything needed to load it is there."""
        folder = self._find_model()
        if importlib.util.find_spec("pyannote") is None:
            raise TibiusError(
                "Falta instalar a separação de vozes. Rode "
                "`uv sync --extra diarizacao` na pasta do projeto e tente de novo."
            )
        return folder

    def _load_pipeline(self):
        folder = self._find_requirements()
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

    def _find_model(self) -> Path:
        """The folder of the model, downloading only what is not in the cache."""
        from huggingface_hub import try_to_load_from_cache

        config = try_to_load_from_cache(self.model, "config.yaml")
        if isinstance(config, str):
            folder = Path(config).parent
            if all((folder / name).is_file() for name in _MODEL_FILES):
                return folder
        return self._download(self._read_token())

    def _read_token(self) -> str:
        """The token, checked so that no library complains of it by showing it."""
        token = os.environ.get("HF_TOKEN", "").strip()
        if not token:
            raise TibiusError(self._explain("Falta o token do Hugging Face"))
        if not re.fullmatch(r"[\w.-]+", token, re.ASCII):
            raise TibiusError(
                self._explain("O valor em HF_TOKEN não tem a forma de um token")
            )
        return token

    def _download(self, token: str) -> Path:
        from huggingface_hub import hf_hub_download, model_info
        from huggingface_hub.errors import HTTPError, XetDownloadError

        try:
            # without a connection this fails at once, and the downloads keep trying
            model_info(self.model, token=token, timeout=10)
            first, *others = _MODEL_FILES
            folder = Path(hf_hub_download(self.model, first, token=token)).parent
            for name in others:
                # all of the same version, whose name is that of the folder
                hf_hub_download(self.model, name, revision=folder.name, token=token)
            return folder
        except (
            OSError,
            ValueError,
            RuntimeError,
            HTTPError,
            XetDownloadError,
        ) as error:
            # `from None`: the original error may have the token
            raise self._download_failure(error, token) from None

    def _download_failure(self, error: Exception, token: str) -> TibiusError:
        cause = error.__cause__ or error  # the library wraps some answers
        status = getattr(getattr(cause, "response", None), "status_code", None)
        if status == 401:
            reason = "O Hugging Face não reconheceu o token em HF_TOKEN"
        elif status == 403:
            reason = (
                "A conta do token em HF_TOKEN ainda não tem acesso ao modelo, porque "
                "os termos não foram aceitos ou porque o token não permite ler "
                "modelos com termos"
            )
        else:
            return TibiusError(
                "Não foi possível baixar o modelo que separa as vozes. Confira a "
                "conexão com a internet e o espaço em disco e tente de novo. "
                f"Detalhe: {str(cause).replace(token, '***')}"
            )
        return TibiusError(self._explain(reason))

    def _explain(self, reason: str) -> str:
        page = f"{_PAGE}/{self.model}"
        return (
            f"{reason}, e sem isso não dá para baixar o modelo que separa as vozes.\n"
            f"1. No navegador, {_ACCEPT_TERMS.format(page=page)}.\n"
            f"2. Em seguida, {_CREATE_TOKEN}.\n"
            f"3. Por fim, {_RUN_AGAIN}."
        )
