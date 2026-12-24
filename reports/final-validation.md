# Release candidate evaluation

## Benchmark lineage

The original 100 questions and their SHA-256 are preserved. Its 80-question comparison is configuration-selection evidence. Only the original 20 development questions informed the imprint remediation. The frozen pipeline uses table-aware chunks (180 words, 30 overlap), local dense TF-IDF/SVD vectors, and IDF-weighted query-term coverage over up to 24 candidates, returning five. The implementation is `SearchIndex.coverage` in `rag/search.py`. The optional sentence-transformers cross-encoder did not run in either evaluation.

The new benchmark has 63 questions over 13 publisher PDFs absent from the selection corpus. It includes ten other county fact sheets and three earlier survey editions. The config records the exact retrieval and parsing source hashes. No implementation changes were made based on the final answers. The runner refuses to overwrite a result. [Frozen configuration](../evaluation/frozen_config.json) · [Final labels](../evaluation/final_questions.jsonl) · [Final source manifest](../data/final_manifest.json)

The 51 positive questions were assistant-authored. An independent pypdf pass verified their county/national columns, inequality markers and report imprints directly against the pinned publisher bytes. The application uses PDFium. The 12 unsupported cases are assistant-authored scope tests with rationales. No human reviewers participated. County fact-sheet templates still overlap, so this result measures transfer to unseen documents within the survey series.

## Results

| Metric | Result | Denominator |
|---|---:|---|
| Recall@5 | 92.2% | 51 answerable questions, mean source-page recall |
| Precision@5 | 20.4% | 255 rank positions over answerable questions |
| MRR / nDCG@5 | .827 / .849 | 51 answerable questions |
| Citation correctness | 100% | 46/46 emitted citations supported a labelled fact |
| Essential-fact completeness | 81.2% | 56/69 source-labelled facts |
| Numerical accuracy | 90.0% | 54/60 non-imprint numerical facts |
| Fully correct answerable responses | 80.4% | 41/51 |
| Correct abstention | 100% | 12/12 unsupported cases |
| Cross-document and cross-edition correctness | 62.5% | 5/8 combined cases |
| Query p95 | 9.0 ms | 63 warm offline queries on the Windows evaluation run |
| Execution errors and API spend | 0 | 63 offline calls, zero external tokens |

All three proposed gates passed. A citation score of 100% is conditional on an excerpt being emitted. It does not represent full answer coverage. The 12/12 abstention result has a Wilson 95% interval of roughly 76%–100% under a binomial sampling model. This does not account for template or label-selection effects. [Raw run and case outcomes](runs/final-release.json)

| Category | Fully correct | Findings |
|---|---:|---|
| Direct table lookup | 24/30 | Source-page recall can succeed even when the exact table row falls out of the top five. |
| Within-table comparison | 10/10 | Both cells were present after numeric scoring was corrected. |
| Cross-county comparison | 5/5 | Both fact-sheet results matched in these cases. |
| Publication year | 2/3 | The 1998 edition's imprint page was absent from the top five. |
| Cross-edition publication years | 0/3 | Neither required imprint page appeared in the top five on any of these three questions. |
| Unsupported | 12/12 | All questions in this subset triggered abstention. |

Cross-edition comparison remains the principal analytical limitation. The 1998 report's issue imprint compresses the month and year in the extracted text and the frozen front-matter recognizer expects whitespace. Treat the final set as a one-time evaluation for this release. If future work uses these cases to improve retrieval, use a new independent final benchmark.

## Diagnosis of the seven original answerable failures

| ID | What failed |
|---|---|
| Q021 | Replay returned the correct <1% cell. The original scorer rejected the printed inequality. |
| Q062 | Replay returned the correct 6.0 children per woman. The original scorer rejected the decimal spelling of an integral value. |
| Q079 | Volume 2 interior pages displaced the Volume 1 imprint. No excerpt was emitted. |
| Q081 | All five candidates were from the wrong edition, so the 2014 title-page imprint was missing. |
| Q082 | The right report was retrieved but its imprint at PDF page 3 was absent. The answer abstained. |
| Q083 | The right report was retrieved but its required publication citation at PDF page 2 was absent. An off-target excerpt was emitted. |
| Q084 | The top five were all 2014 interior pages. Neither required imprint was retrieved. |

The development-only update preserves short publication imprints under a dedicated heading. Publication-date answers now require an imprint candidate and use edition terms for scope. On the 20 development questions (16 answerable, four unsupported), the selected configuration rose from 87.5% to 93.8% source-page Recall@5 and from 14/16 to 15/16 fully correct answerable responses. The development date case Q080 newly resolved to the correct page. The old 80-question run remains a diagnostic record. A post-run replay identified two metric false negatives. The evaluator now parses decimal values and checks inequality qualifiers and units. The five new regression cases test the scorer directly. Questions, labels, retrieval, reranking and generation stayed frozen. On Windows, the two final within-table answers already contained the correct cells. Rescoring raised fully correct answers from 39/51 to 41/51. [Original scorer run](final-original-scorer.json) [Original selection results](validation.md)

## Docker and release verification

The Linux container reproduced the same 92.2% source-page Recall@5 and 12/12 abstentions on the same locked input hashes. It emitted 48/48 correct citations and answered 43/51 questions fully. Windows emitted 46/46 and answered 41/51. Both environments produced 7,292 chunks and shared 7,283 chunk IDs. Nine IDs differed before index fitting, all in the 2003 and 2008–09 PDFs. Retrieval ordering also differed on two table questions, F027 and F035. The contribution of PDF extraction versus numerical ranking was not isolated. Both cleared the three defined gates. [Linux reproduction](final-docker-reproduction.json)

Docker Desktop built and ran the non-root release image. The CI commands ran locally. The test suite passed 24 tests, covering parser support for the six file formats, versions, chunking, retrieval, citation traceability, API access and Streamlit workflows. FastAPI health, a page-one real-corpus citation, abstention and disabled-by-default external generation were verified on a running container. Six application screens were checked at 1,440 and 390 CSS pixels. GitHub-hosted CI was not triggered.

Pillow was built as 13.1.0.dev0 from the published upstream security-fix revision. The upstream archive hash is pinned and the Linux wheel hash is recorded. pip check passed. pip-audit found no reported advisories in the 78 packages it could resolve. It could not match the pre-release Pillow build on PyPI. The release gate verifies that exact upstream build separately and leaves all other skips or findings blocking. This is not an operating-system image vulnerability audit. [Security evidence](final-security.json) · [Upstream fix](https://github.com/python-pillow/Pillow/commit/f1d7ae17507a9131ee5f7599dd045a6ef4d40e08)

Tesseract 5.5.0 recovered text from 2/2 selected printed pages from genuine Library of Congress scans after removing the supplied transcription layer by rendering an image-only equivalent. It recovered six of seven reference terms. The two original handwritten National Archives PDFs (three pages total) produced zero OCR blocks. The result validates the printed-page fallback and demonstrates weak handwriting support. [OCR evidence](final-ocr.json)

The proposed public preview was exercised over loopback in Docker with a dedicated four-document allowlist. Both printed volumes provided indexable text. The two handwritten facsimiles remained source links without searchable extracts. The preview rejected uploads by design, provided a working Library of Congress citation, and used zero paid services. [Preview screenshot](../visuals/demo_preview.png)

The candidate is prepared for owner review. Public repository release, hosted CI, and a public listener still require approval. The original deployment, Git refs and portfolio site were preserved. The report makes no claim about optional cross-encoder quality or human adjudication.
