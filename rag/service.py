"""Shared application service for FastAPI and Streamlit."""
from dataclasses import asdict
from functools import lru_cache
import json
import os
from pathlib import Path
from threading import RLock
from time import perf_counter

from .answer import answer
from .search import SearchIndex, local_cross_encoder
from .store import Store


class Service:
    def __init__(self, root):
        self.root = Path(root)
        self.store = Store(self.root / "vault.sqlite3")
        self.indexes = {}
        self.lock = RLock()
        self.cross_encoder = None

    def invalidate(self):
        with self.lock:
            self.indexes.clear()

    def retrieve(self, question, strategy, mode, k, documents, year, kind, rerank):
        with self.lock:
            index = self.indexes.get(strategy)
            if index is None:
                index = SearchIndex(self.store.chunks(strategy))
                self.indexes[strategy] = index
            if rerank and self.cross_encoder is None and (model := os.getenv("RAG_CROSS_ENCODER")):
                self.cross_encoder = local_cross_encoder(model)
            scorer = self.cross_encoder
        return index.search(question, mode, k, documents, year, kind, rerank, scorer)

    def execute(self, question, *, strategy="table", mode="lexical", k=5, documents=(),
                year=None, kind=None, rerank=False, generate=True, provider=None):
        start = perf_counter()
        name = "answer" if generate else "search"
        status = "error"
        try:
            hits = self.retrieve(question, strategy, mode, k, documents, year, kind, rerank)
            retrieved = perf_counter()
            result = answer(question, hits, provider) if generate else None
            ended = perf_counter()
            status = result["status"] if result else "ok"
            return dict(hits=[asdict(hit) for hit in hits], answer=result,
                        timings={"retrieval_ms": (retrieved - start) * 1000,
                                 "generation_ms": (ended - retrieved) * 1000,
                                 "total_ms": (ended - start) * 1000})
        finally:
            self.store.event(name, status, (perf_counter() - start) * 1000)

    def runs(self):
        runs = {path.name: path for path in Path("reports/runs").glob("*.json")}
        runs.update({path.name: path for path in (self.root / "runs").glob("*.json")})
        return [json.loads(path.read_text(encoding="utf8")) for path in sorted(runs.values(), reverse=True)[:20]]

    def ingest(self, raw, filename, ocr=False):
        status = "error"
        start = perf_counter()
        try:
            result = self.store.ingest(raw, filename, ocr=ocr)
            status = result["status"]
            if not result.get("duplicate"):
                self.invalidate()
            return result
        finally:
            self.store.event("ingest", status, (perf_counter() - start) * 1000)


def get_service(root=None):
    location = Path(root or os.getenv("RAG_ROOT", ".rag")).resolve()
    return service_for_root(location)


@lru_cache(maxsize=4)
def service_for_root(location):
    return Service(location)
