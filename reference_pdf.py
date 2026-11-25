"""Local copies of reference PDFs, indexed by section and content fingerprint."""

import hashlib
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path


class ReferencePDFs:
    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        self.catalog = self.folder / "catalog.sqlite3"

    def list_books(self, section):
        """Return (digest, original filename) pairs for this reference section."""
        if not self.catalog.exists():
            return []
        with closing(sqlite3.connect(self.catalog)) as db:
            self._setup(db)
            return db.execute(
                "SELECT digest, name FROM books WHERE section=? ORDER BY name COLLATE NOCASE, digest",
                (section,),
            ).fetchall()

    @staticmethod
    def _setup(db):
        db.execute("""CREATE TABLE IF NOT EXISTS books (
            section TEXT NOT NULL, digest TEXT NOT NULL, name TEXT NOT NULL,
            PRIMARY KEY(section, digest)
        )""")

    def add(self, section, source):
        """Copy and index one PDF. A renamed copy in the same section is idempotent."""
        source = Path(source)
        if source.suffix.lower() != ".pdf" or not source.is_file():
            raise ValueError("请选择可读取的 .pdf 文件。")
        self.folder.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.folder, suffix=".part", delete=False) as stage:
            staging = Path(stage.name)
        try:
            checksum = hashlib.sha256()
            with source.open("rb") as original, staging.open("wb") as output:
                prefix = original.read(16)
                if not re.match(rb"%PDF-\d+\.\d+\b", prefix):
                    raise ValueError("文件缺少有效的 PDF 标头。")
                original.seek(0)
                for block in iter(lambda: original.read(1024 * 1024), b""):
                    output.write(block)
                    checksum.update(block)
            # An intact PDF ends with a pointer to its latest cross-reference section.
            with staging.open("rb") as copied:
                size = copied.seek(0, os.SEEK_END)
                copied.seek(max(0, size - 8192))
                footer = re.search(rb"startxref\s+(\d+)\s+%%EOF\s*\Z", copied.read())
                if not footer or int(footer[1]) >= size:
                    raise ValueError("PDF 文件不完整，请重新选择或下载原文件。")
            digest = checksum.hexdigest()
            target = self.folder / (digest + ".pdf")
            with closing(sqlite3.connect(self.catalog)) as db, db:
                self._setup(db)
                db.execute("BEGIN IMMEDIATE")
                if target.is_symlink():
                    raise ValueError("资料目录中的 PDF 路径异常。")
                # Names supplied by the user are display text, never destination paths.
                if not target.is_file() or target.stat().st_size != size:
                    os.replace(staging, target)
                added = db.execute(
                    "INSERT OR IGNORE INTO books(section, digest, name) VALUES (?, ?, ?)",
                    (section, digest, source.name),
                ).rowcount
            return digest, bool(added)
        finally:
            staging.unlink(missing_ok=True)

    def remove(self, section, digest):
        if not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("无效的 PDF 资料编号。")
        if not self.catalog.exists():
            return
        with closing(sqlite3.connect(self.catalog)) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute("SELECT name FROM books WHERE section=? AND digest=?",
                                 (section, digest)).fetchone()
                if row is None:
                    return
                db.execute("DELETE FROM books WHERE section=? AND digest=?", (section, digest))
            # Check again under a write lock: another window may have reimported the PDF.
            error = None
            with db:
                db.execute("BEGIN IMMEDIATE")
                if not db.execute("SELECT 1 FROM books WHERE digest=?", (digest,)).fetchone():
                    try:
                        (self.folder / (digest + ".pdf")).unlink(missing_ok=True)
                    except OSError as exc:
                        db.execute("INSERT INTO books(section,digest,name) VALUES(?,?,?)",
                                   (section, digest, row[0]))
                        error = exc
            if error:
                raise error

    def open(self, digest):
        if not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("无效的 PDF 资料编号。")
        target = self.folder / (digest + ".pdf")
        if target.is_symlink() or not target.is_file():
            raise FileNotFoundError("找不到此 PDF 的本地副本，请重新导入原文件。")
        if sys.platform == "win32":
            os.startfile(target, "open")
        else:
            viewer = "open" if sys.platform == "darwin" else "xdg-open"
            subprocess.Popen([viewer, str(target)])
