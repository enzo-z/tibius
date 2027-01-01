import shutil
from pathlib import Path

import pytest
from support import ToneDiarizer, ToneTranscriber, make_recording

from tibius.core import Core
from tibius.publisher import Publisher

FIXTURE_VAULT = Path(__file__).parent / "fixtures" / "vault"


def copy_vault(target: Path) -> Path:
    # the development command leaves its notes in the fixture, outside git
    generated = shutil.ignore_patterns("*-Transcricao.md")
    return Path(shutil.copytree(FIXTURE_VAULT, target, ignore=generated))


@pytest.fixture
def vault(tmp_path):
    return copy_vault(tmp_path / "vault")


@pytest.fixture
def real_vault(tmp_path):
    """A stand-in for the vault that must never be written. The true one is not touched."""
    return copy_vault(tmp_path / "Vault Real")


@pytest.fixture
def make_core(tmp_path, vault, real_vault):
    def build(transcriber=None, diarizer=None, **options):
        return Core(
            work_dir=tmp_path / "trabalho",
            publisher=Publisher(vault, forbidden_vault=real_vault),
            transcriber=transcriber or ToneTranscriber(),
            diarizer=diarizer or ToneDiarizer(),
            **options,
        )

    return build


@pytest.fixture(scope="session")
def session_recording(tmp_path_factory):
    folder = tmp_path_factory.mktemp("acervo")
    return make_recording(
        folder / "Session-37_p1.mp4",
        seconds=60,
        beeps=[(10, 12), (37.1, 38), (41.9, 43)],
        codec="aac",
        video=True,
    )


@pytest.fixture
def recording(session_recording, tmp_path):
    return Path(shutil.copy2(session_recording, tmp_path / session_recording.name))
