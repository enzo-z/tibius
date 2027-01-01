"""The notes of the vault as terms, seen through the core interface."""

import json
import os
import re
import unicodedata
from pathlib import Path

import pytest
from support import ScriptedTranscriber

from tibius.errors import TibiusError
from tibius.lexicon import Lexicon

EXCERPT = {"start": "00:00:30", "end": "00:00:45"}


def finished_job(core, recording):
    job = core.prepare(recording, **EXCERPT)
    core.run(job)
    return job


def corrected(core, recording):
    """What the lines of the transcription became."""
    return core.correction_report(finished_job(core, recording)).texts


def add_note(vault, path):
    note = vault / path
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("Nota sintética.\n", encoding="utf-8")
    return note


def term_named(lexicon, name):
    """The only term with this name, in this very writing, among its right ones."""
    [term] = [
        term for term in lexicon.terms if name in (*term.forms.values(), *term.accepted)
    ]
    return term


@pytest.fixture
def lexicon_of(tmp_path):
    def build(*terms):
        path = tmp_path / "lexicon.json"
        content = {"format_version": 1, "terms": list(terms)}
        path.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
        return Lexicon.load(path)

    return build


def test_a_new_note_is_a_term_in_the_next_transcription(make_core, recording, vault):
    """Without the note, "Belkyan Torto" has a variant of Belkian in it."""
    transcriber = ScriptedTranscriber("o Belkyan Torto chegou")
    core = make_core(transcriber)
    assert corrected(core, recording) == ["o Belkian Torto chegou"]

    add_note(vault, "Characters/NPCs/Belkyan Torto.md")
    add_note(vault, "Lore/Torre Torta.md")

    # the same core, as the queue keeps it, and the same recording
    assert corrected(core, recording) == ["o Belkyan Torto chegou"]
    assert transcriber.calls == 1
    lexicon = core.read_lexicon()
    term = term_named(lexicon, "Belkyan Torto")
    assert term.note == "Characters/NPCs/Belkyan Torto.md"
    assert term.category == "character"
    assert term_named(lexicon, "Torre Torta").category == "lore"


def test_a_note_created_during_the_transcription_waits_for_the_next(
    make_core, recording, vault
):
    class CreatesANote(ScriptedTranscriber):
        def transcribe(self, audio):
            add_note(vault, "Characters/Belkyan Torto.md")
            return super().transcribe(audio)

    core = make_core(CreatesANote("o Belkyan Torto chegou"))

    assert corrected(core, recording) == ["o Belkian Torto chegou"]
    assert corrected(core, recording) == ["o Belkyan Torto chegou"]


@pytest.mark.parametrize(
    ("title", "forms"),
    [
        (
            "Raven's Den (Covil dos Corvos)",
            {"en": "Raven's Den", "pt": "Covil dos Corvos"},
        ),
        (
            "A Torre Partida (Broken Tower)",
            {"pt": "A Torre Partida", "en": "Broken Tower"},
        ),
        # nothing tells the language: both are right, and the one outside is the form
        ("Zorbia (Zorbalia)", {"any": "Zorbia"}),
        ("Zorbelino, o Breve", {"any": "Zorbelino"}),
        # what comes first in parentheses is where it is, and not another name
        ("(Zadash) Arquivo da Alma de Cobalto", {"any": "Arquivo da Alma de Cobalto"}),
    ],
)
def test_a_composed_title_is_split_into_names(make_core, vault, title, forms):
    add_note(vault, f"Lore/{title}.md")

    lexicon = make_core().read_lexicon()

    [term] = [term for term in lexicon.terms if term.note == f"Lore/{title}.md"]
    assert term.forms == forms


def test_every_name_in_a_composed_title_is_recognized(
    make_core, recording, vault, lexicon_of
):
    wrong = {"lang": "any", "sources": ["antigo"]}
    base = lexicon_of(
        {
            "forms": {"any": "Zorba"},
            "category": "character",
            "sources": ["antigo"],
            "variants": {"Sorba": wrong, "Zorva": wrong},
        }
    )
    add_note(vault, "Lore/Sorba's Hall (Salão do Zorva).md")
    add_note(vault, "Lore/Torre Sorba (Zorva Keep).md")
    add_note(vault, "Characters/Lia Sorba, a Breve.md")
    add_note(vault, "Lore/A Mão Sorba (The Sorba Hand).md")
    heard = (
        "Sorba's Hall, Salão do Zorva, Torre Sorba, Zorva Keep, Lia Sorba, "
        # the article is heard in another way
        "da Mão Sorba e a Sorba Hand"
    )
    core = make_core(ScriptedTranscriber(heard, "a Sorba"), lexicon=base)

    assert corrected(core, recording) == [heard, "a Zorba"]


@pytest.mark.parametrize(
    ("title", "form"),
    [
        ("Kord, o Stormlord", "Kord"),
        ("Bahamut, O Dragão de Platina", "Bahamut"),
        ("Matron of Ravens", "Raven Queen"),
        ("O Viajante", "o Viajante"),
        ("O Tri-Pináculo (Tri-Spires)", "Tri-Pináculo"),
        ("Darktow (Revelia)", "Darktow"),
        ("ShadycreekRun", "Shadycreek Run"),
        ("Siif Duthar", "Siff Duthar"),
        ("Zentorin", "Zentarin"),
        ("A Costa Selvagem", "Costa Selvagem"),
        ("A Costa Menagerie", "Costa Selvagem"),
        (unicodedata.normalize("NFD", "Baradhür"), "Baradhür"),
    ],
)
def test_a_known_term_gets_its_note(make_core, vault, title, form):
    path = f"Lore/Lugares/{title}.md"
    add_note(vault, path)
    core = make_core()
    known = len(Lexicon.load().terms)

    lexicon = core.read_lexicon()

    assert term_named(lexicon, form).note == path
    # no other was created, and the note is of no other
    assert len(lexicon.terms) == known
    assert [term.note for term in lexicon.terms].count(path) == 1


def test_a_title_does_not_make_the_other_names_wrong(make_core, recording, vault):
    for title in (
        "Matron of Ravens",
        "Kord, o Stormlord",
        "O Tri-Pináculo (Tri-Spires)",
        "Darktow (Revelia)",
    ):
        add_note(vault, f"Lore/{title}.md")
    heard = (
        "Raven Queen, Rainha dos Corvos, Matron of Ravens, Kord, Tri-Pináculo, "
        "Tri-Spire, Tri-Spires, Darktow, Revelia e Revelry"
    )
    core = make_core(ScriptedTranscriber(heard))

    assert corrected(core, recording) == [heard]


def test_a_name_of_another_term_in_parentheses_does_not_join_them(make_core, vault):
    add_note(vault, "Lore/Darktow (Revelia).md")
    add_note(vault, "Characters/Mira Sunspear (Zadash).md")
    add_note(vault, "Lore/Torre da Noite (Zadash).md")

    lexicon = make_core().read_lexicon()

    assert term_named(lexicon, "Revelia").forms == {"pt": "Revelia", "en": "Revelry"}
    assert term_named(lexicon, "Revelia").note is None
    assert term_named(lexicon, "Zadash").note is None
    assert term_named(lexicon, "Mira Sunspear").forms == {"any": "Mira Sunspear"}
    assert term_named(lexicon, "Torre da Noite").forms == {"any": "Torre da Noite"}
    assert lexicon.divergences == ()


def test_two_notes_about_the_same_name_make_one_term(make_core, vault):
    add_note(vault, "Lore/Lugares/Zorbelândia.md")
    add_note(vault, "Lore/Cidades/" + unicodedata.normalize("NFD", "Zorbelândia.md"))

    term = term_named(make_core().read_lexicon(), "Zorbelândia")

    assert term.note == "Lore/Cidades/" + unicodedata.normalize("NFD", "Zorbelândia.md")


