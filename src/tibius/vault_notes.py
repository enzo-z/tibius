"""The notes of the vault that name terms. Only reads: nothing here writes to a vault."""

import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from tibius.errors import TibiusError

# what the notes of each folder are about, as far as the folder tells
FOLDERS = {"Characters": "character", "Lore": "lore"}
EXCLUDED_NOTES = Path(__file__).resolve().parent / "data" / "notas-fora-do-lexico.txt"


@dataclass(frozen=True)
class Note:
    """`path` is relative to the vault, with "/", exactly as the file is named."""

    path: str

    @property
    def title(self) -> str:
        return PurePosixPath(self.path).stem

    @property
    def category(self) -> str:
        return FOLDERS[self.path.partition("/")[0]]


def read_notes(vault: Path, excluded: Path = EXCLUDED_NOTES) -> list[Note]:
    """The notes about characters and lore, always in the same order.

    `excluded` is a text with the ones that are not terms; the file explains its format.
    """
    rules = _read_rules(excluded)
    notes = []
    for folder in FOLDERS:
        if not (vault / folder).is_dir():
            # going on would undo, without anyone noticing, what the notes correct
            raise TibiusError(
                f"O destino não parece um vault: falta a pasta {vault / folder}, de "
                "onde vêm os termos."
            )
        for parent, _, files in os.walk(vault / folder, onerror=_raise):
            relative = Path(parent).relative_to(vault).as_posix()
            notes += [
                Note(f"{relative}/{file}")
                for file in files
                if file.lower().endswith(".md")
            ]
    kept = [note for note in notes if not _is_excluded(note, rules)]
    return sorted(kept, key=lambda note: note.path)


def _read_rules(path: Path) -> list[re.Pattern[str]]:
    try:
        # Notepad may put a mark at the beginning
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeDecodeError) as error:
        raise TibiusError(
            f"Não foi possível ler a lista de notas que não são termos em {path}. "
            f"Ela precisa ser um texto em UTF-8. Detalhe: {error}"
        ) from error
    rules = [line.strip().replace("\\", "/") for line in lines]
    return [_rule(rule) for rule in rules if not rule.startswith("#")]


def _rule(line: str) -> re.Pattern[str]:
    """Only the asterisk has a special meaning, and it does not go past a folder."""
    place = re.sub(r"^(\.?/)+", "", _plain(line)).removesuffix(".md")
    return re.compile(re.escape(place).replace(r"\*", "[^/]*"))


def _is_excluded(note: Note, rules: list[re.Pattern[str]]) -> bool:
    """By its title, its path, or the name or path of a folder, which ends with "/"."""
    path = PurePosixPath(_plain(note.path))
    folders = [folder for folder in path.parents if folder.name]
    places = [path.stem, str(path.with_suffix(""))]
    places += [f"{place}/" for folder in folders for place in (folder.name, folder)]
    return any(rule.fullmatch(place) for place in places for rule in rules)


def _plain(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _raise(error: OSError) -> None:
    raise error
