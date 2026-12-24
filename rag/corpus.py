"""Acquire only explicitly allowlisted public publisher files."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
import json
import re
from threading import Lock

PDF_LOCK = Lock()

HOSTS = {"dhsprogram.com", "www.dhsprogram.com"}
LIMIT = 64 * 1024 * 1024

def trusted(url):
    parts = urlsplit(url)
    return parts.scheme == "https" and parts.hostname in HOSTS and not parts.username and not parts.password and parts.port in (None, 443)

class PublisherRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not trusted(newurl):
            raise ValueError("Unexpected publisher redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def acquire_one(spec, folder, locked):
    import pypdfium2 as pdfium
    name = spec["id"]
    if not re.fullmatch(r"[a-z0-9-]{1,64}", name) or not trusted(spec["url"]):
        raise ValueError("Publisher or ID is not allowlisted")
    target = folder / (name + ".pdf")
    download = date.today().isoformat()
    if target.exists():
        raw = target.read_bytes()
    else:
        opener = build_opener(PublisherRedirect())
        with opener.open(Request(spec["url"], headers={"User-Agent": "Document-Intelligence-Research/1.0"}), timeout=60) as response:
            raw = response.read(LIMIT + 1)
    if len(raw) > LIMIT or not raw.startswith(b"%PDF-"):
        raise ValueError("Download is not a supported PDF")
    digest = sha256(raw).hexdigest()
    if locked and digest != locked["sha256"]:
        raise ValueError("Publisher bytes differ from the locked manifest")
    with PDF_LOCK, pdfium.PdfDocument(raw) as document:
        pages = len(document)
        if pages < 1 or pages > 1800:
            raise ValueError("PDF page count outside limits")
        front = "\n".join(document[i].get_textpage().get_text_range() for i in range(min(pages, 6)))
    if not target.exists():
        tmp = target.with_suffix(".download")
        tmp.write_bytes(raw)
        tmp.replace(target)
    year = spec["publication_year"]
    note = "Year from the cited publication imprint"
    if not year:
        years = re.findall(r"(?:KNBS and ICF\.|KNBS and ICF\s+|Copyright\s+|©\s*)(20\d{2})", front, re.I)
        year = int(years[0]) if years else spec["survey_year"]
        note = "Year from publisher imprint" if years else "Survey year shown; issue year not confirmed"
    return {**spec, "publication_year": year if note!="Survey year shown; issue year not confirmed" else None,
            "year_basis": note, "downloaded": locked.get("downloaded",download) if locked else download,
            "sha256": digest, "bytes": len(raw), "page_count": pages, "file": target.name, "status": "verified PDF"}

def acquire(root, source, lock=None):
    folder = root / "downloads"
    folder.mkdir(parents=True, exist_ok=True)
    specs = json.loads(source.read_text(encoding="utf8"))
    known = {d["id"]: d for d in json.loads(lock.read_text(encoding="utf8"))} if lock and lock.exists() else {}
    def one(spec):
        try:
            return acquire_one(spec, folder, known.get(spec["id"]))
        except Exception as exc:
            return {**spec, "status": "excluded", "error": type(exc).__name__ + ": " + str(exc)[:160]}
    with ThreadPoolExecutor(max_workers=4) as pool:
        items = list(pool.map(one, specs))
    (root / "acquisition.json").write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf8")
    return items
