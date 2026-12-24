# Reproduction, API and deployment

The [README](../README.md) shows the local analyst workflow. Docker is the verified route for Windows hosts. A native CPython 3.14 install of the locked Pillow source requires a C toolchain and JPEG/zlib development libraries. Use `requirements-dev.txt` for tests and the independent pypdf label verifier. See [upstream advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) and the [pinned fix](https://github.com/python-pillow/Pillow/commit/f1d7ae17507a9131ee5f7599dd045a6ef4d40e08).

## Release checks

```sh
docker build --target checks -t zenik-rag:checks .
docker run --rm zenik-rag:checks
docker run --rm zenik-rag:runtime python -m pip check
docker run --rm zenik-rag:checks python -m evaluation.audit_installed
python -m evaluation.release_check
```

Use an isolated evaluation directory. The first final command downloads the pinned new source documents and fails on checksum drift. The second independently verifies labels from those downloaded bytes. Choose a new result path for each run.

```sh
python -m evaluation.run_final --root .rag/final --out .rag/final-reproduction.json
python -m evaluation.final_labels .rag/final/downloads --verify
```

To review the initial configuration comparison, run `python -m rag.evaluate --split development` or inspect the recorded historical report. Running the old held-out benchmark against new code is a diagnostic, rather than independent evaluation.

## FastAPI

```sh
docker run --rm -p 127.0.0.1:8000:8000 -v zenik-rag-local:/vault zenik-rag:runtime python -m uvicorn rag.api:create_app --factory --host 0.0.0.0 --port 8000 --no-access-log
```

Open `http://127.0.0.1:8000/docs`. Try `GET /health`, `POST /answer` with `{"question":"In the 2022 Mombasa County fact sheet, what was the drinking water figure?","mode":"dense","rerank":true,"documents":["kdhs-mombasa"]}`, then `GET /sources/{chunk_id}`. Admin routes require a separately configured Bearer token. The default answer path is offline. Remote provider selection requires per-request opt-in and all three provider environment variables. The public preview serves only Streamlit.

## Proposed public preview

The preview creates a fresh temporary vault from four public-domain assets in [demo_manifest.json](../data/demo_manifest.json). No private vault is mounted. Fetch the assets using `python -m deployment.fixed_demo acquire --assets .rag/demo-assets` from a prepared local environment. Alternatively, use the same command inside the runtime with a writable asset directory mounted. The browser session loads only assets that pass byte and SHA-256 checks. Handwritten facsimiles with insufficient OCR remain visible as source links and stay out of search results. Add rate limits and host-level access controls before any public deployment.

```sh
docker run --rm --mount "type=bind,source=$PWD/.rag/demo-assets,target=/assets,readonly" zenik-rag:runtime python -m evaluation.verify_ocr /assets
docker run --rm -p 127.0.0.1:8501:8501 --mount "type=bind,source=$PWD/.rag/demo-assets,target=/assets,readonly" zenik-rag:runtime python -m deployment.fixed_demo serve --assets /assets --container
```

On PowerShell, replace `$PWD` in mount paths with the directoryâ€™s absolute path if required by Docker Desktop. No public deployment or GitHub workflow was triggered during local verification.
