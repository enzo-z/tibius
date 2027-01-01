"""The only module that writes to the vault."""

import hashlib
import json
from pathlib import Path

from tibius.errors import TibiusError
from tibius.files import digest, write_whole


def read_forbidden_vault(config: Path) -> Path:
    """The real vault, which is read-only during development."""
    try:
        vault = Path(json.loads(config.read_text(encoding="utf-8"))["vault_real"])
    except (OSError, ValueError, KeyError, TypeError):
        vault = None
    if vault is None or not vault.is_absolute():
        raise TibiusError(
            f"Não foi possível saber qual é o vault real em {config}. "
            "Sem isso, nada é publicado."
        )
    return vault


class Publisher:
    def __init__(self, vault: Path, forbidden_vault: Path):
        self.vault = vault
        self._folder = vault / "Sessions"
        self._forbidden_vault = forbidden_vault
        self._check_folder()

    def publish(
        self, name: str, text: str, last_published: str | None
    ) -> tuple[Path, str]:
        """Write the note and return its path and digest.

        `last_published` is the digest of the note as this tool last wrote it. A note
        with any other content may be the user's and is left alone.
        """
        self._check_folder()
        target = self._folder / name
        content = text.encode("utf-8")
        new = hashlib.sha256(content).hexdigest()
        current = digest(target)
        if current != new:
            if target.exists() and current != last_published:
                raise TibiusError(
                    f"Já existe uma nota em {target}, e ela não corresponde à última "
                    "publicação registrada deste trecho, por isso não foi alterada. "
                    "Ela pode ter sido editada, ser de outra gravação com o mesmo nome "
                    "ou ter sobrado de uma publicação interrompida. Renomeie ou mova a "
                    "nota e publique de novo."
                )
            write_whole(target, content)
        return target, new

    def check_work_folder(self, folder: Path) -> None:
        """Refuse to keep checkpoints and audio in the real vault. It need not exist."""
        if self._in_forbidden_vault(folder):
            raise TibiusError(
                f"A pasta de trabalho {folder} fica no vault real, que é somente "
                "leitura durante o desenvolvimento. Escolha uma pasta fora dele."
            )

    def _check_folder(self) -> None:
        if self._in_forbidden_vault(self._folder):
            raise TibiusError(
                "Publicação recusada: o destino fica no vault real, que é "
                "somente leitura durante o desenvolvimento."
            )
        if not self._folder.is_dir():
            raise TibiusError(
                f"O destino não parece um vault: falta a pasta {self._folder}"
            )

    def _in_forbidden_vault(self, folder: Path) -> bool:
        if not self._forbidden_vault.is_dir():
            raise TibiusError(
                f"O vault real não está em {self._forbidden_vault}, como diz a "
                "configuração. Sem saber onde ele fica, nada é gravado."
            )
        # compares the folders themselves, since one folder can be written in many ways
        folder = folder.resolve()
        return any(
            ancestor.exists() and ancestor.samefile(self._forbidden_vault)
            for ancestor in (folder, *folder.parents)
        )
