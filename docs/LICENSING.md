# Licensing

What Intervo is built from, under which licences, and what that means for using or sharing it. This is an engineering inventory, **not legal advice**.

> **Intervo's own code licence has not been chosen yet** (owner decision). Until it is, the repository is "all rights reserved" by default. Everything Intervo *depends on* is open source or openly licensed, and Platform v2 added no paid or proprietary service.

## 1. Rules followed

- **Open source first.** Every runtime dependency, model and font is under a permissive or open licence; no service needs payment or an account to run Intervo.
- **No scraping.** Job listings come only from providers that publish public APIs or feeds for this purpose ([ADR-0013](decisions/0013-job-recommendations.md)). LinkedIn is not used in any form.
- **No redistribution of third-party data we don't have rights to.** Raw ML datasets are downloaded by a script, not committed. Job listings are cached temporarily and always link back to the source.

## 2. Models

| Model | Used for | Licence | How it gets here |
|---|---|---|---|
| `qwen3.5:4b` (Qwen team, Alibaba) | optional local LLM through Ollama | **Apache-2.0** | pulled by the operator (`ollama pull`), never bundled |
| Whisper `small` via faster-whisper (CTranslate2 conversion, Systran) | speech-to-text | **MIT** (OpenAI Whisper weights and faster-whisper) | downloaded from Hugging Face at image build time |
| `sentence-transformers/all-MiniLM-L6-v2` | English answer similarity | **Apache-2.0** | baked into the backend image at build time |
| `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (pinned revision) | Arabic answers, job matching | **Apache-2.0** | baked into the backend image at build time |
| Intervo answer-correctness model ([`backend/ml/artifacts/`](../backend/ml/artifacts/)) | layer 3 of scoring | **CC BY-SA 3.0** with attribution, because it was trained on SemEval-2013 data (see §5) | trained in this repository |
| Piper voices (optional) | local text-to-speech | per voice (most are MIT or CC BY 4.0; check each voice's model card) | installed by the operator if wanted, never bundled |

Ollama itself is MIT-licensed. Its optional Docker service uses the official `ollama/ollama` image.

## 3. Backend dependencies (Python)

All pinned in [`backend/requirements.txt`](../backend/requirements.txt), [`requirements-ml.txt`](../backend/requirements-ml.txt) and [`requirements-ai.txt`](../backend/requirements-ai.txt).

| Package | Licence |
|---|---|
| FastAPI, Pydantic, pydantic-settings, SQLAlchemy, Alembic, uvicorn, python-multipart, email-validator, spaCy, pypdf, python-docx, PyYAML, argon2-cffi, sentence-transformers, transformers, huggingface-hub, faster-whisper, CTranslate2 | MIT, or Apache-2.0 for transformers, huggingface-hub, sentence-transformers and CTranslate2 (MIT for faster-whisper) |
| httpx, uvicorn's `standard` extras, scikit-learn, NumPy, SciPy, pandas, joblib, PyTorch | BSD-style |
| psycopg 3 | **LGPL-3.0**: used unmodified as a library, which LGPL allows in software under any licence |
| PyAV (via faster-whisper) | BSD-3; its bundled FFmpeg libraries are **LGPL** builds |

Test-only tools (pytest, ruff, mypy, pip-audit) are MIT, Apache-2.0 or BSD and aren't shipped in the runtime image.

## 4. Frontend dependencies (JavaScript)

From [`frontend/package.json`](../frontend/package.json):

| Package | Licence |
|---|---|
| Next.js, React, React DOM | MIT |
| lucide-react (icons) | ISC |
| Tailwind CSS, Vitest, Testing Library, jsdom, ESLint, TypeScript, @vitejs/plugin-react | MIT, or Apache-2.0 for TypeScript |
| IBM Plex Sans, IBM Plex Sans Arabic, IBM Plex Mono (via `@fontsource`) | **SIL Open Font License 1.1** |
| Source Serif 4 (via `@fontsource`) | **SIL Open Font License 1.1** |

The fonts are self-hosted from the npm packages, so no request goes to Google Fonts or any other font CDN. The OFL allows bundling them in an application; the font files themselves must not be sold on their own.

The visual design is *inspired by* the owner's MarkeTrax design system (colour tokens, type pairing and layout patterns re-implemented in this repository). No MarkeTrax code or assets were copied.

## 5. Data

| Data | Licence | Notes |
|---|---|---|
| SemEval-2013 Task 7 (SciEntsBank + Beetle) | **CC BY-SA 3.0** | primary ML training set; downloaded by [`download_data.py`](../backend/ml/download_data.py) with SHA-256 checks; not committed ([DATASET_FEASIBILITY.md](DATASET_FEASIBILITY.md)) |
| Mohler et al. 2011 short-answer grading | GNU GPL (per the author's page) | evaluation only; not committed; not used to train the shipped model |
| Question bank, rubrics, reference answers, skills taxonomy, roles ([`backend/app/questions/`](../backend/app/questions/), [`backend/app/nlp/data/`](../backend/app/nlp/data/), [`backend/app/jobs/data/`](../backend/app/jobs/data/)) | written for Intervo | covered by Intervo's own licence once chosen |
| Arabic question translations ([`questions/i18n/ar.yaml`](../backend/app/questions/i18n/ar.yaml)) | derived from the bank above | machine-translated with the local model; not yet reviewed by a native speaker |
| Learning catalogue ([`learning/data/resources.yaml`](../backend/app/learning/data/resources.yaml)) | links only | Intervo stores titles and URLs of free resources, never their content |

## 6. Job sources

Listings are fetched from public APIs and cached for at most `JOB_LISTING_TTL_DAYS` (30 days). Each listing shows its source and links to the original posting. Terms of use vary by provider: most free job APIs ask for attribution or a link back, which Intervo always gives, and some limit request rates, which the cache respects. Before a public deployment, re-read each enabled provider's current terms.

| Source | Access | Default |
|---|---|---|
| Arbeitnow, Himalayas, Jobicy, RemoteOK | free public feeds, no key | on |
| Greenhouse, Lever, Ashby | official public job-board APIs of companies listed in the config, no key | on |
| Adzuna, Jooble | free developer keys from the provider | off until keys are set |
| Remotive | public API whose terms restrict some reuse | **opt-in only** |
| LinkedIn | not used | never |

## 7. Before publishing Intervo

1. Choose a licence for Intervo's own code (MIT or Apache-2.0 would match the dependencies) and add a `LICENSE` file.
2. Keep the ML artifact under CC BY-SA 3.0 with the SemEval attribution, separately from the code licence, or retrain on data with a more permissive licence.
3. Re-check the terms of each enabled job source for the intended audience (for example, commercial use).
4. If a hosted LLM or speech API is ever added, record its terms here and update the privacy notes.
