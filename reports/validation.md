# Historical configuration-selection record

This records the earlier review snapshot. For current security, OCR and evaluation results, see [final validation](final-validation.md).

## Corpus and index

[The corpus validation record](corpus-validation.json) accounts for 13 publisher PDFs, 1,866 physical PDF pages and 46 page warnings. All 13 documents had indexable content. The vault contained 5,471 fixed chunks, 7,771 structure-aware chunks and 8,779 table-aware chunks. Duplicate ingestion was tested using the real corpus and lightweight fixtures. Source anchors represent PDF page positions, which can differ from printed labels.

## Held-out run ec94541adc15

[Machine-readable experiment](runs/heldout-ec94541adc15.json) includes all 18 configurations and case outcomes. This table compares the six runs using table-aware chunks. Runtime is the p95 warm local query time for the recorded run. An API request can also include startup, fitting and network overhead.

| Mode | Rerank | Recall@5 | Precision@5 | MRR | nDCG@5 | Correct citations | Citation completeness | Abstention | p95 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Lexical | No | 94.1% | 20.6% | .890 | .905 | 78.8% | 90.2% | 91.7% | 10.3 ms |
| Lexical | Yes | 89.7% | 19.1% | .808 | .827 | 74.1% | 85.4% | 91.7% | 12.7 ms |
| Dense | No | 69.1% | 15.6% | .426 | .488 | 94.4% | 69.5% | 100% | 20.0 ms |
| Dense | Yes | 92.6% | 20.3% | .892 | .903 | 94.4% | 90.2% | 100% | 20.1 ms |
| Hybrid | No | 86.8% | 19.1% | .778 | .799 | 88.7% | 85.4% | 100% | 21.9 ms |
| Hybrid | Yes | 91.2% | 19.7% | .846 | .861 | 81.3% | 87.8% | 91.7% | 24.5 ms |

Dense with term-coverage reranking met the 85% recall, 90% citation and 90% abstention gates. It answered 61/68 answerable cases fully, found 74/82 required facts, matched 74/76 non-imprint numerical facts, and answered 6/7 cross-document or cross-edition cases. Its 71 emitted excerpts were traceable to retrieved text, including 67 citations supporting a labelled fact. No execution errors, request timeouts, API token usage or provider spend were recorded in that run. The Streamlit default was set to the gate-passing configuration after reviewing the comparison. The result remains a configuration selection on one benchmark. A fresh independent benchmark is needed to estimate transfer.

The 12/12 abstention result has a Wilson 95% interval of roughly 76% to 100% under a binomial sampling model. The examples are structured and related, so that interval does not address corpus or template bias.

## Failure analysis

- Q021 returned an off-target excerpt for a Kisumu education cell with a printed inequality. The label was repaired before held-out execution. The selector still missed the qualified fact in this configuration.
- Q062 was a direct Turkana indicator lookup with an incorrect citation. Repeated county fact-sheet vocabulary can rank a related row ahead of the exact statistic.
- Q079, Q081 and Q082 produced no answer on publication-year questions. The benchmark requires the imprint, while the index sometimes ranks content pages containing the survey title ahead of the imprint.
- Q083 returned an off-target source excerpt. Q084 failed the cross-edition comparison. The extractive selector does not reliably locate and juxtapose both edition imprints.
- Fixed and structure chunking retained some relevant source pages but frequently lacked a short, scope-labelled excerpt. This limited the answer evaluator even when retrieval returned the correct page.

The strongest follow-up evaluation would hold out entire official publications, add manually reviewed question paraphrases and cross-edition contradictions, and measure how often exact page anchors answer an unseen question.

## Release status

This is a review candidate for the local worktree. The existing deployment, website and original checkout were preserved. No GitHub CI execution or publication was initiated. Docker build and run were blocked by the unavailable Docker Desktop daemon. Optional remote-provider, local cross-encoder and real OCR integrations were not exercised.

The project installed in a fresh Windows virtual environment from the pinned requirements and passed pip check. The full automated suite passed 16 tests. A separate rebuilt vault reproduced the index counts. A second import detected all 13 documents as duplicates. The independent held-out run retained all gate metrics with zero recorded regressions against the first run.

FastAPI returned the scoped Mombasa water indicator and its resolvable page-one citation. The corresponding future-period question abstained. All six Streamlit views loaded at 1,440 px and 390 px without document-level horizontal overflow. The release contains six desktop screenshots and a mobile example.

The local pip-audit report identified one unresolved Pillow 13.0.0 advisory, CVE-2026-137940. It listed no fixed release. Review that advisory and repeat the dependency audit before public deployment. The CI workflow retains the failing dependency gate. The licence position for redistributed publisher extracts is unconfirmed, so the candidate ships no publisher PDFs, full text, private databases or embeddings.