def test_a_second_note_does_not_change_how_the_first_writes_the_name(make_core, vault):
    add_note(vault, "Characters/Zorbelino.md")
    add_note(vault, "Lore/ZORBELINO.md")

    term = term_named(make_core().read_lexicon(), "Zorbelino")

    assert term.forms == {"any": "Zorbelino"}
    assert term.note == "Characters/Zorbelino.md"


def test_the_name_in_parentheses_does_not_take_the_place_of_the_main_one(
    make_core, vault
):
    add_note(vault, "Characters/Belkian (Belkiam).md")

    term = term_named(make_core().read_lexicon(), "Belkiam")

    assert term.forms == {"any": "Belkian"}


def test_the_note_named_as_the_form_goes_before_one_named_otherwise(make_core, vault):
    add_note(vault, "Lore/Deuses/Matron of Ravens.md")
    add_note(vault, "Lore/Deuses/Raven Queen.md")

    term = term_named(make_core().read_lexicon(), "Matron of Ravens")

    assert term.note == "Lore/Deuses/Raven Queen.md"


OLD = "dicionario_antigo"
CONFLICTS = Path(__file__).resolve().parents[1] / "docs" / "lexico-conflitos.md"


def old_term(form, *variants, sources=(OLD,), **fields):
    """A term as the base lexicon has it, whose variants have the same sources."""
    variant = {"lang": "any", "sources": list(sources)}
    return {
        "forms": {"any": form},
        "category": "character",
        "sources": list(sources),
        "variants": dict.fromkeys(variants, variant),
    } | fields


def listed(lexicon):
    return [
        ([(w.text, *w.sources) for w in divergence.writings], divergence.in_use)
        for divergence in lexicon.divergences
    ]


@pytest.mark.parametrize(
    ("sources", "title", "heard", "written", "in_use"),
    [
        # the same name with other accents, signs or doubled letters: the title prevails
        (
            (OLD,),
            "Zorbba",
            "Zorba, Zorbba e Sorba",
            "Zorbba, Zorbba e Zorbba",
            "Zorbba",
        ),
        ((OLD,), "Zórba", "Zorba, Zórba e Sorba", "Zórba, Zórba e Zórba", "Zórba"),
        # the title was an error for the dictionaries: it is the form, and both are right
        ((OLD,), "Sorba", "Zorba, Sorba e Zorva", "Zorba, Sorba e Sorba", None),
        # what Enzo decided prevails over the title
        (("enzo",), "Zorbba", "Zorba, Zorbba e Sorba", "Zorba, Zorba e Zorba", "Zorba"),
        (("enzo",), "Sorba", "Zorba, Sorba e Zorva", "Zorba, Zorba e Zorba", "Zorba"),
    ],
)
def test_the_title_prevails_over_the_dictionaries_and_enzo_over_the_title(
    make_core, recording, vault, lexicon_of, sources, title, heard, written, in_use
):
    add_note(vault, f"Characters/{title}.md")
    base = lexicon_of(old_term("Zorba", "Sorba", "Zorva", sources=sources))
    core = make_core(ScriptedTranscriber(heard), lexicon=base)

    assert corrected(core, recording) == [written]
    lexicon = core.read_lexicon()
    assert listed(lexicon) == [
        ([(title, f"vault/Characters/{title}.md"), ("Zorba", *sources)], in_use)
    ]
    assert term_named(lexicon, "Zorba" if "enzo" in sources else title).note == (
        f"Characters/{title}.md"
    )


def test_a_name_that_ends_in_m_or_n_is_the_same_name(make_core, recording, vault):
    add_note(vault, "Lore/Névoa de Jasmin.md")
    core = make_core(ScriptedTranscriber("a Névoa de Jasmim e a Jasmine Mist"))

    assert corrected(core, recording) == ["a Névoa de Jasmin e a Jasmine Mist"]
    lexicon = core.read_lexicon()
    term = term_named(lexicon, "Névoa de Jasmin")
    assert term.forms == {"pt": "Névoa de Jasmin", "en": "Jasmine Mist"}
    assert term.note == "Lore/Névoa de Jasmin.md"
    assert listed(lexicon) == [
        (
            [
                ("Névoa de Jasmin", "vault/Lore/Névoa de Jasmin.md"),
                ("Névoa de Jasmim", "transcriber/dicionarios_campanha"),
            ],
            "Névoa de Jasmin",
        )
    ]


@pytest.mark.parametrize(
    ("known", "title"),
    [
        ("Cillian Seelie", "Lillian Seelie"),
        ("Marca Justa", "Barca Justa"),
        ("Lyanna Darktide", "Lyanne Darktide"),
        ("Trent Ikithon", "Brent Ikithon"),
        ("Laxus Zentarin", "Laxus Zentaren"),
        ("Belkian", "Belkiar"),
        ("Belkian", "Belkrian"),
        ("Kairo", "Kaira"),
    ],
)
def test_names_one_letter_apart_are_only_listed(
    make_core, recording, vault, known, title
):
    path = f"Characters/{title}.md"
    add_note(vault, path)
    heard = f"{known} e {title}"
    core = make_core(ScriptedTranscriber(heard))

    assert corrected(core, recording) == [heard]
    lexicon = core.read_lexicon()
    assert term_named(lexicon, title).note == path
    assert term_named(lexicon, known).note is None
    assert [([text for text, *_ in names], use) for names, use in listed(lexicon)] == [
        ([title, known], None)
    ]


def test_maria_does_not_become_mario(make_core, recording, vault, lexicon_of):
    add_note(vault, "Characters/Maria Torres.md")
    base = lexicon_of(old_term("Mario Torres"))
    core = make_core(ScriptedTranscriber("Mario Torres e Maria Torres"), lexicon=base)

    assert corrected(core, recording) == ["Mario Torres e Maria Torres"]
    assert listed(core.read_lexicon()) == [
        (
            [
                ("Maria Torres", "vault/Characters/Maria Torres.md"),
                ("Mario Torres", OLD),
            ],
            None,
        )
    ]


def test_the_second_name_of_a_title_may_differ_in_one_letter(
    make_core, recording, vault
):
    add_note(vault, "Lore/O Tri-Pináculo (Tri-Spires).md")
    core = make_core(ScriptedTranscriber("Tri-Spire, Tri-Spires e Tri Spire"))

    assert corrected(core, recording) == ["Tri-Spire, Tri-Spires e Tri-Spires"]
    [(writings, in_use)] = listed(core.read_lexicon())
    assert ([text for text, *_ in writings], in_use) == (
        ["Tri-Spires", "Tri-Spire"],
        None,
    )


def test_a_second_name_like_one_of_another_term_is_listed(make_core, vault):
    add_note(vault, "Lore/Torre Partida (Belkiar).md")

    [(writings, in_use)] = listed(make_core().read_lexicon())

    assert ([text for text, *_ in writings], in_use) == (["Belkiar", "Belkian"], None)


def test_a_second_language_in_the_title_of_a_term_with_variants(
    make_core, recording, vault
):
    """The term has variants that are in no language."""
    add_note(vault, "Lore/Evening Nip (Gole da Noite).md")
    core = make_core(ScriptedTranscriber("o Evenin Nip e o Gole da Noite"))

    assert corrected(core, recording) == ["o Evening Nip e o Gole da Noite"]


@pytest.mark.parametrize(
    ("known", "title"),
    [
        ("Zorbelino", "Zorbelina"),  # one word only
        ("Torre Zorbelina", "Porta Zorbelino"),  # two words changed
        ("Torre Norbelina", "Torre Zorbelino"),  # two letters of a word
        ("Torre Zorb", "Torre Zorc"),  # a short word
        ("Torre Zorbelina", "Torre Alta Zorbelino"),  # another word
    ],
)
def test_names_that_differ_more_stay_as_two_terms(
    make_core, recording, vault, lexicon_of, known, title
):
    add_note(vault, f"Lore/{title}.md")
    heard = f"{known} e {title}"
    core = make_core(ScriptedTranscriber(heard), lexicon=lexicon_of(old_term(known)))

    assert corrected(core, recording) == [heard]
    assert term_named(core.read_lexicon(), known).note is None


