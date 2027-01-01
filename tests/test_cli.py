"""The development command: arguments, refusals and messages. No model is loaded."""

import json
import os
import subprocess
import sys

import pytest
from support import ScriptedTranscriber, ToneDiarizer, ToneTranscriber

from tibius import cli
from tibius.cli import main


@pytest.fixture
def config(tmp_path, real_vault):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"vault_real": str(real_vault)}), encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def diarizer(monkeypatch):
    double = ToneDiarizer()
    monkeypatch.setattr(cli, "PyannoteDiarizer", lambda: double)
    return double


def arguments(recording, vault, tmp_path, start="00:00:30", end="00:00:45"):
    return [
        str(recording),
        *("--inicio", start),
        *("--fim", end),
        *("--vault", str(vault)),
        *("--trabalho", str(tmp_path / "trabalho")),
    ]


def test_the_command_publishes_the_note_and_says_where(
    config, recording, vault, tmp_path, capsys, monkeypatch
):
    monkeypatch.setattr(
        cli, "build_transcriber", lambda engine, model: ToneTranscriber(model)
    )

    code = main(
        [*arguments(recording, vault, tmp_path), "--modelo", "modelo-b"], config
    )

    assert code == 0
    [note] = vault.rglob("*-Transcricao.md")
    text = note.read_text(encoding="utf-8")
    assert "**00:00:37** fala número 1" in text
    assert 'modelo: "modelo-b"' in text
    assert str(note) in capsys.readouterr().out


def test_the_command_says_how_many_terms_changed_and_where_the_report_is(
    config, recording, vault, tmp_path, capsys, monkeypatch
):
    monkeypatch.setattr(
        cli,
        "build_transcriber",
        lambda engine, model: ScriptedTranscriber("Belkin e Caio", "Zentorin"),
    )

    assert main(arguments(recording, vault, tmp_path), config) == 0

    [report] = (tmp_path / "trabalho").rglob("correction.json")
    said = capsys.readouterr().out
    assert "Termos corrigidos: 2. Em dúvida: 1." in said
    assert str(report) in said


def test_the_command_lists_the_divergences_with_their_sources(
    config, recording, vault, tmp_path, capsys, monkeypatch
):
    monkeypatch.setattr(
        cli, "build_transcriber", lambda engine, model: ToneTranscriber()
    )
    assert main(arguments(recording, vault, tmp_path), config) == 0
    assert "Divergências" not in capsys.readouterr().out

    for title in ("Siif Duthar", "Belkiar"):
        (vault / "Characters" / f"{title}.md").write_text("", encoding="utf-8")
    assert main(arguments(recording, vault, tmp_path), config) == 0

    said = capsys.readouterr().out
    assert "Divergências de grafia entre as fontes: 2." in said
    lines = [line.strip() for line in said.splitlines()]
    assert (
        '"Siif Duthar" (vault/Characters/Siif Duthar.md) e "Siff Duthar" '
        '(enzo, transcriber/dicionarios_campanha). Vale "Siff Duthar".'
    ) in lines
    assert (
        '"Belkiar" (vault/Characters/Belkiar.md) e "Belkian" '
        "(transcriber/dicionarios_campanha). Cada nome fica como foi dito."
    ) in lines


def test_the_divergences_are_the_ones_of_the_lexicon_that_was_used(
    config, recording, vault, tmp_path, capsys, monkeypatch
):
    """The notes may change, or go away, while the transcription is being made."""
    (vault / "Characters" / "Belkiar.md").write_text("", encoding="utf-8")

    class LosesLore(ScriptedTranscriber):
        def transcribe(self, audio):
            (vault / "Characters" / "Belkiar.md").unlink()
            (vault / "Lore").rename(vault / "Mundo")
            return super().transcribe(audio)

    monkeypatch.setattr(
        cli, "build_transcriber", lambda engine, model: LosesLore("o Belkian saiu")
    )

    assert main(arguments(recording, vault, tmp_path), config) == 0

    assert '"Belkiar" (vault/Characters/Belkiar.md)' in capsys.readouterr().out


