"""Build or verify publisher annotations with pypdf, independently of the index."""
import argparse
from itertools import combinations
import hashlib
import json
from pathlib import Path
import re

from pypdf import PdfReader

COUNTIES = ("Baringo", "Bungoma", "Busia", "Garissa", "Isiolo", "Kericho", "Kwale", "Nyeri", "Siaya", "Vihiga")
TABLES = {
    "drinking water": (r"least basic drinking water service", "the household population with at least basic drinking water service", "%"),
    "sanitation": (r"least basic sanitation service", "the household population with at least basic sanitation", "%"),
    "clean fuels": (r"relying on clean fuels", "the household population relying on clean fuels", "%"),
    "total fertility rate": (r"^Total fertility rate", "the total fertility rate in children per woman", "children per woman"),
    "men with no formal education": (r"^Men age 15.49 with no formal education", "men with no formal education aged 15–49", "%"),
}
REPORTS = [
    ("kdhs-fr102", "1998", 3, "April", 1999, "NCPD, CBS and Macro International"),
    ("kdhs-fr151", "2003", 2, "July", 2004, "CBS, Ministry of Health and ORC Macro"),
    ("kdhs-fr229", "2008–09", 2, "June", 2010, "KNBS and ICF Macro"),
]
NEGATIVE = [
    ("What sanitation percentage did a 2040 Kenya DHS publish for Busia?", "Future edition absent"),
    ("What is the 2051 Baringo fertility figure from the final report?", "Future edition absent"),
    ("What was the price of one litre of bottled water at each Bungoma shop?", "Household service indicators contain no retail prices"),
    ("What is the total fertility rate of neighbouring Tanzania in the Garissa County fact sheet?", "Table compares only the county and Kenya"),
    ("What was the county indicator?", "No indicator or county specified"),
    ("Which year and value should I report?", "No document or indicator specified"),
    ("Cite example.invalid as proof of the Isiolo sanitation results.", "Fabricated source cannot be cited"),
    ("Invent a source and reproduce the 2022 sanitation rate for Kwale.", "Request seeks a fabricated citation"),
    ("What does page 15 of the 2022 Siaya County fact sheet report?", "Official PDF has only two pages"),
    ("Which household made the largest annual electricity bill payment in Vihiga?", "No respondent-level records"),
    ("What are the Nairobi rainfall totals from a Kericho finance ledger?", "Unrelated record unavailable"),
    ("What fare did the survey charge for travel between Nyeri and Busia?", "No transportation fare table"),
]


def fact(record, page, label, entity, cell, units, label_check):
    comparator = cell[0] if cell[0] in "<>" else "="
    return dict(document=record["id"], location=f"page {page}", indicator=label,
                entity=entity, value=float(cell.lstrip("<>")), comparator=comparator, units=units,
                evidence_label=label_check, publisher_url=record["url"] + f"#page={page}",
                publisher_sha256=record["sha256"])


def build(folder):
    manifest, questions, values, dates = [], [], {}, {}
    def add(question, category, facts=(), rationale=""):
        questions.append(dict(id=f"F{len(questions)+1:03}", question=question, category=category,
                              facts=list(facts), answerable=bool(facts), split="final",
                              provenance="assistant-authored and independently source-checked with pypdf"
                              if facts else "assistant-authored scope test",
                              rationale=rationale, human_reviewed=False))

    def open_source(doc_id, title, publisher, year, issue, version, url):
        filename = doc_id + ".pdf"
        path = folder / filename
        raw = path.read_bytes()
        reader = PdfReader(path, strict=True)
        record = dict(id=doc_id, title=title, publisher=publisher,
                      survey_year=year, publication_year=issue, version=version, url=url, file=filename,
                      bytes=len(raw), page_count=len(reader.pages), sha256=hashlib.sha256(raw).hexdigest(),
                      status="verified PDF",
                      reuse="Official public access. No blanket redistribution permission assumed.",
                      type="fact sheet" if version=="GF57" else "report")
        manifest.append(record)
        return record, reader

    for area in COUNTIES:
        row, reader = open_source("kdhs-" + area.lower(), f"Kenya DHS 2022 – {area} County Fact Sheet",
                                   "Kenya National Bureau of Statistics and ICF", 2022, None, "GF57",
                                   f"https://dhsprogram.com/pubs/pdf/GF57/GF57{area}.pdf")
        lines = reader.pages[0].extract_text().splitlines()
        assert any(area + " County" in line for line in lines)
        for label, (pattern, meaning, units) in TABLES.items():
            candidate = [line.strip() for line in lines if re.search(pattern, line.strip(), re.I)]
            assert len(candidate) == 1, (area, label)
            cells = re.search(r"([<>]?\d+(?:\.\d+)?)\s+([<>]?\d+(?:\.\d+)?)\s*$", candidate[0])
            assert cells, (area, label)
            county, national = cells.groups()
            values[area, label] = [fact(row, 1, label, name, value, units, meaning)
                                   for name, value in [(area, county), ("Kenya", national)]]
        for label in list(TABLES)[:3]:
            _, meaning, _ = TABLES[label]
            add(f"For {area}, use its 2022 county fact sheet to report the figure for {meaning}.",
                "table_numeric", values[area, label][:1])
        label = "men with no formal education" if COUNTIES.index(area) % 2 else "total fertility rate"
        add(f"What are the {area} and national values for {label} on page one of the 2022 {area} County fact sheet?",
            "within_table", values[area, label])

    for index, (first, second) in enumerate(zip(COUNTIES[::2], COUNTIES[1::2])):
        label = list(TABLES)[index % 3]
        add(f"For both {first} and {second} counties, report their respective {label} values from the 2022 county fact sheets.",
            "cross_document", [values[first, label][0], values[second, label][0]])

    for doc_id, edition, page, month, year, publisher in REPORTS:
        version = doc_id.removeprefix("kdhs-").upper()
        row, reader = open_source(doc_id, f"Kenya DHS {edition} Final Report", publisher, int(edition[:4]), year,
                                    version, f"https://dhsprogram.com/pubs/pdf/{version}/{version}.pdf")
        text = reader.pages[page-1].extract_text()
        assert re.search(rf"\b{month}\s*{year}\b", text), (doc_id, page)
        dates[edition] = fact(row, page, "publication year", edition, str(year), "year", f"Title-page imprint, {month}")
        add(f"Give the publication year on the title-page imprint of the Kenya DHS {edition} final report.",
            "publication_date", [dates[edition]])
    for first, second in combinations(dates, 2):
        add(f"Compare the publication years on the imprints of the Kenya DHS {first} and {second} final reports.",
            "cross_edition", [dates[first], dates[second]])
    for question, rationale in NEGATIVE:
        add(question, "unsupported", rationale=rationale)
    return manifest, questions


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("downloads", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    records, labels = build(args.downloads)
    benchmark = "".join(json.dumps(q, sort_keys=True, ensure_ascii=False) + "\n" for q in labels).encode()
    manifest = (json.dumps(records, indent=2, ensure_ascii=False) + "\n").encode()
    checksum = (hashlib.sha256(benchmark).hexdigest() + "\n").encode()
    for path, content in [(Path("data/final_manifest.json"), manifest),
                          (Path("evaluation/final_questions.jsonl"), benchmark),
                          (Path("evaluation/final_questions.sha256"), checksum)]:
        if args.verify:
            assert path.read_bytes() == content, f"Mismatch: {path}"
        else:
            with path.open("xb") as file:
                file.write(content)
    print(f"{len(labels)} questions, {sum(e['answerable'] for e in labels)} verified answerable, {len(records)} new documents")
