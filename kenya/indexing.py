"""Separate local Kenyan document vault using the existing parser and store."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit

from rag.store import Store
from .acquire import DATA,ROOT,fetch,LIMIT

REGISTER=DATA/"register.json"
CANDIDATE=DATA/"demo_allowlist.json"


def register():
    return json.loads(REGISTER.read_text(encoding="utf8"))


def public_rows(rows,allowlist=None):
    allowlist=allowlist if allowlist is not None else json.loads(CANDIDATE.read_text(encoding="utf8"))
    selected={entry["id"]:entry for entry in allowlist}
    if not selected:
        raise ValueError("No Kenyan demo documents cleared")
    result=[]
    for row in rows:
        if row["id"] not in selected:
            continue
        permission=selected[row["id"]]
        if row["sha256"]!=permission["sha256"] or row["public_review"]!="candidate_open":
            raise ValueError("Public permission record does not match source")
        result.append({**row,"access":"cleared_public_demo","rights":permission["rights"],"allowed_pdf_pages":permission["allowed_pdf_pages"]})
    if set(selected)!={row["id"] for row in result}:
        raise ValueError("Public allowlist contains unknown document")
    if sum(row["bytes"] for row in result)>26_000_000 or sum(row["pages"] for row in result)>420:
        raise ValueError("Public corpus exceeds budget")
    return result


def indexing(vault=None,public=False,ocr=True,rows=None):
    ready=perf_counter()
    rows=rows or register()
    if public:
        rows=public_rows(rows)
    vault=Path(vault or ROOT/("public.sqlite3" if public else "local.sqlite3"))
    store=Store(vault)
    output=[]
    for row in rows:
        target=ROOT/"pdfs"/(row["id"]+".pdf")
        if target.exists():
            raw=target.read_bytes()
        else:
            url=row["pdf_url"].replace("https://documents.worldbank.org/curated/","https://documents1.worldbank.org/curated/")
            raw=fetch(url,LIMIT,seconds=55)
            target.parent.mkdir(parents=True,exist_ok=True)
            if sha256(raw).hexdigest()!=row["sha256"]:
                raise ValueError("Source version differs from the registered checksum")
            target.write_bytes(raw)
        if sha256(raw).hexdigest()!=row["sha256"]:
            raise ValueError("Source version differs from the registered checksum")
        date=row["publication_date"]
        meta={**row,"url":row["pdf_url"],"publication_year":int(date[:4]) if date else None,"page_count":row["pages"]}
        x=store.ingest(raw,target.name,meta,ocr=ocr,strategies=("structure",))
        output.append(x)
    allowed={row["id"]:row["sha256"] for row in rows}
    if {x["id"]:x["sha256"] for x in store.documents()}!=allowed:
        raise ValueError("Vault does not match the permitted document versions")
    chunks=store.chunks("structure")
    metrics={"documents":len(output),"pages_registered":sum(x["pages"] for x in output),"chunks":len(chunks),
             "indexed_pages":len({(chunk.document,chunk.location) for chunk in chunks}),
             "ocr_pages":len({(chunk.document,chunk.location) for chunk in chunks if chunk.kind=="ocr"}),
             "table_chunks":sum(chunk.kind=="table" for chunk in chunks),
             "start_seconds":round(perf_counter()-ready,3),"index_bytes":vault.stat().st_size,
             "idempotent_reuse":sum(bool(x.get("duplicate")) for x in output)}
    print(json.dumps(metrics),flush=True)
    return store,metrics


if __name__=="__main__":
    args=argparse.ArgumentParser()
    args.add_argument("--public",action="store_true")
    args.add_argument("--no-ocr",action="store_true")
    args.add_argument("--vault",type=Path)
    p=args.parse_args()
    _,metrics=indexing(p.vault,p.public,not p.no_ocr)
    destination=Path("reports")/("kenya-demo-ingest.json" if p.public else "kenya-ingest.json")
    destination.write_text(json.dumps(metrics,indent=2)+"\n",encoding="utf8")

