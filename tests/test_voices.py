"""Whose voice each speech is, seen through the core interface. Only engines are fake."""

import threading
import time

import pytest
from support import ToneDiarizer, ToneTranscriber, make_recording

from tibius import pyannote_engine, voices
from tibius.engines import Segment, Turn
from tibius.errors import TibiusError
from tibius.pyannote_engine import PyannoteDiarizer


@pytest.fixture
def record(tmp_path):
    """A recording of a minute with a tone for each speech; its pitch is the voice."""

    def build(*speeches, name="Sessão 13.wav"):
        return make_recording(
            tmp_path / name, seconds=60, beeps=list(speeches), codec="pcm_s16le"
        )

    return build


def body_of(core, recording, **request):
    """The part of the published note where the speeches are, without its headings."""
    job = core.prepare(recording, **{"start": "00:30", "end": "01:00"} | request)
    core.run(job)
    text = core.publish(job).read_text(encoding="utf-8")
    return text.split("\n\n", maxsplit=3)[3].strip().split("\n\n")


def test_each_speech_has_a_voice_and_the_ones_in_a_row_are_grouped(make_core, record):
    recording = record(
        (31, 32, 2000), (33, 34, 2000), (35, 36, 1000), (37, 38, 2000), (39, 40, 3000)
    )

    assert body_of(make_core(), recording) == [
        "**Voz 1**",
        "**00:00:31** fala número 1",
        "**00:00:33** fala número 2",
        "**Voz 2**",
        "**00:00:35** fala número 3",
        "**Voz 1**",
        "**00:00:37** fala número 4",
        "**Voz 3**",
        "**00:00:39** fala número 5",
    ]


def test_speech_that_was_lost_is_marked_under_its_voice(make_core, record):
    recording = record((31, 32, 1000), (33, 34, 2000), (35, 36, 2000))

    assert body_of(make_core(ToneTranscriber(inaudible=(2,))), recording) == [
        "**Voz 1**",
        "**00:00:31** fala número 1",
        "**Voz 2**",
        "**00:00:33** _[inaudível até 00:00:34]_",
        "**00:00:35** fala número 3",
    ]


def test_correcting_the_terms_keeps_the_voice_of_each_speech(make_core, record):
    recording = record((31, 32, 2000), (33, 34, 1000), (35, 36, 2000), (37, 38, 3000))
    core = make_core(
        ToneTranscriber(says="Belkin", inaudible=(2,)), ToneDiarizer(unknown=(3000,))
    )

    assert body_of(core, recording) == [
        "**Voz 1**",
        "**00:00:31** Belkian 1",
        "**Voz 2**",
        "**00:00:33** _[inaudível até 00:00:34]_",
        "**Voz 1**",
        "**00:00:35** Belkian 3",
        "**Voz desconhecida**",
        "**00:00:37** Belkian 4",
    ]


def test_a_speech_whose_voice_cannot_be_told_is_marked_as_unknown(make_core, record):
    recording = record((31, 32, 1000), (33, 34, 2000), (35, 36, 3000))

    assert body_of(make_core(diarizer=ToneDiarizer(unknown=(2000,))), recording) == [
        "**Voz 1**",
        "**00:00:31** fala número 1",
        "**Voz desconhecida**",
        "**00:00:33** fala número 2",
        "**Voz 2**",
        "**00:00:35** fala número 3",
    ]


class ScriptedDiarizer(ToneDiarizer):
    """Tells the voices as written in the test."""

    def __init__(self, *turns):
        super().__init__()
        self.turns = [Turn(*turn) for turn in turns]

    def diarize(self, audio, participants):
        self.participants.append(participants)
        return self.turns


class ScriptedTranscriber(ToneTranscriber):
    """Hears a single speech, with the edges written in the test."""

    def __init__(self, start, end):
        super().__init__()
        self.speech = Segment(start, end, "fala")

    def transcribe(self, audio):
        return [self.speech]


