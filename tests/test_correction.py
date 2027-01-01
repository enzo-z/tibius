"""Correction by the lexicon, seen through the core interface. The lexicon is real."""

import json
import os
import unicodedata

import pytest
from support import ScriptedTranscriber

from tibius.errors import TibiusError
from tibius.lexicon import Lexicon

EXCERPT = {"start": "00:00:30", "end": "00:00:45"}


def finished_job(core, recording):
    job = core.prepare(recording, **EXCERPT)
    core.run(job)
    return job


def spoken_lines(note_text):
    """What the note says at each moment, without the timestamps and the voices."""
    return [
        line.partition("** ")[2]
        for line in note_text.splitlines()
        if line.startswith("**") and not line.startswith("**Voz ")
    ]


@pytest.fixture
def lexicon_file(tmp_path):
    def write(*terms):
        path = tmp_path / "lexicon.json"
        content = {"format_version": 1, "terms": list(terms)}
        path.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
        return path

    return write


ZORBA = {
    "forms": {"any": "Zorba"},
    "category": "character",
    "sources": ["enzo"],
    "variants": {"Sorba": {"lang": "any", "sources": ["enzo"]}},
}


def terms(*entries):
    return json.dumps({"format_version": 1, "terms": entries}, ensure_ascii=False)


CORRECTED = [
    ("Belkin abriu a porta", "Belkian abriu a porta"),
    ("o belkin saiu", "o Belkian saiu"),
    ("(BELKIN!) e “Belkin”, 'Belkin'...", "(Belkian!) e “Belkian”, 'Belkian'..."),
    ("Belkin, Belkin e Belkin", "Belkian, Belkian e Belkian"),
    ("Belkin— não, Belkin- espera", "Belkian— não, Belkian- espera"),
    ("Belkin's sword", "Belkian's sword"),
    ("Belkin’s sword", "Belkian’s sword"),
    ("o Zentorin chegou", "o Zentarin chegou"),
    ("Odo Zentorin e Otto Zentorin", "Odo Zentarin e Odo Zentarin"),
    ("Sif Duthar", "Siff Duthar"),
    # several words, however they are spaced, and the longest name first
    ("Kairo  Darktaid", "Kairo Darktide"),
    ("Magnus Obendorf e Cree Deep Roots", "Magnus Obendorff e Cree Deeproots"),
    ("Kairo Darktaid e Khairo", "Kairo Darktide e Kairo"),
    # accents and apostrophes, straight or typographic
    ("Baradhur e Conrad Papalegas", "Baradhür e Conrad Papaléguas"),
    ("Divers Grave e Ludinus Daleth", "Diver's Grave e Ludinus Da'leth"),
    ("Concórdia Cloviánica", "Concórdia Cloviânica"),
    (unicodedata.normalize("NFD", "a Mídriade"), "a Míriade"),
    # the language spoken is kept, even where the old value was a translation
    ("a Alma Cobalto", "a Alma de Cobalto"),
    ("Marrow Valley e Merrow's Valley", "Merrow's Valley e Merrow's Valley"),
    # names that Enzo decided to have one writing
    ("a Baliza de Luxon", "a Beacon de Luxon"),
    ("a Clovian Concordance", "a Clovis Concord"),
    ("a Costa Menagerie", "a Costa Selvagem"),
    ("Iothia Moorland e Iothia Moorlands", "Iothia Moorlands e Iothia Moorlands"),
    ("a Antiga Toca Lamaçenta", "a Antiga Toca Lamacenta"),
    ("Starosta Fedar e Wyatt Fedar", "Starosta Wyatt Fedar e Wyatt Fedar"),
    # also ordinary speech, but Enzo prefers the replacement
    ("O Killian e o Samoura no Cairo", "O Cillian e o Zamora no Kairo"),
    ("Clive Binds, Clive Bins e Kuta", "Clive Binz, Clive Binz e Kutha"),
    ("o Da Leth, o Corde e Zorras", "o Da'leth, o Kord e Xhorhas"),
    ("a Impera Escura na Cobalt Reserva", "a Imperaescura na Cobalt Reserve"),
    ("usei doge e healing world", "usei dodge e healing word"),
    ("hunters mark e heroes feast", "hunter's mark e heroes' feast"),
    ("Eldritch Blaster e Dimensional Door", "Eldritch Blast e Dimension Door"),
    ("Tides Breath e Sopro da Mare", "Tide's Breath e Sopro da Maré"),
    ("a Faeria", "a Faéria"),
    # an ordinary word does not gain a capital letter
    ("ele está caido", "ele está caído"),
    ("dois gentidais", "dois hit dice"),
    ("Misti Step", "Misty Step"),
    ("uma divergencia de opinião", "uma divergência de opinião"),
    ("uma miriade de estrelas", "uma míriade de estrelas"),
    ("o sopro da mare", "o sopro da maré"),
    ("uma biblioteca onirica", "uma biblioteca onírica"),
    ("um atlass de mapas", "um atlas de mapas"),
    ("post divergence", "post-divergence"),
    ("the divers grave", "the diver's grave"),
    # but a name of the campaign does, and keeps the ones it was given
    ("a Miriade e a Divergencia", "a Míriade e a Divergência"),
    ("o kairo darktaid", "o Kairo Darktide"),
]


