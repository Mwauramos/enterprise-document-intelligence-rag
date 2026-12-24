"""Prepare and serve only checksum-pinned public-domain archival documents."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.parse import urlsplit

from rag.store import Store

MANIFEST = Path("data/demo_manifest.json")
ARCHIVES = {"www.archives.gov", "tile.loc.gov"}


def public_url(value):
    parts = urlsplit(value)
    return parts.scheme == "https" and parts.netloc in ARCHIVES


class ArchiveRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not public_url(newurl):
            raise ValueError("Unexpected archive redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def input_manifest():
    entries = json.loads(MANIFEST.read_text(encoding="utf8"))
    if any(not public_url(d["url"]) or d["file"] != d["id"] + ".pdf" for d in entries):
        raise ValueError("Invalid archive manifest")
    return entries


def read_asset(folder, document):
    with (folder / document["file"]).open("rb") as source:
        raw = source.read(document["bytes"] + 1)
    if len(raw) != document["bytes"] or sha256(raw).hexdigest() != document["sha256"]:
        raise ValueError("Demo document differs from allowlist: " + document["id"])
    return raw


def acquire(folder):
    folder.mkdir(parents=True, exist_ok=True)
    opener = build_opener(ArchiveRedirect())
    for entry in input_manifest():
        target = folder / entry["file"]
        if not target.exists():
            with opener.open(Request(entry["url"], headers={"User-Agent":"Document-Intelligence-Research/1.0"}), timeout=90) as response:
                raw = response.read(entry["bytes"] + 1)
            if len(raw) != entry["bytes"] or sha256(raw).hexdigest() != entry["sha256"]:
                raise ValueError("Publisher bytes changed")
            with target.open("xb") as file:
                file.write(raw)
        read_asset(folder, entry)
        print(entry["id"], "verified", flush=True)


def build_vault(assets, directory):
    store = Store(directory / "vault.sqlite3")
    if store.documents():
        raise ValueError("Demo requires a fresh vault")
    entries = input_manifest()
    for document in entries:
        data = read_asset(assets, document)
        result = store.ingest(data, document["file"], document, ocr=document["ocr"])
        if result["status"] != "indexed" and document.get("require_indexed", True):
            raise ValueError("Demo document failed to index: " + document["id"])
    approved = {(row["id"], row["sha256"]) for row in entries}
    if {(row["id"], row["sha256"]) for row in store.documents()} != approved:
        raise ValueError("Demo vault did not match the approved corpus")
    return store


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["acquire", "serve"])
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--container", action="store_true", help="Bind within Docker; publish only a loopback port for local review")
    args = parser.parse_args()
    if args.action == "acquire":
        acquire(args.assets)
        return
    with TemporaryDirectory() as folder:
        build_vault(args.assets, Path(folder))
        environment = {key: value for key, value in os.environ.items()
                       if not key.startswith(("RAG_PROVIDER_", "RAG_ADMIN_", "RAG_READ_", "RAG_CROSS_"))}
        environment.update(RAG_DEMO="1", RAG_ROOT=folder, RAG_UI_UPLOAD="0")
        subprocess.run([sys.executable, "-m", "streamlit", "run", "app.py",
                        "--server.address=" + ("0.0.0.0" if args.container else "127.0.0.1")],
                       env=environment, check=True)


if __name__ == "__main__":
    main()
