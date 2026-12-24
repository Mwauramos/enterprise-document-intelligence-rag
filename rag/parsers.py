"""Bounded local extraction with location-preserving parser adapters."""
from contextlib import closing
import csv
import io
import re
import shutil
import subprocess
import tempfile
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath

from .corpus import LIMIT, PDF_LOCK
from .types import Block
from .counties import county_rows

EXTENSIONS = {".pdf", ".docx", ".xlsx", ".csv", ".txt", ".md"}
MAX_TEXT = 20_000_000
MAX_ROWS = 20_000


def safe_name(name):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._()-]{0,159}", name or ""):
        raise ValueError("Unsupported filename")
    if Path(name).suffix.lower() not in EXTENSIONS:
        raise ValueError("Unsupported document type")
    return name


def check_package(raw, marker):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        entries = archive.infolist()
        if len(entries) > 3000 or sum(item.file_size for item in entries) > 100_000_000:
            raise ValueError("Office package outside parser limits")
        for item in entries:
            name = PurePosixPath(item.filename)
            if name.is_absolute() or ".." in name.parts or "\\" in item.filename or ":" in item.filename or item.flag_bits & 1:
                raise ValueError("Unsafe Office package member")
            if name.suffix.lower() in {".xml", ".rels"}:
                from defusedxml.ElementTree import fromstring
                fromstring(archive.read(item))
        if marker not in archive.namelist():
            raise ValueError("Office format signature mismatch")


def ocr_page(page):
    command = shutil.which("tesseract")
    if not command:
        return ""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "page.png"
        page.render(scale=min(2, 1800 / max(page.get_size()))).to_pil().save(path)
        result = subprocess.run([command, str(path), "stdout", "--psm", "3"],
                                capture_output=True, timeout=20, check=False)
        return result.stdout.decode("utf8", errors="replace") if not result.returncode else ""


def paragraphs(text, location, section="", kind="text"):
    buffer = []
    for line in text.splitlines() + [""]:
        line = line.strip()
        heading = line.startswith("#") or (3 < len(line) < 100 and line.isupper() and any(c.isalpha() for c in line))
        if heading or not line:
            if buffer:
                yield Block(location, section, kind, "\n".join(buffer))
                buffer.clear()
            if heading:
                section = line.strip("# ").strip()
        elif len(line) < 450 and re.search(r"\S[ \t]{2,}\S", line):
            if buffer:
                yield Block(location, section, kind, "\n".join(buffer))
                buffer.clear()
            yield Block(location, section, "table", re.sub(r"[ \t]{2,}", " | ", line))
        else:
            buffer.append(line)


MONTH = r"January|February|March|April|May|June|July|August|September|October|November|December"
IMPRINT = re.compile(rf"^(?:{MONTH})\s+(?:19|20)\d{{2}}$", re.I)


def front_matter_imprints(lines):
    for line in map(str.strip, lines):
        if IMPRINT.fullmatch(line) or (
            line.lower().startswith("recommended citation:") and re.search(r"\b(?:19|20)\d{2}\b", line)
        ):
            yield line


