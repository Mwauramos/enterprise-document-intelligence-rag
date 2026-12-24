"""Measure OCR on original handwriting and image-only copies of printed archive scans."""
import argparse
from collections import Counter
from contextlib import closing
from io import BytesIO
from pathlib import Path
import json
import re
import shutil
import subprocess

import pypdfium2

from deployment.fixed_demo import input_manifest, read_asset
from rag.parsers import extract

REFERENCES = {
    "nara-declaration": (None, ("congress", "states", "people", "government", "independence")),
    "nara-bill-of-rights": (None, ("congress", "states", "rights", "people", "constitution")),
    "loc-constitution-1920": (4, ("constitution", "congress", "states")),
    "loc-virginia-1788": (6, ("constitution", "people", "virginia", "delegates")),
}


def raster_only(source, number):
    """Remove an existing text layer by wrapping the actual scanned page image."""
    with pypdfium2.PdfDocument(source) as document, closing(document[number - 1]) as page:
        with closing(page.get_textpage()) as text:
            if not text.get_text_bounded().strip():
                raise ValueError("Expected an existing archive transcription layer")
        with closing(page.render(scale=min(2, 2000 / max(page.get_size())))) as bitmap:
            image = bitmap.to_pil().convert("RGB")
            buffer = BytesIO()
            image.save(buffer, "PDF", resolution=144)
            return buffer.getvalue()


def check(folder):
    engine = shutil.which("tesseract")
    if not engine:
        raise ValueError("Tesseract is required for the integration check")
    version = subprocess.check_output([engine, "--version"], text=True).splitlines()[0]
    reports = []
    for item in input_manifest():
        number, anchors = REFERENCES[item["id"]]
        original = read_asset(folder, item)
        raw = raster_only(original, number) if number else original
        num_pages = 1 if number else item["page_count"]
        without_ocr, _ = extract(raw, item["file"])
        with_ocr, warnings = extract(raw, item["file"], ocr=True)
        assert not without_ocr, "The OCR input must be image-only"
        pages = Counter(block.location for block in with_ocr if block.kind == "ocr")
        tokens = set(re.findall(r"[a-z]+", " ".join(b.text.lower() for b in with_ocr)))
        matched = sorted(set(anchors) & tokens)
        reports.append(dict(id=item["id"], source=item["url"], sha256=item["sha256"],
                            original_pdf_page=number, ocr_input_pages=num_pages,
                            input="image-only copy of original printed scan page" if number else "original handwritten image-only PDF",
                            extracted_without_ocr=len(without_ocr), pages_with_ocr=sorted(pages),
                            ocr_blocks=sum(pages.values()), anchor_matches=matched, anchor_count=len(anchors),
                            page_warnings=warnings, production_gate=bool(number),
                            success=len(pages) == num_pages and len(matched) >= 2))
    return dict(engine=version, sources=reports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("asset_directory", type=Path)
    args = parser.parse_args()
    result = check(args.asset_directory)
    print(json.dumps(result, indent=2))
    if not all(row["success"] for row in result["sources"] if row["production_gate"]):
        raise SystemExit(1)
