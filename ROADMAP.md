# MedScribe — work plan

Ticked as we go. One step = one clean commit. **This file is the source of truth for progress**: a new session
starts by reading it (with `CLAUDE.md` for the working method). Steps before 30/12/2026 were written in French; their
full text is in `ROADMAP_archive.md` (French, never read whole: grep a step number).

## Where we are (updated on 30/12/2026)

- **Decision of 29/12/2026: MedScribe is a public portfolio project, not a product for sale.** The repository is
  public on GitHub for interviewers, with an English README, a free demo (`python -m tools.demo --riche --langue en`)
  and an account of how it was built (designed and led by the owner, implemented with Claude Code agents under his
  specifications and review).
- **Done**: phases 0 to 21, except what waits for a purchase, an account or legal advice (✋ below), and phase 22
  (this publication). ~3,250 free tests green.
- **Not done, and said so in the README**: no real patient ever; no full lawyer review (a lawyer was consulted on
  recording consent only), penetration test or real providers (SMS, e-mail, hosting); the GPU pass (phase 15); never
  used by a real doctor for a full day.
- **Now: phase 23**, the whole project in English. **Next step: 23.1a (documentation), 🤖 Sonnet**, one session per
  step.
- **Waiting on the owner**: read the night's choices (🌙 below); a backup copy of `ENCRYPTION_KEY` (14.3f); the old
  history backup in `_personal/backup/` (keep it, or delete it once you are sure).

## 🌙 Night of 29–30/12/2026 ("you have every approval, as long as it costs nothing"): choices made for you
See phase 22 below for each step. Money spent: **$0** (no paid evaluation, no API call).

## Which model for each step (owner's request, 24/10/2026)

Every open step carries **🤖 Sonnet** or **🤖 Opus**: the owner picks the model (`/model sonnet` or `/model opus`)
before running the step. Every new step written here gets its tag (rule in `CLAUDE.md`, "Working method").

## Phase 23 — the whole project in English (owner's request, 30/12/2026)
His words: "make sure the code of MedScribe is not written in French — an interviewer does not understand French,
in the README or in the documentation either". His choices: **everything, in stages** (docs, then comments and
messages, then every identifier); the lawyer documents become **Hebrew + English** (French removed). Free work, no
paid evaluation. Each step: one session, the full suite green, one commit, pushed to GitHub (owner's rule: "update
GitHub whenever you make changes"). **Never translated**: the French *interface language* (`static/langues/fr.json`,
a product feature), drug names and data files (`app/data/`), Hebrew content of the demo.

- [ ] **23.1a** Documentation in English: every `docs/*_fr.md` and other French doc (`couts`, `lancement`,
  `petites_lignes`, `essai_complet`, `etude_*`, `app_store`, `messagerie_ses`, `faux_rendez_vous`) translated, file
  names in English, links and `docs/README.md` updated. 🤖 Sonnet
- [ ] **23.1b** Lawyer documents: `docs/securite/*_fr.md` and `docs/clients/textes_clients_fr.md` → English
  (`*_en.md`), the Hebrew kept; the tests that compare the FR/HE plans now compare EN/HE. Legal wording: careful,
  nothing may say "compliant". 🤖 Opus
- [ ] **23.1c** `ROADMAP_archive.md` (460 KB, French): replaced by an English archive (each finished step in 1–3
  lines, numbers kept); the French original stays readable in the git history. 🤖 Sonnet
- [ ] **23.2** Comments, docstrings, log and error messages, CLI help, report generators of `evals/` → English,
  module by module (`app/`, `tools/`, `evals/`, `tests/`); the eval reports in `evals/*.md` regenerated or translated.
  🤖 Sonnet (Opus for `app/llm/`, `app/security.py`, `app/crypto.py`)
- [ ] **23.3a** Identifiers of the data layer: models, columns and tables → English names, with a hand-written Alembic
  migration (rename only, tested up/down on a throwaway database, then applied to the local database and `demo.db`
  rebuilt). Never lose data: backup of `medscribe.db` first. 🤖 Opus
- [ ] **23.3b** Identifiers of `app/` (functions, variables, modules, file names), API routes, Celery tasks; the front
  end (`static/js`) follows the routes. 🤖 Opus
- [ ] **23.3c** Settings (`.env` names such as `ESPACE_PATIENT`, `DOUBLE_AUTH_OBLIGATOIRE`) → English; the owner's
  `.env` updated in the same step (old names refused with a clear message). 🤖 Opus
