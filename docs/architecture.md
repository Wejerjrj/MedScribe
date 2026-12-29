# MedScribe architecture

This document explains **how the code is built and why**. What each screen does is in `docs/CARTE_PROJET.md`
(French); installation and evaluation results are in the `README.md`.

In one sentence: a modular, monolithic **FastAPI** API, a relational database where every piece of health data is
**encrypted column by column**, a **Celery worker** for audio (Whisper runs on our own machines: audio never leaves),
**Claude** for drafting and for the Jarvis copilot, always **checked by code**, and a web interface with **no
dependencies and no build step**.

> The code itself (identifiers, comments, error messages, commit history) is in French: it was the working language
> of the project. The interface is translated into 6 languages.

## 1. Overview

```mermaid
flowchart LR
    subgraph Browser
      UI[index.html + static/js/*.js<br/>one script per screen, strict CSP]
      PUB[Public pages<br/>rdv.html · document.html]
    end
    UI -->|short JWT + renewal| API
    PUB -->|random token, stored hashed| API
    subgraph Server
      API[FastAPI · app/main.py<br/>headers, logs, 17 routers]
      MET[Business rules<br/>app/*.py]
      IA[app/llm/<br/>report · Jarvis · document reading]
      W[Celery worker · app/worker.py<br/>local Whisper, scheduled jobs]
    end
    API --> MET --> DB[(PostgreSQL / SQLite<br/>Fernet columns)]
    API --> IA
    API -->|encrypted audio chunks| R[(Redis)] --> W
    W --> IA
    IA -->|text only| C[(Claude API)]
    MET -->|SMS · e-mail| EXT[(Providers<br/>simulated until connected)]
```

| Layer | Where | Rule |
|---|---|---|
| Interface | `app/static/` | No framework, no `innerHTML` (`h()` helper), texts in `static/langues/*.json` (6 languages). |
| HTTP routes | `app/routers/*.py` | Thin: check access, call the business rule, write the audit line, `commit`. |
| Business rules | `app/*.py` | One rule = one module (`prise_rdv`, `liens`, `courriels`, `consentement`…), testable without HTTP. |
| AI | `app/llm/` | Every call to Claude goes through `llm.client._ask_claude`; every answer is re-checked by code. |
| Data | `app/models.py`, `migrations/` | SQLAlchemy 2, hand-written Alembic migrations tested in both directions. |
| Background | `app/worker.py` | Audio, reminders, backups, audit-log sealing, incident detection, purges. |

## 2. Modules

**Foundation**: `config.py` (every setting, validated at startup: an invalid key stops the server), `database.py`
(engine, session, and the only two functions that know SQLite forgets time zones: `en_utc`, `pour_requete`),
`models.py`, `schemas.py` (API input and output, validated by Pydantic), `i18n.py` + `langues.py`.

**Security**: `security.py` (scrypt passwords, JWT, rate limiter, token fingerprints), `totp.py` (two-factor
authentication), `crypto.py` (encrypted columns, encrypted files, key rotation with `rotation_cles.py`), `audit.py`
(access log, sealed by an HMAC chain), `alertes.py` (incidents), `journaux.py` (no data in server logs),
`sauvegarde.py` (backups), `retention.py`.

**Consultation**: `flux.py` (live listening: chunks, lock, cutting at silences), `llm/transcription.py` (Whisper),
`notes.py` (notes during the consultation), `llm/compte_rendu.py` (checked report drafting), `brouillon.py` (one
single way to fill a draft, whatever the input), `doublons.py` (the same molecule twice), `consentement.py`, `pdf.py`.

**Practice**: `routers/patients.py` (including `creer_patient`, the only place a patient record is created),
`routers/agenda.py`, `routers/taches.py`, `documents.py`, `fichiers.py`, `cabinet_export.py`, `import_patients.py`,
`import_cabinet.py`, `zikaron.py` (archives agent).

**Patients and the outside world**: `sms.py`, `rappels.py` (reminders), `resultats.py`, `courriels.py` (the doctor's
mailbox: single entry point and single sending point), `courriels_patients.py`, `ses.py` (Amazon SES, request
signing written by hand), `liens.py` (PDFs through secure links), `prise_rdv.py` (public booking page).

**AI (`app/llm/`)**: `client` → `contexte` → `transcription`, `compte_rendu`, `lecture_documents`, `pharmaco`, and
Jarvis in four files: `jarvis_outils` (tool descriptions, arguments re-checked), `jarvis_dossiers` and
`jarvis_agenda` (what each tool does), `jarvis` (rules and the conversation loop). `from app import llm` gives access
to everything; a function that a test replaces is replaced **in its own module** (`llm.client._ask_claude`).

## 3. A consultation, end to end