def test_a_replacement_by_the_title_tells_the_note(
    make_core, recording, vault, lexicon_of
):
    add_note(vault, "Characters/Zórba.md")
    core = make_core(
        ScriptedTranscriber("Zorba"), lexicon=lexicon_of(old_term("Zorba"))
    )

    [replaced] = core.correction_report(finished_job(core, recording)).replacements

    assert (replaced.result, replaced.sources) == (
        "Zórba",
        ["vault/Characters/Zórba.md"],
    )


@pytest.mark.parametrize(
    ("title", "form", "divergences"),
    [
        ("ZADASH", "Zadash", []),
        ("Luxon beacon", "Luxon Beacon", []),
        ("SHADYCREEK_RUN", "Shadycreek Run", ["SHADYCREEK_RUN"]),
        ("shadycreekrun", "Shadycreek Run", ["shadycreekrun"]),
        ("Shadycreek-Run", "Shadycreek Run", ["Shadycreek-Run"]),
        # the dictionaries have it as a variant
        ("Yuanti", "Yuan-ti", ["Yuanti"]),
        # only what is in the name counts, and not what describes it
        ("Kord,_o_Stormlord", "Kord", []),
        ("Darktow_(Revelia)", "Darktow", []),
        ("Shadycreek_Run,_a_Vila", "Shadycreek Run", ["Shadycreek_Run"]),
    ],
)
def test_how_a_file_is_named_does_not_change_the_form(
    make_core, recording, vault, title, form, divergences
):
    add_note(vault, f"Lore/{title}.md")
    core = make_core(ScriptedTranscriber(form))

    assert corrected(core, recording) == [form]
    lexicon = core.read_lexicon()
    assert term_named(lexicon, form).note == f"Lore/{title}.md"
    assert [(texts[0][0], use) for texts, use in listed(lexicon)] == [
        (written, form) for written in divergences
    ]


def test_the_divergences_of_the_campaign_tell_their_sources(make_core, vault):
    campaign = "transcriber/dicionarios_campanha"
    for title in ("Siif Duthar", "Siif", "ShadycreekRun", "Belkiar", "O Viajante"):
        add_note(vault, f"Characters/{title}.md")

    lexicon = make_core().read_lexicon()

    assert sorted(listed(lexicon)) == [
        (
            [("Belkiar", "vault/Characters/Belkiar.md"), ("Belkian", campaign)],
            None,
        ),
        (
            [
                ("ShadycreekRun", "vault/Characters/ShadycreekRun.md"),
                ("Shadycreek Run", campaign, "tibius-main/dicionario_wildemount"),
            ],
            "Shadycreek Run",
        ),
        (
            [
                ("Siif", "vault/Characters/Siif.md"),
                ("Siff Duthar", "enzo", campaign),
            ],
            None,
        ),
        (
            [
                ("Siif Duthar", "vault/Characters/Siif Duthar.md"),
                ("Siff Duthar", "enzo", campaign),
            ],
            "Siff Duthar",
        ),
    ]


def test_a_title_that_spells_another_right_name_otherwise(
    make_core, recording, vault, lexicon_of
):
    base = lexicon_of(old_term("Zorba", accepted=["Torto Velho"]))
    add_note(vault, "Characters/Tórto Velho.md")
    core = make_core(ScriptedTranscriber("Torto Velho, Tórto Velho"), lexicon=base)

    assert corrected(core, recording) == ["Torto Velho, Tórto Velho"]
    lexicon = core.read_lexicon()
    assert term_named(lexicon, "Tórto Velho").note == "Characters/Tórto Velho.md"
    assert term_named(lexicon, "Zorba").note is None
    path = "vault/Characters/Tórto Velho.md"
    assert listed(lexicon) == [([("Tórto Velho", path), ("Torto Velho", OLD)], None)]


@pytest.mark.parametrize(
    ("english", "title", "heard", "written"),
    [
        ("Broken Tower", "Bróken Tower", "Broken Tower", "Bróken Tower"),
        ("Moon", "Móon", "Moon", "Móon"),
        # the dictionaries had it as an error, so the old form may be right too
        ("Broken Towen", "Broken Tower", "Broken Towen", "Broken Towen"),
    ],
)
def test_the_second_name_of_a_title_prevails_in_its_language(
    make_core, recording, vault, lexicon_of, english, title, heard, written
):
    term = old_term("") | {"forms": {"pt": "Torre Partida", "en": english}}
    if heard == written:
        term["variants"] = {title: {"lang": "en", "sources": [OLD]}}
    add_note(vault, f"Lore/Torre Partida ({title}).md")
    core = make_core(
        ScriptedTranscriber(f"Torre Partida, {heard}, {title}"),
        lexicon=lexicon_of(term),
    )

    assert corrected(core, recording) == [f"Torre Partida, {written}, {title}"]
    lexicon = core.read_lexicon()
    assert term_named(lexicon, title).forms == {"pt": "Torre Partida", "en": title}
    assert lexicon.readings(title) == []


def test_a_form_that_is_also_of_another_term_stays_right(
    make_core, recording, vault, lexicon_of
):
    base = lexicon_of(old_term("Zorba"), old_term("Zorba", category="spell"))
    add_note(vault, "Characters/Zórba.md")
    core = make_core(ScriptedTranscriber("Zorba e Zórba"), lexicon=base)

    assert corrected(core, recording) == ["Zorba e Zórba"]
    path = "vault/Characters/Zórba.md"
    lexicon = core.read_lexicon()
    assert listed(lexicon) == [([("Zórba", path), ("Zorba", OLD)], None)]
    assert lexicon.readings("Zorba") == []


def test_the_article_stays_as_it_is_in_the_form(
    make_core, recording, vault, lexicon_of
):
    add_note(vault, "Characters/Zorbellino.md")
    base = lexicon_of(old_term("o Zorbelino"))
    core = make_core(ScriptedTranscriber("vi o Zorbelino"), lexicon=base)

    assert corrected(core, recording) == ["vi o Zorbellino"]


@pytest.mark.parametrize(
    ("known", "title", "written", "in_use"),
    [
        (("Zorba", "Sorba"), "O Sorba", "O Sorba", None),
        (("Zor-ba", "Zorba"), "O Zorba", "Zorba", "Zor-ba"),
        # the correction replaces the name together with the article of the form
        (("o Zorba",), "Zorbba", "o Zorbba", "o Zorbba"),
    ],
)
def test_a_title_with_an_article_is_listed_once(
    make_core, vault, lexicon_of, known, title, written, in_use
):
    add_note(vault, f"Characters/{title}.md")

    lexicon = make_core(lexicon=lexicon_of(old_term(*known))).read_lexicon()

    assert listed(lexicon) == [
        ([(written, f"vault/Characters/{title}.md"), (known[0], OLD)], in_use)
    ]
    # the known term got the note, and the other ones are of the notes of the fixture
    assert len(lexicon.terms) == 3
    variants = [v.text for term in lexicon.terms for v in term.variants]
    assert [name for name in variants if lexicon.knows(name)] == []


@pytest.mark.parametrize("title", ["Zorbelino (Zorbelina)", "Torre_Torta"])
def test_a_note_does_not_diverge_from_itself(make_core, vault, title):
    add_note(vault, f"Lore/{title}.md")

    assert listed(make_core().read_lexicon()) == []


def test_the_sources_of_a_form_start_with_the_note_that_changed_it(
    make_core, vault, lexicon_of
):
    add_note(vault, "Characters/Zorbelíno.md")
    add_note(vault, "Lore/Zorbelina.md")

    lexicon = make_core(lexicon=lexicon_of(old_term("Zorbelino"))).read_lexicon()

    assert (
        [
            ("Zorbelina", "vault/Lore/Zorbelina.md"),
            ("Zorbelíno", "vault/Characters/Zorbelíno.md", OLD),
        ],
        None,
    ) in listed(lexicon)


