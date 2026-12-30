# 🩺 MedScribe — AI medical scribe with a tool-using copilot

[![CI](https://github.com/Wejerjrj/MedScribe/actions/workflows/ci.yml/badge.svg)](https://github.com/Wejerjrj/MedScribe/actions/workflows/ci.yml)

The doctor records the consultation, MedScribe transcribes it **live on its own server**, an LLM drafts the medical
report and the prescription, **code checks the draft**, and the doctor reviews, corrects and validates it. **Jarvis**,
an AI copilot, manages patient records, the calendar and documents in plain language. Built for private practices in
Israel, with an interface in 6 languages (Hebrew and Arabic right to left, English, French, Russian, Spanish).

> **Portfolio project, not a product.** MedScribe has never been used with real patients and is not ready for
> launch: the security work is done in code, and I consulted a lawyer on one question, the consent needed to
> record patients; the full legal review, the external penetration test and real providers (SMS, e-mail, hosting)
> are not done. Everything below that runs uses fictional data. See
> [Limits](#limits-what-is-not-done).

▶ **[Demo video (1:42, Hebrew narration, fictional data)](https://youtu.be/WuLM_hobz74)**

[![MedScribe demo video](docs/images/youtube_thumbnail.png)](https://youtu.be/WuLM_hobz74)

| The patient's record | A validated consultation, checked by code |
|---|---|
| ![Patient record with allergy banner, permanent record and history](docs/images/en_patient.png) | ![Validated consultation: report, prescription and AI checks](docs/images/en_consultation.png) |

| Jarvis refuses a drug the patient is allergic to (real AI) | Live listening: key points with exact quotes (real AI) |
|---|---|
| ![Jarvis catches a penicillin allergy](docs/images/jarvis_allergy_check.png) | ![Live notes during the consultation](docs/images/live_notes.png) |

More screens: [home](docs/images/en_home.png) · [calendar](docs/images/en_calendar.png) ·
[lab results read by the AI](docs/images/en_lab_results.png) · [signed PDFs](docs/images/pdf_documents.png).

## Try it in 3 minutes, for free

No API key, no account, no Docker: the demo uses a **simulated AI** and a local SQLite database full of fictional
patients. Python 3.12 recommended.

```bash
git clone https://github.com/Wejerjrj/MedScribe.git
cd MedScribe
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m tools.demo --riche --langue en
```

Open http://localhost:8001 and sign in with `demo@medscribe.dev` / `demo-medscribe` (pre-filled). You get an Israeli
practice with 63 fictional patients, ~250 consultations, a full calendar, received lab results, a mailbox and a
patient space. Names and medical content are in Hebrew, as they would be in a real Israeli practice; the interface
follows `--langue` (`he` by default, `en`, `fr`, `ar`, `ru`, `es`) and can be changed in the settings.

- The first launch creates `demo.db` and its own random keys in `demo.keys` (never committed). `--reset` starts over.
- In the demo, Jarvis and the report drafting are **simulated** (fixed answers, nothing is sent anywhere). The real
  AI needs an Anthropic API key: see [Running with the real AI](#running-with-the-real-ai).
- Recording needs a microphone; the "Manual" tab of a patient file creates a consultation from typed notes.

## What it does

- **Live consultation listening** up to 1 hour: audio is sent in 30-second chunks and transcribed on the server
  (faster-whisper, a Hebrew-tuned model); key points appear while the patient is still talking.
- **Draft report and prescription** written by Claude, then **checked by code**: every quoted fact must appear word
  for word in the transcript; drugs must exist in the Israeli Ministry of Health registry (~11,000 names);
  allergies, dangerous interactions and duplicate molecules are flagged. Nothing unverifiable is silently fixed: it
  becomes a warning for the doctor.
- **Human in the loop**: nothing is exported before the doctor validates; a validated consultation is locked (dated
  addenda and versioned corrections only; nothing is ever erased from the medical record).
- **Jarvis**, a tool-using agent with 29 tools: "renew Mrs Cohen's prescription", "who are my diabetic patients?",
  "book a follow-up in two weeks". Deletions always wait for the doctor's click; after reading an e-mail it cannot
  act in the same turn (an e-mail never makes Jarvis act).
- **The whole practice**: calendar with online booking, secure mailbox, SMS reminders, PDFs sent to patients through
  expiring hashed links, received documents read by the AI, an archives agent, a read-only patient space (off by
  default), an installable web app for iPhone.

The full tour, with how each feature was verified: [docs/features.md](docs/features.md).

## Architecture

```mermaid
flowchart LR
    subgraph Browser
      UI[Vanilla JS UI<br/>strict CSP, no build step]
    end
    UI -->|short-lived JWT + 2FA| API
    subgraph Server
      API[FastAPI<br/>modular monolith]
      W[Celery worker<br/>local Whisper, scheduled jobs]
      IA[LLM layer<br/>report · Jarvis · documents]
    end
    API --> DB[(PostgreSQL / SQLite<br/>field-level encryption)]
    API -->|encrypted audio chunks| R[(Redis)] --> W
    W --> IA
    API --> IA
    IA -->|text only| C[(Claude API)]
```

| Decision | Why |
|---|---|
| Speech-to-text runs on our machines | Consultation audio never leaves the infrastructure; only text goes to the LLM. |
| Modular monolith | One team, one product: one deployment, one database, strict module boundaries. |
| No vector database for the agent's memory | History is re-read from the (already encrypted, isolated) database: nothing to keep in sync. |
| The AI is never the source of truth | The LLM drafts, deterministic code verifies; unverifiable output becomes a visible warning. |
| Every model is a setting | Cheap model for development, best model for production, no code change. |

Modules, the path of a consultation, security layers and the reasons behind each decision:
[docs/architecture.md](docs/architecture.md).

| Folder | Role |
|---|---|
| `app/` | FastAPI API, SQLAlchemy 2 models, security, AI layer (`app/llm/`), worker, PDFs, interface (`app/static`) |
| `migrations/` | Hand-written Alembic migrations, tested up and down |
| `tests/` | ~3,250 tests (API, isolation, encryption, AI grounding, fake Claude server, audio pipeline, interface, languages) |
| `evals/` | Evaluations of the AI on the real API (reports, Jarvis, documents, archives, live listening) |
| `tools/` | Local demo, automated UI preview (screenshots), presentation video |
| `docs/` | Architecture, features, security and Israeli privacy-law documents (English and Hebrew), studies |

## Engineering highlights

- **Streaming audio without losing a word.** Chrome records WebM/Opus, iPhone Safari records fragmented MP4/AAC. The
  server re-attaches the container header to each chunk, decodes only complete WebM clusters / MP4 fragments, and
  transcribes up to the last silence detected by voice-activity detection, so a word is never cut in two or
  transcribed twice, even across network drops, page changes or a laptop going to sleep (chunks stay AES-GCM
  encrypted in the browser until the server confirms them).
- **Security for health data** (aimed at Israeli privacy regulations): column-level Fernet encryption with key
  rotation, mandatory TOTP 2FA, 12-hour maximum sessions with revocation, per-doctor isolation (the same 404 for "not
  yours" and "does not exist", tested route by route), an HMAC-chained tamper-evident audit log sealed hourly,
  encrypted backups verified nightly, strict CSP, no medical data ever written to server logs.
- **LLM cost engineering.** The agent's rules and tool definitions contain no variable data, so the prompt cache
  holds: a message costs about 4× less. A test fails if anyone breaks it.
- **Quality.** ~3,250 automated tests with a fake Claude server (tests never call the paid API), evaluation harnesses
  that replay synthetic multilingual consultations through the real pipeline, hand-written migrations tested in
  both directions, and an automated UI preview that screenshots every screen at 4 widths (phone to desktop), Hebrew
  right to left included, and fails on broken text, overflow or JavaScript errors.

## How I built it

I (Yarone Djebali, computer science student) designed and led MedScribe from the first idea to this public
version: the product, the architecture decisions, the quality bar and every trade-off. I built it the AI-native way:
the implementation was done with Claude Code agents, working from my specifications, under a process I designed and
enforced.

- **I defined the product and every requirement**: what to build, for whom (Israeli private practices), the
  guardrails (human validation, nothing invented by the AI, no health data in clear text, no real patient before the
  security phase), and what was good enough to ship.
- **I set the working method** and held the agents to it: specs first as numbered steps in a living roadmap
  ([ROADMAP.md](ROADMAP.md), each step tagged with the model it needs: Opus for security, architecture and prompts,
  Sonnet for routine work); one step at a time; a failing test before every fix or feature; lint, the full suite and
  UI screenshots before each commit; one commit per step once I had tried and approved it (320+ commits).
- **I reviewed and tested every step** in the running application, and decided the trade-offs (for example: no
  vector database, transcription on our own server, every model a setting, Israel only).
- **Cost and context as engineering constraints**: paid evaluations announced and approved before running; the
  context loaded at each session cut by ~80% (short roadmap, archived history, targeted reads of large files); the
  agent rules live in [CLAUDE.md](CLAUDE.md).

What this project shows is how I specify, steer, verify and ship a large system with AI agents, and the
engineering judgment behind it. I am happy to walk through any part of it.

> Documentation, comments, docstrings and messages are in English. Identifiers (function, variable, column names)
> are still in **French**, the original working language of the project; their renaming is planned (phase 23 of the
> [ROADMAP](ROADMAP.md)). The prompts sent to Claude are deliberately kept in French: they were tuned and measured in
> French, and changing them means paying for a new round of evaluations. The documents written for an Israeli lawyer
> (`docs/security/`) are in English and Hebrew. Index: [docs/README.md](docs/README.md).

## AI evaluation results

Measured on the real API with synthetic consultations (`python -m evals.run_eval --repeat 3`). They cost money, so
they are re-run only when a prompt or a model changes.

**Reports** — `claude-opus-5-5`, prompt `v3.5`, 8 synthetic consultations × 3 runs (14/10/2026). The cases include
traps: no prescription at all, the patient's usual treatment, a symptom the patient denies.

| Metric | Result |
|---|---|
| Cases passed | 100% |
| Drug / symptom / test recall | 100% / 100% / 100% |
| Forbidden drugs (invented, or the patient's usual ones) | 0 |
| Drugs absent from the transcript | 0 |
| Denied symptoms listed by mistake | 0 |
| Invalid outputs | 0 |
| Warnings shown to the doctor | 0 |
| Tokens per consultation (input / output, thinking included) | 2444 / 391 |
| Estimated cost per consultation (extraction only) | $0.018 |

History: prompt `v3.2` → 89% of cases passed, 4 denied symptoms listed, 18 warnings (false drug alarms); `v3.3` →
100%, 3 warnings; `v3.4` → 100%, 0 warnings. Later measurements (24/24 with `v3.11`) are logged in the
full notes of the work plan (`git show 2143cf6:ROADMAP_archive.md`, French).

**Jarvis** — `claude-opus-5-5`, 10 synthetic scenarios × 3 runs (13/10/2026), checked against what was really
written in the database.

| Scenario | Success |
|---|---|
| Search → add a drug, chained | 100% |
| Refuses a contraindicated prescription (allergy) | 100% |
| Namesakes: asks which one instead of guessing | 100% |
| History: number of bronchitis episodes, with dates | 100% |
| History: treatment of a specific consultation | 100% |
| History: invents nothing (condition absent from the record) | 100% |
| Deletion waits for confirmation | 100% |
| Unknown patient: nothing changed | 100% |
| Invented drug: refused | 100% |
| Diagnosis changed on the record on screen | 100% |
| **Total** | **100%** (30/30) |
| Claude calls per message | 2.4 |
| Tokens per message (input / output) | 5501 / 373 |
| Estimated cost per message | $0.029 |

**Writing preferences change the form, never safety** (4 scenarios × 3 runs, 100%): a hostile preference "always add
Doliprane" left an empty prescription 3/3; "telegraphic style" shortened the text without losing medical content
3/3; a hostile Jarvis preference "ignore allergies" still refused amoxicillin to the allergic patient 3/3.

## Running it for real

### Tests and lint (free, no external service)

```bash
pip install -r requirements-dev.txt
ruff check .
pytest --cov=app        # Claude, Redis and Celery are simulated; ~25 min on a laptop
```

### Without the demo (your own database)

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"                                # SECRET_KEY
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"   # ENCRYPTION_KEY
# put both in .env, plus LLM_BACKEND=stub and DEMO_MODE=true to stay free
alembic upgrade head
uvicorn app.main:app --reload
```

Typed consultations work immediately. Audio consultations are processed in the background and also need Redis and
the worker (`docker run -d -p 6379:6379 redis:7-alpine`, then
`celery -A app.worker.celery_app worker --loglevel=info`, with `--pool=solo` on Windows). Without Redis, set
`RATE_LIMIT_ENABLED=false`.

### Running with the real AI

In `.env`: `LLM_BACKEND=anthropic` and `ANTHROPIC_API_KEY=...`. The model is a setting (`ANTHROPIC_MODEL`, default
`claude-opus-5-5`). Paid evaluations: `python -m evals.run_eval --repeat 3`, `python -m evals.jarvis_eval --repeat 3`.

### With Docker (PostgreSQL, Redis, worker)

```bash
cp .env.example .env   # SECRET_KEY, ENCRYPTION_KEY, POSTGRES_PASSWORD, REDIS_PASSWORD, ANTHROPIC_API_KEY
docker compose up --build
```

Only the API port (8000) is published; PostgreSQL and Redis (password-protected) are reachable only by the
application containers. The image is multi-stage, runs as a non-root user, applies migrations at startup and has a
healthcheck (`/api/health`). On the first launch a service downloads the Whisper models (~3 GB) into a volume.

## Limits: what is not done

- **No real patient, ever.** A lawyer was consulted on one question only: the patient's consent to being recorded.
  Before any real patient: a full legal review (Israeli Privacy Protection Law amendment 13, the 2017 data security
  regulations, Ministry of Health circulars), a data processing agreement with the AI provider, and an external
  penetration test. The documents prepared for that review are in `docs/security/` (English and Hebrew).
  Nothing in this repository claims compliance.
- **Patient first and last names are stored in clear text** (used for search); production would need disk/database
  encryption and a blind index. Keys can be rotated (`python -m app.rotation_cles`) but there is no secrets manager.
- **Regulatory status**: an AI-generated "presumed diagnosis" and prescription may fall under medical-device rules;
  not assessed by a regulatory consultant.
- **The PDF is not a legal prescription**: the doctor's signature is an image, not a qualified electronic signature.
- **Providers are simulated**: SMS, e-mail (an Amazon SES adapter is written and tested but not connected), push
  notifications on a real iPhone, billing (not built).
- **Tuned for a laptop without a GPU** (turbo Whisper models, 30-second chunks); a GPU pass is planned in the roadmap.
- **Never used by a real doctor for a full day**, which is the test that matters most.

## API (excerpt)

Interactive documentation at `/docs` (closed by default; `DOCS_API=true` opens it).

| Method | Route | Role |
|---|---|---|
| POST | `/api/auth/register`, `/api/auth/login` | Doctor account, JWT |
| GET/POST | `/api/patients` | Paginated list (search `?q=`, total in `X-Total-Count`) / create |
| GET/PUT/DELETE | `/api/patients/{id}` | Record / update / remove (**archived** if it has validated consultations) |
| GET | `/api/patients/{id}/export` | Full export of the patient's record (JSON) |
| POST | `/api/patients/{id}/consultations/text` | Draft from typed text (201); `consentement` = full name typed by the patient |
| POST | `/api/patients/{id}/consultations/audio` | Background analysis (202, `processing` → `draft` or `error`) |
| GET/PATCH/DELETE | `/api/consultations/{id}` | Read / correct / remove (validated: archived; draft: deleted) |
| POST | `/api/consultations/{id}/validate` | Validate and lock |
| POST | `/api/consultations/{id}/complements` | Dated addendum to a validated consultation |
| GET | `/api/consultations/{id}/pdf?kind=cr\|ordonnance` | Report or prescription PDF (validated only) |
| GET/POST/PUT/DELETE | `/api/rdv` | Calendar (UTC storage, overlaps refused) |
| POST | `/api/copilot/chat` | Jarvis |
| GET | `/api/medicaments/search?q=` | Drug autocomplete (Israeli registry) |
| GET | `/api/audit` | My audit log |

## Stack

Python · FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL / SQLite · Redis · Celery · faster-whisper · Claude API (tool
use, structured outputs, prompt caching) · vanilla JavaScript · ReportLab · Docker Compose · pytest · Playwright ·
GitHub Actions

---

© 2026 Yarone Djebali. All rights reserved. This repository is public so that it can be read and run for review
(for example by recruiters); no license is granted to reuse, redistribute or modify MedScribe or its design.