@pytest.mark.parametrize(("heard", "written"), CORRECTED)
def test_a_variant_becomes_the_canonical_form(make_core, recording, heard, written):
    core = make_core(ScriptedTranscriber(heard))

    note = core.publish(finished_job(core, recording))

    assert spoken_lines(note.read_text(encoding="utf-8")) == [written]


@pytest.mark.parametrize(
    "heard",
    [
        # the same letters inside another word
        "Belkinense, Rebelkin, Belkins e Belkin_2",
        "o anti-Belkin e a Belkin-Atlas",
        "D'Belkin e Belkin'al",
        "Corderio, acorde e Moradimento",
        # the name in the language spoken
        "a Cobalt Soul e a Alma de Cobalto",
        "o Raven Queen e a Rainha dos Corvos",
        "Porto Damali ou Port Damali",
        "um guerreiro, um mago e a natureza",
        "o Fighter atordoado ficou Stunned",
        "Eu polimorfe o guarda",
        # other right names of a term, which must not grow words nobody said
        "Ludinus, Tibius, Tyffial, Shadycreek e Soltryce",
        "o Plano Astral, a Matron of Ravens e as Claret Orders",
        "a Cobalt Reserve",
        # a right name that contains a variant
        "Baradhür e " + unicodedata.normalize("NFD", "Baradhür"),
        "o rei no Hall do Rei",
        "o quadro ficou torto",
        # a name cut by punctuation is not that name
        "Kairo, Darktaid",
    ],
)
def test_what_was_said_right_stays_as_it_was(make_core, recording, heard):
    core = make_core(ScriptedTranscriber(heard))
    job = finished_job(core, recording)

    note = core.publish(job).read_text(encoding="utf-8")

    assert spoken_lines(note) == [heard]
    assert core.correction_report(job).replacements == []
    assert core.correction_report(job).doubts == []


def test_each_replacement_tells_what_changed_where_and_why(make_core, recording):
    core = make_core(
        ScriptedTranscriber("Silêncio.", "Então Belkin viu Iun e o Zentorin.")
    )
    job = finished_job(core, recording)

    report = core.correction_report(job)

    assert [
        (r.time, r.segment, r.start, r.end, r.original, r.result, r.sources)
        for r in report.replacements
    ] == [
        (
            31,
            1,
            6,
            12,
            "Belkin",
            "Belkian",
            ["enzo", "transcriber/dicionarios_campanha"],
        ),
        (31, 1, 17, 20, "Iun", "Ioun", ["transcriber/dicionarios_campanha"]),
        (31, 1, 25, 33, "Zentorin", "Zentarin", ["enzo"]),
    ]
    assert report.doubts == []