- [ ] **23.3d** `tools/`, `evals/`, `tests/` names and commands (`python -m tools.demo --riche --langue` → English
  flags), README and CLAUDE.md commands updated. 🤖 Sonnet
- [ ] **23.4** ✋ **Prompts sent to Claude** (report, Jarvis, notes, documents, Zikaron) are in French and tuned by
  paid evaluations: translating them changes the AI's behaviour, so it needs a re-measure (cost announced first, the
  owner decides). Until then they stay as they are and the README says why.
- [ ] **23.5** `docs/CARTE_PROJET.md` → English (`docs/PROJECT_MAP.md`) with the new names; `CLAUDE.md` language
  rule rewritten ("everything in English"); final check: a search for French words, full suite, CI green, demo
  started from a fresh clone, 2–3 screenshots. 🤖 Sonnet

## Phase 22 — public portfolio (owner's request, 29/12/2026)
His words: "I want this project to be public ... I know the project is not finished, but it is not a problem to tell
an interviewer that some parts are not solved and it is not ready for launch — I just want the project to be
accessible to an interviewer, so make my project perfect, and when you finish, move everything to GitHub!" Then:
everything translated to English, full history kept if the scan is clean, a free demo, full honesty about his role,
only the e-mail address rewritten in the history, all MedScribe folders merged into one.
- [x] **22.1 Full safety scan before publishing** 🤖 Opus: every tracked file and the whole history (324 commits)
  searched for secrets, keys, real personal data, databases and audio: none. The only key-like string is AWS's
  official example key. `.env`, `*.db`, audio and `demo.keys` are ignored and were never committed.
- [x] **22.2 Demo that works on a fresh clone** 🤖 Sonnet: without a `.env`, `tools.demo` creates its own random keys
  once (`demo.keys`, ignored); `--langue en` for visitors who do not read Hebrew. Checked on a fresh clone: login,
  63 patients, simulated Jarvis. 4 tests.
- [x] **22.3 CI green again** 🤖 Sonnet: the presentation layout tests measure pages with a Windows font (Segoe UI);
  they are skipped on Linux, where CI had been red since 27/10.
- [x] **22.4 English documentation** 🤖 Sonnet: README rewritten for reviewers (demo, results, limits, how it was
  built), `docs/architecture.md`, `docs/features.md` (was `fonctionnalites_fr.md`), `CLAUDE.md`, this ROADMAP,
  `docs/README.md` (index; the lawyer documents stay in French and Hebrew), fresh English screenshots. The code
  itself stays in French.
- [x] **22.8 Known vulnerabilities** 🤖 Sonnet: `pip-audit` found 15 advisories in `pypdf` 6.20.1, which reads PDFs
  coming from outside (lab results, e-mail attachments): upgraded to 7.4.2 (857 PDF tests, then the full suite,
  green). Left: one Pillow advisory without a fix yet (ImageMath on a crafted TIFF; the code never uses ImageMath).
- [x] **22.9 Checked like an interviewer would** 🤖 Sonnet: fresh clone + brand-new Python 3.12 environment +
  `pip install -r requirements.txt` + `python -m tools.demo --riche --langue en`: server up in 15 s, login works, 63
  patients, English interface. Full suite on the final commit: 3,246 passed, 0 failed (Windows).
- [x] **22.5 Private e-mail removed from the history** 🤖 Opus: author and committer of every commit rewritten to the
  GitHub noreply address (messages and dates unchanged); a full backup bundle of the old history is kept outside
  the repository.
- [x] **22.6 Published** 🤖 Sonnet: the private repository (old history) deleted and recreated public with the
  clean history; CI green on GitHub for the first time since 27/10 (Linux: 3,233 passed, 13 skipped = the Windows-font
  layout tests; Docker build and audio decoding OK).
- [x] **22.7 One folder** 🤖 Sonnet: `Coding/medscribe` holds everything. The showcase folder, the two early
  prototypes from Downloads (1 and 5/10/2026, older than the history) and the old-history backup are in
  `_personal/` (excluded from Git in `.git/info/exclude`, never published). The old copy `medscribe_base` (all 279
  files found byte for byte in the history) and the empty `medscribe-core` went to the Recycle Bin. The rename to
  `MedScribe` was refused by Windows while VS Code had the folder open: close VS Code and rename it if you want.

## Phase 21 — request of 29/10/2026: the video with a voice
- [x] **21.1 Short video with a Hebrew female voice-over, no subtitles** 🤖 Opus — done on 29/10: **1 min 42** instead
  of 4 min 23 (`docs/video/medscribe_presentation_he.mp4`, not committed; published on YouTube). Free Microsoft voice
  "Hila"; scenes timed on the generated sentences; music composed by the script (no rights). 14 tests
  (`tests/test_video.py`).

