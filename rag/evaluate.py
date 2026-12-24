"""Deterministic metrics and content-free experiment logs."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
import math
import platform
from pathlib import Path
import re
from statistics import mean
from time import perf_counter
from uuid import uuid4

import sklearn

from .answer import answer, PROMPT_VERSION
from .search import SearchIndex, SEARCH_VERSION
from .store import Store, digest


def benchmark():
    path = Path("evaluation/questions.jsonl")
    blob = path.read_bytes()
    checksum = sha256(blob).hexdigest()
    if checksum != path.with_name("benchmark.sha256").read_text().strip():
        raise ValueError("Benchmark checksum does not match the locked digest")
    return [json.loads(line) for line in blob.splitlines()], checksum


def metrics(predicted, relevant, k=5):
    rank = {}
    gains = []
    for position, value in enumerate(predicted[:k], 1):
        gains.append(int(value in relevant and value not in rank))
        rank.setdefault(value, position)
    found = sum(gains)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(k, len(relevant))))
    return {
        "recall": found / len(relevant), "precision": found / k,
        "mrr": max((1 / rank[value] for value in relevant if value in rank), default=0),
        "ndcg": sum(hit / math.log2(i + 2) for i, hit in enumerate(gains)) / ideal,
        "source_coverage": float(found == len(relevant)),
    }


def supports(expected, claim):
    if (claim["document"], claim["location"]) != (expected["document"], expected["location"]):
        return False
    fact = Decimal(str(expected["value"]))
    quote = claim["quote"].lower()
    indicator = expected["indicator"].lower()
    if indicator == "publication year":
        return bool(re.search(r"(?<![\d.])" + str(int(fact)) + r"(?![\d.])", quote))
    entity = re.escape(expected["entity"].lower())
    units = re.escape(expected["units"].lower())
    cell = re.search(rf"\b{entity}:\s*([<>]?)\s*(\d+(?:\.\d+)?)\s*{units}(?=\s*(?:\||$))", quote)
    return bool(indicator in quote and cell and (cell[1] or "=") == expected.get("comparator", "=")
                and Decimal(cell[2]) == fact)


def p95(values):
    values = sorted(values)
    return values[max(0, math.ceil(len(values) * 0.95) - 1)]


def evaluate(index, examples, mode, rerank, k):
    samples = []
    for example in examples:
        begun = perf_counter()
        hits, claims, status = [], [], "error"
        retrieval_ms, generation_ms, failed, timeout = 0, 0, False, False
        try:
            hits = index.search(example["question"], mode=mode, k=k, rerank=rerank)
            retrieved = perf_counter()
            result = answer(example["question"], hits)
            ended = perf_counter()
            retrieval_ms, generation_ms = (retrieved - begun) * 1000, (ended - retrieved) * 1000
            claims, status = result["claims"], result["status"]
        except Exception as exc:
            failed, timeout = True, isinstance(exc, TimeoutError)
        lookup = {hit.chunk.id: hit.chunk for hit in hits}
        authentic = [claim for claim in claims if claim["chunk_id"] in lookup and
                     claim["quote"] in lookup[claim["chunk_id"]].text and
                     claim["location"] == lookup[claim["chunk_id"]].location and
                     claim["document"] == lookup[claim["chunk_id"]].document]
        facts = example["facts"]
        relevant = {(item["document"], item["location"]) for item in facts}
        retrieved_keys = [(hit.chunk.document, hit.chunk.location) for hit in hits]
        found = sum(any(supports(fact, claim) for claim in authentic) for fact in facts)
        relevant_citations = sum(any(supports(fact, claim) for fact in facts) for claim in authentic)
        samples.append({
            "id": example["id"], "category": example["category"], "answerable": bool(facts),
            "expected_facts": len(facts), "facts_found": found, "claims": len(claims),
            "faithful_claims": len(authentic), "correct_citations": relevant_citations,
            "unsupported_claims": len(claims) - len(authentic), "abstained": status == "insufficient",
            "correct": found == len(facts) if facts else status == "insufficient",
            "retrieval": metrics(retrieved_keys, relevant, k) if relevant else None,
            "observed_sources": [list(location) for location in retrieved_keys],
            "ms": round((perf_counter() - begun) * 1000, 4),
            "retrieval_ms": round(retrieval_ms, 4), "generation_ms": round(generation_ms, 4),
            "error": failed, "timeout": timeout,
        })

    positive = [row for row in samples if row["answerable"]]
    negative = [row for row in samples if not row["answerable"]]
    multi = [row for row in positive if row["category"] in {"cross_document", "cross_edition"}]
    numeric = [row for row in positive if row["category"] not in {"cross_edition", "publication_date"}]
    total_claims = sum(row["claims"] for row in samples)
    total_facts = sum(row["expected_facts"] for row in positive)
    def ratio(numerator, denominator):
        return numerator / denominator if denominator else None
    result = {
        "n": len(samples), "n_answerable": len(positive), "n_unanswerable": len(negative),
        "n_cross_document": len(multi), "n_emitted_claims": total_claims, "n_expected_facts": total_facts,
        **{name: mean(row["retrieval"][name] for row in positive) if positive else None
           for name in ["recall", "precision", "mrr", "ndcg", "source_coverage"]},
        "answer_correctness": mean(row["correct"] for row in samples),
        "answerable_correctness": ratio(sum(row["correct"] for row in positive), len(positive)),
        "faithfulness": ratio(sum(row["faithful_claims"] for row in samples), total_claims),
        "citation_correctness": ratio(sum(row["correct_citations"] for row in samples), total_claims),
        "citation_completeness": ratio(sum(row["facts_found"] for row in positive), total_facts),
        "numerical_accuracy": ratio(sum(row["facts_found"] for row in numeric), sum(row["expected_facts"] for row in numeric)),
        "abstention_accuracy": ratio(sum(row["abstained"] for row in negative), len(negative)),
        "cross_document_correctness": ratio(sum(row["correct"] for row in multi), len(multi)),
        "unsupported_claims": sum(row["unsupported_claims"] for row in samples),
        "mean_ms": mean(row["ms"] for row in samples), "p95_ms": p95(row["ms"] for row in samples),
        "retrieval_p95_ms": p95(row["retrieval_ms"] for row in samples),
        "generation_p95_ms": p95(row["generation_ms"] for row in samples),
        "provider_tokens": 0, "api_cost_usd": 0,
        "error_rate": mean(row["error"] for row in samples), "timeout_rate": mean(row["timeout"] for row in samples),
    }
    return result, samples


def experiment(store, split, strategies, output, *, k=5, gates_path=Path("evaluation/gates.json"), baseline=None):
    data, checksum = benchmark()
    selected = [item for item in data if item["split"] == split]
    threshold = json.loads(gates_path.read_text())
    run_id = uuid4().hex[:12]
    run = dict(run_id=run_id, timestamp=datetime.now(timezone.utc).isoformat(),
               benchmark_sha256=checksum, split=split, k=k, python=platform.python_version(), sklearn=sklearn.__version__,
               search=SEARCH_VERSION, prompt=PROMPT_VERSION, embedding="local TF-IDF TruncatedSVD-96 seed 42",
               corpus_sha256=digest(json.dumps([(d["id"], d["sha256"]) for d in store.documents()])),
               combinations=[], cases={})
    for strategy in strategies:
        started = perf_counter()
        index = SearchIndex(store.chunks(strategy))
        fit_ms = round((perf_counter() - started) * 1000, 2)
        for mode in ("lexical", "dense", "hybrid"):
            for rerank in (False, True):
                key = f"{strategy}/{mode}/{'rerank' if rerank else 'base'}"
                line, cases = evaluate(index, selected, mode, rerank, k)
                gates = {field: line[field] is not None and line[field] >= minimum for field, minimum in threshold.items()}
                run["combinations"].append(dict(key=key, strategy=strategy, mode=mode, rerank=rerank,
                                                fit_ms=fit_ms, gates=gates, **line))
                run["cases"][key] = cases
                print(f"{key}: recall={line['recall']:.3f}, citations={line['citation_correctness']}, abstention={line['abstention_accuracy']}", flush=True)
    if baseline:
        previous = json.loads(baseline.read_text(encoding="utf8"))
        if any(run[field] != previous[field] for field in ("benchmark_sha256", "split", "k", "corpus_sha256")):
            raise ValueError("Baseline used different benchmark data, corpus or k")
        reference = {row["key"]: row for row in previous["combinations"]}
        run["regressions"] = [
            {"key": row["key"], "metric": metric, "delta": row[metric] - reference[row["key"]][metric]}
            for row in run["combinations"] if row["key"] in reference for metric in threshold
            if row[metric] is not None and reference[row["key"]][metric] is not None
            and row[metric] < reference[row["key"]][metric] - 0.02
        ]
    output.mkdir(parents=True, exist_ok=True)
    (output / f"{split}-{run_id}.json").write_text(json.dumps(run, indent=2, allow_nan=False), encoding="utf8")
    return run


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--vault", type=Path, default=Path(".rag/vault.sqlite3"))
    parser.add_argument("--split", choices=["development", "heldout"], default="development")
    parser.add_argument("--out", type=Path, default=Path(".rag/runs"))
    parser.add_argument("--strategy", nargs="+", choices=["fixed", "structure", "table"], default=["fixed", "structure", "table"])
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--gates", type=Path, default=Path("evaluation/gates.json"))
    config = parser.parse_args()
    if not config.vault.exists():
        parser.error("Build the corpus index first")
    experiment(Store(config.vault), config.split, config.strategy, config.out, k=config.k,
               gates_path=config.gates, baseline=config.baseline)
