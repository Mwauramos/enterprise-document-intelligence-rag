"""Isolated public catalogue and traceable national indicator observations."""
import json
import re
from decimal import Decimal, localcontext
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from rag.types import Hit
from .research import Workspace, norm

DATA = Path("kenya_data/phase2")
YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
COMPARISON = re.compile(r"\b(?:compare|change|difference|versus|vs|between|shift)\b", re.I)
# The release displays annual national rates only. These modifiers change the measure.
OTHER_SCOPE = re.compile(r"\b(?:county|mombasa|nairobi|kwale|rural|urban|quarter|monthly|households|homes|"
                         r"projection|predict|forecast|live|workers|per capita|census|dhs|children)\b", re.I)
OTHER_OPERATION = re.compile(r"\b(?:average|sum|multiply|product|ratio|every year|annualized|compound|"
                             r"highest|lowest|estimate|caused|because|explain why|owed to)\b", re.I)
INSUFFICIENT = {"status": "abstained", "mode": "Kenya indicator lookup",
                "answer": "That request is outside the supported annual national series or needs a clearer indicator and period.",
                "claims": []}


def load(name, path=DATA):
    return json.loads((path / name).read_text(encoding="utf-8"))


def indicator_series(local_path=None):
    return load("public-series.json") if local_path is None else json.loads(Path(local_path).read_text(encoding="utf-8"))


def indicator_doc(item):
    return dict(item, title=item["title"]+" | Kenya WDI", publication_date=None, reporting_period="2000–2024 annual",
                publication_kind="structured indicator", source_url=item["source_url"], pdf_url=item["source_url"],
                sha256=item["sha256"], rights="CC BY 4.0; attributed WDI observation slice")


class Catalogue:
    def __init__(self, publications, series, private=None):
        self.publications = publications
        self.series = series
        self.private = private

    def documents(self):
        docs = [dict(item, sha256=item["source_record_sha256"], pdf_url=item["source_url"]) for item in self.publications]
        return docs + [indicator_doc(item) for item in self.series] + (self.private.documents() if self.private else [])

    def chunks(self, strategy):
        from rag.types import Chunk
        chunks = self.private.chunks(strategy) if self.private else []
        for item in self.publications:
            value = item["summary"]
            digest = sha256((item["id"] + value).encode()).hexdigest()
            chunks.append(Chunk(digest, item["id"], item["source_record_sha256"][:16], item["title"],
                                int(item["publication_date"][:4]), item["publisher"], item["source_url"],
                                item["summary_location"], "Curated summary of the publisher abstract", "text",
                                sha256(value.encode()).hexdigest(), value))
        return chunks


def quantitative_support(item, period):
    value = item["values"][period]
    return {
        "document": item["id"], "title": item["title"]+" | Kenya",
        "publisher": item["publisher"], "publication_date": None, "reporting_period": period,
        "location": f"KEN {item['code']} {period}", "source": item["source_url"], "kind": "structured_indicator",
        "score": 1.0, "excerpt": f"Kenya, {period}: {value} {item['unit']}. Source series {item['code']}.",
    }


class Phase2Workspace(Workspace):
    def __init__(self, publications, series, private=None):
        super().__init__(Catalogue(publications, series, private))
        self.series = series
        self.publications = publications

    def ask(self, question, **options):
        clean = " " + norm(question) + " "
        signals = [row for row in self.series if any(f" {norm(alias)} " in clean for alias in row["aliases"])]
        if not signals:
            result, hits = super().ask(question, **options)
            if result["mode"] == "local extractive" and result["claims"] and all(
                claim["location"] == "publisher abstract" for claim in result["claims"]
            ):
                result["mode"] = "curated publisher-abstract summary"
            return result, hits
        years = list(dict.fromkeys(YEAR.findall(question)))
        if (len(question) > 600 or len(signals) != 1 or not years or len(years) > 2 or
            OTHER_SCOPE.search(question) or OTHER_OPERATION.search(question) or
            not re.search(r"\bkenya(?:n)?\b", question, re.I)):
            return INSUFFICIENT, []
        item, = signals
        if any(year not in item["values"] for year in years):
            return INSUFFICIENT, []
        if len(years) == 2 and not COMPARISON.search(question):
            return INSUFFICIENT, []
        if len(years) == 1 and COMPARISON.search(question):
            return INSUFFICIENT, []
        claims = [quantitative_support(item, year) for year in years]
        values = [{"document": item["id"], "location": claim["location"], "value": item["values"][year]}
                  for claim, year in zip(claims, years)]
        hits = [Hit(self.structured(item["id"], claim["location"], item["code"], claim["excerpt"], "structured_indicator"), 1.0)
                for claim in claims]
        lines = [claim["excerpt"] for claim in claims]
        difference, unit = None, None
        if len(years) == 2:
            first, second = [Decimal(entry["value"]) for entry in values]
            difference = second - first
            unit = "percentage points" if "%" in item["unit"] else item["unit"]
            if re.search(r"\b(?:relative|percent change|percentage change)\b", question, re.I):
                if first <= 0:
                    return INSUFFICIENT, hits
                with localcontext() as ctx:
                    ctx.prec = 24
                    difference = (second - first) / first * 100
                unit = "% relative to first period"
            lines.append(f"Second period minus first: {difference:.6f} {unit}.")
        return {"status": "supported", "mode": "structured national indicator", "answer": "\n".join(lines),
                "claims": claims, "values": values, "difference": str(difference) if difference is not None else None,
                "difference_unit": unit}, hits


def public_workspace():
    start = perf_counter()
    publications = load("publications.json")
    series = indicator_series()
    if len(publications) < 10 or any(
        not item["rights_url"].startswith("https://creativecommons.org/licenses/by/") for item in publications
    ) or any(not item["public"] for item in series):
        raise ValueError("The staged public collection is incomplete or uncleared")
    workspace = Phase2Workspace(publications, series)
    metrics = {"documents": len(publications), "series": len(series),
               "series_observations": sum(len(item["values"]) for item in series),
               "search_chunks": len(workspace.chunks),
               "bundle_bytes": sum((DATA / fname).stat().st_size for fname in ("publications.json", "public-series.json"))}
    return workspace, metrics, perf_counter() - start