def test_a_refused_title_is_replaced_by_who_decided_the_form(
    make_core, recording, vault
):
    add_note(vault, "Characters/Siif Duthar.md")
    core = make_core(ScriptedTranscriber("Siif Duthar"))

    [replaced] = core.correction_report(finished_job(core, recording)).replacements

    assert (replaced.result, replaced.sources) == (
        "Siff Duthar",
        ["enzo", "transcriber/dicionarios_campanha"],
    )


@pytest.mark.parametrize(
    ("notes", "form"),
    [
        (["Characters/Siif Duthar", "Lore/Siif Duthar"], "Siff Duthar"),
        (["Lore/Siff Duthar", "Lore/Lugares/Siif Duthar"], "Siff Duthar"),
        (["Characters/Costa Selvagen", "Lore/Costa Selvagen"], "Costa Selvagem"),
        (["Lore/A/ShadycreekRun", "Lore/B/ShadycreekRun"], "Shadycreek Run"),
        # a name in parentheses does not undo it either
        (["Lore/Siif Duthar", "Lore/Torre Torta (Siif Duthar)"], "Siff Duthar"),
        (["Lore/Siff Duthar (Siif Duthar)"], "Siff Duthar"),
        (["Lore/Costa Selvagen", "Lore/Nicodranas (Costa Selvagen)"], "Costa Selvagem"),
        (["Lore/OrdemClaret"], "Ordem Claret"),
        (["Lore/Costa Selvagemm"], "Costa Selvagem"),
    ],
)
def test_no_number_of_notes_makes_a_refused_title_right(
    make_core, recording, vault, notes, form
):
    for note in notes:
        add_note(vault, f"{note}.md")
    title = re.split(r"[/(]", notes[-1].rstrip(")"))[-1]
    core = make_core(ScriptedTranscriber(title, form))

    assert corrected(core, recording) == [form, form]
    lexicon = core.read_lexicon()
    assert term_named(lexicon, form).note == f"{notes[0]}.md"
    assert [([text for text, *_ in names], use) for names, use in listed(lexicon)] == [
        ([title, form], form)
    ]


def test_only_the_first_note_writes_the_form_of_a_known_term(
    make_core, recording, vault, lexicon_of
):
    """Three spellings of one name, and the dictionary has the third one as an error."""
    for note in ("Characters/Zórba", "Lore/Zorbba", "Lore/Zorrba"):
        add_note(vault, f"{note}.md")
    core = make_core(
        ScriptedTranscriber("Zorba, Zórba, Zorbba, Zorrba"),
        lexicon=lexicon_of(old_term("Zorba", "Zorrba")),
    )

    assert corrected(core, recording) == ["Zórba, Zórba, Zorbba, Zorrba"]
    lexicon = core.read_lexicon()
    for note in ("Characters/Zórba", "Lore/Zorbba", "Lore/Zorrba"):
        assert term_named(lexicon, note.partition("/")[2]).note == f"{note}.md"


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Ana", "Anna"),
        ("Jim", "Jin"),
        ("Avó", "Avô"),
        ("O Regente", "A Regente"),
        ("Torre Partida", "A Torre Partida"),
        # a name in parentheses is also of a title
        ("Fulano (Zorba)", "Zorbba"),
    ],
)
@pytest.mark.parametrize("known", [None, "first", "second"])
def test_two_titles_that_look_alike_are_two_names(
    make_core, recording, vault, lexicon_of, first, second, known
):
    """In any order, and even if the lexicon already had one of them."""
    names = [re.split(r"[()]", title)[-2:][0] for title in (first, second)]
    terms = {None: [], "first": [old_term(names[0])], "second": [old_term(names[1])]}
    for folders in (("Characters", "Lore"), ("Lore", "Characters")):
        notes = [
            add_note(vault, f"{folder}/{title}.md")
            for folder, title in zip(folders, (first, second), strict=True)
        ]
        core = make_core(ScriptedTranscriber(*names), lexicon=lexicon_of(*terms[known]))

        assert corrected(core, recording) == names
        pairs = [
            ({text for text, *_ in writings}, in_use)
            for writings, in_use in listed(core.read_lexicon())
        ]
        assert (set(names), None) in pairs
        for note in notes:
            note.unlink()


@pytest.mark.parametrize(
    ("notes", "heard", "written"),
    [
        # a file name follows its own name, which another title spells otherwise
        (
            ["Characters/Fulano (Torre_Zorba)", "Lore/Torre Zorbba"],
            "Torre_Zorba, Torre Zorba, Torre Zorbba",
            "Torre_Zorba, Torre Zorba, Torre Zorbba",
        ),
        # the dictionaries have as an error a name that is in two file names
        (
            ["Characters/TorreSorba", "Lore/Torre Sorba"],
            "TorreSorba, Torre Sorba, Torre Zorba",
            "TorreSorba, TorreSorba, Torre Zorba",
        ),
        # and as an error of each word, if the whole name is not the form of a term
        (
            ["Characters/Fulano (Torre-Sorba)", "Lore/Torre Sorba"],
            "Torre-Sorba, Torre Sorba, a Sorba",
            "Torre-Sorba, Torre Sorba, a Zorba",
        ),
        # they also have the file name as an error
        (
            ["Characters/Fulano (TorreZorba)", "Lore/Torre Zorbba"],
            "a TorreZorba e a Torre Zorbba",
            "a TorreZorba e a Torre Zorbba",
        ),
        (
            ["Characters/O Fulano (A TorreZorba)", "Lore/Torre Zorbba"],
            "a TorreZorba e a Torre Zorbba",
            "a TorreZorba e a Torre Zorbba",
        ),
        (
            ["Characters/Salão (A TorreZorba)", "Lore/Torre Zorbba"],
            "a TorreZorba e a Torre Zorbba",
            "a TorreZorba e a Torre Zorbba",
        ),
    ],
)
def test_the_name_of_a_file_does_not_become_the_name_of_another(
    make_core, recording, vault, lexicon_of, notes, heard, written
):
    for note in notes:
        add_note(vault, f"{note}.md")
    base = lexicon_of(
        old_term("Torre Zorba", "Torre Sorba", "TorreZorba"), old_term("Zorba", "Sorba")
    )
    core = make_core(ScriptedTranscriber(heard), lexicon=base)

    assert corrected(core, recording) == [written]
    lexicon = core.read_lexicon()
    variants = [v.text for term in lexicon.terms for v in term.variants]
    assert [name for name in variants if lexicon.knows(name)] == []


@pytest.mark.parametrize(
    ("known", "title", "form"),
    [
        (["Zor Ba", "Zorba"], "Zorba", "Zorba"),
        (["Os Zorbas"], "OsZorbas", "Os Zorbas"),
    ],
)
def test_a_file_name_is_the_known_name_closest_to_it(
    make_core, recording, vault, lexicon_of, known, title, form
):
    add_note(vault, f"Lore/{title}.md")
    base = lexicon_of(*map(old_term, known))
    core = make_core(ScriptedTranscriber(title), lexicon=base)

    assert corrected(core, recording) == [form]
    assert term_named(core.read_lexicon(), form).note == f"Lore/{title}.md"


def test_a_file_name_goes_before_a_title_that_changes_the_form(make_core, vault):
    add_note(vault, "Lore/A/Shádycreek Run.md")
    add_note(vault, "Lore/B/ShadycreekRun.md")

    lexicon = make_core().read_lexicon()

    for note, name in (("A", "Shádycreek Run"), ("B", "Shadycreek Run")):
        term = term_named(lexicon, name)
        assert term.forms == {"any": name}
        assert term.note.startswith(f"Lore/{note}/")