@pytest.mark.parametrize(
    ("speech", "turns", "voice"),
    [
        pytest.param((0, 5), [(0, 5, "A")], "Voz 1", id="one voice, all along"),
        pytest.param((5, 10), [(0, 60, "A")], "Voz 1", id="part of a long turn"),
        pytest.param((0, 5), [(0, 1, "A")], "Voz 1", id="followed by a pause"),
        pytest.param((0, 5), [(4, 5, "A")], "Voz 1", id="preceded by a pause"),
        pytest.param(
            (0, 5), [(0, 3, "A"), (3, 5, "B")], "Voz 1", id="three fifths of one"
        ),
        pytest.param(
            (0, 5),
            [(0, 1, "B"), (1, 3, "A"), (3, 4, "B"), (4, 5, "A")],
            "Voz 1",
            id="three fifths of one, in pieces",
        ),
        # the engines disagree on the edges by a few tenths of a second
        pytest.param(
            (5, 7), [(0, 5.3, "B"), (5.3, 9, "A")], "Voz 1", id="edge of a neighbor"
        ),
        pytest.param((5, 5.6), [(5.3, 5.9, "A")], "Voz 1", id="short and shifted"),
        pytest.param((5, 9), [(5.4, 6.5, "A")], "Voz 1", id="shifted, then a pause"),
        pytest.param((5, 9), [(8, 9.4, "A")], "Voz 1", id="a pause, then shifted"),
        pytest.param(
            (0, 5), [(4, 6, "A")], "Voz desconhecida", id="brief neighbor at the end"
        ),
        pytest.param(
            (5, 10), [(4, 6, "A")], "Voz desconhecida", id="brief neighbor at the start"
        ),
        pytest.param(
            (0, 5), [(4, 9, "A")], "Voz desconhecida", id="neighbor begins at the end"
        ),
        pytest.param(
            (5, 10), [(1, 6, "A")], "Voz desconhecida", id="neighbor ends at the start"
        ),
        pytest.param(
            (0, 5), [(2, 3.5, "A")], "Voz desconhecida", id="short aside in the middle"
        ),
        pytest.param(
            (0, 5), [(0, 0.5, "A")], "Voz desconhecida", id="a sound at the start"
        ),
        pytest.param(
            (0, 5),
            [(0, 2.55, "A"), (2.55, 5, "B")],
            "Voz desconhecida",
            id="51 to 49",
        ),
        pytest.param(
            (0, 5),
            [(0, 2.5, "A"), (2.5, 5, "B")],
            "Voz desconhecida",
            id="as much of one as of the other",
        ),
        # in floating point, one of these halves comes out longer than the other
        pytest.param(
            (0.1, 1.7),
            [(0.1, 0.9, "A"), (0.9, 1.7, "B")],
            "Voz desconhecida",
            id="a tie that is not round",
        ),
        pytest.param(
            (0, 5),
            [(0, 2, "A"), (2, 3.5, "B"), (3.5, 5, "C")],
            "Voz desconhecida",
            id="nobody speaks for most of it",
        ),
        pytest.param((0, 5), [(5, 9, "A")], "Voz desconhecida", id="somebody after"),
        pytest.param((0, 5), [], "Voz desconhecida", id="no voice at all"),
        # an instant, when the engine gives the same time to both edges
        pytest.param((5, 5), [(0, 9, "A")], "Voz 1", id="instant in a turn"),
        pytest.param(
            (5, 5),
            [(0, 5, "A"), (5, 9, "B")],
            "Voz desconhecida",
            id="instant between two turns",
        ),
        pytest.param(
            (5, 5), [(6, 9, "A")], "Voz desconhecida", id="instant in silence"
        ),
    ],
)
def test_a_voice_is_only_given_to_a_speech_that_is_clearly_its_own(
    make_core, record, speech, turns, voice
):
    core = make_core(ScriptedTranscriber(*speech), ScriptedDiarizer(*turns))

    assert body_of(core, record())[0] == f"**{voice}**"


def test_each_recording_of_a_session_has_its_own_voices(make_core, record):
    """The same number in two recordings does not mean the same person."""
    first = record((31, 32, 1000), (33, 34, 2000), name="Sessão 13 p1.wav")
    second = record((31, 32, 3000), (33, 34, 1000), name="Sessão 13 p2.wav")
    core = make_core()

    jobs = [core.prepare(part, start="00:30", end="01:00") for part in (first, second)]
    for job in jobs:
        core.run(job)
    texts = [core.publish(job).read_text(encoding="utf-8") for job in jobs]

    for text in texts:
        assert "**Voz 1**\n\n**00:00:31** fala número 1" in text
        assert "**Voz 2**\n\n**00:00:33** fala número 2" in text
        assert "Voz 3" not in text


