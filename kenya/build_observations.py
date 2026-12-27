"""Derive verified counts and rates from locked official PDF pages."""
from contextlib import closing
import json
import logging
import re
from hashlib import sha256

import pypdfium2
from pypdf import PdfReader

from .acquire import DATA, ROOT
from .indexing import register


def verified_pages(document, pages):
    path = ROOT / "pdfs" / f'{document["id"]}.pdf'
    if sha256(path.read_bytes()).hexdigest() != document["sha256"]:
        raise ValueError(f'PDF changed: {document["id"]}')
    reader = PdfReader(path)
    with pypdfium2.PdfDocument(path) as pdf:
        result = {}
        for number in pages:
            with closing(pdf[number - 1]) as page:
                with closing(page.get_textpage()) as text:
                    result[number] = (reader.pages[number - 1].extract_text(extraction_mode="layout"),
                                      text.get_text_range())
    return result


def agreement(texts, pattern):
    matches = [re.search(pattern, text, re.I | re.M) for text in texts]
    if not all(matches) or matches[0][1] != matches[1][1]:
        raise ValueError(f"Extraction disagreement: {pattern}")
    return matches[0][1].replace(",", "")


def build():
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    documents = {doc["id"]: doc for doc in register()}
    facts = []

    def add(doc, page, indicator, place, period, population, method, unit, value, locator, aliases):
        facts.append(dict(document=doc["id"], sha256=doc["sha256"], page=page, indicator=indicator,
                          place=place, period=period, population=population, method=method, unit=unit,
                          value=value, locator=locator, aliases=aliases))

    doc = documents["moh-census23"]
    pages = verified_pages(doc, (20, 21))
    if not all("Coverage" in layout and "assessed)" in layout and re.search(r"\(\s*total\s+facilities\s+assessed\)", raw, re.I) for layout, raw in pages.values()):
        raise ValueError("Table 2 assessed facilities header missing")
    for place, number in [("Kericho", 20), ("Nairobi", 21), ("Siaya", 21), ("Nandi", 21),
                          ("Nakuru", 21), ("Kisii", 21), ("Mombasa", 21), ("Baringo", 21),
                          ("Kilifi", 21), ("Kisumu", 21), ("Kwale", 21)]:
        value = agreement(pages[number], rf"^\s*{place}[ \t]+\d+[ \t]+(\d+)")
        add(doc, number, "total facilities assessed", place, "2023", "facilities visited during the census",
            "MoH September 2023 facility census coverage count", "facilities", value,
            f"Table 2, {place} row, Coverage (Total facilities assessed)", ["facilities assessed"])
    national = agreement(pages[20], r"Coverage \(Total facilities assessed\)\s+([\d,]+)")
    add(doc, 20, "total facilities assessed", "Kenya national", "2023", "facilities visited during the census",
        "MoH September 2023 facility census coverage count", "facilities", national,
        "Table 1, Coverage (Total facilities assessed)", ["facilities assessed"])
    sources = [
        ("dhs14", 19, "2014", r"further\s+to\s+(\d\.\d)\s+in\s+2014"),
        ("dhs22", 27, "2022", r"\(TFR\)\s+was\s+(\d\.\d)\s+children\s+per\s+woman"),
    ]
    for key, number, period, pattern in sources:
        doc = documents[key]
        value = agreement(verified_pages(doc, (number,))[number], pattern)
        add(doc, number, "total fertility rate", "Kenya", period, "women ages 15 to 49",
            "DHS period total fertility rate", "children per woman", value,
            "Foreword, national total fertility rate", ["TFR"])
    (DATA / "observations.json").write_text(json.dumps(facts, indent=2) + "\n", encoding="utf-8")
    print(f"Verified {len(facts)} observations with two parsers.")


if __name__ == "__main__":
    build()
