# Enterprise Document Intelligence & RAG

**[Launch live app · US archive](https://zenik-document-intelligence.streamlit.app/)** · [Case study](https://mwauramos.github.io/zenik-ai/projects/enterprise-document-intelligence-rag/)

A local research workspace for searching official documents, tracing excerpts to publisher pages and measuring answer coverage. It supports PDF, DOCX, XLSX, CSV, TXT and Markdown. The interface includes a document library, research workspace, source inspector, document intelligence view, evaluation dashboard and system monitor.

![Research Workspace showing the Mombasa water indicator and its cited PDF page](visuals/research_workspace.png)

## Run locally

Use Docker Desktop or a Linux Docker engine. The runtime builds the checksum-pinned upstream Pillow fix, includes Tesseract English OCR, and runs as a non-root user.

```sh
docker build --target runtime -t zenik-rag:runtime .
docker volume create zenik-rag-local
docker run --rm -v zenik-rag-local:/vault zenik-rag:runtime python -m rag.cli bootstrap --root /vault
docker run --rm -p 127.0.0.1:8501:8501 -v zenik-rag-local:/vault zenik-rag:runtime
```

Open `http://127.0.0.1:8501`. Ingestion and retrieval run locally. Publisher PDFs are fetched once and verified against the manifest. See the [reproduction guide](docs/reproduce.md) to start FastAPI, reproduce evaluation, verify OCR, or launch the fixed public-domain preview.

## Final evaluation on unseen source documents

The original 100-question benchmark remains available as configuration-selection evidence. The frozen dense configuration uses table-aware chunking and IDF-weighted term reranking. It was evaluated on 63 new questions drawn from 13 different publisher PDFs.

| Metric | Final result |
|---|---:|
| Source-page Recall@5 | 92.2% across 51 answerable questions |
| Citation correctness | 46/46 emitted citations |
| Fully correct answerable responses | 41/51 |
| Correct abstention | 12/12 unsupported questions |
| Cross-edition publication-year comparisons | 0/3 |

Those results are from Windows. Docker reproduced all three gates and answered 43/51 questions fully. The 51 positive labels were programmatically verified using a PDF parser independent of the runtime. There was no human review. Citation correctness covers emitted citations, while full answer accuracy includes misses and abstentions. No external API was used. [Final report and historical failure diagnosis](reports/final-validation.md)

## Screenshots

[Research Workspace](visuals/research_workspace.png) Â· [Document Library](visuals/library.png) Â· [Source Inspector](visuals/source_inspector.png) Â· [Document Intelligence](visuals/intelligence.png) Â· [Evaluation Dashboard](visuals/evaluation.png) Â· [System Monitoring](visuals/monitor.png) Â· [Mobile](visuals/mobile_monitor.png)

## Project references

- [Architecture and retrieval configuration](docs/architecture.md)
- [Original source manifest](data/manifest.json) Â· [Final evaluation manifest](data/final_manifest.json) Â· [Public-demo allowlist](data/demo_manifest.json)
- [Original benchmark](evaluation/questions.jsonl) Â· [Final benchmark](evaluation/final_questions.jsonl) Â· [Frozen configuration](evaluation/frozen_config.json)
- [Source attribution](docs/sources.md) Â· [Evaluation methodology](docs/evaluation.md)
- [Security and limitations](docs/security.md) Â· [Reproduction and deployment](docs/reproduce.md)
- [Technical audit](docs/audit.md) Â· [Portfolio case study](docs/case-study.md)

The [public archive demo](https://zenik-document-intelligence.streamlit.app/) uses a separate public-domain corpus. It disables uploads, external generation and cross-encoder overrides. The [ZENIK.AI case study](https://mwauramos.github.io/zenik-ai/projects/enterprise-document-intelligence-rag/) shows the architecture, measured results and application screenshots.

The repository is publicly viewable. No separate open-source license is granted for the project code. See the source attribution for publisher terms.

[Public archive demo screenshot](visuals/demo_preview.png)

## Experimental Kenyan research extension

The [archival Streamlit demonstration](https://zenik-document-intelligence.streamlit.app/) remains the public default. The Kenyan extension documents a separate [experimental preview](docs/kenya-experimental.md) and an optional local research environment. The preview can run locally from 11 publication summaries and 75 national indicator observations. The extended PDF vault requires separately authorised local sources.

The frozen final challenge scored 68/82 overall in each scope. Both scopes missed the overall and abstention release gates. See the [evaluation methodology and measured denominators](docs/kenya-experimental.md#frozen-evaluation) for what passed, failure cases, and limitations.

## Experimental Kenya preview

The [preview guard](kenya/guarded.py) screens incompatible units, pooled fertility estimates and missing comparison years. [Review worksheet and limitations](docs/preview-review.md). The archival deployment and frozen evaluations are unchanged.