def test_the_number_of_participants_reaches_the_engine_as_a_hint(make_core, record):
    recording = record((31, 32, 1000), (33, 34, 2000))
    diarizer = ToneDiarizer()

    body = body_of(make_core(diarizer=diarizer), recording, participants=6)

    assert diarizer.participants == [6]
    assert body[::2] == ["**Voz 1**", "**Voz 2**"]  # two spoke, whoever was there


def test_another_number_of_participants_redoes_only_the_voices(make_core, record):
    recording = record((31, 32, 1000))
    transcriber, diarizer = ToneTranscriber(), ToneDiarizer()
    core = make_core(transcriber, diarizer)

    for participants in (None, 5, 5, 6):
        body_of(core, recording, participants=participants)

    assert diarizer.participants == [None, 5, 6]
    assert transcriber.calls == 1


@pytest.mark.parametrize("participants", [0, -1])
def test_a_session_without_participants_is_refused(make_core, record, participants):
    with pytest.raises(TibiusError, match="participantes"):
        make_core().prepare(
            record(), start="00:30", end="01:00", participants=participants
        )

    # and by whoever already has a recording that was checked
    job = make_core().prepare(record())
    with pytest.raises(TibiusError, match="participantes"):
        make_core().job_for(job.recording, job.excerpt, participants)


def test_voices_and_text_are_recognized_at_the_same_time(make_core, record):
    """Each engine only answers after the other has started."""
    meeting = threading.Barrier(2, timeout=30)

    class MeetingTranscriber(ToneTranscriber):
        def transcribe(self, audio):
            meeting.wait()
            return super().transcribe(audio)

    class MeetingDiarizer(ToneDiarizer):
        def diarize(self, audio, participants):
            meeting.wait()
            return super().diarize(audio, participants)

    core = make_core(MeetingTranscriber(), MeetingDiarizer())

    assert body_of(core, record((31, 32, 1000))) == [
        "**Voz 1**",
        "**00:00:31** fala número 1",
    ]


def test_each_stage_is_told_when_it_is_what_is_left_to_do(make_core, record):
    core = make_core()
    recording = record((2, 3, 1000))
    stages = []

    core.run(core.prepare(recording), on_stage=stages.append)
    assert stages == [
        "extraction",
        "transcription",
        "diarization",
        "junction",
        "correction",
        "assembly",
    ]

    stages.clear()
    core.run(core.prepare(recording, participants=5), on_stage=stages.append)
    assert stages == ["diarization", "junction", "correction", "assembly"]

    stages.clear()
    core.run(core.prepare(recording, participants=5), on_stage=stages.append)
    assert stages == []


def test_another_engine_for_one_leaves_the_checkpoint_of_the_other(make_core, record):
    recording = record((31, 32, 1000))
    transcriber, diarizer = ToneTranscriber("modelo-a"), ToneDiarizer("vozes-a")
    body_of(make_core(transcriber, diarizer), recording)

    other_diarizer = ToneDiarizer("vozes-b")
    body_of(make_core(transcriber, other_diarizer), recording)
    other_transcriber = ToneTranscriber("modelo-b", says="outra versão")
    body = body_of(make_core(other_transcriber, other_diarizer), recording)

    assert transcriber.calls == other_transcriber.calls == 1
    assert len(diarizer.participants) == len(other_diarizer.participants) == 1
    assert body == ["**Voz 1**", "**00:00:31** outra versão 1"]


def test_a_failure_in_the_voices_does_not_lose_the_transcription(make_core, record):
    recording = record((31, 32, 1000))
    transcriber = ToneTranscriber()
    broken = ToneDiarizer(failure=TibiusError("falta o token"))

    with pytest.raises(TibiusError, match="falta o token"):
        body_of(make_core(transcriber, broken), recording)
    body = body_of(make_core(transcriber), recording)

    assert transcriber.calls == 1
    assert body == ["**Voz 1**", "**00:00:31** fala número 1"]


