"""Content-addressed G-code, with one atomic booking journal per printer."""

import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path

from .gcode import metadata

LIMIT = 100 * 1024 * 1024
IDENT = re.compile(r"[a-f0-9]{64}")


def _flush(directory: Path):
    if os.name != "posix":
        return
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic(path: Path, data: dict):
    with tempfile.NamedTemporaryFile(
        mode="w", dir=path.parent, encoding="utf-8", delete=False
    ) as handle:
        temp = Path(handle.name)
        try:
            json.dump(data, handle, ensure_ascii=False, allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            handle.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
        _flush(path.parent)
    finally:
        temp.unlink(missing_ok=True)


class Archive:
    def __init__(self, root):
        self.root = Path(root)
        self.files = self.root / "gcode"
        self.booking = self.root / "reservation.json"

    def initialize(self):
        return self.read_state()[0]

    def read_state(self):
        for d in (self.root.parent, self.root, self.files):
            if d.is_symlink():
                raise ValueError("Invalid archive path.")
            d.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.booking.is_symlink():
            raise ValueError("Invalid booking path.")
        if not self.booking.exists():
            return None, [], []
        data = json.loads(self.booking.read_text(encoding="utf-8"))
        if data.get("schema") not in (1, 2):
            raise ValueError("Unsupported booking format.")
        return data["job"], data.get("queue", []), data.get("history", [])

    def save(self, job, queue=(), history=()):
        atomic(self.booking, {"schema": 2, "job": job, "queue": queue, "history": history})

    def path(self, ident, extension=".gcode"):
        if not isinstance(ident, str) or not IDENT.fullmatch(ident):
            raise ValueError("Invalid file identifier.")
        dest = self.files / (ident + extension)
        if dest.is_symlink():
            raise ValueError("Symbolic links are not allowed.")
        return dest

    def get(self, ident):
        p = self.path(ident)
        meta = self.path(ident, ".json")
        if not p.is_file() or not meta.is_file():
            raise ValueError("File not found.")
        info = json.loads(meta.read_text(encoding="utf-8"))
        if info["id"] != ident or p.stat().st_size != info["size"]:
            raise ValueError("Invalid index or file size.")
        return info

    def check(self, ident):
        item = self.get(ident)
        with self.path(ident).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != ident:
                raise ValueError("File integrity check failed.")
        return item

    def list(self):
        return sorted(
            [self.get(p.stem) for p in self.files.glob("*.json") if IDENT.fullmatch(p.stem)],
            key=lambda x: x["saved"],
            reverse=True,
        )

    def import_file(self, path):
        src = Path(path)
        if not re.fullmatch(r"[\w .()+-]{1,150}\.gcode", src.name, re.I) or src.is_symlink():
            raise ValueError("Choose a simple .gcode filename.")
        size = src.stat().st_size
        if not 0 < size <= LIMIT:
            raise ValueError("File must be between 1 byte and 100 MiB.")
        with tempfile.NamedTemporaryFile(dir=self.files, delete=False) as dst:
            temp = Path(dst.name)
        try:
            sha = hashlib.sha256()
            with src.open("rb") as f, temp.open("wb") as out:
                while block := f.read(1024 * 1024):
                    if out.tell() + len(block) > LIMIT:
                        raise ValueError("File too large.")
                    sha.update(block)
                    out.write(block)
                if out.tell() != size:
                    raise ValueError("Incomplete read.")
                out.flush()
                os.fsync(out.fileno())
            ident = sha.hexdigest()
            dest = self.path(ident)
            meta = self.path(ident, ".json")
            if meta.is_file():
                return self.check(ident)
            with temp.open("rb") as f:
                head = f.read(1024 * 1024)
                f.seek(max(f.tell(), size - 1024 * 1024))
                item = metadata(head, f.read())
            item.update(id=ident, name=src.stem + ".gcode", size=size, saved=int(time.time()))
            os.replace(temp, dest)
            atomic(meta, item)
            return item
        finally:
            temp.unlink(missing_ok=True)

    def remove(self, ident):
        self.get(ident)
        self.path(ident, ".json").unlink()
        self.path(ident).unlink()
        _flush(self.files)
