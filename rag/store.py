"""Local transactional vault. The database and native originals are private."""
import json
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from datetime import datetime, timezone

from .parsers import extract, safe_name
from .types import Chunk


def digest(value):
    return sha256(value if isinstance(value, bytes) else value.encode()).hexdigest()


def chunk_document(blocks, metadata, strategy="table", size=180, overlap=30):
    if strategy not in {"fixed", "structure", "table"} or not 20 <= size <= 1000 or not 0 <= overlap < size:
        raise ValueError("Invalid chunking strategy or window")
    groups = {}
    if strategy == "fixed":
        for block in blocks:
            groups.setdefault((block.location, "", "text"), []).append(block.text)
    elif strategy == "structure":
        for block in blocks:
            groups.setdefault((block.location, block.section, block.kind), []).append(block.text)
    else:
        groups = {(block.location, block.section, block.kind, i): [block.text] for i, block in enumerate(blocks)}
    seen = set()
    for key, parts in groups.items():
        location, section, kind = key[:3]
        words = " ".join(parts).split()
        for start in range(0, len(words), size - overlap):
            value = " ".join(words[start:start + size])
            checksum = digest(value)
            identifier = digest(json.dumps([metadata["id"], metadata["version"], strategy, location, section, kind, checksum]))
            if identifier not in seen:
                seen.add(identifier)
                yield Chunk(identifier, metadata["id"], metadata["version"], metadata["title"],
                            metadata.get("publication_year") or metadata.get("survey_year") or 0,
                            metadata.get("publisher", ""), metadata.get("url", ""), location, section, kind, checksum, value)
            if start + size >= len(words):
                break


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT, version TEXT, checksum TEXT, metadata TEXT, raw BLOB,
                    PRIMARY KEY (id, version), UNIQUE(checksum)
                );
                CREATE TABLE IF NOT EXISTS chunks (
                    id TEXT PRIMARY KEY, document TEXT, version TEXT, strategy TEXT, body TEXT,
                    FOREIGN KEY(document, version) REFERENCES documents(id,version) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS events (timestamp TEXT, event TEXT, status TEXT, milliseconds REAL);
                CREATE INDEX IF NOT EXISTS ix_chunks_document ON chunks(document,version,strategy);
            """)

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path, timeout=15)
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                yield connection
        finally:
            connection.close()

    def ingest(self, raw, name, metadata=None, *, ocr=False, strategies=("fixed", "structure", "table")):
        name = safe_name(name)
        checksum = digest(raw)
        with self.connect() as db:
            known = db.execute("SELECT metadata FROM documents WHERE checksum=?", (checksum,)).fetchone()
            if known:
                return {**json.loads(known[0]), "duplicate": True}
        meta = dict(metadata or {})
        doc_id = meta.get("id") or re.sub(r"[^a-z0-9]+", "-", Path(name).stem.lower()).strip("-")[:60] or "local-" + checksum[:12]
        if not re.fullmatch(r"[a-z0-9-]{1,64}", doc_id):
            raise ValueError("Invalid document ID")
        meta.update(id=doc_id, version=checksum[:16], sha256=checksum, bytes=len(raw), file=name,
                    title=meta.get("title", Path(name).stem), format=Path(name).suffix[1:].lower())
        meta.setdefault("type", "local upload")
        blocks, warnings = extract(raw, name, document_id=doc_id, ocr=ocr)
        meta["warnings"] = warnings
        meta["status"] = "indexed" if blocks else "unreadable"
        if name.lower().endswith(".pdf") and not meta.get("page_count"):
            from .corpus import PDF_LOCK
            import pypdfium2
            with PDF_LOCK, pypdfium2.PdfDocument(raw) as pdf:
                meta["page_count"] = len(pdf)
        all_chunks = [(strategy, list(chunk_document(blocks, meta, strategy))) for strategy in strategies]
        meta["chunks"] = {strategy: len(chunks) for strategy, chunks in all_chunks}
        with self.connect() as db:
            result = db.execute("INSERT OR IGNORE INTO documents VALUES (?,?,?,?,?)",
                                (doc_id, meta["version"], checksum, json.dumps(meta), raw))
            if result.rowcount:
                for strategy, chunks in all_chunks:
                    self.insert_chunks(db, chunks, strategy)
            else:
                known = db.execute("SELECT metadata FROM documents WHERE checksum=?", (checksum,)).fetchone()
                return {**json.loads(known[0]), "duplicate": True}
        return meta

    @staticmethod
    def insert_chunks(db, chunks, strategy):
        db.executemany("INSERT INTO chunks VALUES (?,?,?,?,?)",
                       ((c.id, c.document, c.version, strategy, json.dumps(asdict(c))) for c in chunks))

    def documents(self):
        with self.connect() as db:
            return [json.loads(row[0]) for row in db.execute("SELECT metadata FROM documents ORDER BY id, version")]

    def chunks(self, strategy="table"):
        with self.connect() as db:
            return [Chunk(**json.loads(row[0])) for row in db.execute("SELECT body FROM chunks WHERE strategy=? ORDER BY document,version,id", (strategy,))]

    def source(self, chunk_id):
        with self.connect() as db:
            row = db.execute("SELECT body FROM chunks WHERE id=?", (chunk_id,)).fetchone()
        return Chunk(**json.loads(row[0])) if row else None

    def delete(self, doc_id, version):
        with self.connect() as db:
            return bool(db.execute("DELETE FROM documents WHERE id=? AND version=?", (doc_id, version)).rowcount)

    def reindex(self, doc_id, version, strategy, size, overlap, *, ocr=False):
        with self.connect() as db:
            row = db.execute("SELECT metadata,raw FROM documents WHERE id=? AND version=?", (doc_id, version)).fetchone()
        if not row:
            raise KeyError(doc_id)
        meta = json.loads(row[0])
        blocks, warnings = extract(row[1], meta["file"], document_id=doc_id, ocr=ocr)
        chunks = list(chunk_document(blocks, meta, strategy, size, overlap))
        meta["chunks"][strategy] = len(chunks)
        meta["warnings"] = warnings
        with self.connect() as db:
            if not db.execute("UPDATE documents SET metadata=? WHERE id=? AND version=?", (json.dumps(meta), doc_id, version)).rowcount:
                raise KeyError(doc_id)
            db.execute("DELETE FROM chunks WHERE document=? AND version=? AND strategy=?", (doc_id, version, strategy))
            self.insert_chunks(db, chunks, strategy)
        return meta

    def event(self, name, status, ms):
        with self.connect() as db:
            db.execute("INSERT INTO events VALUES (?,?,?,?)", (datetime.now(timezone.utc).isoformat(), name, status, ms))

    def events(self):
        with self.connect() as db:
            rows = db.execute("SELECT event,status,milliseconds FROM events ORDER BY rowid DESC LIMIT 500").fetchall()
        return [dict(event=name, status=status, milliseconds=ms) for name, status, ms in rows]
