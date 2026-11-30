# 0005. Local CPU embeddings with `all-MiniLM-L6-v2`

- **Status:** Accepted
- **Date:** 2026-10-16

## Context
Semantic similarity (does the answer *mean* the same as the reference, even with different words?) is a core NLP feature. It is used both by ML training and at runtime, and **the same embedding model must be used in both places**, otherwise the trained model sees different features in production.

## Options considered
1. **Local `sentence-transformers/all-MiniLM-L6-v2`.** Small (~90 MB of weights), 384-dimensional vectors, runs fast enough on a CPU, Apache-2.0 licence. Works offline, and candidate answers never leave the machine.
2. **A provider embedding API.** Smaller image, but every candidate answer goes to a third party, it costs money per call, and the ML training pipeline would depend on a paid, changing external model.

## Decision
Option 1. Specifically:

- The model files are downloaded **at image build time** into the backend image, pinned by Hugging Face revision hash. The container doesn't need internet access at runtime, and builds are reproducible.
- The model is loaded **once** at backend start-up and reused (see the `ml` and `nlp` modules), never per request.
- **CPU-only PyTorch wheels** keep the image smaller. No GPU is needed.

## Consequences
- The backend image grows by roughly 1 GB (PyTorch CPU plus model weights). The exact size gets measured and documented in `DOCKER_GUIDE.md` during Phase 2.
- Backend RAM grows by roughly 300–600 MB. **Recommended host: at least 4 GB free RAM for the full stack.** Measured in Phase 8: the backend uses ≈ 0.5 GB after start-up and up to ≈ 0.75 GB in use, so the whole stack needs well under 1 GB; 4 GB leaves room for the browser, builds and training.
- First build is slower. Later builds use Docker's layer cache.
- The model name and revision are stored with every evaluation result, so historical reports stay interpretable.