def test_a_right_name_stays_even_if_it_looks_like_a_decided_one(
    make_core, recording, vault, lexicon_of
):
    base = lexicon_of(old_term("Zorba", sources=("enzo",)), old_term("Zórba"))
    add_note(vault, "Characters/Zórba.md")
    core = make_core(ScriptedTranscriber("Zorba e Zórba"), lexicon=base)

    assert corrected(core, recording) == ["Zorba e Zórba"]
    assert term_named(core.read_lexicon(), "Zórba").note == "Characters/Zórba.md"


def test_a_name_in_parentheses_does_not_change_a_decided_form(
    make_core, recording, vault
):
    """One letter apart, it is not the same name, and both are right."""
    add_note(vault, "Lore/Concórdia Cloviânica (Clovis Concorde).md")
    core = make_core(ScriptedTranscriber("Clovis Concord, Clovis Concorde"))

    assert corrected(core, recording) == ["Clovis Concord, Clovis Concorde"]
    forms = term_named(core.read_lexicon(), "Clovis Concord").forms
    assert forms == {"pt": "Concórdia Cloviânica", "en": "Clovis Concord"}


def test_a_variant_enzo_decided_follows_the_form_that_a_title_writes(
    make_core, recording, vault
):
    """He decided about "Killian", and the spelling of "Cillian" is of the title."""
    add_note(vault, "Characters/Fulano (Killian).md")
    add_note(vault, "Lore/Cilliann.md")
    core = make_core(ScriptedTranscriber("Killian, Cillian e Cilliann"))

    assert corrected(core, recording) == ["Cilliann, Cillian e Cilliann"]


def test_a_file_name_that_joins_the_words_of_another_title_is_the_same_name(
    make_core, recording, vault
):
    for note in ("Characters/Zorba Neto", "Lore/ZorbaNeto", "Lore/Zorba-Neto"):
        add_note(vault, f"{note}.md")
    core = make_core(ScriptedTranscriber("Zorba Neto, ZorbaNeto, Zorba-Neto"))

    assert corrected(core, recording) == ["Zorba Neto, Zorba Neto, Zorba Neto"]


@pytest.mark.parametrize(
    "names", [("Torre 1", "Torre 11"), ("Rei Otto I", "Rei Otto II", "Rei Otto III")]
)
def test_names_with_different_numbers_are_different(make_core, recording, vault, names):
    for name in names:
        add_note(vault, f"Characters/{name}.md")
    core = make_core(ScriptedTranscriber(*names))

    assert corrected(core, recording) == list(names)
    lexicon = core.read_lexicon()
    for name in names:
        assert term_named(lexicon, name).note == f"Characters/{name}.md"
    assert listed(lexicon) == []


def test_two_notes_that_write_a_name_differently_are_listed(
    make_core, vault, lexicon_of
):
    add_note(vault, "Characters/Zorbelino.md")
    add_note(vault, "Lore/Zorbellino.md")

    lexicon = make_core(lexicon=lexicon_of()).read_lexicon()

    assert listed(lexicon) == [
        (
            [
                ("Zorbellino", "vault/Lore/Zorbellino.md"),
                ("Zorbelino", "vault/Characters/Zorbelino.md"),
            ],
            None,
        )
    ]
    assert term_named(lexicon, "Zorbellino").note == "Lore/Zorbellino.md"


def test_names_that_only_look_alike_are_not_listed(make_core, vault, lexicon_of):
    names = ("Mara", "Maya", "Torre 12", "Torre 13", "Zorba", "Zorba Neto", "Belmiro")
    for name in names:
        add_note(vault, f"Lore/{name}.md")

    assert listed(make_core(lexicon=lexicon_of()).read_lexicon()) == []


def test_every_title_that_differs_in_the_article_is_listed(
    make_core, vault, lexicon_of
):
    for name in ("Regente", "O Regente", "A Regente"):
        add_note(vault, f"Characters/{name}.md")

    lexicon = make_core(lexicon=lexicon_of()).read_lexicon()

    titles = {writings[0][0] for writings, _ in listed(lexicon)}
    assert titles == {"O Regente", "A Regente"}


def test_names_the_lexicon_already_had_are_not_listed(make_core, vault, lexicon_of):
    add_note(vault, "Lore/Zorbelino.md")
    base = lexicon_of(old_term("Zorbelino"), old_term("Zorbelina"))

    assert listed(make_core(lexicon=base).read_lexicon()) == []


@pytest.mark.parametrize(
    ("title", "heard", "written", "doubts"),
    [
        # Enzo decided that it is a doubt
        ("Caio", "o Caio e o Belkin", "o Caio e o Belkian", ["Caio"]),
        ("Tifani", "a Tifani", "a Tifani", ["Tifani"]),
        ("A Tifani", "a Tifani", "a Tifani", ["Tifani"]),
        ("A_Tifani", "a Tifani", "a Tifani", ["Tifani"]),
        ("Fulano (Tifani)", "a Tifani e o Fulano", "a Tifani e o Fulano", ["Tifani"]),
        # Enzo decided that it is always replaced
        ("Cairo", "o Cairo", "o Kairo", []),
        ("Fulano (Cairo)", "o Cairo e o Fulano", "o Kairo e o Fulano", []),
        ("O Doge", "o doge", "o dodge", []),
    ],
)
def test_a_title_equal_to_a_variant(
    make_core, recording, vault, title, heard, written, doubts
):
    add_note(vault, f"Characters/{title}.md")
    core = make_core(ScriptedTranscriber(heard))

    report = core.correction_report(finished_job(core, recording))

    assert report.texts == [written]
    assert [doubt.original for doubt in report.doubts] == doubts
    writings = [w for d in core.read_lexicon().divergences for w in d.writings]
    assert writings
    assert all(writing.sources for writing in writings)


@pytest.mark.parametrize("known", ["Zorba", "Sórba"])
def test_the_title_takes_a_name_from_a_doubt_enzo_did_not_decide(
    make_core, recording, vault, lexicon_of, known
):
    """Even if only an accent tells them apart, one may be an ordinary word."""
    doubt = {"lang": "any", "sources": [OLD], "ambiguous": True}
    base = lexicon_of(old_term(known) | {"variants": {"Sorba": doubt}})
    add_note(vault, "Characters/Sorba.md")
    core = make_core(ScriptedTranscriber(f"Sorba e {known}"), lexicon=base)

    report = core.correction_report(finished_job(core, recording))

    assert (report.texts, report.doubts) == ([f"Sorba e {known}"], [])
    lexicon = core.read_lexicon()
    assert term_named(lexicon, "Sorba").forms == {"any": "Sorba"}
    assert term_named(lexicon, known).note is None
    assert listed(lexicon) == [
        ([("Sorba", "vault/Characters/Sorba.md"), (known, OLD)], None)
    ]


def test_the_name_of_a_file_is_replaced_by_its_own_term(
    make_core, recording, vault, lexicon_of
):
    """And not by the one that only an accent tells apart, which it was a doubt for."""
    doubt = {"lang": "any", "sources": [OLD], "ambiguous": True}
    known = old_term("Torre Sórba") | {"variants": {"Torre Sorba": doubt}}
    add_note(vault, "Lore/Torre_Sorba.md")
    core = make_core(ScriptedTranscriber("Torre_Sorba"), lexicon=lexicon_of(known))

    assert corrected(core, recording) == ["Torre Sorba"]


@pytest.mark.parametrize("title", ["Sorba", "SORBA"])
def test_a_variant_of_a_term_decided_by_enzo_is_decided(
    make_core, recording, vault, lexicon_of, title
):
    """Even if the variant itself does not have the mark, or is in capital letters."""
    base = lexicon_of(old_term("Zorba", "Sorba") | {"sources": ["enzo", OLD]})
    add_note(vault, f"Characters/{title}.md")
    core = make_core(ScriptedTranscriber(title), lexicon=base)

    assert corrected(core, recording) == ["Zorba"]
    assert listed(core.read_lexicon()) == [
        ([(title, f"vault/Characters/{title}.md"), ("Zorba", "enzo", OLD)], "Zorba")
    ]


