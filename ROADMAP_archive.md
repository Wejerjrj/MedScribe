# MedScribe — archive of the work plan: finished steps (phases 0 to 20)

This is the English summary of every finished step, one line each, in the order they were done. The original archive
(about 460 KB, written in French, the project's first working language, with the full notes, numbers and the owner's
words) was replaced on 30/12/2026 (step 23.1c). It is still readable in the git history:

```bash
git show 2143cf6:ROADMAP_archive.md
```

`[x]` = done, `[ ]` = not done when it was archived (the open ones are listed in `ROADMAP.md`).

## Phase 0 — Safety net
- [x] **0.1** `git init`, `.env`, `.venv` and `*.db` ignored, first commit (nothing was versioned before).
- [ ] **0.2** Private GitHub repository + push (later done; the repository is now public).
- [x] **0.3** Install `requirements-dev.txt`, run `pytest` and `ruff`, record what breaks.

## Phase 1 — Finish the migration to Claude
- [x] **1.0** Dependencies made consistent (recent FastAPI compatible with httpx 0.28, pinned versions), `ruff --fix`.
- [x] **1.1** `anthropic` SDK updated; the retired model replaced by a current one, configurable through `ANTHROPIC_MODEL`.
- [x] **1.2** Reliable structured output: extraction through tool use with the Pydantic schema, one shared client,
  retries on 429/529.
- [x] **1.3** `config.py` centralises `REDIS_URL`, the model and the other settings (read in 3 places before).
- [x] **1.4** `tests/conftest.py` and `tests/test_llm.py` rewritten (they tested functions that no longer existed).
- [x] **1.5** `.env.example`, README (architecture, start, limits) and `evals/run_eval.py` moved to Claude + Whisper.
- [x] **1.6** Evals run, results table in the README.

## Phase 2 — Functional bugs
- [x] **2.1** Drug validation accepted only the database's exact label: brand and substance names now accepted.
- [x] **2.2** The worker read a field that did not exist, so the pharmacological check never ran: fixed, also on the
  text route.
- [x] **2.3** Docker: the API and the worker had separate `/tmp` folders, so audio failed: shared volume.
- [x] **2.4** On API start-up, consultations still being processed by the worker were wrongly marked as failed.
- [x] **2.6** The "presumed diagnosis without a quote" check restored in `check_grounding` (lost in a rewrite).
- [x] **2.7** Denied symptoms: an explicit prompt rule (a symptom the patient denies never goes in the report).
- [x] **2.8** The last 3 false warnings fixed (advice without a product name, etc.).
- [x] **2.5** Small clean-ups: dead code in the PATCH route, unused column wired or removed, relative path fixed.

## Phase 3 — Securing Jarvis
- [x] **3.1** 🔴 Isolation flaw: three Jarvis tools found the consultation without checking it belonged to the doctor.
  Fixed and tested.
- [x] **3.2** Deleting a patient no longer happens on a single sentence: Jarvis proposes, the front end asks for
  confirmation, the API executes.
- [x] **3.3** Every Jarvis action writes the audit log and refuses a validated consultation.
- [x] **3.4** Medical history read from the database (no longer sent by the browser); no error text sent back to the
  client; rate limit on the chat; roles limited to user/assistant.
- [x] **3.5** A real tool loop (several calls in a row), real image type.
- [x] **3.6** Tests: Jarvis isolation, delete confirmation, refusal on a validated consultation.

## Phase 4 — Patient memory
- [x] **4.1** The vector database stored reports in clear text; replaced by a search in PostgreSQL (encrypted data).
- [x] **4.2** Right to erasure: patient data removed everywhere when a patient or consultation is deleted.
- [x] **4.3** Upsert instead of add, `doctor_id` in the metadata, lazy loading of the model.
- [x] **4.4** Patient history search wired into Jarvis.

