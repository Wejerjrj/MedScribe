# MedScribe — notes for Claude

Medical documentation assistant: the doctor dictates/records the consultation → transcription (local Whisper)
→ Claude writes a **draft** report + prescription → the doctor corrects and **validates** it (locked) → PDF.
Plus a conversational copilot, "Jarvis", that acts on the database through tool use.

**Status (owner's decision, 29/12/2026): public portfolio project, not for sale.** It is shown to recruiters and
interviewers; it is not launched and has never had a real patient. Nothing may claim it is ready for launch.

Languages (phase 23, 30/12/2026): **English** for all documentation, comments, docstrings, log / CLI / error
texts and commit messages; write new ones in English. **Identifiers** (functions, variables, modules, routes, columns)
are still **French**, the original working language (renaming them is 23.3): keep new names consistent with their
module until then. **Prompts sent to Claude** stay French (23.4: they were tuned and measured in French; changing
them needs a paid re-eval approved by the owner). The documents written for an Israeli lawyer (`docs/security/`,
`docs/clients/`) are in English and Hebrew (tests check that both versions keep the same plan). The French UI
dictionary (`static/langues/fr.json`) is a product language, not a leftover. The work plan is in `ROADMAP.md`.

## Stack
- FastAPI + SQLAlchemy 2 + Alembic; SQLite locally, PostgreSQL in Docker.
- `app/llm/` (package, 18.5c: one module per topic, listed in `app/llm/__init__.py`): faster-whisper transcription,
  report via the Anthropic API, Jarvis (`executer_commande_copilot`), pharmacological check. `from app import llm`
  then `llm.name(...)` works; a function that a test replaces is read and replaced in ITS module
  (`llm.transcription.transcrire_audio`, `llm.client._ask_claude`). `LLM_BACKEND=stub` = simulated AI (demo/tests
  without a key). Every call to Claude goes through `_ask_claude()` (model `ANTHROPIC_MODEL`, default
  `claude-opus-5-5`, fallback `fallbacks="default"`, errors → `LLMError`) and text is read with `_text()` (never
  `content[0]`: answers start with thinking blocks). `anthropic` SDK 1.x: no `temperature`/`top_p`/`top_k`.
- `app/worker.py`: Celery + Redis processes audio in the background (status `processing` → `draft` | `error`).
- `app/security.py`: scrypt, JWT HS256, Redis rate limiter (fail-open). Token (14.3e): `ver` (revocation), `auth` =
  login time, kept on renewal (`/auth/refresh`) → a session of `SESSION_MAX_HEURES` (12) at most; a token without
  `auth` is refused. API documentation closed unless `DOCS_API=true`; behind a proxy, `FORWARDED_ALLOW_IPS`
  (otherwise HSTS is never sent and rate limits apply to a single address). Headers in `main.security_and_logging`
  (CSP, COOP / CORP same-origin).
- `app/crypto.py`: `EncryptedText` / `EncryptedBytes` / `EncryptedJSON` columns (Fernet) for all health data.
  Rotation (14.3f): `ENCRYPTION_KEY` encrypts, `ENCRYPTION_OLD_KEYS` reads old data; `python -m app.rotation_cles`
  re-encrypts (any new encrypted column is picked up automatically). Audio waiting for the worker (14.3f2): encrypted
  on disk (`FichierChiffre` / `lire_chiffre`), decrypted in memory only; never clear audio on disk.
  Patient e-mail (16.5b): `email` encrypted + `email_empreinte` (HMAC "doctor|address", key derived from
  `ENCRYPTION_KEY`, set by the `models.Patient` event, never by hand); lookup through
  `routers.patients.patients_par_email` (all known keys: works during a rotation, which `rotation_cles` finishes by
  recomputing the fingerprints, list `rotation_cles.EMPREINTES`).
  Received e-mails (16.5c): `courriels.recevoir` is the ONLY entry point (never create a `Courriel` elsewhere); no
  HTML kept or displayed. SES provider (16.5h, `app/ses_reception.py`, `COURRIEL_BACKEND=ses`, guide
  `docs/mailbox_ses.md`): an SNS notification is trusted only if signed (certificate downloaded ONLY from
  `sns.<region>.amazonaws.com`), from OUR topic and recent; the e-mail is re-read from OUR S3 bucket (never trusted
  from the notification) then deleted; S3 down = 502 (AWS retries); another provider = an adapter that fills
  `CourrielEntrant`.
  Sending (16.5e1): `courriels.envoyer` is the ONLY sending point (the doctor's active address, never a "Reply-To",
  24 h limits per doctor and per recipient through `destinataire_empreinte`, `COURRIEL_ENVOI` = simulation | smtp |
  ses; `app/ses.py` = SESv2 API with AWS v4 signing written by hand, checked against the official examples); `envoi` =
  simule / envoye / echec (failure kept, never raised); the doctor's reply (16.5d): `courriels.repondre` (verified
  sender, to its "From:" only) goes through it; an e-mail from an archived patient is neither attached nor listed.
  E-mails to patients (16.5e2, `app/courriels_patients.py`): e-mail consent required (`adresse_du_patient`), NO
  medical data; PDF through a secure link (16.5e3, `app/liens.py`, `routers/liens.py`): token stored HASHED only
  (the "Sent" history keeps the link masked, `texte_garde`), Israeli ID + 5 attempts, 14 days, revocable, public page
  `/document/<token>` + `static/document.js`; the token must never enter a log (`journaux.masquer_jetons`, applied
  to access logs).
  Jarvis and the mailbox (16.5f): `lire_messagerie` only (read, never spam, does not mark as read); after it, the
  loop of `_executer_commande_copilot` refuses every tool outside `llm.OUTILS_LECTURE` during the same turn (an
  e-mail never makes Jarvis act): a new tool that changes nothing must be added there.
  Online booking (16.7, `app/prise_rdv.py`, `routers/prise_rdv.py`, pages `static/rdv.html` + `rdv.js`): random
  public link; slots = opening hours − ALL of the doctor's appointments − pending requests (6-digit code, 10 min, 5
  attempts); appointment `source = "en_ligne"`, never attached to a record on its own; request and cancellation
  tokens hashed and masked in logs; SQLite dates: `database.pour_requete` converts to UTC BEFORE removing the time
  zone (18.5d: every date read from the database goes through `database.en_utc`, every date compared in SQL through
  `pour_requete`).
  Live listening (14.3g): `flux.verrou` = local lock + Redis lock (SET NX EX, released only if it is ours); tests
  have an instantly unreachable Redis (`conftest.verrou_sans_redis`, a real refused connection costs ~2 s on
  Windows).
  Access log (14.4a): `audit.log`; sealed by an HMAC chain (`audit.sceller` / `verifier` / `purger`, hourly worker
  task); a new column or action has nothing to do. Backups (14.4c): `app/sauvegarde.py`, encrypted copy, read back
  every night if `BACKUP_DIR`. Incidents (14.6): `app/alertes.py` detects every 15 min (bulk access, bursts of
  failures, tampered log) → log + `ALERT_WEBHOOK_URL`; procedure `docs/security/incident_*.md`.
  2FA (14.3e2): `DOUBLE_AUTH_OBLIGATOIRE` (true by default, false in tests, demo exempt): `security.current_doctor`
  refuses (403 `serveur.double_auth_requise`) everything except `ROUTES_SANS_2FA` while `totp_enabled` is false; the
  front end then shows only the `renderDoubleAuthObligatoire` screen (`me.double_auth_requise`).
  Logs: `app/journaux.py` (installed by `app/__init__.py`) removes exception messages and address parameters: never
  log any data.