@pytest.mark.parametrize("title", ["Sórba", "Sorrba", "Sorbam"])
def test_a_title_that_looks_like_a_variant_enzo_decided_is_another_name(
    make_core, recording, vault, lexicon_of, title
):
    """It may be someone else, so what was said right is not changed."""
    base = lexicon_of(old_term("Zorba", "Sorba") | {"sources": ["enzo", OLD]})
    add_note(vault, f"Characters/{title}.md")
    core = make_core(ScriptedTranscriber(f"{title} e Sorba"), lexicon=base)

    assert corrected(core, recording) == [f"{title} e Zorba"]
    assert term_named(core.read_lexicon(), title).note == f"Characters/{title}.md"


@pytest.mark.parametrize(
    ("title", "form"),
    [
        ("Família Zentorin", "Família Zentarin"),
        ("Templo de Corde", "Templo de Kord"),
        ("Cairo e Samoura", "Kairo e Zamora"),
        # the part that Enzo did not decide stays as in the title
        ("Belkyan Zentorin", "Belkyan Zentarin"),
    ],
)
def test_a_decision_of_enzo_is_also_valid_inside_a_title(
    make_core, recording, vault, title, form
):
    path = f"Lore/{title}.md"
    add_note(vault, path)
    core = make_core(ScriptedTranscriber(f"{title} e {form}"))

    assert corrected(core, recording) == [f"{form} e {form}"]
    lexicon = core.read_lexicon()
    term = term_named(lexicon, form)
    assert (term.forms, term.note) == ({"any": form}, path)
    assert [variant.text for variant in term.variants] == [title]
    assert ([title, form], form) in [
        ([text for text, *_ in names], use) for names, use in listed(lexicon)
    ]


def test_a_title_with_a_decided_word_may_also_spell_the_rest_otherwise(
    make_core, recording, vault
):
    """Enzo decided that "Killian" is "Cillian", but nothing about "Seelie"."""
    add_note(vault, "Characters/Cillian Seelie.md")
    add_note(vault, "Lore/Killian Seeliee.md")
    core = make_core(ScriptedTranscriber("Killian Seeliee e Cillian Seeliee"))

    assert corrected(core, recording) == ["Cillian Seeliee e Cillian Seeliee"]
    pairs = [
        ([text for text, *_ in names], use)
        for names, use in listed(core.read_lexicon())
    ]
    assert (["Killian Seeliee", "Cillian Seeliee"], "Cillian Seeliee") in pairs
    assert (["Cillian Seeliee", "Cillian Seelie"], None) in pairs


def test_a_title_takes_its_own_name_from_what_the_dictionaries_had(
    make_core, recording, vault
):
    """They have "Killian Seeley" as an error of "Cillian Seelie"."""
    add_note(vault, "Characters/Cillian Seelie.md")
    add_note(vault, "Lore/Killian Seeley.md")
    core = make_core(ScriptedTranscriber("Killian Seeley e Cillian Seelie"))

    assert corrected(core, recording) == ["Cillian Seeley e Cillian Seelie"]


def test_both_names_of_a_title_follow_the_decisions_of_enzo(
    make_core, recording, vault
):
    add_note(vault, "Lore/Irmãos Zentorin (Zentorin Brothers).md")
    core = make_core(ScriptedTranscriber("Irmãos Zentorin, Zentorin Brothers"))

    assert corrected(core, recording) == ["Irmãos Zentarin, Zentarin Brothers"]
    term = term_named(core.read_lexicon(), "Irmãos Zentarin")
    assert term.forms == {"pt": "Irmãos Zentarin", "en": "Zentarin Brothers"}


def test_a_decided_name_that_was_an_error_of_another_term_is_only_right(
    make_core, vault, lexicon_of
):
    base = lexicon_of(
        old_term("Kairo", "Cairo", sources=("enzo",)), old_term("Zorba", "Kairo Sorba")
    )
    add_note(vault, "Characters/O Cairo Sorba.md")

    lexicon = make_core(lexicon=base).read_lexicon()

    assert lexicon.knows("Kairo Sorba")
    assert lexicon.readings("Kairo Sorba") == []


@pytest.mark.parametrize(
    ("title", "other", "sources"),
    [
        ("Belkyan Torto", "Belkian Torto", ["transcriber/dicionarios_campanha"]),
        # what is a doubt by itself is not one in a longer name
        ("Caio Torto", "Kairo", ["enzo", "transcriber/dicionarios_campanha"]),
    ],
)
def test_a_title_prevails_over_a_variant_in_it_and_this_is_listed(
    make_core, recording, vault, title, other, sources
):
    add_note(vault, f"Characters/{title}.md")
    core = make_core(ScriptedTranscriber(title))

    report = core.correction_report(finished_job(core, recording))

    assert (report.texts, report.doubts) == ([title], [])
    assert listed(core.read_lexicon()) == [
        ([(title, f"vault/Characters/{title}.md"), (other, *sources)], None)
    ]


def test_a_note_named_as_a_variant_of_a_term_with_its_own_note_is_another_term(
    make_core, recording, vault
):
    add_note(vault, "Characters/Belkyan.md")
    add_note(vault, "Characters/Belkian.md")
    core = make_core(ScriptedTranscriber("Belkyan, Belkian e Belquian"))

    assert corrected(core, recording) == ["Belkyan, Belkian e Belkian"]
    lexicon = core.read_lexicon()
    assert term_named(lexicon, "Belkyan").note == "Characters/Belkyan.md"
    assert term_named(lexicon, "Belkian").note == "Characters/Belkian.md"


def test_a_title_is_in_the_order_of_the_name_enzo_decided(make_core, recording, vault):
    """ "Belkin" is "Belkian", whose own note goes before the one of "Belkyan"."""
    add_note(vault, "Characters/A/Belkyan.md")
    add_note(vault, "Characters/B/Belkin.md")
    core = make_core(ScriptedTranscriber("Belkin, Belkian e Belkyan"))

    assert corrected(core, recording) == ["Belkian, Belkian e Belkyan"]
    lexicon = core.read_lexicon()
    assert term_named(lexicon, "Belkian").note == "Characters/B/Belkin.md"
    assert ([["Belkin", "Belkian"], "Belkian"]) in [
        [[text for text, *_ in names], use] for names, use in listed(lexicon)
    ]


def test_a_note_named_as_the_form_goes_before_a_misspelled_one(make_core, vault):
    add_note(vault, "Characters/A/Belkin.md")
    add_note(vault, "Characters/B/Belkian.md")

    term = term_named(make_core().read_lexicon(), "Belkian")

    assert term.note == "Characters/B/Belkian.md"


def test_what_is_listed_is_what_the_correction_does_at_the_end(make_core, vault):
    """Each title, when joined, met a form that a later one changed."""
    add_note(vault, "Characters/A/Fulano (Belkin).md")
    add_note(vault, "Characters/B/Belkyan.md")

    lexicon = make_core().read_lexicon()

    note = "vault/Characters/A/Fulano (Belkin).md"
    campaign = "transcriber/dicionarios_campanha"
    assert ([("Belkin", note), ("Belkyan", "enzo", campaign)], "Belkyan") in listed(
        lexicon
    )


def test_a_title_is_compared_with_what_the_others_became(make_core, vault):
    """The dictionaries have "Belkyan" as "Belkian", which the first note rewrote."""
    add_note(vault, "Characters/A/Bélkian.md")
    add_note(vault, "Characters/B/Belkyan.md")
    campaign = "transcriber/dicionarios_campanha"
    first, second = "vault/Characters/A/Bélkian.md", "vault/Characters/B/Belkyan.md"

    assert listed(make_core().read_lexicon()) == [
        ([("Bélkian", first), ("Belkian", campaign)], "Bélkian"),
        ([("Belkyan", second), ("Bélkian", first, campaign)], None),
    ]