## Phase 5 — Quality
- [x] **5.1** Worker and copilot tests, CI green.
- [x] **5.5** Jarvis evaluation: synthetic scenarios replayed against the real API, like the report evals.
- [x] **5.6** Patient search by full name ("first last" found nothing before).
- [x] **5.4** 🔴 Redis was published on the host's port 6379 without a password: port removed.
- [x] **5.2** Lighter Docker image (~540 MB of machine-learning libraries removed).
- [x] **5.7** Jarvis's Markdown answers rendered properly in the chat.
- [x] **5.8** Voice waves while recording (the owner's request, "like WhatsApp").
- [x] **5.3** Jarvis's inline styles moved to `style.css` (dark mode fixed).

## Phase 6 — Product
- [x] **6.1** First target market chosen (France at the time; Israel only since phase 13).
- [ ] **6.2** Online demo, 2-minute video, final README (later covered by phases 18, 20 and 22).
- [x] **6.4** Writing preferences per doctor (style, abbreviations, report structure), encrypted.
- [x] **6.5** ⚖️ Medical record retention: a validated consultation can no longer be deleted; archiving instead.
- [x] **6.3a** Account lockout after 5 wrong passwords (15 min).
- [x] **6.3b** Two-factor authentication (TOTP, 6-digit codes).
- [x] **6.3c** Logout after inactivity.
- [x] **6.3e** Password reset by e-mail.
- [x] **6.3f** Session revocation (a token stayed valid after logout before).
- [ ] **6.3d** Outside the code: host, AI provider contract, impact assessment, legal review, terms, insurance.

## Phase 7 — The owner's requests after his first browser test (13/10/2026)
- [x] **7.1** A validated consultation can be corrected (with its history kept; see 12.5).
- [x] **7.2** The permanent patient record separated from the consultation of the day.
- [x] **7.3** Certificates and letters from Jarvis as PDF files.
- [x] **7.4** Documents filled in with the doctor's details + a doctor profile.
- [x] **7.5**, **7.7** No change needed (confirmed by the owner).
- [x] **7.6** AI preferences can be changed from Jarvis's chat.
- [x] **7.8** Consent given by typing the patient's name instead of ticking a box.
- [x] **7.9** Consent checked by the server and written in the audit log.

## Phase 8 — Interface
- [x] **8.0** `tools/apercu_ui.py`: throwaway demo (simulated AI, free) with screenshots of every screen.
- [x] **8.1** New layout: fixed dark left menu (logo, search, "+ New patient").
- [x] **8.3** "MedScribe" goes back home + the doctor's photo.
- [x] **8.2** The menu's patient list sent every patient's full record: now only names.

## Phase 9 — Appointment calendar
- [x] **9.1** Server: appointments table (doctor, patient or free name, start, length, reason).
- [x] **9.2** Home screen: "Next appointments" timeline of the day.
- [x] **9.3** Monthly calendar page.
- [x] **9.4** Appointment ↔ record links (next appointment on the patient page, "+ Appointment").

## Phase 10 — Jarvis, the doctor's right hand
- [x] **10.1** Create a patient by voice or text (homonyms handled).
- [x] **10.2** Update the record (allergies, history, treatments, measurements).
- [x] **10.3** The whole prescription (remove or change a drug, add or remove tests).
- [x] **10.4** Dated addenda to a validated consultation.
- [x] **10.5** Navigation ("open the record of…", "open the calendar").
- [x] **10.6** Talking to Jarvis: microphone in the chat, local Whisper transcription.
- [x] **10.7** Briefing before a consultation.
- [x] **10.8** Search across all patients ("which patients take metformin?").
- [x] **10.9** Reminders and dated tasks.
- [x] **10.10** Jarvis and the calendar (book, move, cancel appointments).

## Phase 11 — New requests from the owner (14/10/2026)
- [x] **11.1** History bug reproduced with a test and a screenshot walk-through, then fixed.
- [x] **11.2** Lighter consent display on screen.
- [x] **11.3** Encrypted file storage (linked to the doctor and the patient, deleted with them).
- [x] **11.4** Consent PDF created when recording starts.
- [x] **11.5** Phone numbers with a country code.
- [x] **11.6** Settings page (appearance: light / dark / automatic).
- [x] **11.7** Translation system + the doctor's language saved on the account.
- [x] **11.8**, **11.8a** to **11.8g** The whole interface translated, screen by screen, and the server's error messages.
- [x] **11.9** Consultations in any language (language detected by Whisper, kept and shown).
- [x] **11.10**, **11.10a**, **11.10b** Jarvis reads medical PDFs: upload, AI reading, review and validation; Jarvis uses
  validated documents.
- [x] **11.11** Messages to patients (base: provider settings, simulation by default).
- [x] **11.12** Reminder 24 h before an appointment (scheduled task).
- [x] **11.13** Message after results ("good" / "not good"), through Jarvis.

## Phase 12 — Testing the application like a real doctor (15/10/2026)
- [x] **12.1** Full demo of a practice active for 18 months, in a separate `demo.db`.
- [x] **12.2** Lighter interface.
- [x] **12.3** Presentation PDF, first version.
- [x] **12.4** "Manual" mode (reason chosen when the patient refuses recording).
- [x] **12.5** "Edit" a consultation, even validated, with every earlier version kept.
- [x] **12.6** "Medical summary (PDF)" for the patient.
- [x] **12.7** The doctor's signature (drawn or photographed, background cleaned).
- [x] **12.8** The doctor's country chosen at sign-up (removed in phase 13: Israel only).
- [x] **12.9** Israel: patient ID (ת״ז with its check digit), health fund.
- [x] **12.10** Israel: the Ministry of Health drug registry.
- [x] **12.10b** Quotes in Hebrew: prefixed letters accepted by the quote check.
- [x] **12.10c** Same molecule twice on a prescription flagged.
- [x] **12.10d** Jarvis and foreign brands: Jarvis asks first (owner's choice).
- [x] **12.11** Israel: consent, PDF and legal notices in Hebrew (draft texts for a lawyer).
- [x] **12.11b** Reversed brackets in right-to-left PDFs fixed.
- [x] **12.12**, **12.12b**, **12.12c** Design: 3 styles compared, Indigo chosen, colours from one hue, colour chosen by
  the doctor.
- [x] **12.13** "Archives" space for patients who left.
- [x] **12.14** Zikaron, the archives agent.
- [x] **12.15** Hebrew and English presentation PDFs with the new design, with a test that refuses an overflowing page.
- [x] **12.15b** Jarvis's and Zikaron's answers shown in the direction of their language.
- [ ] **12.15c** Israeli demo practice in Hebrew (later done in 18.2).
- [x] **12.15d**, **12.15d2** "Start the demo" opens the Israeli practice; demo tasks never on Friday or Saturday.
- [x] **12.15e** Presentation PDFs rebuilt (28/10).
- [ ] **12.16** Full engineering review of the project (done as 18.3 to 18.5).

## Phase 13 — Israel only, languages, hour-long consultations (18/10/2026)
- [x] **13.1** Consultations of 10 min to 1 h, listened to live. Sub-steps:
  - [x] **13.1a** Study and measurements on the owner's laptop.
  - [x] **13.1b**, **13.1b2** Continuous recording sent in ~30 s chunks.
  - [x] **13.1c**, **13.1c2** A cut loses nothing (microphone, network, closed tab, sleep): chunks kept in IndexedDB.
  - [x] **13.1d**, **13.1d2** Live notes every 2–3 min, shown discreetly.
  - [x] **13.1e** End of consultation: report and prescription from the complete transcript.
  - [x] **13.1f**, **13.1f1** to **13.1f1e4** Live listening eval: engine, checker, judge, short and long scenarios, real
    audio with synthetic voices, Whisper model choice, language per passage, Hebrew model, medical vocabulary.
  - [x] **13.1f2** to **13.1f2c** Tuning on Haiku: clinical examination added (server, screen, PDF, Jarvis tool), notes
    with no ceiling over 1 h.
  - [x] **13.1f3** to **13.1f3d** Moving to Opus 5.5: brand names heard in Hebrew, the patient record given after the
    transcript, a renewal is not a duplicate.
- [x] **13.2** Israel only: inventory and plan (the 6 interface languages kept).
- [x] **13.3** The French demo practice removed.
- [x] **13.4** Tests run on an Israeli practice by default.
- [x] **13.5**, **13.5a** to **13.5d** France removed from the product (drugs, doctor, patient, consent, migration).
- [x] **13.6**, **13.6a** to **13.6b** All evals moved to the Israeli practice; a Hebrew PDF read backwards fixed.
- [x] **13.7** Jarvis and Zikaron answer in the language of the message (any of the 6).
- [x] **13.8**, **13.8a** to **13.8c** Complete, up-to-date Israeli drug list: completeness test and guard, withdrawn
  brands recognised, automatic weekly update.

## Phase 14 — Security of all data, at the level required by Israeli law (18/10/2026)
- [x] **14.1** Data map and risk analysis (`docs/security/data_map_en.md`).
- [x] **14.2** Templates of the documents required by the 2017 regulations.
- [x] **14.3a** Dependencies checked for known flaws (`pip-audit`).
- [x] **14.3b**, **14.3b2**, **14.3b3** Audio kept in the browser: erased at logout, encrypted on the computer.
- [x] **14.3c** Audio of a listening session never resumed: erased after a delay.
- [x] **14.3d** Isolation and rights: every route that takes an id checked.
- [x] **14.3e** Authentication, sessions, headers, TLS review.
- [x] **14.3e2** Mandatory two-factor authentication.
- [x] **14.3f** Encryption keys: rotation without loss, backup copy (`docs/security/keys_en.md`).
- [x] **14.3f2** Audio encrypted on disk while it waits for the worker.
- [x] **14.3g** Live listening lock shared across processes (Redis).
- [ ] **14.3** Full security review of the code, OWASP style (sub-steps above done).
- [x] **14.4**, **14.4a** to **14.4c** Sealed access log (HMAC chain), forgotten audio erased, encrypted nightly backups.
- [x] **14.5** Hosting and subcontractors: decision aid (`docs/security/hosting_en.md`).
- [x] **14.6** Incident and data leak: alerts every 15 min and a procedure (`docs/security/incident_en.md`).
- [x] **14.7** Draft legal texts for clients (`docs/clients/`).

## Phase 16 — Requests of 26/10/2026
- [x] **16.1** Study "getting data in and out" (`docs/import_export_study.md`).
- [x] **16.2** Examples, import and full export (practice ZIP export).
- [x] **16.3** Zikaron becomes a floating robot.
- [x] **16.4** Jarvis suggests the next step.
- [ ] **16.5** The doctor's mailbox (all sub-steps below done except the provider adapter test with a real account):
  - [x] **16.5a** Short study (`docs/mailbox_study.md`).
  - [x] **16.5b** Patient e-mail address, encrypted, with an HMAC fingerprint.
  - [x] **16.5c** Receiving an e-mail (single entry point, no HTML kept).
  - [x] **16.5d** "Mailbox" screen.
  - [x] **16.5e1** Real sending (simulation, SMTP or SES).
  - [x] **16.5e2** Appointment confirmations and reminders by e-mail.
  - [x] **16.5e3** PDF through a secure link (hashed token, Israeli ID, 14 days).
  - [x] **16.5e4** Screens.
  - [x] **16.5f** Jarvis reads the mailbox (read-only; no write allowed after reading an e-mail).
  - [x] **16.5g** Security review of the mailbox (3 alerts).
  - [ ] **16.5h** Adapter for the chosen provider (SES adapter written, `docs/mailbox_ses.md`).
- [ ] **16.6** Checks (part done).
- [x] **16.7**, **16.7a** to **16.7d** Online booking page for patients: settings, free slots, booking with a code,
  the doctor's screens and review.
- [x] **16.8** Preview defect in the live notes: a real interface bug, fixed.

## Phase 17 — Requests of 27/10/2026
- [x] **17.1** Every price before committing (`docs/costs.md`).
- [x] **17.2** Booking page as a calendar.
- [x] **17.3** Tidier patient page.
- [x] **17.4** Manual consultation simplified.
- [x] **17.5** Continuous recording across the whole site (changing page no longer stops listening).
- [x] **17.6** Date on the home screen.
- [x] **17.7** Tour of the whole site: 61 useless small lines removed.
- [x] **17.8** Does the doctor's Jarvis really know everything? Checked and completed.
- [ ] **17.9** Patient space (off by default; 17.9a to 17.9c done: invitation, ID + code, read-only record, requests,
  the patient's Jarvis without tools).
- [ ] **17.10** The big summary of every feature (later done as `docs/features.md`).

## Phase 18 — Preparing a launch without paying, demo, exemplary quality (27/10/2026)
- [x] **18.1** Launch file, everything in one place (`docs/launch.md`).
- [x] **18.2** Rich demo in Hebrew (`python -m tools.demo --riche`).
- [x] **18.3** Full test from A to Z + list of improvements.
- [x] **18.4** Clean-up: nothing that serves no purpose (`vulture` + a search for each name).
- [x] **18.5**, **18.5a** to **18.5f** Exemplary architecture: faster tests, `app.js` split by screen, `llm.py` split into
  the `app/llm/` package, duplicates removed, stricter tooling, `docs/architecture.md`.
- [x] **18.6** Hebrew video of the site (done in 20.2).
- [ ] **18.7** iOS application (study done, `docs/ios_study.md`):
  - [x] **18.7a** Installable site (PWA).
  - [x] **18.7b** Live listening on iPhone Safari.
  - [x] **18.7g** Notifications on iPhone, Android and computers.
  - [x] **18.7h** Closing the doctor's account.
  - [ ] **18.7c**, **18.7d** Apple account, Capacitor shell (✋ the owner).

## Phase 19 — Improvements chosen from 18.3
- [x] **19.1**, **19.1b** "Renew the prescription" in one click, and through Jarvis.
- [x] **19.2** The doctor's frequent drugs.
- [x] **19.3** Sending to the patient explained (greyed-out button with the reason).
- [x] **19.4** "Delete" moved into a "⋯" menu on the patient page.
- [x] **19.5** Badge for appointments booked online.
- [x] **19.6** Calm home screen (tasks grouped).
- [x] **19.7** Practice export in the background, encrypted on disk.

## Phase 20 — Requests of 28/10/2026
- [x] **20.1** Screen touch-ups (the owner's points 1 to 9).
- [x] **20.2** Presentation video in Hebrew (`docs/video/`).
- [x] **20.3** Demo: false "part of the recording is missing" warning fixed.
- [x] **20.4** Public booking page in the doctor's colour.
- [x] **20.5** Video, second version (subtitles at the bottom).
