from hashlib import sha256
import json
from pathlib import Path

import pytest

from deployment.fixed_demo import read_asset
from rag.answer import answer
from rag.evaluate import benchmark
from rag.parsers import front_matter_imprints
from rag.types import Chunk, Hit


def test_frozen_artifacts_and_document_disjointness():
    old, original_digest = benchmark()
    assert original_digest == "57f0a8f4d36a602e667bfea807a2cd51251b2141aad551945a453927ab8fc451"
    final = Path("evaluation/final_questions.jsonl")
    assert sha256(final.read_bytes()).hexdigest() == final.with_suffix(".sha256").read_text().strip()
    rows = [json.loads(line) for line in final.read_bytes().splitlines()]
    assert len(rows) == 63 and sum(row["answerable"] for row in rows) == 51
    assert all(row["human_reviewed"] is False for row in rows)
    old_sources = {d["sha256"] for d in json.loads(Path("data/manifest.json").read_text(encoding="utf8"))}
    new_manifest = json.loads(Path("data/final_manifest.json").read_text(encoding="utf8"))
    assert all(d["sha256"] not in old_sources for d in new_manifest)
    assert not {row["question"] for row in rows}.intersection(row["question"] for row in old)
    config = json.loads(Path("evaluation/frozen_config.json").read_text(encoding="utf8"))
    for path, digest in config["source_sha256"].items():
        assert sha256(Path(path).read_bytes()).hexdigest() == digest


def test_publication_year_quotes_require_imprint():
    lines = ["2007", "Reported 2009 count", "June 2009", "Recommended citation: Sample office. 2009. Report"]
    imprints = list(front_matter_imprints(lines))
    assert imprints == lines[-2:]
    chunk = Chunk("c", "sample", "v1", "Sample 2007 report", 2009, "publisher", "", "page 2",
                  "Publication imprint · report publication date and year", "text", "check", "June 2009")
    off_target = Chunk("d", "sample", "v1", "Sample 2007 report", 2009, "publisher", "", "page 1",
                       "Introduction", "text", "check", "Earlier data from 2004")
    result = answer("When was the Sample 2007 report published?", [Hit(off_target, 10), Hit(chunk, 5)])
    assert [c["quote"] for c in result["claims"]] == ["June 2009"]


def test_demo_reads_only_verified_bytes(tmp_path):
    asset = tmp_path / "archive.pdf"
    asset.write_bytes(b"test fixture bytes")
    data = {"file": "archive.pdf", "id": "archive", "bytes": asset.stat().st_size, "sha256": "invalid"}
    with pytest.raises(ValueError, match="differs from allowlist"):
        read_asset(tmp_path, data)
    data["sha256"] = sha256(asset.read_bytes()).hexdigest()
    assert read_asset(tmp_path, data) == asset.read_bytes()



@pytest.mark.parametrize("value,operator,rendered,is_match", [
    (1, "<", "<1 %", True),
    (1, "<", "1 %", False),
    (1, "=", "<1 %", False),
    (6, "=", "6.0 %", True),
    (6, "=", "6.1 %", False),
])
def test_numeric_scoring_respects_qualifier_and_decimal(value, operator, rendered, is_match):
    from rag.evaluate import supports

    fact = dict(document="sample", location="page 1", indicator="measure", entity="County",
                value=value, comparator=operator, units="%")
    citation = dict(document="sample", location="page 1", quote=f"measure | County: {rendered} | Kenya: 2 %")
    assert supports(fact, citation) is is_match
