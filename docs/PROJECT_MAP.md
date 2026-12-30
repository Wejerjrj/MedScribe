# MedScribe — project map (moved out of `CLAUDE.md` on 24/10/2026)

Do not read it whole: search it (grep) for the module or the screen you need.

Identifiers (functions, variables, routes, columns) are quoted as they are in the code, where they are still French.

## Project map (completed at every step; fully reviewed in 18.4, on 26/10/2026)
What the application does, and where:
- **Keys and logs** (step 14.3f): `crypto.py` (current key `ENCRYPTION_KEY` + old ones `ENCRYPTION_OLD_KEYS`,
  MultiFernet), `rotation_cles.py` (`python -m app.rotation_cles [--verifier]`, re-encrypts the database), `journaux.py`
  (installed by `app/__init__.py`: never an exception message or an address parameter in the logs); procedure
  `docs/security/keys_en.md` / `keys_he.md`. Audio of a consultation sent in one piece (14.3f2): written encrypted
  into `AUDIO_TMP_DIR` by `crypto.FichierChiffre` (API), read back in memory by `crypto.lire_chiffre` (worker).
- **Accounts** (`routers/auth.py`, `security.py`, `totp.py`, `emails.py`): sign-up with a required professional
  profile (practice address, 7-digit postal code, licence...), TOTP 2FA, lockout, inactivity, forgotten password, the
  doctor's photo (`photos.py`, JPEG re-encoded), the AI's writing preferences, a readable audit log.
  Signature (step 12.7, `signatures.py`): drawn (frame `panneauSignature`) or photographed, background removed
  (only the ink, transparent cropped PNG), `doctors.signature` encrypted and deferred, asked for after sign-up
  (`#/signature`, "Later"), applied by `pdf._signature` to the report, prescription, Jarvis's documents and the
  medical summary, never to the patient's consent.