def test_an_ambiguous_variant_is_a_doubt_and_not_a_replacement(make_core, recording):
    heard = "Se eu caio, Caio, vou com Belkin"
    core = make_core(ScriptedTranscriber(heard))
    job = finished_job(core, recording)

    note = core.publish(job).read_text(encoding="utf-8")
    report = core.correction_report(job)

    assert spoken_lines(note) == ["Se eu caio, Caio, vou com Belkian"]
    assert [
        (d.time, d.segment, d.start, d.end, d.original, d.options, d.sources)
        for d in report.doubts
    ] == [
        (30, 0, 6, 10, "caio", ["Kairo"], ["enzo", "transcriber/dicionarios_campanha"]),
        (
            30,
            0,
            12,
            16,
            "Caio",
            ["Kairo"],
            ["enzo", "transcriber/dicionarios_campanha"],
        ),
    ]
    assert [r.original for r in report.replacements] == ["Belkin"]


@pytest.mark.parametrize(
    ("heard", "original", "options"),
    [
        ("O carro blindado passou", "blindado", ["blinded"]),
        ("Ele é propenso a errar", "propenso", ["prone"]),
        ("She was starstruck", "starstruck", ["Star Razor"]),
        ("Uma miríade de estrelas", "miríade", ["míriade"]),
        ("A Miríade chegou", "Miríade", ["Míriade"]),
        ("A Tifani", "Tifani", ["Tyffial Wase", "Tibius Mish", "Tiefling"]),
    ],
)
def test_what_is_also_ordinary_speech_is_a_doubt(
    make_core, recording, heard, original, options
):
    core = make_core(ScriptedTranscriber(heard))
    job = finished_job(core, recording)

    note = core.publish(job).read_text(encoding="utf-8")
    report = core.correction_report(job)

    assert spoken_lines(note) == [heard]
    assert report.replacements == []
    assert [(d.original, d.options) for d in report.doubts] == [(original, options)]


def test_an_apostrophe_at_the_end_of_a_word_is_part_of_the_name(
    make_core, recording, lexicon_file
):
    source = {"lang": "any", "sources": ["enzo"]}
    hall = {
        "forms": {"any": "Zorbas' Hall"},
        "category": "place",
        "sources": ["enzo"],
        "variants": {"Zorbas Hall": source},
    }
    core = make_core(
        ScriptedTranscriber("Zorbas Hall e Zorbas' Hall"),
        lexicon=Lexicon.load(lexicon_file(hall)),
    )

    note = core.publish(finished_job(core, recording))

    assert spoken_lines(note.read_text(encoding="utf-8")) == [
        "Zorbas' Hall e Zorbas' Hall"
    ]


def test_a_spelling_decided_by_enzo_says_so(make_core, recording):
    core = make_core(
        ScriptedTranscriber("Sif Duthar, Odo Zentaryn, Otto Zentorin, Laxus Zentaryn")
    )

    report = core.correction_report(finished_job(core, recording))

    both = ["enzo", "transcriber/dicionarios_campanha"]
    assert [(r.result, r.sources) for r in report.replacements] == [
        ("Siff Duthar", both),
        ("Odo Zentarin", both),
        ("Odo Zentarin", both),
        ("Laxus Zentarin", both),
    ]


def test_a_variant_of_two_terms_is_a_doubt_between_them(
    make_core, recording, lexicon_file
):
    other = ZORBA | {"forms": {"any": "Sorbo"}}
    core = make_core(
        ScriptedTranscriber("Sorba"),
        lexicon=Lexicon.load(lexicon_file(ZORBA, other)),
    )
    job = finished_job(core, recording)

    assert core.correction_report(job).replacements == []
    [doubt] = core.correction_report(job).doubts
    assert doubt.options == ["Zorba", "Sorbo"]


