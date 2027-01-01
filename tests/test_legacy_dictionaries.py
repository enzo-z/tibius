"""Nothing of the old dictionaries was lost on the way to the lexicon.

Reads the old files and the published lists as text, without the code that uses the
lexicon.
"""

import ast
import json
import re
from collections import defaultdict
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
CONFLICTS = PROJECT / "docs" / "lexico-conflitos.md"
DISCARDS = PROJECT / "docs" / "lexico-descartes.md"


def old_entries():
    """Every pair and every prompt name, as (dictionary, key, value or None)."""
    for path in sorted((PROJECT / "legado").glob("*/dicionarios/*.py")):
        dictionary = f"{path.parts[-3]}/{path.stem}"
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Dict):
                for key, value in zip(node.keys, node.values, strict=True):
                    yield dictionary, key.value, value.value
            elif isinstance(node, ast.List) and path.stem != "__init__":
                for name in node.elts:
                    yield dictionary, name.value, None


def table_rows(document):
    """The texts between backticks in each row of the tables of a document."""
    lines = document.read_text(encoding="utf-8").splitlines()
    return [re.findall(r"`([^`]+)`", line) for line in lines if line.startswith("|")]


def lexicon_terms():
    path = PROJECT / "src" / "tibius" / "data" / "lexicon.json"
    return json.loads(path.read_text(encoding="utf-8"))["terms"]


def names_of_each_term():
    for term in lexicon_terms():
        yield {
            *term["forms"].values(),
            *term.get("accepted", []),
            *term.get("variants", {}),
        }


def test_every_old_entry_is_in_the_lexicon_or_in_a_list_that_explains_it():
    entries = list(old_entries())
    # counted by hand with a text search in the old files
    assert len({dictionary for dictionary, _, _ in entries}) == 5
    assert len(entries) == 2410
    terms = list(names_of_each_term())
    explained = [set(row) for row in table_rows(CONFLICTS) + table_rows(DISCARDS)]

    lost = {
        (key, value)
        for _, key, value in entries
        if not any({key, value or key} <= names for names in terms + explained)
    }

    assert lost == set()


def test_every_discard_names_an_old_entry_and_its_reason():
    entries = set(old_entries())
    lines = DISCARDS.read_text(encoding="utf-8").splitlines()
    rows = [line.strip("|").split("|") for line in lines if line.startswith("| `")]

    assert rows
    for key, value, dictionary, reason in rows:
        entry = tuple(cell.strip(" `") for cell in (dictionary, key, value))
        assert entry in entries
        assert reason.strip()


def test_every_key_the_dictionaries_disagree_about_is_listed():
    values = defaultdict(set)
    for _, key, value in old_entries():
        if value is not None:
            values[key.casefold()].add(value)
    listed = {row[0].casefold(): set(row) for row in table_rows(CONFLICTS) if row}

    disagreements = {key: found for key, found in values.items() if len(found) > 1}

    assert len(disagreements) == 14
    missing = {
        key: found
        for key, found in disagreements.items()
        if not found <= listed.get(key, set())
    }
    assert missing == {}


def test_every_other_name_of_a_term_is_listed_with_the_one_in_use():
    """Different keys for one term: comparing the keys of the dictionaries misses it."""
    rows = [set(row) for row in table_rows(CONFLICTS)]
    choices = {
        (name, *term["forms"].values())
        for term in lexicon_terms()
        for name in term.get("accepted", [])
    }

    assert ("Matron of Ravens", "Rainha dos Corvos", "Raven Queen") in choices
    unlisted = {
        name
        for name, *forms in choices
        if not any(name in row and row & set(forms) for row in rows)
    }
    assert unlisted == set()


def test_a_name_replaced_by_the_one_of_another_dictionary_is_listed():
    names = defaultdict(set)
    for dictionary, key, value in old_entries():
        names[dictionary] |= {key, value}
    rows = [set(row) for row in table_rows(CONFLICTS)]

    borrowed = {
        (variant, form)
        for term in lexicon_terms()
        for variant, details in term.get("variants", {}).items()
        for form in [term["forms"][details["lang"]]]
        if any(form in found for found in names.values())
        and any(variant in found and form not in found for found in names.values())
    }

    unlisted = {pair for pair in borrowed if not any(set(pair) <= row for row in rows)}
    assert unlisted == set()


def test_every_variant_enzo_decided_has_his_mark():
    """Without it, the title of a note would prevail over the decision."""
    text = CONFLICTS.read_text(encoding="utf-8")
    section = text.partition("### Decididos pelo Enzo em")[2]
    decided = set(re.findall(r'[`"]([^`"|]+)[`"]', section))
    variants = [
        (text, details["sources"])
        for term in lexicon_terms()
        for text, details in term.get("variants", {}).items()
        if text in decided
    ]

    assert len(variants) > 30
    assert [text for text, sources in variants if "enzo" not in sources] == []
