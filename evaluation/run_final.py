"""Score the frozen configuration once on previously unseen source documents."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import platform
from time import perf_counter

import sklearn

from rag.corpus import acquire
from rag.evaluate import benchmark, evaluate
from rag.search import SEARCH_VERSION, SearchIndex
from rag.answer import PROMPT_VERSION
from rag.store import Store


def hash_bytes(path):
    return sha256(path.read_bytes()).hexdigest()


def run(root, output, offline=False):
    config_path = Path("evaluation/frozen_config.json")
    config = json.loads(config_path.read_text(encoding="utf8"))
    for filename, expected in config["source_sha256"].items():
        if hash_bytes(Path(filename)) != expected:
            raise ValueError("Frozen implementation has changed: " + filename)
    old, old_digest = benchmark()
    locked = Path("evaluation/final_questions.jsonl")
    digest = hash_bytes(locked)
    if digest != locked.with_suffix(".sha256").read_text().strip():
        raise ValueError("Final question checksum mismatch")
    questions = [json.loads(line) for line in locked.read_bytes().splitlines()]
    manifest_path = Path("data/final_manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf8"))
    expected = {(document["id"], document["sha256"]) for document in manifest}
    old_manifest = json.loads(Path("data/manifest.json").read_text(encoding="utf8"))
    if expected & {(item["id"], item["sha256"]) for item in old_manifest}:
        raise ValueError("Final documents overlap the selection corpus")
    if {q["question"] for q in questions} & {q["question"] for q in old}:
        raise ValueError("Final questions overlap the selection benchmark")
    if not offline:
        results = acquire(root, manifest_path, manifest_path)
        if any(item["status"] != "verified PDF" for item in results):
            raise ValueError("A pinned final PDF could not be acquired")
    store = Store(root / "vault.sqlite3")
    for document in manifest:
        local = root / "downloads" / document["file"]
        if hash_bytes(local) != document["sha256"]:
            raise ValueError("Final source checksum mismatch")
        metadata = store.ingest(local.read_bytes(), document["file"], document)
        if metadata["status"] != "indexed":
            raise ValueError("Final document is empty")
    if {(d["id"], d["sha256"]) for d in store.documents()} != expected:
        raise ValueError("Final vault contains different documents")
    started = perf_counter()
    index = SearchIndex(store.chunks(config["strategy"]))
    fit_ms = (perf_counter() - started) * 1000
    metrics, cases = evaluate(index, questions, config["mode"], config["rerank"], config["k"])
    gates = json.loads(Path("evaluation/gates.json").read_text(encoding="utf8"))
    key = config["id"]
    report = dict(run_id="final-" + digest[:10], split="final", k=config["k"],
                  timestamp=datetime.now(timezone.utc).isoformat(), benchmark_sha256=digest, historical_sha256=old_digest,
                  frozen_config_sha256=hash_bytes(config_path), corpus_sha256=hash_bytes(manifest_path),
                  scorer_sha256=hash_bytes(Path("rag/evaluate.py")),
                  python=platform.python_version(), sklearn=sklearn.__version__, search=SEARCH_VERSION, prompt=PROMPT_VERSION,
                  reranker=config["reranker"], indexed_documents=len(manifest), chunks=len(index.chunks),
                  combinations=[dict(key=key, strategy=config["strategy"], mode=config["mode"], rerank=config["rerank"],
                                     fit_ms=fit_ms, gates={k: metrics[k] is not None and metrics[k] >= v for k,v in gates.items()},
                                     **metrics)], cases={key: cases})
    with output.open("x", encoding="utf8", newline="\n") as file:
        json.dump(report, file, indent=2, allow_nan=False)
        file.write("\n")
    print(json.dumps(report["combinations"], indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=Path(".rag/final"), type=Path)
    parser.add_argument("--out", default=Path(".rag/final-result.json"), type=Path)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    run(args.root, args.out, args.offline)