def test_a_right_name_that_contains_a_variant_is_not_split(
    make_core, recording, lexicon_file
):
    place = {"forms": {"any": "Porto Sorba"}, "category": "place", "sources": ["enzo"]}
    core = make_core(
        ScriptedTranscriber("Sorba foi a Porto Sorba"),
        lexicon=Lexicon.load(lexicon_file(ZORBA, place)),
    )

    note = core.publish(finished_job(core, recording))

    assert spoken_lines(note.read_text(encoding="utf-8")) == ["Zorba foi a Porto Sorba"]


@pytest.mark.parametrize(
    ("heard", "written"),
    [
        ("o Velho Zorba chegou", "o Velho Zorba Torto chegou"),
        ("O VELHO ZORBA", "O Velho Zorba Torto"),
        # the longer name is right, and the variant in it is not replaced
        ("o Velho Sorba chegou", "o Velho Sorba chegou"),
        ("o Velho chegou com Sorba", "o Velho chegou com Zorba"),
        ("o Velho Zorba Torto", "o Velho Zorba Torto"),
        # only an article is set aside: any other right name is not split
        ("Porto Velho Zorba", "Porto Velho Zorba"),
    ],
)
def test_a_right_name_with_an_article_does_not_hide_the_name_after_the_article(
    make_core, recording, lexicon_file, heard, written
):
    """Looking from the left, "o Velho" would be found first and taken whole."""
    old = {
        "forms": {"any": "Velho"},
        "category": "character",
        "sources": ["enzo"],
        "accepted": ["o Velho", "Velho Sorba", "Porto Velho"],
    }
    whole = {
        "forms": {"any": "Velho Zorba Torto"},
        "category": "character",
        "sources": ["enzo"],
        "variants": {"Velho Zorba": {"lang": "any", "sources": ["enzo"]}},
    }
    core = make_core(
        ScriptedTranscriber(heard),
        lexicon=Lexicon.load(lexicon_file(ZORBA, old, whole)),
    )

    report = core.correction_report(finished_job(core, recording))

    assert report.texts == [written]


def test_the_report_and_the_raw_text_are_on_disk(make_core, recording):
    core = make_core(ScriptedTranscriber("Belkin e Caio"))
    job = finished_job(core, recording)

    raw = json.loads((job.folder / "transcription.json").read_text(encoding="utf-8"))
    corrected = json.loads((job.folder / "correction.json").read_text(encoding="utf-8"))

    assert [s["text"] for s in raw["output"]["segments"]] == ["Belkin e Caio"]
    assert corrected["output"] == {
        "texts": ["Belkian e Caio"],
        "replacements": [
            {
                "segment": 0,
                "time": 30.0,
                "start": 0,
                "end": 6,
                "original": "Belkin",
                "result": "Belkian",
                "sources": ["enzo", "transcriber/dicionarios_campanha"],
            }
        ],
        "doubts": [
            {
                "segment": 0,
                "time": 30.0,
                "start": 9,
                "end": 13,
                "original": "Caio",
                "options": ["Kairo"],
                "sources": ["enzo", "transcriber/dicionarios_campanha"],
            }
        ],
    }


def test_another_lexicon_redoes_the_correction_and_not_the_transcription(
    make_core, recording, lexicon_file
):
    transcriber = ScriptedTranscriber("Sorba e Belkin")
    before = make_core(transcriber)
    job = finished_job(before, recording)
    note = before.publish(job)
    raw = (job.folder / "transcription.json").read_bytes()

    after = make_core(transcriber, lexicon=Lexicon.load(lexicon_file(ZORBA)))
    # what was already finished can still be published as it was
    assert after.publish(job) == note
    assert spoken_lines(note.read_text(encoding="utf-8")) == ["Sorba e Belkian"]
    stages = []
    after.run(job, on_stage=stages.append)
    assert stages == ["correction", "assembly"]
    after.publish(job)

    assert spoken_lines(note.read_text(encoding="utf-8")) == ["Zorba e Belkin"]
    assert [r.original for r in after.correction_report(job).replacements] == ["Sorba"]
    assert transcriber.calls == 1
    assert (job.folder / "transcription.json").read_bytes() == raw


