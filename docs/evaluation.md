# Evaluation methodology

The corpus benchmark comprises 100 questions, with 20 in development and 80 in a checksum-locked held-out split. An independent script checks 84 answerable questions against the pinned original PDFs. The 16 negative examples were assistant-authored. No examples were human-reviewed. The question-level split shares some facts and templates between development and held-out examples. A separate publication-level evaluation would better measure transfer.

Three chunk strategies, three retrieval modes and reranking on and off produced 18 configurations. Recall and precision use distinct relevant document-page pairs. Repeated results still occupy ranks. MRR and nDCG reward early relevant results. Source coverage requires every labelled page.

Citation existence verifies each quote and location against its retrieved chunk. Citation correctness also requires a labelled fact match. Citation completeness and numerical accuracy count supported essential facts. Answerable correctness requires all expected facts and can coexist with extra off-target quotes, which lower citation precision. Exact provenance measures faithfulness to a retrieved passage. It gives no guarantee that a quoted line is relevant or reliable outside its source context. No LLM judge was used. Offline runs incurred zero provider tokens and API spend. Warm-query latency excludes index fitting.

## Label erratum before held-out execution

The original Kisumu men's education label Q021 dropped the source's `<` qualifier. The generator and parser were corrected before the first held-out execution. Question IDs, text, splits and evidence locations remained fixed. Original digest `4f6cee6a4bcda49a9aa63325d979db73915a4c6b2c0293869c9597740a547497`. The reported development and held-out comparisons use the [corrected digest](../evaluation/benchmark.sha256).

```text
python evaluation/build_labels.py --verify
python -m rag.evaluate --split development
python -m rag.evaluate --split heldout
python -m rag.evaluate --split heldout --baseline reports/runs/heldout-ec94541adc15.json
```

Use `--gates` to select a JSON quality configuration. Baseline regression comparison flags drops greater than two percentage points on gate metrics. It checks that benchmark, corpus, split and k agree.

## Final release evaluation

The original 80 held-out results influenced configuration selection and are retained as historical evidence. The original 20 development cases were used for the imprint remediation only. The separate final benchmark holds out all 13 source documents from the earlier corpus. Its positive labels use an independently implemented pypdf verifier. See the [final validation report](../reports/final-validation.md) for denominators, limitations and failed cases.