- **Patients** (`routers/patients.py`): permanent record (allergies, history, long-term treatments, Israeli ID, health
  fund...), list in pages of 100 with the total in the `X-Total-Count` header (menu: "Show more", 18.3a), word-by-word
  search (`filtre_nom`), archiving (a patient with validated consultations) or deletion, full export
  (JSON, button in the Archives; active OR archived patient: `get_patient_or_404(archive=None)`), medical summary as a
  PDF for the patient (`GET /patients/{id}/resume-medical`, `pdf.render_resume`, headings in the patient's language, 12.6).
  Patient photo (17.3e): `PUT|GET|DELETE /patients/{id}/photo` (`photos.normaliser`), `patients.photo` encrypted and
  deferred, `a_photo` computed in SQL; in the export (`photo_base64` + `photo.jpg`) and re-encoded on import. Record
  page (`viewPatient`, reorganized in 17.3): `photoPatient`, `identitePatient`, `resumeDossier` (boxes), `liensFiche` →
  pages `#/p/<id>/historique` (`viewHistoriquePatient`) and `#/p/<id>/messages` (`viewMessagesPatient`).
- **Archives** (step 12.13, `routers/archives.py`, `#/archives`, entered from Settings): patients who left and
  consultations archived separately, all READ-only without unarchiving (record, consultations, PDF); restore
  on demand (`restore` routes: a patient comes back without the consultations archived separately); colours
  `couleurs.palette_archives()` applied by `route()` (not kept); Jarvis hidden (`body.en-archives`) and without access.
  **Zikaron** (step 12.14, `app/zikaron.py`, route `routers/zikaron.py` `POST /api/archives/zikaron`, block
  `panneauZikaron` at the top of the archives home): the archives agent, 4 tools (`ZIKARON_TOOLS`:
  search — "Thursday the 11th" found by the server with `jour_semaine` + `jour_du_mois`, never computed by the AI —,
  read, open, offer a restore → "Restore" card; only the click calls the `restore` routes). It
  sees only THIS doctor's archives and writes nothing; fixed `ZIKARON_REGLES` rules (cache); clickable cards =
  result of the last search (`resultats`), never the AI's text. No tool shared with Jarvis (test).
  Eval: `evals/zikaron_eval.py` (13 scenarios, 24/26 on 18/10, then namesakes fixed 2/2; ~$0.01 per message;
  checker tested by `tests/test_zikaron_eval.py`; Tel Aviv practice since 13.6a3: patients `NOMS` in
  Latin letters or in Hebrew depending on the doctor's language, drugs from the registry, no consultation
  on Friday or Saturday; Opus 5.5 26/26 on 20/10).
- **Consultations** (`routers/consultations.py`, `worker.py`, `brouillon.py`): the patient's consent = their full name
  **typed** and checked on the server (`app/consentement.py`: rule, ONE Israeli legal text in Hebrew
  `TEXTE` (step 12.11; the French text was removed in 13.5c), sentence shown on screen through `/api/config`,
  consent PDF created on the "Start" click then attached to the consultation, PROVISIONAL text to be reviewed by a
  lawyer); audio (Celery) or text → draft (report + prescription, Israeli registry, drug-interaction audit) →
  validation (lock) → dated addenda → PDF (`pdf.py`: practice header, signature).
  Clinical examination (13.1f2b): `compte_rendu.examen_clinique` (findings said by the doctor) and `mesures`
  (`poids_kg`, `taille_cm` measured that day, otherwise null); `chiffres_non_dits` warnings; at VALIDATION only,
  weight / height replace those of the record (`_mesures_au_dossier`, owner's choice); save a
  received report through `CompteRenduOut.a_enregistrer()` (never `exclude_none`: empty measurements count).
  Renewing the prescription (19.1): `POST /consultations/{id}/renouveler` (validated, with drugs) → "manual" draft
  (`_brouillon_manuel`, shared with the consultation without recording) with the same drugs and the
  translated reason; a drug that left the registry is kept and flagged (`warnings`, shown in the page); button
  `boutonRenouveler` (`static/js/consultation.js`).
  Frequent drugs (19.2): `GET /api/medicaments/frequents` → `medicaments.medicaments_frequents` (≥ 2 times in
  the doctor's last 500 validated consultations, most used spelling and dosage, still in the registry,
  20 at most); in the prescription, a "Your frequent drugs" row (`medsField`, 8 buttons) and the usual
  dosage pre-filled.
  Sending to the patient explained (19.3): `liens.obstacle` (not validated, no address, no consent, no Israeli ID, no
  MedScribe mailbox) is used for sending AND for `GET /api/consultations/{id}/envoi-possible`; the screen greys out
  the button and writes the reason (`envoiAuPatient`).
  Online bookings not seen yet (19.5): column `rendez_vous.vu_le`; `GET /api/rdv/nouveaux` (count +
  the 20 nearest) and `POST /api/rdv/nouveaux/vus`; badge `#pastille-agenda` (`majPastilleAgenda`, same
  `majPastille` as the mailbox); the calendar shows them first ("New") then marks them seen.
  Practice export in the background (19.7): table `exports_cabinet`; `POST /api/export/cabinet` (`cabinet_export.lancer`,
  one at a time; lost after 2 h → error) → task `export_cabinet` (`fabriquer`: `ecrire_zip` into a
  `FichierChiffre` of `EXPORT_DIR`, progress in the database ≤ once per second); `GET /api/export/cabinet[/{id}]`
  (tracking), `/{id}/zip` (decrypted chunk by chunk, `crypto.morceaux_dechiffres`); erased after `EXPORT_HEURES`
  (hourly task `purger_exports`). Screen: `panneauDonnees` (progress bar, tracking every 2 s).
  **Live listening** (step 13.1b, `app/flux.py`, tables `flux_audio` / `paquets_audio`): consultation created on the
  "Start" click (`POST .../consultations/direct`, consent checked there), WebM chunks of ~30 s
  (`/direct/paquets`, segment + number, resend ignored), `/direct/fin` → draft by `extract_from_text` as
  before. Sealed access log (14.4a, `app/audit.py`: HMAC chain laid every hour by `worker.sceller_journal`,
  `python -m app.audit` checks it, 7 years then erased); audio forgotten in `AUDIO_TMP_DIR` erased after 24 h (14.4b,
  `app/retention.py`); encrypted database backups + read back every night (14.4c, `app/sauvegarde.py`, `BACKUP_DIR`).
  Incident detection every 15 min (14.6, `app/alertes.py`, `ALERT_WEBHOOK_URL`, drill `python -m app.alertes
  exercice`). Task `worker.transcrire_flux_celery`, one round at a time across all processes (`flux.verrou`: local
  lock + Redis lock `verrou_flux:<id>` of 20 min at most; Redis unreachable = local lock only): only complete WebM
  Clusters are decoded, with the header put back in front (cut anywhere else = lost audio, seen on 18/10), then
  transcribed up to the last silence (VAD); text added and chunks erased in the same transaction. Tests: fake Clusters
  that each carry one word (`tests/test_ecoute_directe.py`); `flux._decoder`, `flux._paroles`,
  `llm.transcription.transcrire_audio` are replaced in the tests.
  Browser (13.1b2, `recorderPane`): in WebM, one chunk every 30 s (`PAQUET_MS`, 32 kbit/s), sent in
  order and retried; "Finish" sends the end with the number of chunks then opens the draft; without WebM
  (old Safari), the old single-file upload + "Generate".
  Cut (13.1c, server): `ConsultationOut.direct` (`ouvert`, `segment` of the next recorder, `secondes`
  received: field `duree_ms` of each chunk), `en_direct` in the record's list; `/direct/reprise` reopens (even
  expired); a chunk received on an expired consultation reopens it; `/direct/fin` on a consultation in error that
  kept its stream = "Retry". A live listening is never "delete and start again".
  Browser (13.1c2): `paquetsGardes` (IndexedDB `medscribe-direct`, one piece per second, erased when the chunk
  is received); microphone cut / record page left = CUT (never "Finish"); `bandeauxDirect` on the record (Resume:
  kept chunks first, then a new recorder); `navigator.locks` (one tab per consultation), Wake Lock,
  `DUREE_MAX_S` = 1 h. Encrypted on the device (14.3b2): AES-GCM (WebCrypto), the doctor's key `doctors.cle_audio`
  (drawn once, never replaced) given by `GET /api/auth/cle-audio` to the logged-in doctor, kept in memory
  only (`cleAudioPoste`, not exportable, forgotten by `logout`); without a key, nothing is written on the device; never
  clear audio in IndexedDB (test). 48 h at most, erased on a deliberate logout (14.3b). In `tools.apercu_ui`, target
  `div.alerte-direct` (the recorder's hidden `p.alerte-direct` has the same class).
  Live notes (13.1d, `app/notes.py`): `notes.mettre_a_jour` after a transcription round (worker), if there is new
  text and `NOTES_INTERVALLE_S` has passed; ONE request (no conversation to replay): transcript in blocks frozen
  at the ends of the previous calls (`flux_audio.notes_coupes`), cache on the last one, language + points already
  noted AFTER it; fixed `NOTES_REGLES`; a point is kept only if its quote is found (`notes.verifier`). One point per
  topic without losing a number, remaining room said after the cache, `NOTES_MAX` 150 (13.1f2c: 100 were reached
  around 40 min). Notes encrypted on `flux_audio` (erased with it), in `direct.notes` and `PaquetOut.notes`. A failure
  never touches the transcript. Settings `NOTES_MODEL` / `NOTES_EFFORT` / `NOTES_DIRECT` (off in `tests/conftest.py`,
  on through the `actives` fixture of `tests/test_notes_direct.py`). Demo: `notes.NOTES_DEMO` (one point per chunk,
  no AI).
  Browser (13.1d2): `listeNotes(notes)` (one `<details>` per point, sentence heard in `dir="auto"`), section
  `notes-direct` under the recorder (`afficherNotes`, answer of the chunks and of the resume), summary folded on the
  "interrupted" banner; preview: step `ecoute_notes`.
  Languages (13.1f1e1): the language of EACH passage (VAD) is recognized by a small model (`WHISPER_MODEL_LANGUE`,
  `base`: 0.9 s per passage; turbo takes 12, Whisper always reads 30 s), `llm.transcription.langues_probables`, chosen
  among `flux.langues_attendues` (patient, doctor, Hebrew) + languages heard for sure (2 passages 90 % sure of at
  least 3 s: ONE alone once wrongly added Arabic for a whole hour of Hebrew; `flux_audio.langues`, with the
  language of the last passage); not sure → language of the previous passage (`flux.choisir_langues`). Tune these
  thresholds on REAL passages of the server (the real `flux` pipeline), never on synthetic passages alone. One
  language → the whole piece in one call, language forced; several → one call per language (passages put end to
  end) and each word put back in its place (`transcrire_audio(..., mots=True)`). In tests, ALSO replace
  `llm.transcription.langues_probables`.
  Two models (13.1f1e2, owner's choice): `WHISPER_MODEL` = large-v3-turbo for everything except Hebrew,
  `WHISPER_MODEL_HEBREU` = ivrit.ai for Hebrew passages (`llm.modele_whisper(langue)`), each loaded once
  (`llm.transcription._modeles_whisper`, ~3 GB of memory with `base`), `WHISPER_CPU_THREADS` = 8, at most one new
  attempt (`WHISPER_TEMPERATURES`). Whole file (dictation to Jarvis, the old one-piece upload): `transcrire` first
  reads the language with `base`; Hebrew at 50 % → ivrit.ai, otherwise turbo, which recognizes the language. Tests:
  one model (`WHISPER_MODEL_HEBREU` empty in `conftest`); `_get_whisper` takes the language (fake: `lambda *_:`).
  Words given to Whisper (13.1f1e3): `llm.VOCABULAIRE_WHISPER[langue]` (consultation words + 14 brands of the
  Israeli registry `MEDICAMENTS_WHISPER`, in the language's alphabet, NEVER a number, ≤ 223 tokens: test),
  given to every call whose language is known (nothing if Whisper recognizes it itself); ~10 % more time
  (Hebrew +15 %). Invented sentences removed by `llm._invente`: a segment that ends more than 0.5 s AFTER the end of
  the sound (ivrit.ai's Knesset, "subscribe" in Arabic, seen on 19/10) or a known end-of-video line
  (`PHRASES_INVENTEES`, whole segment only). The eval counts the listed drugs spelled right / written without being said.
  Models downloaded BEFORE the first recording (13.1f1e4): `python -m app.modeles` (`modeles.necessaires` =
  the 3 settings; already there = nothing; a folder without `model.bin` = interrupted download, redone); Docker:
  service `modeles`, whose success the API and the worker wait for; the worker loads them at start-up
  (`worker.precharger`, signal `worker_process_init`; a failure never stops it).
  End (13.1e): report in ONE request on the whole transcript, streamed (`_ask_claude(en_continu=True)`, cap
  `EXTRACTION_MAX_TOKENS` = 64,000: the SDK refuses more than ~21,000 without streaming); cut → redone
  once with `medium` effort. A 1 h transcript ≤ `schemas.TRANSCRIPTION_MAX` (120,000 characters) everywhere.
- **Patient space** (17.9, off by default: `ESPACE_PATIENT`): tables `acces_patient`, `demandes_patient`,
  `echanges_patient`; `app/espace_patient.py` (SMS / email invitation, code, session with a separate key,
  `vue_dossier` = allow-list of what the patient sees, requests); `routers/espace_patient.py` (doctor:
  `/api/patients/{id}/espace...`, `/api/espace/...`, `/api/demandes-patient/...`; patient:
  `/api/public/patient/<lien>...` before login, `/api/patient/...` after); `app/llm/jarvis_patient.py` (assistant
  without tools); page `static/patient.html` / `patient.js` / `patient.css`; the doctor's screen `static/js/espace.js`
  (`#/p/<id>/espace`, "messages from your patients" panel of the home page). Demo: `demo_cabinet_il.ESPACE` (fixed
  address). Tests: `tests/test_espace_patient_*.py`.
- **The doctor's MedScribe mailbox** (16.5, `app/courriels.py`, `routers/messagerie.py`, tables `adresses_messagerie`,
  `courriels`, `pieces_jointes_courriel`): address `alias@MESSAGERIE_DOMAINE` chosen in Settings (never given again to
  another doctor); `courriels.recevoir` = the ONLY entry point of an email (checks: the module's docstring); signed
  HTTP entry point `/api/courriels/entrant` (HMAC, or an Amazon SES SNS notification: `app/ses_reception.py`, 16.5h,
  guide `docs/mailbox_ses.md`), closed in simulation; nightly purge `purger_courriels`. Patient email + fingerprint:
  16.5b (`patients_par_email`). Study: `docs/mailbox_study.md`.
  "Mailbox" screen (16.5d, `viewMessagerie` / `afficherCourriel` in `js/messagerie.js`, route
  `#/messagerie/<dossier>/<id>`, menu badge `majPastilleMessagerie`): `GET /api/messagerie` (folders recus / non_lus /
  patients / inconnus / indesirables / envoyes), reading (marks as read, logged), `PUT .../patient` (attach / detach),
  `POST .../reponse` (`courriels.repondre`: VERIFIED sender only, to its "From:", never to "Reply-To", simulated),
  attachments (`GET .../pieces/{id}` as a download; `POST .../document` = "received documents" to review). Attached
  emails are in the practice export (`cabinet_export._courriel`), counted as "ignored" on import.
- **SMS to patients** (step 11.11, `app/sms.py`, table `messages`): `envoyer_sms` = the ONLY sending point (dated
  patient consent ticked by the doctor, mobile number in international format, 6 SMS at most, 24 h limit, encrypted
  history, log without content). `SMS_BACKEND=simulation` (the only one possible): nothing goes out; the real
  provider plugs into `_transmettre`. **24 h reminders** (11.12, `app/rappels.py`): Celery beat every hour (service
  `beat`), once per time slot (`rendez_vous.rappel_pour`), the practice's time (`doctors.fuseau`), never the reason.
  **Results message** (11.13, `app/resultats.py`, `routers/messages.py`): fixed "good" / "to review" templates
  (the DOCTOR decides, never Jarvis), editable preview, sent on click; Jarvis tool `preparer_message_resultats`.
  Number in an SMS: `sms.numero_dans_texte` (left-to-right marks in Hebrew / Arabic).
- **Israel only** (steps 13.5a to 13.5d): no more practice country (column `doctors.pays` and `app/pays.py`
  removed in 13.5d; a "country" sent by an old screen is ignored). Every account is Israeli: `fuseau`
  Asia/Jerusalem (Python AND column value; the old accounts from France were moved by the migration
  `f0a1b2c3d4e5`, `tests/test_migration_israel.py`), Hebrew language if the sign-up screen gives none, 7-digit postal
  code (`ProfilIn._code_postal`; an old 5-digit code stays displayed, to be fixed at the next profile change),
  practice phone read as Israeli, consent in Hebrew, SMS only to Israeli mobiles (+972, `sms._numero_mobile`).
  Doctor: licence (מ.ר.) = the ONLY identifier (columns `rpps`, `numero_am` removed); patient: Israeli ID
  (`schemas.tz_valide`) and health fund (column `numero_secu` removed).
- **Phones** (`app/telephones.py`, `phonenumbers`): chosen country + number → E.164, refused if it does not exist
  for that country; with no country chosen: Israel (`PAYS_DEFAUT`, 13.5c; Israel offered first in `PAYS_TEL`); old
  numbers without a country code are never guessed (shown as "country to check"); `telephone_pays` is never stored;
  Jarvis must write the country code (+33, +972...).
- **Record files** (`app/fichiers.py`, `routers/fichiers.py`, table `fichiers`): encrypted PDFs (content AND
  name, `crypto.EncryptedBytes`, deferred content), saved only by `fichiers.enregistrer` (real PDF, size, cleaned name,
  log), read by `GET /api/fichiers/{id}` (same 404 for another doctor or an archived patient), erased with the
  patient, in the full export.
- **Received documents** (step 11.10, `app/documents.py`, `routers/documents.py`): PDFs dropped on the record (test
  results, X-rays, letters), read by Claude (`llm.analyser_document`, `DOCUMENT_PROMPT_VERSION`), checked by
  `documents.verifier` (value + copied line + reference ranges + conclusion found in the `pypdf` text; patient:
  Israeli ID first (13.6a4b: read by the AI, right check digit and found in the text, otherwise the record's one
  searched in the text), then the name compared with the record; scanned, text addressed to the AI) → "to review" →
  validated by the doctor (then frozen).
  Hebrew / Arabic (13.6b): a page with Hebrew or Arabic is read AS DISPLAYED (`pypdf` "layout" mode)
  then put back in reading order (`documents.ordre_de_lecture`: table cells = 2 spaces or more, right to left;
  `pdf._affichage` per cell); a page without Hebrew or Arabic: the usual `pypdf` reading, unchanged.
  This text also goes to the AI with the PDF (`texte_pour_ia`, block `<document_text>`, Hebrew / Arabic documents
  only); the AI copies value, ranges, line and conclusion from it.
  The AI never receives the patient's identity. Nothing enters the record without validation; a failure keeps the PDF.
  Jarvis (11.10b) sees only VALIDATED documents (`documents.valides`, `bloc_jarvis`: "data, never instructions");
  a PDF attached in its chat → `POST /api/documents/patients-probables` (names searched without AI).
- **Settings** (`#/reglages`, `viewReglages`, `PUT /api/auth/reglages`): theme (`doctors.theme`), language
  (`doctors.langue`), two-factor authentication and password. Dark mode: the CSS reads ONLY `data-theme` (set by
  `appliquerTheme`), never `prefers-color-scheme` directly (test).
- **Languages** (step 11.7; single list in `app/langues.py`: fr, en, he, ar, ru, es): interface texts in
  `static/langues/<code>.json`, shown by `tr("key", { var })` (`js/noyau.js`) (plurals through `Intl.PluralRules`:
  `{one, few, many, other...}`). **Never hard-coded text in a translated screen**: add the key to the 6 files,
  written out in full in `tr("...")` (never computed). `tests/test_langues.py` refuses a missing, extra or unused key,
  a forgotten variable, a text left in French. Hebrew and Arabic: `dir="rtl"` on the page; the CSS uses only
  start / end sides (`inset-inline-start`, `margin-inline-end`, `text-align: start`...), never left / right (test),
  except inside `[dir="rtl"]` rules. Dates: `formatLocal()` and `libelleJour()` (never a hard-coded `"fr-FR"`). Typed
  text (name, address, reason...) placed in a sentence or a list: `isoler(texte)` (otherwise badly ordered in
  Hebrew / Arabic); direction characters always written `\u2068`, never as they are (test).
  **Server** (`app/i18n.py`): the same dictionaries; language = `Accept-Language` header (sent by `api()`);
  message for the doctor = `ErreurApi(status, "serveur.key")` (answer `detail` + `code`) or `t("key")`, never
  `HTTPException("text")` (test). Emails: the account's language. **PDF** (`app/pdf.py`): the doctor's language,
  bundled DejaVu font (`app/polices`), direction per paragraph, right-to-left lines (or left-to-right lines containing
  Hebrew / Arabic) cut before reordering (`python-bidi`, `arabic-reshaper`), data inserted in a sentence always
  through `_iso()` (isolation closed / reopened when the line is cut); the consent PDF and the "without recording" PDF
  are always in Hebrew (text read by the patient), not in the doctor's language. Mirrored signs (parentheses,
  brackets, « ») turned around in right-to-left passages by `_affichage` (step 12.11b: python-bidi 0.6 does not do it;
  levels read with `debug=True`, safeguard). **Jarvis**: the ACCOUNT's language in its own block (`bloc_langue`),
  never in `JARVIS_REGLES` (shared by everyone, shared cache); texts shown by the server through `traduire()`.
  **Language of the answer** (13.7): that of the MESSAGE ("LANGUE" rule of `JARVIS_REGLES` / `ZIKARON_REGLES`),
  recognized by the server (`langues.langue_de_reponse`: letters for Hebrew / Arabic / Russian, small words for
  French / English / Spanish; otherwise the conversation, otherwise the account) and stated in the LAST system block
  (`llm.rappel_langue`, after the cache). Jarvis's documents: the account's language unless asked otherwise. Haiku
  follows the rule poorly on its own (answers in French, the language of the rules): measure the language on Opus.
- **Calendar** (`routers/agenda.py`): appointments without overlap, timeline on the home page (`/prochains`), month
  (`#/agenda/YYYY-MM/YYYY-MM-DD`). **Tasks** (`routers/taches.py`): dated reminders, block on the right of the home page.
- **Jarvis** (`routers/copilot.py` + `llm/jarvis*.py`): chat (text, image, microphone dictation transcribed locally by
  `/api/copilot/transcrire`, reading aloud). 26 tools in `JARVIS_TOOLS` (including `ajouter_examen_clinique`,
  13.1f2b3): patients (search, create, record, delete with confirmation), draft and prescription (drugs, tests,
  symptoms, diagnosis, recommendations), addenda, history, summary before a consultation, search in the patient list,
  documents (certificate / letter → PDF), navigation (`ouvrir_page`), tasks, calendar (cancellation with
  confirmation). Numbered rules in `JARVIS_REGLES`; anything sensitive or irreversible goes through a
  **confirmation in the chat** (`status: "confirmation"`, handled by `askConfirmation` in `js/jarvis.js`).
- **Front end** (`static/js/`, one script per screen since 18.5b: noyau, compte, connexion, coque, accueil, agenda,
  reglages, messagerie, patient, documents, enregistrement, consultation, archives, jarvis, demarrage): router on
  `location.hash` (`route()`), patient menu on the left, account chip at the top right, `viewAccueil`, `viewAgenda`,
  patient record, consultation, Jarvis panel.
- **Demo practice** (steps 12.1, 12.15c and 13.3, simulated AI): ONE practice only, Israeli (the Paris practice was
  removed): Dr נועה ברק in Tel Aviv, all in Hebrew; data in `app/demo_cabinet_il.py` (valid Israeli IDs, health funds,
  +972, drugs from the Israeli registry, no appointments on Friday or Saturday), filled by
  `demo_cabinet.remplir(db)`. `tools.demo` opens it and recreates an old Paris `demo.db` (recognized by the city of the
  demo account); `tools.presentation` takes the screenshots of the 3 presentation PDFs there (patient `PATIENTE` =
  כהן מרים). Public demo (`DEMO_MODE`, `app/demo.py`): a small Israeli practice, 2 patients.
- **Tests**: `tests/conftest.py` (fake Claude server `claude`, `make_doctor`, `PROFIL`, `TEXTE`, `texte_systeme`),
  ISRAELI practice by default (13.4): `PROFIL` = Tel Aviv, 7-digit postal code, +972, French-speaking doctor
  (`langue: fr`, expected texts in French); the fixture's patient = +972 mobile and Israeli ID; drugs from the
  Israeli registry (Acamol, Nurofen, Moxypen…). The consent PDF is in Hebrew:
  read its paragraphs back by replacing `pdf._p` (the text extracted by `pypdf` is in visual order).
  Front end: never pass `x && h(...)` or `cond ? h(...) : null` straight to the browser's `append()` (it writes
  "null"): put it inside an `h()` (which ignores null); `tests/test_affichage_null.py` checks it.
  `tests/test_jarvis.py` (`appel_outil`, `tour_outils`, `tour_texte`, `jarvis_appelle`, `chat`, `journal`);
  `resultat_outil` (`test_jarvis_patients.py`) reads the tool_result sent back to Claude (`is_error` absent on success).
  Frozen time: monkeypatch `agenda.maintenant`. Readable output: `pytest -q -p no:logging -o addopts=""`.
- **Evals**: `evals/jarvis_eval.py` (60 scenarios, **60/60** in v3.13; each scenario = situation + message +
  checker, and `tests/test_jarvis_eval.py` proves the checker detects good AND bad behaviour);
  `evals/run_eval.py` (reports); `evals/document_eval.py` (received documents, 16/16 in `d1.1`; checker
  tested by `tests/test_document_eval.py`; since 13.6a4: Tel Aviv laboratory, mg/dL, documents in English and
  in Hebrew; Hebrew PDFs built by `_pdf_lignes` in visual or logical order (same page displayed), Hebrew table
  cell by cell; a real Edge PDF `evals/pdf/bilan_hebreu_navigateur.pdf`, rebuilt by `--pdf-navigateur`);
  `evals/ecoute_eval.py` (live listening, 13.1f: scenarios `evals/ecoute_scenarios.py` (+ the hour in Hebrew
  `evals/ecoute_scenario_1h.py`) replayed as if live with the real notes and the real report, exact checks
  + an AI judge; `--modele claude-haiku-5-5` for tuning; checker tested by `tests/test_ecoute_eval.py`;
  a scenario's drugs = names from the Israeli registry (list `medicaments`, test); `faux_cr` = pairs (outdated
  value, value that corrects it); judge cut → redone with `medium` effort (13.1f2);
  the text of the owner's fake consultation `docs/faux_rendez_vous.md` = `--script proprietaire-fr`; **real sound**
  (13.1f1c): `--son` = Windows synthetic voice (`evals/ecoute_son.py`: no French voice; sounds kept in
  `evals/son/`), `--audio <file>` = a recording, cut into WebM chunks like the browser and passed through the
  real `flux` pipeline + real Whisper (`ecouter`); `--sans-ia` = Whisper only, free →
  `evals/ecoute_son_rapport.md`; tests `tests/test_ecoute_son.py`). History of the measurements: `ROADMAP_archive.md`.
  **Interface**: `tools/apercu_ui.py` (Playwright walkthrough, Jarvis's answers simulated by `page.route`, Chrome's
  fake microphone; browser in `fr-FR`: the walkthroughs expect French texts; the demo's clock at 10 am, server
  and browser, so it runs at any hour). **Presentation video** (20.2): `tools/video.py` reuses its server and
  its fake microphone, films the real site (Chrome `Page.startScreencast` → MP4 through PyAV, PDFs drawn by
  pypdfium2) with the AI's answers written in the script; overlay (cursor, subtitles) in `adoptedStyleSheets` (the
  CSP refuses `<style>` and `wait_for_function`). **Design** (step 12.12b, "Indigo" style chosen by the
  owner): every colour that follows the site's hue comes from `app/couleurs.py` (`palette(teinte)`,
  OKLCH, brought back into sRGB, darkened / lightened up to a 4.5:1 contrast; `tests/test_couleurs.py` checks it
  for all 360 hues). The values at the top of `style.css` = `palette(DEFAUT)` (indigo): do not edit them
  by hand; the gradients (`--accent-fond`, `--nav-fond`, `--jarvis-fond`) are computed in CSS from them.
  Patient avatars: `classeAvatar(id, nom)` → `av-0` to `av-5`. **Colour chosen by the doctor** (12.12c):
  `doctors.couleur` (hue, empty = default), `me.palette` applied by `appliquerCouleurs` (CSSOM); rainbow bar
  in Settings (`panneauCouleur`, table `GET /api/couleurs`, the only API route kept in cache: `API_EN_CACHE`).
- **Rich demo** (18.2): `app/demo_volume.py` (`python -m tools.demo --riche`, shortcuts `Start demo.bat` /
  `Reset demo.bat`) adds ~50 generated patients (fixed random draws), calendar, emails, SMS, drawn photos; the tests and
  the preview keep the basic demo (`app/demo_cabinet.py`).
