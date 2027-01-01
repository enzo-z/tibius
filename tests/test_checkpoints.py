"""Interruption and resumption, seen through the core interface and the job folder."""

import json
import os
import shutil
from pathlib import Path

import pytest
from support import ToneDiarizer, ToneTranscriber

EXCERPT = {"start": "00:00:30", "end": "00:00:45"}


def transcribe_and_publish(core, recording):
    job = core.prepare(recording, **EXCERPT)
    core.run(job)
    return core.publish(job).read_text(encoding="utf-8")


def assert_complete(text):
    assert "**00:00:37** fala número 1" in text
    assert "**00:00:41** fala número 2" in text


def test_every_stage_records_what_produced_it(make_core, recording):
    core = make_core()
    os.utime(recording, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))
    job = core.prepare(recording, **EXCERPT)
    core.run(job)
    core.publish(job)

    checkpoints = {
        path.stem: json.loads(path.read_text(encoding="utf-8"))
        for path in job.folder.glob("*.json")
    }

    engines = {
        stage: (checkpoint["engine"], checkpoint["model"])
        for stage, checkpoint in checkpoints.items()
    }
    assert engines == {
        "extraction": ("pyav", None),
        "transcription": ("motor-de-teste", "modelo-a"),
        "diarization": ("diarizador-de-teste", "vozes-a"),
        "junction": ("motor-de-teste", "modelo-a"),
        "correction": ("lexicon", None),
        "assembly": ("motor-de-teste", "modelo-a"),
        "publication": ("motor-de-teste", "modelo-a"),
    }
    for checkpoint in checkpoints.values():
        assert checkpoint["format_version"] == 1
        assert checkpoint["recording"] == {
            "path": str(recording),
            "size": recording.stat().st_size,
            "modified_ns": 1_700_000_000_000_000_000,
        }
        assert checkpoint["excerpt"] == {"start": 30, "end": 45}
    first = checkpoints["transcription"]["output"]["segments"][0]
    assert first["text"] == "fala número 1"
    assert first["start"] == pytest.approx(37.1, abs=0.05)
    assert first["end"] == pytest.approx(38.0, abs=0.05)
    turn = checkpoints["diarization"]["output"]["turns"][0]
    assert turn["voice"] == "SPEAKER_00"
    assert turn["start"] == pytest.approx(37.1, abs=0.05)
    assert turn["end"] == pytest.approx(38.0, abs=0.05)
    speech = checkpoints["junction"]["output"]["speeches"][0]
    assert speech == first | {"voice": 1}


def test_running_again_repeats_nothing(make_core, recording):
    transcriber, diarizer = ToneTranscriber(), ToneDiarizer()
    core = make_core(transcriber, diarizer)
    job = core.prepare(recording, **EXCERPT)
    core.run(job)
    before = {path: path.stat().st_mtime_ns for path in job.folder.iterdir()}

    again = make_core(transcriber, diarizer)
    again.run(again.prepare(recording, **EXCERPT))

    assert transcriber.calls == 1
    assert len(diarizer.participants) == 1
    assert {path: path.stat().st_mtime_ns for path in job.folder.iterdir()} == before


def test_a_path_typed_in_another_case_is_the_same_recording(make_core, recording):
    transcriber = ToneTranscriber()
    core = make_core(transcriber)
    job = core.prepare(recording, **EXCERPT)
    core.run(job)
    before = {path: path.stat().st_mtime_ns for path in job.folder.iterdir()}

    again = core.prepare(Path(str(recording).swapcase()), **EXCERPT)
    core.run(again)

    assert again.folder.samefile(job.folder)
    assert transcriber.calls == 1
    assert {path: path.stat().st_mtime_ns for path in job.folder.iterdir()} == before


def test_interrupted_transcription_resumes_from_the_extracted_audio(
    make_core, recording, vault
):
    core = make_core(ToneTranscriber(failure=KeyboardInterrupt()))
    job = core.prepare(recording, **EXCERPT)
    with pytest.raises(KeyboardInterrupt):
        core.run(job)
    extracted = (job.folder / "audio.wav").stat().st_mtime_ns

    assert_complete(transcribe_and_publish(make_core(), recording))
    assert (job.folder / "audio.wav").stat().st_mtime_ns == extracted


