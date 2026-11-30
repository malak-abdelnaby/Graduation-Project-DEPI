# syntax=docker/dockerfile:1
# Intervo backend image, built in stages (a "multi-stage build"):
#   builder -> installs Python packages into a virtual environment and downloads the
#              sentence-embedding model (pinned revision) into /opt/models
#   test    -> builder + dev/ML tools + tests (used by `docker compose --profile test`)
#   ml      -> builder + training tools (used by `docker compose --profile ml`)
#   runtime -> slim final image: venv, embedding model, app code and the trained model
#              artifact, running as a non-root user and fully offline

ARG PYTHON_IMAGE=python:3.12-slim-bookworm

FROM ${PYTHON_IMAGE} AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
WORKDIR /app
# Copy only the requirements first: Docker caches this layer, so editing app code
# doesn't reinstall every package.
COPY requirements.txt .
RUN pip install -r requirements.txt
# Download the embedding model once, at build time, at an exact revision
# (docs/decisions/0005-local-embeddings.md). The running app never needs the internet.
ARG EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
ARG EMBEDDING_REVISION=1110a243fdf4706b3f48f1d95db1a4f5529b4d41
ENV EMBEDDING_MODEL=${EMBEDDING_MODEL} \
    EMBEDDING_REVISION=${EMBEDDING_REVISION} \
    EMBEDDING_CACHE_DIR=/opt/models
RUN python -c "from sentence_transformers import SentenceTransformer as S; \
S('${EMBEDDING_MODEL}', revision='${EMBEDDING_REVISION}', cache_folder='/opt/models', device='cpu')"
# Platform v2: speech-to-text and HTTP clients in their own layer (ADR-0009, ADR-0010).
COPY requirements-ai.txt .
RUN pip install -r requirements-ai.txt
# Multilingual embeddings (ADR-0011) and the Whisper STT model (ADR-0010), pinned revisions.
ARG MULTILINGUAL_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
ARG MULTILINGUAL_REVISION=e8f8c211226b894fcb81acc59f3b34ba3efd5f42
RUN python -c "from sentence_transformers import SentenceTransformer as S; \
S('${MULTILINGUAL_MODEL}', revision='${MULTILINGUAL_REVISION}', cache_folder='/opt/models', device='cpu')"
ARG WHISPER_REPO=Systran/faster-whisper-small
ARG WHISPER_REVISION=536b0662742c02347bc0e980a01041f333bce120
# Retried: large downloads occasionally drop mid-transfer.
RUN for i in 1 2 3 4; do python -c "from huggingface_hub import snapshot_download as d; \
d('${WHISPER_REPO}', revision='${WHISPER_REVISION}', local_dir='/opt/models/whisper/small')" \
 && break || { echo "retry $i"; sleep 5; }; done \
 && test -f /opt/models/whisper/small/model.bin

FROM builder AS test
COPY requirements-ml.txt requirements-dev.txt requirements-ai.txt ./
RUN pip install -r requirements-dev.txt
ENV HF_HUB_OFFLINE=1
COPY . .
CMD ["pytest"]

FROM builder AS ml
COPY requirements-ml.txt requirements-ai.txt ./
RUN pip install -r requirements-ml.txt
ENV HF_HUB_OFFLINE=1
COPY . .
CMD ["python", "-m", "ml.train"]

FROM ${PYTHON_IMAGE} AS runtime
ARG EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
ARG EMBEDDING_REVISION=1110a243fdf4706b3f48f1d95db1a4f5529b4d41
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    EMBEDDING_MODEL=${EMBEDDING_MODEL} \
    EMBEDDING_REVISION=${EMBEDDING_REVISION} \
    EMBEDDING_CACHE_DIR=/opt/models \
    STT_MODEL=/opt/models/whisper/small \
    HF_HUB_OFFLINE=1 \
    TOKENIZERS_PARALLELISM=false
# A dedicated unprivileged user: if the app were compromised, the attacker wouldn't be root.
RUN groupadd --system --gid 10001 intervo \
 && useradd --system --uid 10001 --gid intervo --home-dir /app --shell /usr/sbin/nologin intervo \
 && mkdir -p /data/uploads \
 && chown -R intervo:intervo /data
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /opt/models /opt/models
WORKDIR /app
# Code and models are owned by root and only readable by the app user: even if the app were
# compromised, it couldn't rewrite its own code. Only /data/uploads is writable.
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
# Only the exported model artifacts, not the training code or data.
COPY ml/artifacts ./ml/artifacts
COPY docker-entrypoint.sh ./
USER intervo
EXPOSE 8000
# Readiness = database reachable and migrations applied (see app/health/router.py).
HEALTHCHECK --interval=10s --timeout=5s --start-period=40s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health/ready', timeout=4).status == 200 else 1)"
ENTRYPOINT ["sh", "./docker-entrypoint.sh"]