## Phases 16 to 20 — done (full text, word for word: `ROADMAP_archive.md`)
- **16** (26/10): the doctor's MedScribe mailbox, sending to patients (PDF through a secure link), Jarvis reading the
  mailbox, public online booking page — all **simulated** until a provider is connected. 16.5h: Amazon SES adapter
  (58 tests; ✋ domain + AWS account, `docs/messagerie_ses_fr.md`). ✋ Mode (b), the doctor's Gmail sorted by Jarvis:
  blocked until a lawyer's advice.
- **17** (27/10): costs (`docs/couts_fr.md`), calendar, tidier patient file, manual consultation, continuous
  recording, **patient space** (17.9, off until a lawyer's advice), features tour (17.10, now `docs/features.md`).
  17.1b (sale price): **cancelled** on 29/12 (not for sale).
- **18**: launch file, rich demo, end-to-end trial, clean-up, architecture, video, installable site, notifications,
  App Store listing prepared (`docs/app_store_fr.md`), account closing (18.7h). ✋ 18.7c–e (Apple account, Mac,
  Capacitor shell, TestFlight): not planned any more.
- **19** (28/10): renew prescription, frequent drugs, explained sending, "⋯" menu, online-booking badge, calm home
  page, practice export in the background.
- **20** (28/10): screen touch-ups, Hebrew presentation video, demo warning fixed, booking page in the doctor's colour.

## Phases 0 to 13 — done
Foundation, reliable pipeline, safe then brilliant Jarvis, accounts, PDFs, evaluations, languages, presentation PDFs
(12.15e, rebuilt on 29/10), **Israel only** (phase 13, 18/10/2026: the French market was removed, the 6 interface
languages kept), one-hour consultations. Details: `ROADMAP_archive.md`.

## Phase 14 — security of all data, at the level required by Israeli law (owner's request, 18/10/2026)
His words: "I want a level of security that passes Israeli law for hosting confidential data like this."
- [x] **14.1 to 14.7 done** (21–25/10): data map and risk analysis, regulatory templates (French and Hebrew, for a
  lawyer), full security review (mandatory 2FA, keys and rotation, encrypted audio, shared lock…), sealed audit log,
  encrypted backups, alerts and incident procedure, draft legal texts, hosting decision aid. `docs/securite/`.
- [ ] **14.8 Penetration test by an outside company** 🤖 Opus (preparation file ready: `docs/securite/test_intrusion_fr.md`;
  ✋ company and contract). Needed before any real patient; not planned for a portfolio project.

**No real patient before the end of phase 14.** ✋ A real launch would also need an Israeli lawyer (privacy +
health), cyber insurance, a host (14.5) and the penetration test (14.8).

## Phase 15 — redo everything on a GPU, before closing the project (owner's request, 20/10/2026, "very important")
Only TRANSCRIPTION (Whisper) is limited by the laptop's processor; live notes and the report (Claude, on Anthropic's
servers) are not: already measured on Opus (13.1f3: 138/138 facts in the notes, 131/132 in the report).

**Tuned for the laptop WITHOUT a GPU (to review one by one)**:
- `WHISPER_MODEL` = large-v3-turbo, `WHISPER_MODEL_HEBREU` = ivrit.ai turbo (13.1f1e2): "turbo" models are faster but
  slightly less accurate than the large ones;
- `WHISPER_MODEL_LANGUE` = `base` to detect the language of each passage (13.1f1e1): 0.9 s per passage, ~90 % right;
  turbo would be ~96 % right but took 12 s per passage on the laptop;
- language thresholds: 2 confident passages at 90 % of at least 3 s (`flux.choisir_langues`), tuned on `base`;
- `WHISPER_CPU_THREADS` = 8; `WHISPER_TEMPERATURES` = (0, 0.4): a single retry, for time;
- 30 s chunks, notes every 150 s (`NOTES_INTERVALLE_S`): chosen so that the laptop keeps up;
- `VOCABULAIRE_WHISPER` ≤ 223 tokens, without digits (13.1f1e3);
- audio is deleted as soon as it is transcribed: no second, more accurate transcription at the end;
- the API (dictation to Jarvis) AND the worker each load their own models (~3 GB each, 13.1f1e4).