```mermaid
sequenceDiagram
    participant M as Doctor (browser)
    participant A as API
    participant R as Redis
    participant W as Worker
    participant C as Claude
    M->>A: patient consent (name typed, logged)
    M->>A: /direct/paquets (every 30 s, audio encrypted on disk)
    A->>R: transcrire_flux task
    R->>W: one round at a time (local lock + Redis lock)
    W->>W: local Whisper, cut at silences, language of each passage
    W->>C: live notes (text only, every ~2.5 min)
    M->>A: /direct/fin
    W->>C: report + prescription (structured output)
    W->>W: checks: word-for-word quotes, numbers, drug registry
    W->>A: draft + warnings (status draft)
    M->>A: reviews, corrects, /validate → locked
    M->>A: /pdf, or a secure link for the patient
```

Three paths lead to the same draft: **dictated text** (`/consultations/text`, synchronous), **audio file**
(`process_audio_task`) and **live listening** (`transcrire_flux`). All of them end in `brouillon.remplir_brouillon`:
one single way to produce a draft and its warnings. A validated consultation is never rewritten: **dated addenda** are
added, or a **correction** first stores the previous version (nothing is ever erased from the medical record).

## 4. Security, in layers

1. **Isolation**: every access goes through `get_patient_or_404` / `_get_consultation`, which filter on the logged-in
   doctor and return the same 404 as a non-existent id (you cannot guess that a record exists).
2. **Encryption at rest**: `EncryptedText` / `EncryptedJSON` / `EncryptedBytes` on all health data; pending audio is
   encrypted on disk and decrypted in memory only; backups are encrypted and read back to verify them.
3. **Session**: short JWT renewed by activity, 12 h at most since login, revocable (`ver`), two-factor authentication
   mandatory for real accounts.
4. **Public link tokens**: random (256 bits), only their hash is stored, masked in logs; Israeli ID number and 5
   attempts to open a document.
5. **Traceability**: every business action writes an audit line (never any medical content); the log is sealed every
   hour; tampering or bulk access raises an alert.
6. **Browser**: strict CSP with no inline script, no `innerHTML`, COOP / CORP, HSTS behind the proxy.
7. **AI**: Jarvis only sees the doctor's own records; after reading an e-mail it can no longer act during the same
   turn (an e-mail never makes Jarvis act); a deletion always waits for the doctor's click.

## 5. The AI is never the source of truth

Claude drafts, code verifies: word-for-word quotes (`check_grounding`), numbers that were never said, drugs missing
from the transcript or from the Israeli registry, the same molecule twice, a pharmacological check against the
patient's record. Whatever cannot be verified becomes a **warning** next to the draft, never a silent fix. Jarvis's
rules and tools are **fixed** (no variable data) so that the prompt cache holds (`tests/test_cache_jarvis.py`): a
message costs about 4 times less. Every model is a setting (`ANTHROPIC_MODEL`, `NOTES_MODEL`…), never hard-coded.

## 6. Decisions and their reasons

| Decision | Why |
|---|---|
| Modular monolith, no microservices | One team, one product: one deployment, one database, clear boundaries per module. |
| Whisper on our machines | Consultation audio never leaves the infrastructure; only text goes to Claude. |
| No vector database for Jarvis's memory | History is re-read from the database (already encrypted, isolated, deleted in cascade): nothing to keep in sync. |
| Interface without framework or build | Nothing to update, no third-party code in the browser, strict CSP possible. Classic scripts (no ES modules): shared state stays exactly as tested. |
| Dates in UTC, time zone sent by the browser | "Today" is computed in the doctor's time zone (Israel by default); one single clock (`agenda.maintenant`), frozen in tests. |
| Israeli registry as the only drug database | Official list, updated weekly by the worker, checked before being written. |
| Providers (SMS, e-mail) simulated by default | The whole flow is testable without any paid account; one setting connects the real provider. |

## 7. Tests and tooling

- **~3,250 tests** (`pytest`, ~25 min on a laptop without a GPU), with no external service: fake Claude server
  (`claude` fixture), unreachable Redis, simulated Whisper. Tables are created once and emptied between tests.
- **Interface**: `tests/test_frontend.py` reads the scripts in the order of `index.html`; `python -m tools.apercu_ui`
  drives a real browser on a throwaway demo (4 widths, light and dark, 6 languages) and rejects broken text,
  horizontal overflow and JavaScript errors.
- **Architecture guards**: `test_regles_communes.py` (a rule is not rewritten elsewhere), `test_cache_jarvis.py`,
  `test_isolation.py`, `test_cles_chiffrement.py` (every encrypted column is known to the key rotation),
  `test_scripts_des_outils.py`.
- **Evaluations** (`evals/`, real API, paid): reports, Jarvis, documents, archives, live listening.
- `ruff` (rules in `pyproject.toml`), `pip-audit` for known vulnerabilities in libraries.

## 8. Adding a feature

1. The business rule in an `app/<topic>.py` module (not in the route), with its tests written first.
2. The route in `app/routers/`: access through `get_patient_or_404`, audit line, `commit`.
3. A new column: hand-written Alembic migration, tested up and down; health data = an encrypted column (key rotation
   picks it up automatically).
4. The screen in the matching script (`static/js/`), texts in the 6 language files.
5. A Jarvis tool: description in `jarvis_outils` (fixed order), action in `jarvis_dossiers` or `jarvis_agenda`,
   added to `OUTILS_LECTURE` if it changes nothing.