def test_the_number_of_participants_can_be_told(
    config, recording, vault, tmp_path, monkeypatch, diarizer
):
    monkeypatch.setattr(
        cli, "build_transcriber", lambda engine, model: ToneTranscriber()
    )

    code = main(
        [*arguments(recording, vault, tmp_path), "--participantes", "6"], config
    )

    assert code == 0
    assert diarizer.participants == [6]


def test_an_interruption_explains_how_to_continue(
    config, recording, vault, tmp_path, capsys, monkeypatch
):
    monkeypatch.setattr(
        cli,
        "build_transcriber",
        lambda engine, model: ToneTranscriber(failure=KeyboardInterrupt()),
    )

    code = main(arguments(recording, vault, tmp_path), config)

    assert code == 130
    assert "continuar de onde parou" in capsys.readouterr().err


def test_a_missing_engine_is_explained_without_losing_the_command(
    config, recording, vault, tmp_path, capsys, monkeypatch
):
    monkeypatch.setenv("TIBIUS_WHISPER_CPP", str(tmp_path / "motor"))

    code = main(arguments(recording, vault, tmp_path), config)

    assert code == 1
    message = capsys.readouterr().err
    assert str(tmp_path / "motor" / "whisper-cli.exe") in message
    assert "TIBIUS_WHISPER_CPP" in message
    assert not list(vault.rglob("*-Transcricao.md"))


def test_a_work_folder_that_cannot_be_created_ends_with_a_message(
    config, recording, vault, tmp_path, capsys
):
    (tmp_path / "trabalho").write_text("isto é um arquivo", encoding="utf-8")

    code = main(arguments(recording, vault, tmp_path), config)

    assert code == 1
    assert "Falha ao ler ou gravar um arquivo" in capsys.readouterr().err


def test_bad_timing_ends_with_a_message_and_an_error_code(
    config, recording, vault, tmp_path, capsys
):
    code = main(arguments(recording, vault, tmp_path, end="00:09:00"), config)

    assert code == 1
    assert "a gravação termina em 00:01:00" in capsys.readouterr().err
    assert not (tmp_path / "trabalho").exists()


def test_the_configured_real_vault_is_refused(
    config, recording, real_vault, tmp_path, capsys
):
    code = main(arguments(recording, real_vault, tmp_path), config)

    assert code == 1
    assert "vault real" in capsys.readouterr().err
    assert not (tmp_path / "trabalho").exists()


def test_a_work_folder_in_the_real_vault_is_refused(
    config, recording, vault, real_vault, capsys
):
    before = sorted(real_vault.rglob("*"))

    code = main(arguments(recording, vault, real_vault), config)

    assert code == 1
    assert "pasta de trabalho" in capsys.readouterr().err
    assert sorted(real_vault.rglob("*")) == before


@pytest.mark.parametrize(
    "content",
    [None, "{", "{}", '{"vault_real": ""}', '{"vault_real": "C:/vault/que/mudou"}'],
)
def test_nothing_is_published_without_knowing_the_real_vault(
    recording, vault, tmp_path, capsys, content
):
    config = tmp_path / "outra.json"
    if content is not None:
        config.write_text(content, encoding="utf-8")
    before = sorted(vault.rglob("*"))

    code = main(arguments(recording, vault, tmp_path), config)

    assert code == 1
    assert "vault real" in capsys.readouterr().err
    assert sorted(vault.rglob("*")) == before


def test_a_name_the_console_cannot_show_does_not_break_the_message(
    config, vault, tmp_path
):
    missing = tmp_path / "Sessão ő.mp4"  # not in cp1252, the usual console encoding
    code = """
import sys
from pathlib import Path
from tibius.cli import main
sys.exit(main(sys.argv[2:], Path(sys.argv[1])))
"""

    result = subprocess.run(
        [sys.executable, "-c", code, str(config), *arguments(missing, vault, tmp_path)],
        capture_output=True,
        env=os.environ | {"PYTHONIOENCODING": "cp1252"},
        check=False,
    )

    assert result.returncode == 1
    assert "Gravação não encontrada" in result.stderr.decode("cp1252")
