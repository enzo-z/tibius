"""The people who usually play, kept only on this machine."""

import json
import threading
from pathlib import Path

from tibius.errors import TibiusError
from tibius.files import write_whole
from tibius.session import clean_name, plain_name

FORMAT_VERSION = 1


class Participants:
    """The usual participants, in the order they were added. They start as none."""

    def __init__(self, work_dir: Path):
        self._path = work_dir / "participants.json"
        self._changing = threading.Lock()
        self._names = self._load()

    @property
    def names(self) -> tuple[str, ...]:
        return self._names

    def add(self, name: str) -> None:
        name = clean_name(name)
        with self._changing:
            known = (plain_name(one).casefold() for one in self._names)
            if name.casefold() in known:
                raise TibiusError(f'"{name}" já está entre os participantes habituais.')
            self._write((*self._names, name))

    def remove(self, name: str) -> None:
        with self._changing:
            self._write(tuple(known for known in self._names if known != name))

    def _write(self, names: tuple[str, ...]) -> None:
        content = {"format_version": FORMAT_VERSION, "participants": names}
        text = json.dumps(content, ensure_ascii=False, indent=2)
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            write_whole(self._path, text.encode("utf-8"))
        except OSError as error:
            raise TibiusError(
                f"Não foi possível gravar os participantes em {self._path}, e a lista "
                "ficou como estava. Verifique o espaço em disco e tente de novo. "
                f"Detalhe: {error}"
            ) from error
        self._names = names

    def _load(self) -> tuple[str, ...]:
        try:
            content = json.loads(self._path.read_text(encoding="utf-8"))
            if content["format_version"] != FORMAT_VERSION:
                raise ValueError(content["format_version"])
            names = content["participants"]
            if type(names) is not list or any(type(name) is not str for name in names):
                raise TypeError(names)
            return tuple(names)
        except FileNotFoundError:
            return ()
        except (OSError, KeyError, TypeError, ValueError) as error:
            raise TibiusError(
                f"Não foi possível ler os participantes em {self._path}: o arquivo está "
                "danificado ou é de outra versão da ferramenta. Ele não foi alterado. "
                "Para começar uma lista nova, renomeie o arquivo."
            ) from error
