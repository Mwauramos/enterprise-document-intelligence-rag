from dataclasses import dataclass
from typing import Literal

Mode = Literal["lexical", "dense", "hybrid"]
Strategy = Literal["fixed", "structure", "table"]

@dataclass(frozen=True)
class Block:
    location: str
    section: str
    kind: Literal["text", "table", "ocr"]
    text: str

@dataclass(frozen=True)
class Chunk:
    id: str
    document: str
    version: str
    title: str
    year: int
    publisher: str
    source: str
    location: str
    section: str
    kind: str
    checksum: str
    text: str

@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float
