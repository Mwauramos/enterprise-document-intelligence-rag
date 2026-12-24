# Security and limitations

The API and UI bind to loopback by default. API uploads and mutations require an admin token. A separate read token protects read endpoints if configured. UI uploads require an explicit local setting. Demo mode disables mutations, UI uploads and external generation. Use one vault per trust boundary. There is no application-level multi-tenant authorization.

Ingestion validates extension and filename, Office archive paths and uncompressed sizes, XML, PDF page count, row count and extraction output. Local OCR has a subprocess timeout. Native parsers still run in-process. Shared or public deployment needs process isolation, whole-request time limits, resource quotas and reverse-proxy rate limiting.

Offline selection rejects known manipulation cues and copies evidence from the index. The optional provider selects only existing evidence IDs. Sources can contain misleading information and the selector can choose irrelevant evidence. When enabled, the external provider may receive question and passage text and incur charges. The optional adapter was tested at the selection interface without a live external request.

The SQLite file stores original uploads and derived chunks. Keep it private and set filesystem access and retention appropriate to each collection. Deleting a document removes active rows. Existing backups and SQLite free pages need independent retention controls. Event logs contain timing and status, without questions or extracted content. A focused credential-pattern scan is part of release checks.

This app supports aggregate research. It is unsuitable for patient diagnosis, clinical triage, individual inference or causal interpretation. The default index uses PDF text, with warnings for blank and unreadable pages. Real OCR requires local Tesseract and language data. Complex multi-page and merged-cell tables require further extraction work. Comparisons show parallel source evidence and preserve edition provenance. Methodological differences require analyst review.

## Final release status

Pillow is pinned to the official upstream commit containing the fix for CVE-2026-137940, with the source tarball hash enforced by pip. This uses an upstream development build until a patched stable wheel becomes available. The preview refuses checksum mismatches before indexing, uses a fresh vault and clears provider and local cross-encoder overrides. The defined scope remains a loopback-tested archive demo. [Upstream advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)
