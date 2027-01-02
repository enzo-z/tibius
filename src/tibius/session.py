"""The session being transcribed: its number and who was there."""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from tibius.errors import TibiusError

# The word as it is written in the archive, in either language and with its slips.
_NUMBERED = re.compile(r"(?<![a-z])ses+(?:ion|ao)[\W_]{0,3}([0-9]{1,3})(?![0-9])")
_DAY, _MONTH = r"(?:0?[1-9]|[12][0-9]|3[01])", r"(?:0?[1-9]|1[0-2])"
# Those with a whole year go first: "12-10-05-2026" is a 12 followed by a date.
_DATES = (
    re.compile(rf"(?<![0-9])[0-9]{{4}}([-._]){_MONTH}\1{_DAY}(?![0-9])"),
    re.compile(rf"(?<![0-9]){_DAY}([-._]){_MONTH}\1[0-9]{{4}}(?![0-9])"),
    re.compile(rf"(?<![0-9]){_DAY}([-._]){_MONTH}\1[0-9]{{2}}(?![0-9])"),
)

_LONGEST_NAME = 80
# What Unicode says to show as nothing (Default_Ignorable_Code_Point, which Python does
# not tell), and the blank of braille.
_INVISIBLE = re.compile(
    "[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f"
    "\u202a-\u202e\u2060-\u206f\u2800\u3164\ufe00-\ufe0f\ufeff\uffa0\ufff0-\ufff8"
    "\U0001bca0-\U0001bca3\U0001d173-\U0001d17a\U000e0000-\U000e0fff]"
)


@dataclass(frozen=True)
class Session:
    """Who was there is told by name: `present` and `absent` are usual participants.

    The names are not checked here, or a stricter rule would refuse what is already kept:
    `clean_name` is for those that the user gives.
    """

    number: int
    present: tuple[str, ...]
    absent: tuple[str, ...] = ()
    guests: tuple[str, ...] = ()

    def __post_init__(self):
        if self.number < 0:
            raise TibiusError("O número da sessão não pode ser negativo.")
        if not self.present and not self.guests:
            raise TibiusError("Diga quem estava na sessão: marque ao menos uma pessoa.")
        known: set[str] = set()
        for name in (*self.present, *self.absent, *self.guests):
            if name.casefold() in known:
                raise TibiusError(f'"{name}" aparece mais de uma vez na presença.')
            known.add(name.casefold())

    @property
    def participants(self) -> int:
        """How many people were in the session."""
        return len(self.present) + len(self.guests)


@dataclass(frozen=True)
class Suggestion:
    """What the names of the recordings tell. They may disagree, and then none is chosen."""

    number: int | None
    found: tuple[int, ...]


def suggest_session(names: Iterable[str]) -> Suggestion:
    found = tuple(sorted({number for name in names for number in _numbers_in(name)}))
    return Suggestion(found[0] if len(found) == 1 else None, found)


def parse_session_number(text: str) -> int:
    if not text.strip():
        raise TibiusError("Informe o número da sessão.")
    if not re.fullmatch("[0-9]{1,4}", text.strip()):
        raise TibiusError(
            f'Número de sessão inválido: "{text}". Use só algarismos, como 37.'
        )
    return int(text)


def plain_name(name: str) -> str:
    """The same for all the names that look the same, except for capital letters."""
    visible = unicodedata.normalize("NFC", _INVISIBLE.sub("", name))
    return " ".join(visible.split())


def clean_name(name: str) -> str:
    """The name of a person as it looks, refused if it could not be read."""
    cleaned = plain_name(name)
    if not any(character.isalnum() for character in cleaned):
        raise TibiusError("Escreva o nome da pessoa, com ao menos uma letra.")
    if any(unicodedata.category(character) in ("Cc", "Cs") for character in cleaned):
        raise TibiusError(
            f"O nome {ascii(cleaned)[:100]} tem caracteres que não aparecem na tela. "
            "Apague-o e digite de novo."
        )
    if len(cleaned) > _LONGEST_NAME:
        raise TibiusError(
            f'O nome "{cleaned[:30]}…" tem {len(cleaned)} caracteres, e o máximo é '
            f"{_LONGEST_NAME}. Encurte-o."
        )
    return cleaned


def _numbers_in(name: str) -> set[int]:
    decomposed = unicodedata.normalize("NFKD", name.casefold())
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    for date in _DATES:
        plain = date.sub(" / ", plain)
    return {int(number) for number in _NUMBERED.findall(plain)}
