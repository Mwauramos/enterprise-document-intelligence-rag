"""Loopback-first FastAPI service. Writes require a configured admin token."""
from dataclasses import asdict
from hmac import compare_digest
import os
from threading import Lock
from typing import Annotated, Literal
from zipfile import BadZipFile

import pypdfium2
from defusedxml.common import DefusedXmlException
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field, StringConstraints
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .answer import APISelector
from .corpus import LIMIT
from .parsers import safe_name
from .service import get_service
from .types import Mode, Strategy

Id = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{1,64}$")]
Version = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{16}$")]
ChunkId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
PARSE_ERRORS = (ValueError, BadZipFile, pypdfium2.PdfiumError, DefusedXmlException)


class Query(BaseModel):
    question: str = Field(min_length=3, max_length=600)
    mode: Mode = "lexical"
    strategy: Strategy = "table"
    k: int = Field(default=5, ge=1, le=30)
    documents: list[Id] = Field(default_factory=list, max_length=30)
    year: int | None = Field(default=None, ge=1800, le=2100)
    kind: Literal["text", "table", "ocr"] | None = None
    rerank: bool = False
    provider: bool = False


class Reindex(BaseModel):
    strategy: Strategy = "table"
    size: int = Field(default=180, ge=20, le=1000)
    overlap: int = Field(default=30, ge=0, le=999)


def create_app(service=None):
    service = service or get_service()
    app = FastAPI(title="Document Intelligence API", version="1.0.0",
                  description="Local document vault, retrieval and source-grounded excerpts.")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "[::1]", "testserver"])
    mutation_lock = Lock()

    @app.middleware("http")
    async def private_read(request, call_next):
        token = os.getenv("RAG_READ_TOKEN")
        if token and request.url.path != "/health" and not compare_digest(request.headers.get("X-RAG-Read-Token", "").encode(), token.encode()):
            return Response(status_code=401)
        if request.method == "POST" and request.url.path != "/documents":
            size = request.headers.get("content-length", "0")
            if not size.isdecimal():
                return Response(status_code=400)
            if int(size) > 16384 or request.headers.get("transfer-encoding"):
                return Response(status_code=413)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    def admin(authorization: Annotated[str | None, Header()] = None):
        token = os.getenv("RAG_ADMIN_TOKEN")
        if not token or os.getenv("RAG_DEMO") == "1":
            raise HTTPException(403, "Document changes are disabled")
        if not compare_digest((authorization or "").encode(), ("Bearer " + token).encode()):
            raise HTTPException(401, "Admin token required")

    @app.get("/health")
    def health():
        return {"status": "ok", "documents": len(service.store.documents()), "backend": "sqlite"}

    @app.get("/documents")
    def documents():
        return service.store.documents()

    @app.post("/documents", status_code=201, dependencies=[Depends(admin)])
    async def ingest(request: Request, filename: str, ocr: bool = False):
        try:
            safe_name(filename)
        except ValueError:
            raise HTTPException(400, "Invalid filename or format") from None
        if request.headers.get("content-type") != "application/octet-stream":
            raise HTTPException(415, "Send application/octet-stream")
        size = request.headers.get("content-length", "")
        if not size.isdecimal() or not 0 < int(size) <= LIMIT:
            raise HTTPException(413, "A bounded Content-Length is required")
        if not mutation_lock.acquire(blocking=False):
            raise HTTPException(409, "There is another document operation in progress")
        try:
            buffer = bytearray()
            async for part in request.stream():
                buffer.extend(part)
                if len(buffer) > LIMIT:
                    raise HTTPException(413, "File too large")
            if len(buffer) != int(size):
                raise HTTPException(400, "Content length mismatch")
            return await run_in_threadpool(service.ingest, bytes(buffer), filename, ocr)
        except PARSE_ERRORS:
            raise HTTPException(422, "Document could not be parsed within format limits") from None
        finally:
            mutation_lock.release()

    @app.delete("/documents/{document}/{version}", dependencies=[Depends(admin)])
    def delete(document: Id, version: Version):
        with mutation_lock:
            if not service.store.delete(document, version):
                raise HTTPException(404, "Document version not found")
            service.invalidate()
        return {"deleted": True}

    @app.post("/documents/{document}/{version}/reindex", dependencies=[Depends(admin)])
    def reindex(document: Id, version: Version, config: Reindex):
        with mutation_lock:
            try:
                result = service.store.reindex(document, version, **config.model_dump())
            except KeyError:
                raise HTTPException(404, "Document version not found") from None
            except PARSE_ERRORS:
                raise HTTPException(422, "Invalid chunk configuration or unreadable document") from None
            service.invalidate()
        return result

    def run(query, generate):
        use_provider = generate and query.provider
        if use_provider and (os.getenv("RAG_DEMO") == "1" or not all(
            os.getenv(key) for key in ("RAG_PROVIDER_URL", "RAG_PROVIDER_KEY", "RAG_PROVIDER_MODEL")
        )):
            raise HTTPException(403, "External generation is disabled")
        try:
            return service.execute(**query.model_dump(exclude={"provider"}), generate=generate,
                                   provider=APISelector() if use_provider else None)
        except Exception:
            raise HTTPException(502 if use_provider else 503, "Retrieval or generation failed") from None

    @app.post("/search")
    def search(query: Query):
        return run(query, False)

    @app.post("/answer")
    def grounded_answer(query: Query):
        return run(query, True)

    @app.get("/sources/{chunk_id}")
    def source(chunk_id: ChunkId):
        chunk = service.store.source(chunk_id)
        if not chunk:
            raise HTTPException(404, "Source location not found")
        return asdict(chunk)

    @app.get("/evaluations")
    def evaluations():
        return service.runs()

    @app.get("/monitor")
    def monitor():
        return service.store.events()

    return app
