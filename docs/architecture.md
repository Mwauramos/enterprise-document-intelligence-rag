# Architecture and retrieval configuration

```mermaid
flowchart LR
  A[Official sources] --> B[HTTPS download and checksum pin]
  B --> C[Bounded parser adapters]
  U[Local upload] --> C
  C --> D[Page, section and table anchors]
  D --> E[(Private SQLite vault)]
  E --> F[Fixed, structure and table chunking]
  F --> G[BM25, latent vectors and rank fusion]
  G --> H[Optional reranking]
  H --> I[Evidence selection and abstention]
  I --> J[Streamlit and FastAPI]
  H --> K[Evaluation logs and gates]
  I --> K
```

PDFium provides physical-page text extraction and optional Tesseract transcribes image-only pages. Python-docx and openpyxl parse validated Office packages. The text reader handles UTF-8 TXT, Markdown and CSV. Configurable windows default to 180 whitespace tokens with 30 tokens of overlap. Chunk IDs include the content checksum, strategy and source provenance. Table-aware mode preserves normalized county fact-sheet rows. Generic PDF table detection relies on layout cues and will miss some tables.

The dense index uses local TF-IDF vectors projected with deterministic truncated SVD up to 96 dimensions. Small collections fall back to TF-IDF cosine. Hybrid retrieval fuses BM25 and dense rankings with RRF constant 40. Term-coverage reranking applies to a bounded candidate window. Optional local cross-encoder support takes a pre-downloaded directory through `RAG_CROSS_ENCODER` and needs a separately installed sentence-transformers package. Pin its weights and version when evaluating it. The bundled benchmark uses no external model weights.

SQLite stores source bytes, stable document IDs and versions, extracted chunks and redacted timing events. Each run records the corpus and benchmark SHA-256, Python and scikit-learn versions, answer prompt version, parameters, aggregate metrics and case outcomes. Scores are ranking signals and depend on retrieval mode.

## Release evaluation and deployment

The same retrieve-and-answer pipeline is frozen by source digest for the separate final evaluation. A pypdf annotation tool checks publisher page evidence independently of PDFium. The release container builds Pillow from the pinned upstream security fix and includes real Tesseract OCR. Public preview starts from a fresh vault populated only by the public-domain archive allowlist; analyst and benchmark vaults are separate.