**Numbers to beat (laptop i7-1355U, free)** — 13.1f1d to 13.1f1e4 and 13.1f3:
| Measure | Laptop (CPU) |
|---|---|
| Word error rate, 7 synthetic-voice scenarios | 10 % (simple Hebrew 4 %, Russian / Hebrew 10 %, Arabic 26 %) |
| Word error rate, the one-hour consultation in Hebrew | 6 % |
| Drugs from the list spelled right | 11/13 |
| Whisper speed (compute time / audio length) | 0.87 on average, 1.05 during speech (not quite real time) |
| Delay of the notes behind live (1 h) | up to 2 min 49 |
| Wait after "Finish" before drafting (1 h) | 1 min 46 (+ ~50 s of drafting by Opus) |
| Dictation to Jarvis | 15 to 20 s |
| Language of a passage right | ~90 % (`base`) |
| Remaining Whisper defects | "100 על 60" → "מעל 60"; distorted names ("וסק" for Norvasc); mixed languages in one chunk |

- [x] **15.1 Costed comparison before buying** 🤖 Sonnet (done 28/10, free): `docs/etude_gpu_fr.md` — a GPU in Tel Aviv
  (ivrit.ai, ≈ $30 per doctor at 10 doctors) vs. online services (≈ $35–50, Hebrew unconfirmed, audio outside Israel);
  advice: the GPU path.
- [ ] **15.2 One-day trial on a rented GPU** 🤖 Sonnet (a few dollars, cost announced first).
- [ ] **15.3 Run the application on the GPU** 🤖 Sonnet: `WHISPER_DEVICE` (cuda), `WHISPER_COMPUTE_TYPE` (float16), a
  GPU Docker image, CPU mode kept as a fallback with an alert; tests.
- [ ] **15.4 Which Whisper with a GPU?** 🤖 Sonnet (`python -m evals.ecoute_eval --comparer`): large-v3, ivrit.ai
  large-v3, the current turbo ones and newer models; word error rate per language, mixed languages, drugs, numbers.
- [ ] **15.5 Review every laptop setting** 🤖 Sonnet (list above), plus the export of a 2,000-patient practice
  (duration, worker memory).
- [ ] **15.6 Second, more accurate transcription after "Finish"** 🤖 Opus: needs keeping the audio until then
  (retention and encryption decision of phase 14).
- [ ] **15.7 Replay everything end to end on the GPU** 🤖 Sonnet (cost announced): a "laptop → GPU" table for each
  number above.
- [ ] **15.8 Full evaluations on the final model** 🤖 Sonnet (cost announced): `ecoute_eval`, `run_eval`,
  `jarvis_eval`, `document_eval`, `zikaron_eval`; 2 runs for variability.
- [ ] **15.9 Load: several doctors at once** 🤖 Opus: N simultaneous one-hour consultations on one GPU; doctors per
  server → real cost per doctor.
- [ ] **15.10 Update everything that mentions it** 🤖 Sonnet: `CLAUDE.md`, `.env.example`, README, docker-compose.

## ✋ For the owner (not for Claude)
- [ ] **Backup copy of the encryption key** (14.3f): copy `ENCRYPTION_KEY` from your `.env` to two places off the
  computer (password manager + paper), never with a database backup: `docs/securite/cles_fr.md`, section 2. Lost =
  all local data unreadable.
- [ ] **Try in the browser what was never checked by eye** (`python -m tools.demo`): Jarvis's delete confirmation,
  documents drafted by Jarvis, the account page (2FA with a real phone), logout after 15 min, "forgotten password",
  addenda, consent by typing the patient's name.
- [ ] **Record a fake consultation read aloud** (`docs/faux_rendez_vous.md`, ~4 min, in French) with the Windows voice
  recorder, then, for free: `python -m evals.ecoute_eval --audio <file> --only proprietaire-fr --sans-ia`.
- [ ] **For a real launch only** (`docs/lancement_fr.md`): lawyer, host, SMS and e-mail providers, penetration test,
  cyber insurance, pilot doctors, native-speaker review of the translations.

## Decisions (13/10/2026, as amended)
1. ~~A real product to sell~~ → **29/12/2026: a public portfolio project.** The security work (phase 14) still
   applies to the code; no real patient, ever, without it.
2. ~~Market: France~~ → **18/10/2026 (phase 13): Israel ONLY**, all interface languages kept.
3. **Jarvis is the main feature** and must be as smart as possible. But **the base of the product** stays: the doctor
   records the consultation → the AI listens, transcribes, summarises → a file (PDF). Order of work: first make that
   base reliable end to end, then Jarvis safe, then Jarvis brilliant.