def test_another_rule_redoes_the_correction(make_core, recording, monkeypatch):
    job = finished_job(make_core(), recording)
    monkeypatch.setattr("tibius.core.RULE_VERSION", 99)
    stages = []

    make_core().run(job, on_stage=stages.append)

    assert stages == ["correction", "assembly"]


@pytest.mark.parametrize("unwritten", ["junction.json", "correction.json"])
def test_a_note_corrected_from_an_older_transcription_is_not_published(
    make_core, recording, monkeypatch, unwritten
):
    """The transcription was done again, and the program died before using it."""
    job = finished_job(make_core(ScriptedTranscriber("antes")), recording)
    (job.folder / "transcription.json").unlink()
    core = make_core(ScriptedTranscriber("depois"))
    real_replace = os.replace

    def die_before_using_it(source, target):
        if target.name == unwritten:
            raise KeyboardInterrupt
        real_replace(source, target)

    monkeypatch.setattr(os, "replace", die_before_using_it)
    with pytest.raises(KeyboardInterrupt):
        core.run(job)
    monkeypatch.undo()

    with pytest.raises(TibiusError, match="desatualizada"):
        core.publish(job)

    core.run(job)
    note = core.publish(job).read_text(encoding="utf-8")
    assert spoken_lines(note) == ["depois"]


def test_a_lexicon_without_terms_changes_nothing(make_core, recording, lexicon_file):
    lexicon = Lexicon.load(lexicon_file())
    core = make_core(ScriptedTranscriber("o Belkin saiu"), lexicon=lexicon)

    note = core.publish(finished_job(core, recording))

    assert spoken_lines(note.read_text(encoding="utf-8")) == ["o Belkin saiu"]


def test_there_is_no_report_before_the_transcription(make_core, recording):
    core = make_core()

    with pytest.raises(TibiusError, match="ainda não foi transcrito"):
        core.correction_report(core.prepare(recording, **EXCERPT))


@pytest.mark.parametrize(
    ("content", "detail"),
    [
        ('{"format_version": 1, "terms": [', "line 1"),
        ('{"format_version": 2, "terms": []}', "versão"),
        ('{"format_version": 1, "terms": [{"forms": {"any": "Zorba"}}]}', "Zorba"),
        (
            json.dumps(
                {
                    "format_version": 1,
                    "terms": [
                        ZORBA | {"variants": {"Sorba": {"lang": "en", "sources": []}}}
                    ],
                }
            ),
            "Sorba",
        ),
        (terms(ZORBA | {"accepted": ["Sorba"]}), "Sorba"),  # right and wrong
        (terms(ZORBA, ZORBA | {"forms": {"any": "sorba"}}), "Sorba"),
        (terms(ZORBA | {"accepted": "Zorbinha"}), "Zorba"),  # a text, not a list
        (terms(ZORBA | {"forms": {"any": None}}), "forms"),
        (terms(ZORBA | {"forms": {"any": " "}}), "forms"),
        (terms(ZORBA | {"forms": {}}), "forms"),
        (terms(ZORBA | {"aceitas": []}), "aceitas"),
        (
            terms(
                ZORBA
                | {"variants": {"Sorba": {"lang": "any", "sources": [], "ambiguos": 1}}}
            ),
            "ambiguos",
        ),
    ],
)
def test_a_damaged_lexicon_is_refused_with_its_path(tmp_path, content, detail):
    path = tmp_path / "lexicon.json"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(TibiusError, match="lexicon.json") as refusal:
        Lexicon.load(path)

    assert detail in str(refusal.value)