def test_an_interruption_does_not_lose_voices_already_told_apart(make_core, record):
    recording = record((31, 32, 1000))
    diarizer = ToneDiarizer()
    core = make_core(diarizer=diarizer)
    job = core.prepare(recording, start="00:30", end="01:00")

    class InterruptedTranscriber(ToneTranscriber):
        def transcribe(self, audio):
            limit = time.monotonic() + 30
            while not (job.folder / "diarization.json").exists():
                assert time.monotonic() < limit, "as vozes não foram gravadas"
                time.sleep(0.01)
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        make_core(InterruptedTranscriber(), diarizer).run(job)
    core.run(job)

    assert len(diarizer.participants) == 1


def test_an_interruption_does_not_wait_for_the_voices_nor_let_them_be_written(
    make_core, record
):
    """Whoever interrupts may start again at once, on the same files."""
    interrupted, done = threading.Event(), threading.Event()

    class SlowDiarizer(ToneDiarizer):
        def diarize(self, audio, participants):
            assert interrupted.wait(30)
            try:
                return super().diarize(audio, participants)
            finally:
                done.set()

    core = make_core(ToneTranscriber(failure=KeyboardInterrupt()), SlowDiarizer())
    job = core.prepare(record((31, 32, 1000)), start="00:30", end="01:00")

    others = set(threading.enumerate())
    with pytest.raises(KeyboardInterrupt):
        core.run(job)
    before = sorted(job.folder.iterdir())
    interrupted.set()
    assert done.wait(30)
    for thread in set(threading.enumerate()) - others:
        thread.join(30)

    assert sorted(job.folder.iterdir()) == before


@pytest.mark.parametrize(
    ("model", "participants"), [("vozes-b", 5), ("vozes-a", 6), ("vozes-a", None)]
)
def test_voices_told_apart_in_another_way_are_not_published(
    make_core, record, model, participants
):
    """What was asked for has to be processed before it can go to the vault."""
    recording, excerpt = record((31, 32, 1000)), {"start": "00:30", "end": "01:00"}
    core = make_core(diarizer=ToneDiarizer("vozes-a"))
    core.run(core.prepare(recording, **excerpt, participants=5))

    other = make_core(diarizer=ToneDiarizer(model))
    with pytest.raises(TibiusError, match="ainda não foi transcrito"):
        other.publish(other.prepare(recording, **excerpt, participants=participants))


def test_voices_told_apart_again_reach_the_note(make_core, record):
    """The same engine may answer differently, as after an update."""
    recording = record((31, 32, 1000), (33, 34, 2000))
    core = make_core()
    job = core.prepare(recording, start="00:30", end="01:00")
    core.run(job)
    (job.folder / "diarization.json").unlink()

    body = body_of(make_core(diarizer=ToneDiarizer(unknown=(2000,))), recording)

    assert body[::2] == ["**Voz 1**", "**Voz desconhecida**"]


@pytest.mark.parametrize(
    ("part", "value"),
    [
        ("version", 99),
        ("least_share", 0.7),
        ("least_presence", 0.7),
        ("least_presence_within", 0.7),
        ("edge", 0.1),
    ],
)
def test_another_rule_redoes_the_junction_but_not_the_engines(
    make_core, record, monkeypatch, part, value
):
    recording, excerpt = record((31, 32, 1000)), {"start": "00:30", "end": "01:00"}
    transcriber, diarizer = ToneTranscriber(), ToneDiarizer()
    core = make_core(transcriber, diarizer)
    job = core.prepare(recording, **excerpt)
    core.run(job)
    before = {path.stem: path.read_bytes() for path in job.folder.glob("*.json")}

    monkeypatch.setitem(voices.RULE, part, value)
    with pytest.raises(TibiusError, match="ainda não foi transcrito"):
        core.publish(job)
    core.run(job)

    after = {path.stem: path.read_bytes() for path in job.folder.glob("*.json")}
    changed = {stage for stage in after if after[stage] != before[stage]}
    assert changed == {"junction", "correction", "assembly"}
    assert transcriber.calls == len(diarizer.participants) == 1