def test_what_became_equal_but_for_the_case_is_not_listed(make_core, vault):
    """Both notes use a name that the dictionaries have as an error."""
    add_note(vault, "Characters/Fulano (EISELCROS).md")
    add_note(vault, "Lore/Os Eiselcros.md")

    pairs = [names for names, _ in listed(make_core().read_lexicon())]

    assert [[text for text, *_ in names] for names in pairs] == [
        ["Eiselcros", "Eiselcross"]
    ]


def test_a_title_without_accents_does_not_change_ordinary_speech(
    make_core, recording, vault
):
    """The dictionaries have "Divergencia" as an error, and not as another spelling."""
    add_note(vault, "Lore/Divergencia.md")
    core = make_core(ScriptedTranscriber("houve uma divergência"))

    assert corrected(core, recording) == ["houve uma divergência"]


def decided_names():
    """Right names and variants in the decisions of Enzo that the document registers."""
    text = CONFLICTS.read_text(encoding="utf-8")
    section = text.partition("### Decididos pelo Enzo em")[2]
    names = []
    for line in section.splitlines():
        if line.startswith("| `"):
            _, known, _, decision, _ = line.split("|")
            names += re.findall(r'"([^"]+)"', decision)
            if "fica como foi dit" in decision:
                names += re.findall(r"`([^`]+)`", known)
        elif line.startswith("**"):
            names += re.findall(r'"([^"]+)"', line)
    return list(dict.fromkeys(names))


@pytest.mark.parametrize("misspelled", [False, True])
def test_no_title_undoes_a_decision_of_enzo(make_core, recording, vault, misspelled):
    """Whoever registers a decision must also mark it in the lexicon."""
    (vault / "Lore" / "Cobalt Soul.md").unlink()  # it would protect its own term
    names = decided_names()
    assert {"Belkin", "Caio", "Clovis Concord", "Plano Astral"} <= set(names)
    assert len(names) >= 50  # counted by hand: one less would be a lost decision
    core = make_core(ScriptedTranscriber(*names))
    before = core.correction_report(finished_job(core, recording))

    if misspelled:
        # a doubled letter is the same name in another spelling, if it is not the last
        doubts = [doubt.original for doubt in before.doubts]
        right = [n for n, text in zip(names, before.texts, strict=True) if n == text]
        right = [name for name in right if name not in doubts] + ["Imperaescura"]
        names = [name[:2] + name[1:] for name in right]
        assert len(names) >= 20
    for name in names:
        add_note(vault, f"Characters/{name}.md")
        add_note(vault, f"Lore/{name}.md")

    after = core.correction_report(finished_job(core, recording))
    assert after.texts == before.texts
    assert [d.original for d in after.doubts] == [d.original for d in before.doubts]


MISSPELLINGS = {
    "article": lambda name: f"O {name}",
    "accent": lambda name: re.sub("[aeo]", lambda v: v[0] + "\u0302", name, count=1),
    "doubled letter": lambda name: name[:2] + name[1:],
    "m and n": lambda name: re.sub(
        r"[mn]\b", lambda end: {"m": "n", "n": "m"}[end[0]], name
    ),
    "many": lambda name: name.replace(" ", "").lower() + name[-1],
}
# of a name as it is in a file: what changes is not a letter
FILE_NAMES = {
    "hyphens": lambda name: name.replace(" ", "-"),
    "underscores": lambda name: name.replace(" ", "_"),
    "glued": lambda name: name.replace(" ", ""),
    "case": str.upper,
}


def same_letters(name):
    return unicodedata.normalize("NFC", name).casefold()


def letters_of(name):
    """Without accents, signs, spaces and doubled letters."""
    plain = unicodedata.normalize("NFKD", name).casefold()
    return re.sub(r"(.)\1+", r"\1", "".join(filter(str.isalnum, plain)))


@pytest.mark.parametrize(
    "misspell",
    [*MISSPELLINGS.values(), *FILE_NAMES.values()],
    ids=[*MISSPELLINGS, *FILE_NAMES],
)
def test_no_pair_of_notes_undoes_a_decision_of_enzo(
    make_core, recording, vault, misspell
):
    """With the title and with the name in parentheses, whichever goes first.

    A misspelled form is the form. A variant is only itself, as it is in a file or with
    an article: with another letter, it may be someone else, and stays as spoken.
    """
    itself = misspell in (MISSPELLINGS["article"], *FILE_NAMES.values())
    forms, variants = {}, {}
    for term in Lexicon.load().terms:
        sure = "enzo" in term.sources
        if sure:
            forms |= {form: form for form in term.forms.values()}
        for variant in term.variants:
            if "enzo" in variant.sources and not variant.ambiguous:
                # without the mark in the term, a title may still write its form
                variants[variant.text] = term.forms[variant.lang], sure
    assert len(forms) >= 20
    assert len(variants) >= 30
    titles = [misspell(name) for name in (*forms, *variants)]
    # the article stays as spoken
    said = [title.removeprefix("O ") for title in titles]
    (vault / "Lore" / "Cobalt Soul.md").unlink()  # it would protect its own term
    core = make_core(ScriptedTranscriber(*said))
    wanted = list(forms)
    without_notes = corrected(core, recording)[len(forms) :]
    for name, before in zip(variants, without_notes, strict=True):
        form, sure = variants[name]
        # "Sif Duthar" with another "r" is still "Siff Duthar" misspelled
        of_the_form = sure and letters_of(before) == letters_of(form)
        exact = itself or misspell(name) == name or of_the_form
        wanted.append(form if exact else before)
    assert itself == (wanted[len(forms) :] == [form for form, _ in variants.values()])
    for folders in (("Characters", "Lore"), ("Lore", "Characters")):
        notes = []
        for position, title in enumerate(titles):
            other = f"Torre {position} ({title})"
            for folder, name in zip(folders, (title, other), strict=True):
                notes.append(add_note(vault, f"{folder}/{position}/{name}.md"))
        texts = corrected(core, recording)
        # a right name in capital letters stays as it was transcribed, and a title
        # is read with its accents composed
        assert [same_letters(text) for text in texts] == [
            same_letters(name) for name in wanted
        ]
        for note in notes:
            note.unlink()


@pytest.mark.parametrize(
    ("title", "heard", "written"),
    [
        ("Characters/O Starosta", "o Starosta Fedar", "o Starosta Wyatt Fedar"),
        ("Characters/O Odo", "o Odo Zentaryn", "o Odo Zentarin"),
        ("Characters/O Magnus", "o Magnus Obendorf", "o Magnus Obendorff"),
        ("Characters/O Otto", "o Otto Zentarin", "o Odo Zentarin"),
        ("Lore/A Costa", "a Costa Menagerie", "a Costa Selvagem"),
        ("Lore/A Costa", "a Costa chegou", "a Costa chegou"),
        ("Lore/A Costa", "a Costa Selvagem", "a Costa Selvagem"),
    ],
)
def test_a_title_with_an_article_does_not_hide_a_longer_name(
    make_core, recording, vault, title, heard, written
):
    add_note(vault, f"{title}.md")

    assert corrected(make_core(ScriptedTranscriber(heard)), recording) == [written]


def test_no_title_with_an_article_hides_a_decision_of_enzo(make_core, recording, vault):
    """A note named as the first word of each variant of two words or more."""
    decided = {
        variant.text: term.forms[variant.lang]
        for term in Lexicon.load().terms
        for variant in term.variants
        if "enzo" in variant.sources and not variant.ambiguous and " " in variant.text
    }
    assert decided["Starosta Fedar"] == "Starosta Wyatt Fedar"
    assert len(decided) >= 15
    for first in {name.split()[0] for name in decided}:
        add_note(vault, f"Characters/O {first}.md")

    texts = corrected(
        make_core(ScriptedTranscriber(*(f"o {name}" for name in decided))), recording
    )

    assert texts == [f"o {form}" for form in decided.values()]


