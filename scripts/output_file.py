"""Publish complete output files without replacing existing files by default."""

from contextlib import contextmanager
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


@contextmanager
def staged_file(path: Path, replace: bool = False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        yield temporary
        if replace:
            os.replace(temporary, path)
        else:
            os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def save_bytes(path: Path, data: bytes, replace: bool = False) -> None:
    with staged_file(path, replace) as temporary:
        temporary.write_bytes(data)
