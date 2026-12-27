# Experimental Kenyan document intelligence

This extension closes the Kenyan optimisation programme. The existing American archive remains the public default. The Kenyan preview is an opt-in research configuration with known reliability limits.

## Three environments

| Environment | Entry point and corpus |
| --- | --- |
| Live American archive | Existing Streamlit deployment and archival entry point. It serves the existing public-domain American archival collection. |
| Experimental Kenyan preview | Explicit local launch of **kenya_phase3_app.py**. Searches 11 curated summaries of publisher abstracts and 75 annual observations across three Kenyan national indicator series. |
| Extended Kenyan local workspace | Explicit local mode with an authorised private vault. The measured research environment used 39 publications, five national series and a small set of source-verified county and national observations. |

[Open the live American archive](https://zenik-document-intelligence.streamlit.app/). [Cleared publisher-summary inventory](../kenya_data/phase2/cleared-publications.json). [Public indicator attribution and licence inventory](../kenya_data/phase2/public-series.json). [Local publisher register](../kenya_data/register.json).

## Architecture

~~~mermaid
flowchart LR
  P[Cleared catalogue summaries and national indicators] --> L[Explicit public or local source scope]
  V[Separately authorised local PDF and observation vault] --> L
  Q[Research question] --> I[Resolve entity, indicator, place, period and operation]
  I --> E[Retrieve each required observation or source independently]
  L --> E
  E --> S[Check measurement scope, evidence and exact source locator]
  S --> N[Decimal arithmetic and citation composition]
  S --> A[Partial evidence, clarification or abstention]
  N --> R[Streamlit answer, source inspector and charts]
  A --> R
  N --> X[Frozen benchmark and redacted evaluation evidence]
~~~

Catalogue retrieval starts with title, alias and indicator matching. In the wider workspace, document retrieval uses the existing BM25 and dense TF-IDF/SVD index with reciprocal rank fusion and term coverage. Structured observations are selected by locked series, geography and reporting year. Calculations distinguish percentage points from relative percentage changes. Values and citations may be returned for the portion of a query the system can verify. County counts and national indicators use distinct source scopes. The system serves curated summaries and aggregate values in public-preview mode. It does not redistribute publisher PDFs, full texts, third-party charts or photographs.

![Research Workspace showing a cited numerical comparison](../visuals/kenya-experimental/research.png)

## Frozen evaluation

Both runs used 82 independently authored prompts with separate scope-specific expected outcomes. Both used unchanged correctness, cross-year, abstention and execution gates. No exact questions or year-and-quoted-title-masked templates from the preceding two Kenyan benchmarks were admitted. Labels were annotated from publisher records, source pages and verified calculations. No independent human label verification occurred. Full questions, answers, review worksheets and private citation traces remain local. The numeric aggregates and outcome categories are published.

| Metric | Experimental Kenyan preview | Extended local workspace |
| --- | ---: | ---: |
| Overall correctness | 68/82 | 68/82 |
| Cross-year accuracy, eligible cases | 9/10 | 12/13 |
| Multi-step accuracy, eligible cases | 8/9 | 12/13 |
| Abstention recall | 34/36 | 19/22 |
| Evidence retrieval recall | 84/94 | 104/116 |
| Citation precision | 84/88 | 104/109 |
| Numerical accuracy | 32/38 | 44/51 |
| Unsupported emitted evidence or calculation units | 7/110 | 8/146 |

Both scopes fell below 85% overall correctness and 95% abstention recall. Both passed the 80% cross-year gate. Remaining false-support cases include answering an installed renewable capacity request with electricity access figures and providing a change-related value without a baseline. The extended local run also produced a figure in response to a request to pool incompatible fertility estimates. Further work could tighten measure and denominator validation, negation and paraphrase handling, comparison operand order, and independently reviewed labels. No further optimisation is underway.

The earlier 197-question Kenya benchmark and 61-question challenge remain preserved separately. The latter scored 39/61 in Phase 2 and 59/61 when revisited as development evidence. This is a paired diagnostic on known questions. The final 82-question run supplies the independent scope comparison above. Existing repository historical benchmark files retain their prior identities and hashes. [Public-scope aggregates](../reports/kenya-phase3-final-public-summary.json). [Local-scope aggregates](../reports/kenya-phase3-final-local-summary.json).

## Reproduction and deployment boundaries

From the repo root, run the built-in preview on loopback:

~~~bash
docker build -f Dockerfile.kenya-preview -t kenya-research-preview .
docker run --rm -p 127.0.0.1:8501:8501 kenya-research-preview
~~~

The image builds from pinned packages and runs from the included cleared source records. No paid service or network access is needed for inference. External publisher links still need a connection. A local install can also run **python -m streamlit run kenya_phase3_app.py** in the project environment. Verify the behavior with **python -m pytest tests/test_kenya_phase3.py -q**.

For the extended workspace, place authorised originals under the **pdfs** directory of a dedicated **KENYA_ROOT**. By default this is the ignored **.kenya** directory. Use the SHA-256 values and source links in the register to identify exact editions. **python -m kenya.indexing --no-ocr** builds the local vault. With the authorised DHS and census files present, **python -m kenya.build_observations** regenerates local numerical annotations using two PDF parsers. Install the pinned pypdf checks dependency for that step. Keep generated annotations and vaults private. For local mode, place the local annual indicator file in **phase2/local-series.json** under **KENYA_ROOT** and set **KENYA_PHASE3_MODE=local** before starting the same app. The bundled public indicator JSON provides a reduced three-series starting point. The exact five-series historical fixture, complete final benchmark and local evidence vault were separate controlled inputs, so the public snapshot reproduces the public configuration and smoke tests without claiming to rerun the full final evaluation.

The existing **app.py**, archive launcher and manifest, production Dockerfile, dependency lock, Streamlit settings and workflows are byte-for-byte preserved by this change set. The Kenya entry point and Dockerfile require explicit selection. Streamlit Community Cloud tracks a configured repository, branch and file. Verify the live deployment coordinates in the owner console before merging any production-tracked branch. Publishing the extension on an unwatched branch is the lower-risk first release. [Streamlit deployment coordinates](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy).

## Source permissions

The preview includes independently written summaries of eleven item records marked CC BY 3.0 IGO and selected WDI data points described as CC BY 4.0 on the individual indicator pages. Per-source credit, links and scope are in the two public inventories. Adaptations are ours and do not imply World Bank endorsement. The wider source register is bibliographic metadata for authorised local use. Files, extracted text, original tables, private indexes and local annotations are excluded. Where local-source access or redistribution rights were unclear, the materials remain outside the proposed public change set. [Repository terms](https://www.worldbank.org/ext/en/legal/terms-conditions/open-knowledge-repository). [Dataset terms](https://www.worldbank.org/ext/en/legal/terms-conditions/datasets). [CC BY 3.0 IGO](https://creativecommons.org/licenses/by/3.0/igo/). [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
