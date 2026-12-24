"""Acquire pinned documents and build the private index."""
import argparse
import json
from pathlib import Path

from .corpus import acquire
from .store import Store


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["acquire", "index", "bootstrap", "verify"])
    parser.add_argument("--root", default=Path(".rag"), type=Path)
    parser.add_argument("--ocr", action="store_true")
    args = parser.parse_args()
    lock = Path("data/manifest.json")
    if args.action in ("acquire", "bootstrap"):
        items = acquire(args.root, Path("data/sources.json"), lock)
        for item in items:
            print(item["id"], item["status"], item.get("error", ""), flush=True)
        if any(item["status"] == "excluded" for item in items):
            raise SystemExit("One or more official documents are unavailable or differ from the pinned manifest")
    if args.action in ("index", "bootstrap"):
        index(args.root, lock, args.ocr)
    if args.action == "verify":
        database = Store(args.root / "vault.sqlite3")
        docs = database.documents()
        manifest = json.loads(lock.read_text(encoding="utf8"))
        if {(d["id"], d["sha256"]) for d in docs} != {(d["id"], d["sha256"]) for d in manifest}:
            raise SystemExit("Index document inventory differs from publisher manifest")
        for strategy in ("fixed", "structure", "table"):
            chunks = database.chunks(strategy)
            assert len(chunks) == sum(d["chunks"][strategy] for d in docs)
            print(strategy, len(chunks), flush=True)
        print(len(docs), "verified documents")


def index(root, lock, ocr):
    from hashlib import sha256
    store = Store(root / "vault.sqlite3")
    for item in json.loads(lock.read_text(encoding="utf8")):
        if item["status"] != "verified PDF":
            continue
        raw = (root / "downloads" / item["file"]).read_bytes()
        if sha256(raw).hexdigest() != item["sha256"]:
            raise SystemExit("Document checksum mismatch: " + item["id"])
        metadata = store.ingest(raw, item["file"], item, ocr=ocr)
        print(item["id"], metadata["status"], metadata["chunks"],
              "duplicate" if metadata.get("duplicate") else "", flush=True)


if __name__ == "__main__":
    main()
