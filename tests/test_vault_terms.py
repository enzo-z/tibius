"""The notes of the vault as terms, seen through the core interface."""

import json
import os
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
    """Without the note, "Belkin Torto" has a variant of Belkian in it."""
    transcriber = ScriptedTranscriber("o Belkin Torto chegou")
    core = make_core(transcriber)
    assert corrected(core, recording) == ["o Belkian Torto chegou"]

    add_note(vault, "Characters/NPCs/Belkin Torto.md")

    # the same core, as the queue keeps it, and the same recording
    assert corrected(core, recording) == ["o Belkin Torto chegou"]
    assert transcriber.calls == 1
    term = term_named(core.read_lexicon(), "Belkin Torto")
    assert term.note == "Characters/NPCs/Belkin Torto.md"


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

    lexicon = make_core().read_lexicon()

    assert term_named(lexicon, "Revelia").forms == {"pt": "Revelia", "en": "Revelry"}
    assert term_named(lexicon, "Revelia").note is None
    assert term_named(lexicon, "Zadash").note is None
    assert term_named(lexicon, "Mira Sunspear").forms == {"any": "Mira Sunspear"}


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


def test_a_long_name_with_one_letter_changed_is_the_same_name(
    make_core, recording, vault
):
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


def test_enzo_prevails_over_a_title_with_one_letter_changed(
    make_core, recording, vault
):
    add_note(vault, "Characters/Laxus Zentaren.md")
    core = make_core(ScriptedTranscriber("Laxus Zentaren e Laxus Zentarin"))

    assert corrected(core, recording) == ["Laxus Zentarin e Laxus Zentarin"]
    term = term_named(core.read_lexicon(), "Laxus Zentarin")
    assert term.note == "Characters/Laxus Zentaren.md"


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


def test_only_the_case_of_the_form_follows_the_title(make_core, vault):
    add_note(vault, "Lore/Luxon beacon.md")
    add_note(vault, "Lore/Myriad.md")

    lexicon = make_core().read_lexicon()

    # decided by Enzo, so it stays; the other is already written as the title
    assert term_named(lexicon, "Luxon Beacon").note == "Lore/Luxon beacon.md"
    assert [texts[0][0] for texts, _ in listed(lexicon)] == ["Luxon beacon"]


def test_the_divergences_of_the_campaign_tell_their_sources(make_core, vault):
    campaign = "transcriber/dicionarios_campanha"
    for title in ("Siif Duthar", "Siif", "ShadycreekRun", "Belkiam", "O Viajante"):
        add_note(vault, f"Characters/{title}.md")

    lexicon = make_core().read_lexicon()

    assert sorted(listed(lexicon)) == [
        (
            [("Belkiam", "vault/Characters/Belkiam.md"), ("Belkian", campaign)],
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


@pytest.mark.parametrize(
    ("title", "heard", "written", "doubts"),
    [
        # the title takes from the doubt a name that is also of a note
        ("Caio", "o Caio e o Belkin", "o Caio e o Belkian", []),
        # Enzo decided that it is a doubt between three terms
        ("Tifani", "a Tifani", "a Tifani", ["Tifani"]),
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
    assert core.read_lexicon().divergences


def test_a_note_named_as_a_variant_of_a_term_with_its_own_note_is_another_term(
    make_core, recording, vault
):
    add_note(vault, "Characters/Belkin.md")
    add_note(vault, "Characters/Belkian.md")
    core = make_core(ScriptedTranscriber("Belkin, Belkian e Belkyan"))

    assert corrected(core, recording) == ["Belkin, Belkian e Belkian"]
    lexicon = core.read_lexicon()
    assert term_named(lexicon, "Belkin").note == "Characters/Belkin.md"
    assert term_named(lexicon, "Belkian").note == "Characters/Belkian.md"


def test_no_title_leaves_a_name_right_and_wrong(make_core, vault):
    """The base lexicon refuses it, because the variant would never be replaced."""
    base = Lexicon.load()
    right = [n for t in base.terms for n in (*t.forms.values(), *t.accepted)]
    wrong = [v.text for t in base.terms for v in t.variants]
    unusual = ["---", "()", "(Zadash)", ", o Breve", "O", "35", "Foo (Bar", "A (O)"]
    for position, title in enumerate([*wrong, *right[:200], *unusual]):
        add_note(vault, f"Lore/{position}/{title}.md")
        add_note(vault, f"Characters/{position}/O {title} ({title}).md")

    lexicon = make_core().read_lexicon()

    variants = [v.text for term in lexicon.terms for v in term.variants]
    assert [name for name in variants if lexicon.knows(name)] == []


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
