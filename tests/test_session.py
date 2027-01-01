"""The session of a transcription: suggested by file names, and who was there."""

import json

import pytest

from tibius.errors import TibiusError
from tibius.participants import Participants
from tibius.session import Session, parse_session_number, suggest_session


@pytest.mark.parametrize(
    ("name", "number"),
    [
        ("Session-37_p1.mp4", 37),
        ("Sessao_23-p2.mkv", 23),
        ("Exandria - Sessão 13.mp4", 13),
        ("Exandria - Sessa\u0303o 13.mp4", 13),  # the accent as a character of its own
        ("SESSÃO 07.mp3", 7),
        ("Sesssion_19.mp4", 19),  # a slip that exists in the archive
        ("session4.m4a", 4),
        ("Sessão 0.mp4", 0),
        # a date beside the number is neither the number nor a reason to ignore it
        ("Sessao_37_2026-05-10.mp4", 37),
        ("2026-05-10 Sessão 37.mp4", 37),
        ("Session-12-10-05-2026.mp4", 12),
        ("Sessão 12 10.05.26.mp4", 12),
    ],
)
def test_the_session_is_suggested_by_the_name(name, number):
    suggestion = suggest_session([name])

    assert (suggestion.number, suggestion.found) == (number, (number,))


@pytest.mark.parametrize(
    "name",
    [
        "2026-05-10 20-31-05.mkv",
        "10-05-2026.mp4",
        "20260510_203105.mp4",
        "Sessão 2026-05-10.mp4",
        "Sessao_10-05-2026.mp4",
        "Sessao 10.05.26.mp4",
        "Sessão 20260510.mp4",
        "Obsessão 3.mp4",
        "Gravação 37.mp4",
        "Sessão.mp4",
        "Sessão 12 e Sessão 13.mp4",
    ],
)
def test_a_name_that_does_not_tell_the_session_suggests_nothing(name):
    assert suggest_session([name]).number is None


def test_recordings_that_disagree_suggest_nothing_and_say_what_they_found():
    suggestion = suggest_session(
        ["Session-38_p1.mp4", "Session-37_p2.mp4", "2026-05-10.mp4"]
    )

    assert (suggestion.number, suggestion.found) == (None, (37, 38))


def test_a_recording_without_a_number_follows_the_others_of_the_session():
    assert suggest_session(["Session-37_p1.mp4", "resto.mp4"]).number == 37


@pytest.mark.parametrize("text", ["", "  ", "37a", "-1", "3.5", "²", "99999"])
def test_a_session_number_that_makes_no_sense_is_refused(text):
    with pytest.raises(TibiusError, match="sessão"):
        parse_session_number(text)


def test_the_guests_count_as_participants_and_the_absent_do_not():
    session = Session(37, present=("Ana", "Beto"), absent=("Caio",), guests=("Téo",))

    assert session.participants == 3


@pytest.mark.parametrize(
    ("people", "message"),
    [
        ({"present": ()}, "quem estava"),
        ({"present": (), "absent": ("Ana",)}, "quem estava"),
        ({"present": ("Ana",), "guests": ("ana",)}, "mais de uma vez"),
        ({"present": ("Ana",), "absent": ("Ana",)}, "mais de uma vez"),
    ],
)
def test_an_attendance_that_makes_no_sense_is_refused(people, message):
    with pytest.raises(TibiusError, match=message):
        Session(37, **people)


@pytest.mark.parametrize(
    "name",
    [
        "Ana\0",
        "Ana\x1b[31m",
        "\ud800",
        "\u200b\u200d",  # takes no space on the screen
        "\u3164",  # letters that are blank, as the next ones
        "\u115f\u1160",
        "\uffa0",
        "\u2800",
        "...",
        "A" * 81,
    ],
)
def test_a_name_that_cannot_be_shown_is_refused_and_not_kept(tmp_path, name):
    participants = Participants(tmp_path)

    with pytest.raises(TibiusError, match="nome"):
        participants.add(name)

    assert participants.names == ()


@pytest.mark.parametrize(
    "name", ["A" * 80, "Zoë 2", "D'Ávila-Sá", "Ana \U0001f409", "美咲"]
)
def test_an_unusual_name_is_accepted_whole(tmp_path, name):
    participants = Participants(tmp_path)

    participants.add(name)

    assert Participants(tmp_path).names == (name,)


@pytest.mark.parametrize(
    "name",
    [
        "Jos\u00e9\u200b",
        "\ufeffJos\u00e9",
        "Jo\u00ads\u00e9",
        "\u3164 Jos\u00e9",
        "Jos\u00e9\u2800",
        "Jos\u00e9\ufe0f",
        "Jose\u0301",  # the accent as a character of its own
    ],
)
def test_names_that_look_the_same_are_the_same(tmp_path, name):
    participants = Participants(tmp_path)

    participants.add(name)

    assert participants.names == ("Jos\u00e9",)
    with pytest.raises(TibiusError, match="já está"):
        participants.add("jos\u00e9")


def test_a_name_kept_before_with_what_does_not_show_is_still_known(tmp_path):
    (tmp_path / "participants.json").write_text(
        json.dumps({"format_version": 1, "participants": ["Ana\u200b"]}),
        encoding="utf-8",
    )
    participants = Participants(tmp_path)

    with pytest.raises(TibiusError, match="já está"):
        participants.add("Ana")
    participants.remove("Ana\u200b")

    assert participants.names == ()


def test_the_usual_participants_are_kept_in_the_work_folder(tmp_path):
    participants = Participants(tmp_path / "trabalho")
    assert participants.names == ()

    participants.add("  Ana   Lúcia ")
    participants.add("Beto")
    participants.add("Caio")
    participants.remove("Beto")

    assert Participants(tmp_path / "trabalho").names == ("Ana Lúcia", "Caio")
    file = tmp_path / "trabalho" / "participants.json"
    assert json.loads(file.read_text(encoding="utf-8")) == {
        "format_version": 1,
        "participants": ["Ana Lúcia", "Caio"],
    }


@pytest.mark.parametrize("name", ["", "   ", "ANA"])
def test_an_empty_or_repeated_usual_participant_is_refused(tmp_path, name):
    participants = Participants(tmp_path)
    participants.add("Ana")

    with pytest.raises(TibiusError):
        participants.add(name)

    assert Participants(tmp_path).names == ("Ana",)


@pytest.mark.parametrize(
    "content",
    [
        "",
        "[]",
        '{"format_version": 9, "participants": []}',
        '{"format_version": 1, "participants": "Ana"}',
        '{"format_version": 1, "participants": [1]}',
    ],
)
def test_a_damaged_list_of_participants_is_refused_and_left_alone(tmp_path, content):
    file = tmp_path / "participants.json"
    file.write_text(content, encoding="utf-8")

    with pytest.raises(TibiusError, match="renomeie o arquivo"):
        Participants(tmp_path)

    assert file.read_text(encoding="utf-8") == content


def test_a_list_that_cannot_be_written_stays_as_it_was(tmp_path):
    participants = Participants(tmp_path)
    participants.add("Ana")
    (tmp_path / ".participants.json.tmp").mkdir()  # where the new content would go

    with pytest.raises(TibiusError, match="Não foi possível gravar"):
        participants.add("Beto")

    assert participants.names == ("Ana",)
