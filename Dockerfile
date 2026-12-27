FROM python:3.14-slim AS wheel-builder
WORKDIR /build
RUN apt-get update && apt-get install -y --no-install-recommends build-essential libjpeg62-turbo-dev zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN python -m pip wheel --no-cache-dir --wheel-dir=/wheels -r requirements.txt
RUN sha256sum /wheels/pillow-13.1.0.dev0-*.whl > /build/pillow-wheel.sha256

FROM python:3.14-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 RAG_ROOT=/vault
WORKDIR /project
RUN apt-get update && apt-get install -y --no-install-recommends libjpeg62-turbo tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 analyst \
    && mkdir /vault && chown analyst:analyst /vault
RUN --mount=type=bind,from=wheel-builder,source=/wheels,target=/wheels \
    python -m pip install --no-cache-dir --no-index /wheels/*.whl && python -m pip check
COPY --from=wheel-builder /build/pillow-wheel.sha256 /build-provenance/pillow-wheel.sha256
COPY --from=wheel-builder /build/requirements.txt /build-provenance/requirements.txt
COPY rag rag
COPY data data
COPY evaluation evaluation
COPY reports reports
COPY deployment deployment
COPY .streamlit .streamlit
COPY app.py .
EXPOSE 8501
USER analyst
CMD ["python", "-m", "streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501"]

FROM runtime AS checks
USER root
COPY requirements.txt .
COPY kenya kenya
COPY kenya_data/phase2/cleared-publications.json kenya_data/phase2/public-series.json ./kenya_data/phase2/
COPY tests tests
RUN python -m pip install --no-cache-dir pytest==9.2.0 pip-audit==2.10.1 pypdf==7.4.2
USER analyst
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