def pdf_blocks(raw, warnings, use_ocr, document_id):
    import pypdfium2
    pages = []
    with PDF_LOCK, pypdfium2.PdfDocument(raw) as document:
        if not 1 <= len(document) <= 1800:
            raise ValueError("PDF page count outside limits")
        for number, page in enumerate(document, 1):
            with closing(page):
                with closing(page.get_textpage()) as textpage:
                    text = textpage.get_text_bounded()
                kind = "text"
                if len(text.strip()) < 15 and use_ocr:
                    try:
                        recovered = ocr_page(page)
                        if recovered.strip():
                            text, kind = recovered, "ocr"
                    except (subprocess.TimeoutExpired, OSError):
                        warnings.append(f"Page {number}: OCR failed")
                if not text.strip():
                    warnings.append(f"Page {number}: no readable text")
                pages.append((number, text.splitlines(), kind))
    margins = Counter(line.strip() for _, lines, _ in pages for line in set(lines[:2] + lines[-2:]) if line.strip())
    repeated = {line for line, count in margins.items() if count >= max(4, len(pages) // 5)}
    for number, lines, kind in pages:
        clean = [line for i, line in enumerate(lines) if not ((i < 2 or i >= len(lines) - 2) and line.strip() in repeated)]
        yield from paragraphs("\n".join(clean), f"page {number}", kind=kind)
        if number <= 8 and kind != "ocr":
            for imprint in front_matter_imprints(clean):
                yield Block(f"page {number}", "Publication imprint · report publication date and year", "text", imprint)
        for county, indicator, units, local, national in county_rows(clean):
            yield Block(f"page {number}", "2022 county fact sheet", "table",
                        f"{indicator} | {county}: {local} {units} | Kenya: {national} {units}")


def text_blocks(raw, suffix):
    content = raw.decode("utf-8-sig")
    if "\0" in content:
        raise ValueError("Binary content in text input")
    if suffix != ".csv":
        yield from paragraphs(content, "text")
        return
    reader = csv.reader(io.StringIO(content), strict=True)
    header = next(reader, [])
    for number, row in enumerate(reader, 2):
        if number > MAX_ROWS or len(row) > 250:
            raise ValueError("CSV dimensions outside limits")
        yield Block(f"row {number}", "CSV", "table", row_text(header, row))


def row_text(header, row):
    return " | ".join(f"{header[i] if i < len(header) and header[i] else f'Column {i+1}'}: {value}"
                      for i, value in enumerate(row) if value is not None and str(value).strip())


def office_blocks(raw, suffix):
    if suffix == ".docx":
        from docx import Document
        check_package(raw, "word/document.xml")
        result = Document(io.BytesIO(raw))
        section = ""
        for number, paragraph in enumerate(result.paragraphs, 1):
            if paragraph.style.name.startswith("Heading"):
                section = paragraph.text
            elif paragraph.text.strip():
                yield Block(f"paragraph {number}", section, "text", paragraph.text)
        for number, table in enumerate(result.tables, 1):
            rows = iter(table.rows)
            header = [cell.text for cell in next(rows).cells]
            for index, row in enumerate(rows, 2):
                yield Block(f"table {number}, row {index}", f"Table {number}", "table",
                            row_text(header, [cell.text for cell in row.cells]))
    else:
        from openpyxl import load_workbook
        check_package(raw, "xl/workbook.xml")
        book = load_workbook(io.BytesIO(raw), read_only=True, data_only=True, keep_links=False)
        try:
            for sheet in book:
                if (sheet.max_row or 0) > MAX_ROWS or (sheet.max_column or 0) > 250:
                    raise ValueError("Worksheet dimensions outside limits")
                rows = sheet.iter_rows(max_row=min(sheet.max_row or MAX_ROWS, MAX_ROWS), max_col=min(sheet.max_column or 250, 250), values_only=True)
                header = next(rows, ())
                for number, row in enumerate(rows, 2):
                    if any(value is not None for value in row):
                        yield Block(f"{sheet.title}!row {number}", sheet.title, "table", row_text(header, row))
        finally:
            book.close()


def extract(raw, name, *, document_id="", ocr=False):
    suffix = Path(safe_name(name)).suffix.lower()
    if not 0 < len(raw) <= LIMIT:
        raise ValueError("File size outside limits")
    warnings = []
    if suffix == ".pdf":
        if not raw.startswith(b"%PDF-"):
            raise ValueError("PDF signature mismatch")
        blocks = pdf_blocks(raw, warnings, ocr, document_id)
    elif suffix in {".docx", ".xlsx"}:
        blocks = office_blocks(raw, suffix)
    else:
        blocks = text_blocks(raw, suffix)
    result, size = [], 0
    for block in blocks:
        size += len(block.text)
        if size > MAX_TEXT or len(result) > 100_000:
            raise ValueError("Extracted content exceeds limits")
        if block.text.strip():
            result.append(block)
    if not result:
        warnings.append("No indexable content")
    return result, warnings