def test_another_rule_reaches_the_note(make_core, record, monkeypatch):
    recording = record()
    engines = ScriptedTranscriber(0, 5), ScriptedDiarizer((0, 3, "A"), (3, 5, "B"))
    assert body_of(make_core(*engines), recording)[0] == "**Voz 1**"

    monkeypatch.setitem(voices.RULE, "least_share", 0.7)

    assert body_of(make_core(*engines), recording)[0] == "**Voz desconhecida**"


def test_other_settings_of_the_engine_redo_only_the_voices(make_core, record):
    recording = record((31, 32, 1000))
    transcriber = ToneTranscriber()
    before, after = ToneDiarizer(max_voices=7), ToneDiarizer(max_voices=8)

    for diarizer in (before, before, after):
        body_of(make_core(transcriber, diarizer), recording)

    assert len(before.participants) == len(after.participants) == 1
    assert transcriber.calls == 1


def test_another_ceiling_of_voices_redoes_what_pyannote_did(
    make_core, record, monkeypatch
):
    recording, calls = record((31, 32, 1000)), []

    class RecordedPyannote(PyannoteDiarizer):
        def check(self):
            pass

        def diarize(self, audio, participants):
            calls.append(participants)
            return [Turn(1, 2, "SPEAKER_00")]

    core = make_core(diarizer=RecordedPyannote())
    body_of(core, recording, participants=5)
    body_of(core, recording, participants=5)
    assert calls == [5]

    monkeypatch.setattr(pyannote_engine, "_SPARE_VOICES", 3)
    body_of(core, recording, participants=5)

    assert calls == [5, 5]


@pytest.mark.parametrize("failure", [TibiusError, RuntimeError, OSError])
def test_what_stops_the_voices_is_told_before_any_work(make_core, record, failure):
    """A long session takes hours to transcribe."""
    transcriber = ToneTranscriber()
    diarizer = ToneDiarizer(unavailable=failure("falta o token"))
    core = make_core(transcriber, diarizer)
    job = core.prepare(record((31, 32, 1000)), start="00:30", end="01:00")

    with pytest.raises(TibiusError, match="falta o token"):
        core.run(job)

    assert transcriber.calls == 0
    assert diarizer.participants == []
    assert not job.audio.exists()


def test_voices_already_told_apart_need_nothing_from_the_engine(make_core, record):
    recording = record((31, 32, 1000))
    body_of(make_core(), recording)

    diarizer = ToneDiarizer(unavailable=TibiusError("falta o token"))
    other = make_core(ToneTranscriber("modelo-b", says="outra versão"), diarizer)

    assert body_of(other, recording) == ["**Voz 1**", "**00:00:31** outra versão 1"]


@pytest.mark.parametrize("failure", [RuntimeError, OSError, KeyError])
def test_an_unexpected_failure_in_the_voices_is_explained(make_core, record, failure):
    recording = record((31, 32, 1000))
    transcriber = ToneTranscriber()

    with pytest.raises(TibiusError) as caught:
        body_of(
            make_core(transcriber, ToneDiarizer(failure=failure("tensor size"))),
            recording,
        )
    body_of(make_core(transcriber), recording)

    message = str(caught.value)
    assert "A separação das vozes falhou" in message
    assert "etapas já concluídas ficam guardadas" in message
    assert "tensor size" in message
    assert transcriber.calls == 1


@pytest.mark.parametrize("failure", [TibiusError, RuntimeError])
def test_when_both_engines_fail_both_reasons_are_told(make_core, record, failure):
    others = set(threading.enumerate())

    class LateTranscriber(ToneTranscriber):
        def transcribe(self, audio):
            for thread in set(threading.enumerate()) - others:
                thread.join(30)  # until the voices have failed
            return super().transcribe(audio)

    core = make_core(
        LateTranscriber(failure=failure("modelo do texto")),
        ToneDiarizer(failure=RuntimeError("modelo das vozes")),
    )

    with pytest.raises(TibiusError) as caught:
        body_of(core, record((31, 32, 1000)))

    assert "modelo do texto" in str(caught.value)
    assert "modelo das vozes" in str(caught.value)