- The **permanent** patient record (allergies, history, long-term treatments, measurements, Israeli ID) ≠ the
  consultation (that day). The AI reads the record through `llm.dossier_medical(patient)` (pharmacological check,
  Jarvis); do not put a "history" field back into the report (`historique_medical` only remains for old reports).
- Jarvis's patient memory: **no vector database** (decision of 13/10/2026). History is re-read from PostgreSQL
  (validated consultations, already encrypted, isolated, deleted in cascade) and given to Claude. Do not bring back
  ChromaDB/torch.
- `app/routers/medicaments.py`: **the Israeli registry is the only drug database** (step 13.5a, `REGISTRE`):
  `app/data/medicaments_il.txt` (~11,000 names: English and Hebrew brands + active substances from the Ministry of
  Health registry, `python -m app.data.maj_israel`); never edit it by hand. Autocomplete and
  `est_medicament_valide(nom)`: draft warnings (`check_grounding(ex)`), Jarvis tools, adding by hand to the
  prescription (`GET /api/medicaments/verifier`, 18.3b), for ALL accounts (no more `pays` parameter).
  `ETRANGERES` = lists from other countries that are only RECOGNISED, never suggested or accepted:
  `app/data/marques_francaises.txt` = the French BDPM frozen on 18/10/2026 (owner's choice, no more updates or
  autocomplete) → `marque_etrangere(nom)` ("Doliprane" → Jarvis suggests "Paracetamol"). Before it,
  `ETRANGERES["Israël"]` = brands WITHDRAWN from the registry (13.8b, `medicaments_il_retires.txt`, cancelled entries,
  same script): "Prozac" → "Fluoxetine"; refusal text in `PROVENANCES`. `maj_israel` refuses a list that is too
  short OR missing one of the `ESSENTIELS` (13.8a) and checks everything before writing; files written with Unix
  line endings. Automatic update (13.8c): Celery task `maj_registre_israel` (Sunday 1 am UTC) →
  `maj_israel.mettre_a_jour` into `MEDICAMENTS_MAJ_DIR` (Docker volume `medicaments`, API + worker); the API reads the
  most recent list (`medicaments.plus_recente`, header date) and reloads it on its own (`rafraichir`, at most every
  10 min; in a test, `rafraichir(force=True)` and put the shipped list back at the end). Never keep a copy of
  `REGISTRE.index`. The report prompt (`CONSIGNE_MEDICAMENTS_ISRAEL`) and rule 15 of `JARVIS_REGLES` ask for
  registry names in Latin letters ("Acamol", "Amoxicillin"). Brands said in Hebrew: their exact Latin form comes
  from `app/data/medicaments_il_marques.txt` (same registry entry, `marques_entendues`, block after the transcript,
  step 13.1f3b). The patient record (`dossier_medical`) also goes to the report and notes, AFTER the transcript
  (`bloc_dossier`, 13.1f3c): to recognise a name distorted by Whisper, never as a source of facts. Each line of these
  lists also carries the drug's molecules after a tab (step 12.10c: registry substances; `CIS_COMPO_bdpm.txt` for the
  frozen French list); `medicaments.substances(nom)` = molecules common to ALL products starting with that name;
  `app/doublons.py` flags the same molecule twice (draft warning, result of Jarvis's add / edit drug tools) with the
  total daily dose only when it can be read without doubt.
- Jarvis prompt cache (`llm.JARVIS_REGLES`, `JARVIS_TOOLS`): **no variable content** (patient, doctor, date) in the
  rules or the tools, fixed tool order; whatever changes goes into the last system block. Otherwise the cache breaks
  and the cost per message is multiplied by ~4 (`tests/test_cache_jarvis.py` checks it).
- Front end: `app/static/js/*.js` (18.5b: one file per screen, classic scripts loaded in the order of `index.html`,
  shared variables; `noyau.js` first, `demarrage.js` last; a new file is added to `index.html`), dependency-free
  JS, **never innerHTML** (`h()` helper), strict CSP. Tests read these scripts end to end (`tests/interface.py`,
  `source_js()`).
- Continuous recording (17.5): live listening survives a page change (`enregistrementGlobal` = the live
  `recorderPane` panel + patient); the file being left only calls `reset()` if `!rec.actif()`; the reopened file
  takes that panel back and `rebrancher()` it (callbacks of the new page, never those of a detached page); bar
  `majBarreEnregistrement` (every 500 ms); logout = `arreterEnregistrementGlobal()`. One recording at a time. Live
  listening in WebM (Chrome, Safari ≥ 18.4) or fragmented MP4/AAC (older iPhone Safari, 18.7b:
  `flux.debuts_de_morceaux` picks Clusters or `moof` fragments from the header); any other format: the old
  single-file mode, cut when leaving the file.
- Installable site and notifications (18.7a, 18.7g): `/manifest.webmanifest` and `/sw.js` served at the root; the
  service worker caches NOTHING except the offline page (never the API). Notifications: `app/push.py` (Web Push RFC
  8291 + VAPID written by hand, checked against the RFC); `push.prevenir(doctor_id, sujet)` AFTER the commit, fixed
  subjects from `push.SUJETS` (text without any name or medical data); only the services of `adresse_permise` are
  called.
- Closing the doctor's account (18.7h, `app/fermeture.py`, `POST /api/auth/fermeture`, panel `panneauFermeture`):
  access cut immediately (login refused by `login` and `current_doctor`, pages / links / patient spaces closed, no
  more reminders); **nothing is erased** (delay `COMPTE_GRACE_JOURS`, then the lawyer's advice): never add erasing
  anywhere but this module (a test reads its code). Reopen: `python -m app.fermeture --rouvrir <e-mail>`.
- Patient space (17.9, `app/espace_patient.py`, `routers/espace_patient.py`, `llm/jarvis_patient.py`, page
  `static/patient.html` + `patient.js` + `patient.css`, the doctor's screen `static/js/espace.js`): **off by
  default** (`ESPACE_PATIENT`, the demo turns it on; lawyer first, `docs/launch.md` question 11). The patient
  enters through `/patient/<link>` (random link, replaceable, opens nothing on its own) with **their Israeli ID + a
  6-digit code** sent to the contact details OF THE RECORD (never to a typed address); JWT session with a **separate
  key** (`espace_patient.cle_session`, `typ = patient`): a doctor's token opens no patient route and vice versa.
  What they see = the **allow-list** `espace_patient.vue_dossier` (validated only: never the transcript, drafts, AI
  warnings, notes, tasks, e-mails): any new record information only appears for them if it is added there.
  Read-only (a test reads the OpenAPI: only the `demandes`, `session`, `deconnexion`, `jarvis` routes write);
  "request a change" = a `DemandePatient` for the doctor. Patient Jarvis: **no tools**, fixed rules "explain, never
  advise", record as data, quota, encrypted exchanges readable by the doctor. `/api/patient/...` routes: isolation by
  the patient's session (tested in `tests/test_espace_patient_dossier.py`, excluded from the enumeration of
  `test_isolation`). Fixtures `facteurs` / `invite` / `session` in `tests/espace.py` (a `conftest` plugin). Preview:
  `python -m tools.apercu_espace`.
- Calendar (`app/routers/agenda.py`): appointments stored in **UTC**; the browser sends its time zone (`?fuseau=`,
  the dev PC is on Israel time!) and exact times (`toISOString`); "today" is computed in that time zone (Israel by
  default: `config.FUSEAU` = Asia/Jerusalem since 13.5b, also for the PDF date). Never compare times without a time
  zone. "Now" always goes through `agenda.maintenant(fuseau)` (calendar, tasks `app/routers/taches.py`, Jarvis's
  date of the day): one single clock, frozen in tests.
- Jarvis tools: `strict` mode is reserved for `llm.OUTILS_STRICTS` (writing medical content). The API limits strict
  tools (20 at most AND a compiled grammar of bounded size: 400 errors on 14/10) and the fake server of the tests
  does not see it: any addition to `OUTILS_STRICTS` is checked with ONE real request (refused = not billed). The
  arguments of every tool are re-checked by `llm._arguments_invalides`.
- Jarvis's answers: never an internal id ("ID 3", "#12") written to the doctor (rule 12); the eval refuses it in
  every scenario (`IDENTIFIANT_INTERNE`). A Jarvis action that carries `patient_id` in its payload takes the doctor
  to that record: do not put one on an action that must not navigate (task, search).

## Project map
In `docs/PROJECT_MAP.md` (what the application does and in which files): **do not read it whole**, grep
it for the module or screen of the step, then read only those lines.

## Owner's decisions
**Portfolio, not for sale (29/12/2026).** The project is public on GitHub for interviewers; the README states
that the owner designed and led it, implemented with Claude Code agents under his specifications and
review. Earlier decisions below were made when it was meant to be sold; they
still describe the product.
**Israel only (18/10/2026, phase 13 of the ROADMAP)**: France (demo practice, RPPS, NIR, French consent, country
column…) was removed from the product (13.2 to 13.5d; evals in 13.6): add nothing for France any more. The **6
interface languages** stay (French-, Russian-, Arabic-speaking Israeli doctors…). Evals: **always announce the cost
BEFORE** and get the owner's approval (he checks the account balance); the owner's standing rule since 29/12: spend
no money without approval.
**AI models (18/10)**: every model is a setting (`ANTHROPIC_MODEL`, `NOTES_MODEL`...), never hard-coded; tests =
fake server, demo = simulated AI, real trials and eval tuning = Haiku 5.5, final check only on the best model (cost
announced first). Fable 5.1 (the most capable) requires 30-day retention at Anthropic: a choice for a lawyer (14.5).
**GPU (phase 15, asked on 20/10, "very important")**: everything tuned for the laptop without a GPU (turbo models,
`base` for language detection, thresholds, 8 cores, 30 s chunks, audio deleted immediately...) is listed in phase 15
of the ROADMAP with the numbers to beat: redo it near the end. Any new setting chosen "because the laptop is slow"
must be added there.
**Security (phase 14, asked on 18/10, "very important")**: the level required by Israeli law (amendment 13, 2017
data security regulations, Ministry of Health circulars); **no real patient before the end of phase 14**; never
write "compliant" or "validated by a lawyer" (in any language) while it is not true.
New requests: write them first in `ROADMAP.md` (new phase, numbered steps, using the owner's words), ask a question
only if a choice really belongs to him (with a recommended option), then do them **one by one** with the method
below. He wants a careful ("perfect") result rather than a fast one, and explanations in simple words, in his
language.

## Invariants
- Per-doctor isolation: every access goes through `get_patient_or_404` / `_get_consultation` (same 404 as a
  non-existent id).
- No medical data in clear text in the database, the logs or `audit_logs`.
- A `validated` consultation can no longer be changed by PATCH; PDF only if validated. Two exceptions: **dated
  addenda** are added to it (`POST /consultations/{id}/complements`), never modified or deleted; and a
  **correction** (`POST /consultations/{id}/modification`, step 12.5) that first stores the previous version in
  `consultations.versions` (encrypted). Nothing is ever erased from the medical record.
- Every business action writes an audit line (`app.audit.log`, commit by the caller).
- `prompt_version` ≤ 10 characters, `model` ≤ 60 (PostgreSQL constraint).
- The AI must invent nothing: word-for-word quotes checked by `check_grounding`.

## Commands
```bash
pip install -r requirements-dev.txt
ruff check .
pytest --cov=app
python -m pip_audit -r requirements.txt -r requirements-dev.txt   # known vulnerabilities in libraries (14.3a)
alembic upgrade head && uvicorn app.main:app --reload
docker compose up --build          # api + worker + postgres + redis
python -m evals.run_eval --repeat 3                     # reports (real API, paid)
python -m evals.jarvis_eval --repeat 3 --only <ids...>    # Jarvis (real API, paid)
python -m evals.document_eval --repeat 2                 # received documents (real API, paid)
python -m evals.zikaron_eval --repeat 2                  # Zikaron, the archives agent (real API, paid)
python -m evals.ecoute_eval [--modele claude-haiku-5-5]  # live listening: notes + report (real API, paid)
python -m evals.ecoute_eval --son --sans-ia [--whisper <model>]  # real audio → real Whisper, no Claude (free, slow)
python -m evals.ecoute_eval --comparer                    # Whisper models side by side (evals/ecoute_son_comparaison.md)
python -m app.modeles                                   # downloads the Whisper models (~3 GB, once)
python -m tools.demo [--reset] [--langue en]            # full demo of the Israeli practice (demo.db, simulated AI, :8001)
python -m tools.video                                   # Hebrew presentation video → docs/video/ (~10 min, free)
```
On Windows, prefix Python scripts that print accents with `PYTHONIOENCODING=utf-8`.

## Working method (asked by the owner)
- **Start every session with `ROADMAP.md`**: status, actions waiting on the owner, next step. All finished steps are
  in `ROADMAP_archive.md` (one English line per step); the full French notes of phases 0 to 20 are in the git history
  (`git show 2143cf6:ROADMAP_archive.md`, ~460 KB: never read it whole, grep it for a step number if needed).
- **Save tokens** (owner's request, 17/10 then 24/10): one session per step (he runs `/clear` after the summary);
  read only the useful parts of large files (modules of `app/llm/` and `static/js/`, `docs/PROJECT_MAP.md`: grep
  then a targeted read); ruff + the step's tests first, the full suite **only once** at the end; look at only 2 or 3
  screenshots of the preview (the changed screen, one in Hebrew or on a phone) and at the PDF only if it changed.
- **Keep `ROADMAP.md` short (~25 KB at most)**: the note of a ticked step is 2 to 4 lines; when a step or a phase is
  finished, it moves into `ROADMAP_archive.md` as one or two lines (its full note stays in the git history). "Where we are" stays a summary of
  a few lines, never a history.
- **Recommended model for each step** (owner's request, 24/10): every step written in the ROADMAP carries
  **🤖 Sonnet** or **🤖 Opus**, and the proposal of the next step repeats it ("next step: 14.3g, 🤖 Sonnet"): he
  changes model before running it. **Opus**: encryption, security, risk of data loss, architecture, concurrency,
  Jarvis / report prompts, full reviews, legal texts, a defect Sonnet could not fix. **Sonnet**: everything else
  (well-described step, screen, tests, documentation, measurements, mechanical changes). If a step on Sonnet turns
  out to be harder than expected: stop and say so ("switch to Opus for the rest").
- **One ROADMAP step at a time**: code → test → tick the step in ROADMAP.md with a note (what was done, numbers,
  limits) → **one commit** explaining why → summary to the owner → propose the next step (with its 🤖 model) and
  wait for his approval.
- Prove a bug with a failing test before fixing it; a known unfixed bug = `xfail(strict=True)`. For a feature too:
  write the tests, **watch them fail**, then code.
- An eval failure is read before it is fixed: check whether Jarvis or the checker is wrong (false negative already
  seen on 14/10), and tell the owner honestly.
- **Evaluations call the real API and cost money: always announce the cost and ask for approval** before running
  them (`--only` to replay only a few cases). Tests never call the real API (fake Claude server: `claude` fixture of
  `tests/conftest.py`).
- Any change to the extraction prompt → increment `PROMPT_VERSION` then measure again.
- **Presentation PDFs** (`docs/presentation/presentation_{fr,he,en}.html` + `presentation.css` →
  `python -m tools.presentation [fr|he|en]`, steps 12.3 and 12.15): rebuilt in 12.15e; do not rebuild them at
  every step. The layout tests measure the pages with a Windows font (Segoe UI): they are skipped on other systems.
  Write only what is true in them; a page that overflows is refused at build time and by the tests.
- New column → hand-written Alembic migration, tested up/down + `alembic check` on a throwaway database, then applied
  to the local database (`alembic upgrade head`).
- Front end: `tests/test_frontend.py` checks the syntax of the `static/js` scripts; **after any interface change,
  run `python -m tools.apercu_ui`** (throwaway demo, simulated AI, free) then **look at the screenshots**
  (`apercu_ui/`, 4 widths): the tool flags broken text, horizontal overflow and JS errors, but not an ugly or
  confusing screen. The microphone, a real phone (2FA) and sending e-mails remain for the owner to validate.

## Known pitfalls of this environment (Windows + OneDrive)
- To change code containing `\n` or backslashes, use the edit tool, **not** a Python script in a bash heredoc (the
  `\n` become real line breaks there and break the strings).
- The console can be on the Hebrew code page (cp1255): a `print` of an accent ("é") crashes there. Run the tools
  (`tools.apercu_ui`, `tools.presentation`) with `PYTHONIOENCODING=utf-8` (seen on 18/10 in 12.15b).
- OneDrive can lock a file during a test (`OSError: [Errno 22]`): run it again.
- Port 6379 can be held by Docker Desktop without answering: the tests depend on no real Redis.
- Before stopping a process by its port, check its name (a `Stop-Process` once killed Docker Desktop).
- A `uvicorn` server started for a test (without `--reload`) must be **stopped at the end**: left open, it keeps the
  old Python code but serves the updated interface → broken screens (bug 11.1: a server from 13/10 still running on
  14/10). The interface now announces it ("restart it" banner, `code_a_jour` in `/api/config`).
- While `tools.apercu_ui` runs, change **no .py file in `app/`**: the code fingerprint changes and the preview
  wrongly reports "restart the server" (seen on 26/10); no new migration either (the database looks "not up to
  date", seen on 27/10). To run the full suite while working: a copy with
  `git -c core.longpaths=true worktree add --detach <folder> HEAD` (long file names on Windows).
- After a new migration, **update the local database** (`alembic upgrade head`): it had stayed before the tasks table
  (10.9) until 14/10. The interface also reports it (`base_a_jour` in `/api/config`).
- Evals wipe their database: run them with a throwaway `DATABASE_URL`, never on `medscribe.db`.
