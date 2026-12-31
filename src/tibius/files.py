"""Writing files so that an interruption never leaves half of one."""

import hashlib
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def replacing(target: Path) -> Iterator[Path]:
    """Give a temporary path to write; it takes the final name only when complete."""
    partial = target.with_name(f".{target.name}.tmp")
    try:
        yield partial
        with open(partial, "r+b") as file:
            os.fsync(file.fileno())
        os.replace(partial, target)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise


def write_whole(target: Path, content: bytes) -> None:
    with replacing(target) as partial:
        partial.write_bytes(content)


def digest(path: Path) -> str | None:
    """SHA-256 of the file, or None when it does not exist."""
    if not path.is_file():
        return None
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()