def test_no_title_leaves_a_name_right_and_wrong(make_core, vault):
    """The base lexicon refuses it, because the variant would never be replaced."""
    base = Lexicon.load()
    right = [n for t in base.terms for n in (*t.forms.values(), *t.accepted)]
    wrong = [v.text for t in base.terms for v in t.variants]
    unusual = [
        "---",
        "()",
        "(Zadash)",
        ", o Breve",
        "O",
        "35",
        "Foo (Bar",
        "A (O)",
    ]
    for position, title in enumerate([*wrong, *right[:200], *unusual]):
        add_note(vault, f"Lore/{position}/{title}.md")
        add_note(vault, f"Characters/{position}/O {title} ({title}).md")

    lexicon = make_core().read_lexicon()

    variants = [v.text for term in lexicon.terms for v in term.variants]
    assert [name for name in variants if lexicon.knows(name)] == []


def test_every_divergence_tells_what_the_correction_does(make_core, recording, vault):
    """With many notes, which also change what the ones before them became."""
    base = Lexicon.load()
    decided = [t for t in base.terms if "enzo" in t.sources]
    right = [n for t in (*decided, *base.terms[::12]) for n in t.forms.values()]
    wrong = [v.text for t in base.terms for v in t.variants]
    some = [*right, *wrong[::6], *decided_names()]
    for position, (name, other) in enumerate(zip(some, reversed(some), strict=True)):
        doubled = name[:2] + name[1:]
        for folder in ("Characters", "Lore"):
            add_note(vault, f"{folder}/{position}/{name}.md")
            add_note(vault, f"{folder}/{position}/{doubled}.md")
        add_note(vault, f"Lore/{position}/O_{name.replace(' ', '_')},_o_Breve.md")
        add_note(vault, f"Lore/{position}/{other} ({doubled}).md")
        add_note(vault, f"Lore/{position}/Casa {name}.md")
    lexicon = make_core().read_lexicon()
    written = [(w.text, d.in_use) for d in lexicon.divergences for w in d.writings]
    assert len(written) >= 200

    core = make_core(ScriptedTranscriber(*[text for text, _ in written]))
    texts = corrected(core, recording)
    assert [(text, now) for (text, _), now in zip(written, texts, strict=True)] == [
        (text, in_use or text) for text, in_use in written
    ]
    for term in decided:
        assert [t.forms for t in lexicon.terms if set(t.names) & set(term.names)] == [
            term.forms
        ]
    marked = [v.text for t in base.terms for v in t.variants if "enzo" in v.sources]
    assert [name for name in marked if not lexicon.readings(name)] == []


def notes_of(core):
    return {term.note for term in core.read_lexicon().terms if term.note}


FIXTURE_NOTES = {"Characters/Atlas.md", "Lore/Cobalt Soul.md"}


def test_notes_that_are_not_terms_are_left_out(make_core, vault):
    """The ones of the vault of the campaign, in the list that goes with the tool."""
    for path in (
        "Characters/NPCS-TODO.md",
        "Characters/NPCs.md",
        "Characters/Ida-1.md",
        "Characters/Dreams-Visions/Sonho do Mar.md",
        "Characters/Dreams-Visions/Antigos/Outro Sonho.md",
        "Lore/Calendar.md",
        "Lore/Holy Days.md",
        "Lore/Cronologia.md",
        "Lore/Resumo_Wildemount.md",
        "Lore/Deuses/1 - Deidades.md",
        unicodedata.normalize("NFD", "Lore/Catálogo do Vagabundo Invulnerável.md"),
        "Lore/Zadash/Books/Canção do Mar.md",
        "Lore/Mapa.canvas",
        "Lore/Mapa.png",
        "Lore/NPCs de Zadash.md",
    ):
        add_note(vault, path)

    assert notes_of(make_core()) == FIXTURE_NOTES | {"Lore/NPCs de Zadash.md"}


@pytest.mark.parametrize(
    "line",
    [
        "Zorbelândia",
        "zorbelândia.md",
        "Zorb*",
        "*lândia",
        "Lore/Lugares/Zorb*",
        "/Lore/Lugares/Zorbelândia",
        "./Lore/Lugares/",
        "Lore/Lugares/Zorbelândia",
        r"Lore\Lugares\Zorbelândia.md",
        "Lugares/",
        "Lore/Lugares/",
        "# comentário\n\n  Zorbelândia  ",
        "\ufeffZorbelândia",  # as Notepad may save it
        unicodedata.normalize("NFD", "Zorbelândia"),
    ],
)
def test_enzo_chooses_what_is_left_out(make_core, vault, tmp_path, line):
    add_note(vault, "Lore/Lugares/Zorbelândia.md")
    excluded = tmp_path / "fora.txt"
    excluded.write_text("", encoding="utf-8")
    core = make_core(excluded_notes=excluded)
    assert notes_of(core) == FIXTURE_NOTES | {"Lore/Lugares/Zorbelândia.md"}

    excluded.write_text(f"{line}\n", encoding="utf-8")

    assert notes_of(core) == FIXTURE_NOTES


@pytest.mark.parametrize(
    "line",
    [
        # without "/" at the end, the folder is not what is named
        "Lug*",
        "Lugares",
        "Lore/Lug*",
        "Lore/Lugares",
        "[DM]*",  # not one of these letters, but the brackets themselves
        "Zorbelândia # cidade",
        "/",
    ],
)
def test_a_line_leaves_out_only_what_it_names(make_core, vault, tmp_path, line):
    notes = {"Lore/Lugares/Zorbelândia.md", "Lore/Lugares/Dama.md"}
    for path in notes:
        add_note(vault, path)
    excluded = tmp_path / "fora.txt"
    excluded.write_text(line, encoding="utf-8")

    assert notes_of(make_core(excluded_notes=excluded)) == FIXTURE_NOTES | notes


def test_brackets_in_a_line_are_the_ones_of_the_title(make_core, vault, tmp_path):
    add_note(vault, "Lore/[DM] Segredos.md")
    excluded = tmp_path / "fora.txt"
    excluded.write_text("[DM]*", encoding="utf-8")

    assert notes_of(make_core(excluded_notes=excluded)) == FIXTURE_NOTES


@pytest.mark.parametrize("content", [None, "Zorbelândia".encode("cp1252")])
def test_a_list_that_cannot_be_read_is_refused_with_its_path(
    make_core, tmp_path, content
):
    path = tmp_path / "fora.txt"
    if content:
        path.write_bytes(content)

    with pytest.raises(TibiusError, match="fora.txt"):
        make_core(excluded_notes=path).read_lexicon()


def test_a_vault_without_the_folder_of_the_terms_stops_before_the_work(
    make_core, recording, vault
):
    (vault / "Lore").rename(vault / "Mundo")
    transcriber = ScriptedTranscriber("o Belkin saiu")
    core = make_core(transcriber)

    with pytest.raises(TibiusError, match="Lore"):
        finished_job(core, recording)

    assert transcriber.calls == 0


def test_a_folder_that_cannot_be_read_stops_before_the_work(
    make_core, recording, vault, monkeypatch
):
    add_note(vault, "Lore/Lugares/Zorbelândia.md")
    real_scandir = os.scandir

    def refuse(path):
        if Path(path).name == "Lugares":
            raise PermissionError("sem acesso a Lugares")
        return real_scandir(path)

    monkeypatch.setattr(os, "scandir", refuse)
    transcriber = ScriptedTranscriber("o Belkin saiu")

    with pytest.raises(PermissionError, match="Lugares"):
        finished_job(make_core(transcriber), recording)

    assert transcriber.calls == 0


def test_no_file_of_the_vault_is_changed(make_core, recording, vault):
    for title in ("Belkin", "ShadycreekRun", "O Tri-Pináculo (Tri-Spires)", "NPCs"):
        add_note(vault, f"Lore/{title}.md")

    def state():
        return {
            path: (path.stat().st_mtime_ns, path.is_file() and path.read_bytes())
            for path in vault.rglob("*")
        }

    before = state()
    core = make_core(ScriptedTranscriber("o Belkian saiu"))

    finished_job(core, recording)
    core.read_lexicon()

    assert state() == before