@pytest.mark.parametrize(
    ("written", "transcriptions"),
    [
        ("audio.wav", 1),
        ("extraction.json", 1),
        ("transcription.json", 2),
        ("diarization.json", 1),
        ("junction.json", 1),
        ("correction.json", 1),
        ("assembly.json", 1),
        ("Session-37_p1_00h00m30s-00h00m45s-Transcricao.md", 1),
        ("publication.json", 1),
    ],
)
def test_a_write_cut_short_does_not_count_as_done(
    make_core, recording, vault, monkeypatch, written, transcriptions
):
    """Files take their final name last, so dying just before that is an interruption."""
    transcriber = ToneTranscriber()
    real_replace = os.replace

    def die_at_chosen_write(source, target):
        if Path(target).name == written:
            raise KeyboardInterrupt
        real_replace(source, target)

    monkeypatch.setattr(os, "replace", die_at_chosen_write)
    with pytest.raises(KeyboardInterrupt):
        transcribe_and_publish(make_core(transcriber), recording)
    monkeypatch.undo()

    assert_complete(transcribe_and_publish(make_core(transcriber), recording))
    assert transcriber.calls == transcriptions
    assert len(list(vault.rglob("*Transcricao*"))) == 1


@pytest.mark.parametrize(
    "damaged",
    [
        "audio.wav",
        "extraction.json",
        "transcription.json",
        "diarization.json",
        "junction.json",
        "correction.json",
        "assembly.json",
    ],
)
def test_a_truncated_file_is_produced_again(make_core, recording, damaged):
    core = make_core()
    job = core.prepare(recording, **EXCERPT)
    core.run(job)
    path = job.folder / damaged
    whole = path.read_bytes()
    path.write_bytes(whole[: len(whole) // 2])

    assert_complete(transcribe_and_publish(make_core(), recording))
    assert path.read_bytes() == whole


def test_a_transcription_done_again_reaches_the_note(make_core, recording):
    """Engines may answer differently each time, even with the same model."""
    core = make_core(ToneTranscriber(says="primeira versão"))
    job = core.prepare(recording, **EXCERPT)
    core.run(job)
    (job.folder / "transcription.json").unlink()

    text = transcribe_and_publish(
        make_core(ToneTranscriber(says="segunda versão")), recording
    )

    assert "segunda versão 1" in text
    assert "primeira versão" not in text


def test_another_model_redoes_the_transcription_but_not_the_extraction(
    make_core, recording
):
    core = make_core(ToneTranscriber("modelo-a"))
    job = core.prepare(recording, **EXCERPT)
    core.run(job)
    extracted = (job.folder / "audio.wav").stat().st_mtime_ns
    other = ToneTranscriber("modelo-b")

    text = transcribe_and_publish(make_core(other), recording)

    assert other.calls == 1
    assert 'modelo: "modelo-b"' in text
    assert (job.folder / "audio.wav").stat().st_mtime_ns == extracted


def test_a_changed_recording_is_processed_again(make_core, recording):
    transcriber = ToneTranscriber()
    core = make_core(transcriber)
    core.run(core.prepare(recording, **EXCERPT))
    os.utime(recording, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))

    core.run(core.prepare(recording, **EXCERPT))

    assert transcriber.calls == 2


def test_a_checkpoint_of_another_format_version_is_ignored(make_core, recording):
    transcriber = ToneTranscriber()
    core = make_core(transcriber)
    job = core.prepare(recording, **EXCERPT)
    core.run(job)
    path = job.folder / "transcription.json"
    checkpoint = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(checkpoint | {"format_version": 0}), encoding="utf-8")

    core.run(job)

    assert transcriber.calls == 2


def test_excerpts_and_recordings_of_the_same_name_do_not_share_checkpoints(
    make_core, recording, tmp_path
):
    (tmp_path / "outra").mkdir()
    namesake = shutil.copy2(recording, tmp_path / "outra" / recording.name)
    core = make_core()

    folders = {
        core.prepare(recording, start="00:30", end="00:45").folder,
        core.prepare(recording, start="00:30", end="00:46").folder,
        core.prepare(namesake, start="00:30", end="00:45").folder,
    }

    assert len(folders) == 3


def test_the_recording_is_left_exactly_as_it_was(make_core, recording):
    content, modified = recording.read_bytes(), recording.stat().st_mtime_ns

    transcribe_and_publish(make_core(), recording)

    assert recording.read_bytes() == content
    assert recording.stat().st_mtime_ns == modified
