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


def names_of_each_term():
    path = PROJECT / "src" / "tibius" / "data" / "lexicon.json"
    for term in json.loads(path.read_text(encoding="utf-8"))["terms"]:
        yield {
            *term["forms"].values(),
            *term.get("kept", []),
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
