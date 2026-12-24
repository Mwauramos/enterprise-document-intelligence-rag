# Portfolio case study

## Enterprise Document Intelligence & RAG

I built a local research workspace for finding, citing and validating evidence in official publications. A reader can inspect the source page behind an answer, compare retrieval strategies and review failed cases. The engineering emphasis was making retrieval and answer coverage separately measurable.

An initial 100-question Kenya DHS benchmark supported configuration selection. After freezing the configuration, I evaluated it on 63 new questions from 13 previously unseen official PDFs. It achieved 92.2% source-page Recall@5, resolved all 46 emitted citations to relevant labelled facts and correctly abstained on all 12 unsupported questions. It answered 41 of 51 answerable questions fully. Cross-edition publication-date comparison remained an open problem.

**Stack** Python · SQLite · PDFium · scikit-learn · FastAPI · Streamlit · Tesseract · Docker · GitHub Actions

**Evidence** [Final evaluation](../reports/final-validation.md) · [Architecture](architecture.md) · [Official source attribution](sources.md)

**Thumbnail** [Research Workspace](../visuals/research_workspace.png)

**Gallery** [Document Library](../visuals/library.png) · [Source Inspector](../visuals/source_inspector.png) · [Document Intelligence](../visuals/intelligence.png) · [Evaluation Dashboard](../visuals/evaluation.png) · [System Monitoring](../visuals/monitor.png)

The public demonstration uses a separate fixed public-domain archive corpus. It disables uploads and external API use. The Kenya DHS evaluation artefacts document source links and aggregate labels. [Live archive demo](https://zenik-document-intelligence.streamlit.app/) · [ZENIK.AI case study](https://mwauramos.github.io/zenik-ai/projects/enterprise-document-intelligence-rag/)

[Fixed public-domain preview screenshot](../visuals/demo_preview.png)
