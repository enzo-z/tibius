"""What the publisher may and may not do to a vault."""

import _winapi
import os
import shutil
from pathlib import Path

import pytest
from support import ToneDiarizer, ToneTranscriber

from tibius.core import Core
from tibius.errors import TibiusError
from tibius.publisher import Publisher

NAME = "Session-37_p1_00h00m30s-00h00m45s-Transcricao.md"


def files_in(folder: Path) -> dict[Path, bytes]:
    return {path: path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def transcribed(core, recording):
    job = core.prepare(recording, start="00:00:30", end="00:00:45")
    core.run(job)
    return job


DISGUISES = [
    pytest.param(lambda path: path, id="as is"),
    pytest.param(lambda path: Path(str(path).upper()), id="upper case"),
    pytest.param(lambda path: Path(path.as_posix()), id="forward slashes"),
    pytest.param(lambda path: path / "Lore" / ".." / "." / "", id="dot dot"),
    pytest.param(lambda path: Path(f"\\\\?\\{path}"), id="extended prefix"),
    pytest.param(lambda path: Path(f"{path}."), id="trailing dot"),
    pytest.param(lambda path: path / "Sessions", id="folder inside it"),
]


@pytest.mark.parametrize("disguise", DISGUISES)
def test_the_real_vault_is_refused_however_it_is_written(real_vault, disguise):
    (real_vault / "Sessions" / "Sessions").mkdir()
    before = files_in(real_vault)

    with pytest.raises(TibiusError, match="vault real"):
        Publisher(disguise(real_vault), forbidden_vault=real_vault)

    assert files_in(real_vault) == before


def test_a_link_to_the_real_vault_is_refused(real_vault, tmp_path):
    link = tmp_path / "copia"
    _winapi.CreateJunction(str(real_vault), str(link))

    with pytest.raises(TibiusError, match="vault real"):
        Publisher(link, forbidden_vault=real_vault)


def test_a_link_placed_inside_the_copy_is_refused(
    make_core, recording, vault, real_vault
):
    core = make_core()
    job = transcribed(core, recording)
    (vault / "Sessions").rename(vault / "Sessions antigas")
    _winapi.CreateJunction(str(real_vault / "Sessions"), str(vault / "Sessions"))
    before = files_in(real_vault)

    with pytest.raises(TibiusError, match="vault real"):
        core.publish(job)

    assert files_in(real_vault) == before


def test_a_real_vault_that_is_not_where_configured_blocks_everything(vault, tmp_path):
    """It may have been moved: the destination could be the vault itself."""
    with pytest.raises(TibiusError, match="Vault Mudado"):
        Publisher(vault, forbidden_vault=tmp_path / "Vault Mudado")


@pytest.mark.parametrize("disguise", DISGUISES)
@pytest.mark.parametrize("folder", [".", "trabalho/transcricoes"])
def test_the_work_folder_may_not_be_in_the_real_vault(
    vault, real_vault, disguise, folder
):
    before = files_in(real_vault)
    folders = sorted(real_vault.rglob("*"))
    publisher = Publisher(vault, forbidden_vault=real_vault)

    with pytest.raises(TibiusError, match="pasta de trabalho"):
        Core(
            disguise(real_vault) / folder, publisher, ToneTranscriber(), ToneDiarizer()
        )

    assert files_in(real_vault) == before
    assert sorted(real_vault.rglob("*")) == folders


@pytest.mark.parametrize("step", ["run", "publish"])
def test_a_work_folder_that_became_a_link_to_the_real_vault_is_refused(
    make_core, recording, vault, real_vault, tmp_path, step
):
    core = make_core()
    job = transcribed(core, recording)
    (tmp_path / "trabalho").rename(real_vault / "trabalho")
    _winapi.CreateJunction(str(real_vault / "trabalho"), str(tmp_path / "trabalho"))
    before = files_in(real_vault) | files_in(vault)

    with pytest.raises(TibiusError, match="pasta de trabalho"):
        getattr(core, step)(job)

    assert files_in(real_vault) | files_in(vault) == before


def test_a_folder_that_is_not_a_vault_is_refused(tmp_path, real_vault):
    with pytest.raises(TibiusError, match="Sessions"):
        Publisher(tmp_path / "Vautl", forbidden_vault=real_vault)

    assert not (tmp_path / "Vautl").exists()


def test_publishing_adds_one_file_and_changes_no_other(make_core, recording, vault):
    before = files_in(vault)
    core = make_core()

    note = core.publish(transcribed(core, recording))

    after = files_in(vault)
    assert after.pop(note)
    assert after == before


def test_publishing_needs_a_finished_transcription(make_core, recording, vault):
    core = make_core()
    job = core.prepare(recording, start="00:00:30", end="00:00:45")

    with pytest.raises(TibiusError, match="ainda não foi transcrito"):
        core.publish(job)

    assert not (vault / "Sessions" / NAME).exists()


def test_a_transcription_by_another_model_is_not_published_as_this_one(
    make_core, recording
):
    transcribed(make_core(ToneTranscriber("modelo-a")), recording)
    core = make_core(ToneTranscriber("modelo-b"))
    job = core.prepare(recording, start="00:00:30", end="00:00:45")

    with pytest.raises(TibiusError, match="ainda não foi transcrito"):
        core.publish(job)


def test_a_note_edited_by_hand_is_never_overwritten(make_core, recording):
    core = make_core()
    job = transcribed(core, recording)
    note = core.publish(job)
    note.write_text("editada no Obsidian", encoding="utf-8")

    with pytest.raises(TibiusError, match=NAME):
        core.publish(job)

    assert note.read_text(encoding="utf-8") == "editada no Obsidian"


def test_a_note_the_tool_did_not_create_is_never_overwritten(
    make_core, recording, vault
):
    note = vault / "Sessions" / NAME
    note.write_text("escrita pelo Mestre", encoding="utf-8")
    core = make_core()

    with pytest.raises(TibiusError, match=NAME):
        core.publish(transcribed(core, recording))

    assert note.read_text(encoding="utf-8") == "escrita pelo Mestre"


def test_the_refusal_does_not_blame_the_user_after_an_interrupted_publication(
    make_core, recording, monkeypatch
):
    """The note is the tool's own, but the record of having written it was lost."""
    first = make_core(ToneTranscriber("modelo-a"))
    note = first.publish(transcribed(first, recording))
    second = make_core(ToneTranscriber("modelo-b"))
    job = transcribed(second, recording)
    real_replace = os.replace

    def die_before_the_record(source, target):
        if Path(target).name == "publication.json":
            raise KeyboardInterrupt
        real_replace(source, target)

    monkeypatch.setattr(os, "replace", die_before_the_record)
    with pytest.raises(KeyboardInterrupt):
        second.publish(job)
    monkeypatch.undo()
    third = make_core(ToneTranscriber("modelo-c"))
    job = transcribed(third, recording)
    before = note.read_bytes()

    with pytest.raises(TibiusError, match="publicação interrompida") as refusal:
        third.publish(job)

    assert "foi editada ou não foi criada" not in str(refusal.value)
    assert b"modelo-b" in before
    assert note.read_bytes() == before


def test_the_refusal_admits_a_note_from_a_namesake_recording(
    make_core, recording, tmp_path
):
    (tmp_path / "outra").mkdir()
    namesake = shutil.copy2(recording, tmp_path / "outra" / "Session-37_p1.mkv")
    core = make_core(ToneTranscriber(says="primeira gravação"))
    note = core.publish(transcribed(core, recording))
    before = note.read_bytes()
    core = make_core(ToneTranscriber(says="segunda gravação"))

    with pytest.raises(TibiusError, match="outra gravação com o mesmo nome") as refusal:
        core.publish(transcribed(core, Path(namesake)))

    assert "foi editada ou não foi criada" not in str(refusal.value)
    assert note.read_bytes() == before


def test_an_interrupted_publication_leaves_nothing_in_the_vault(
    make_core, recording, vault, monkeypatch
):
    core = make_core()
    job = transcribed(core, recording)
    before = files_in(vault)

    def die(source, target):
        raise KeyboardInterrupt

    monkeypatch.setattr(os, "replace", die)
    with pytest.raises(KeyboardInterrupt):
        core.publish(job)

    assert files_in(vault) == before


def test_an_untouched_note_is_updated_by_a_new_transcription(make_core, recording):
    core = make_core(ToneTranscriber("modelo-a"))
    first = core.publish(transcribed(core, recording))
    core = make_core(ToneTranscriber("modelo-b"))

    second = core.publish(transcribed(core, recording))

    assert second == first
    assert 'modelo: "modelo-b"' in second.read_text(encoding="utf-8")
