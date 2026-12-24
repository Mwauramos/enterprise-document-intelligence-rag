# Baseline audit and implementation plan

The new worktree branches from c92f47fa6a880dee83f447e3420269d6f03f1e69. The original main checkout, deployed Streamlit app and its untracked requirements.txtgit are preserved. No cloud credentials or indexes were used.

The original app has a small Streamlit question flow, cached engine and expandable source previews that are useful interaction patterns. Its LlamaIndex engine depends on OpenAI embeddings and GPT-4o plus a shared Pinecone index. It has no local path, source manifest, page citation enforcement, fixed public/private boundary, repeatable corpus versions, or retrieval evaluation. The checked-in report is a demo seed without verified publication provenance. It is not in the new index. The original lock pins transitive dependencies and does not match the older hosted runtime declaration. Two tracked bytecode files have no source value.

The sibling LLMOps project has useful run summaries, latency and cost fields, quality gates and report export. Its paid LLM judge conflates answer equivalence with source faithfulness and uses a default score for invalid judge output. The new evaluator keeps the tracking pattern and uses deterministic evidence and accuracy checks rather than replaying those scores.

Implementation order: verify official sources and manifest, implement bounded parsers and provenance, build a local index and evidence-only answers, lock evaluation splits, expose the API and six-view application, then run evaluation and release QA. The original deployment is outside this branch's release.
