# MedScribe — data map and risk analysis (step 14.1)

*Version of 21/10/2026, updated on 29/10/2026 (the doctor's mailbox, steps 16.5b to 16.5h; booking page, 16.7; patient space, 17.9), drawn up from the
application's code on those dates. Working document for the lawyer
(privacy and health) and for the project owner. **This is not legal advice**: everything that touches the law
is written as questions (section 10). No real patient data has ever been processed: every
trial was run on made-up data.*

## 1. The product in brief

MedScribe is software designed for doctors in Israel (private practices, general practitioners first).
During the consultation it **listens** (with the patient's written consent), **transcribes** the speech on the server, and
has **an AI write a draft** report and prescription, which the doctor corrects and then **validates**. It
keeps the patient's **permanent record** (allergies, history, treatments), **received documents** (lab results,
X-rays, letters as PDF), the calendar and tasks, and (later) sends **text messages** to patients who agree to them. Two
AI assistants help the doctor: **Jarvis** (acts on the records when asked) and **Zikaron** (searches the
archives). The interface exists in 6 languages (Hebrew, Arabic, Russian, French, English, Spanish).

Likely roles, **to be confirmed by the lawyer**: the doctor or the clinic = database owner (בעל מאגר);
MedScribe = provider that holds it for them (מחזיק); Anthropic (the AI), the host, the text message and
e-mail providers = subcontractors.

## 2. Where the data goes

```
 Doctor's browser ──(HTTPS)──► MedScribe server (API + worker) ──► PostgreSQL database (medical fields encrypted)
   │ session token                     │ Whisper (transcription): ON the server, nothing leaves
   │ audio waiting to be sent          ├──► Anthropic (United States): texts and PDFs for the AI to read
   │                                   ├──► Text message provider (not chosen yet: nothing is sent today)
   │                                   ├──► E-mail provider (not chosen yet): new password link
   │                                   └◄─► The doctor's MedScribe mailbox (16.5, provider not chosen yet: everything is
   │                                        simulated): e-mails received from patients; sent (appointments, link to a PDF)
   └── downloaded PDFs, full export of a patient (leave the system, at the doctor's)
 Patient (no account) ──(HTTPS)──► public page /document/<link>: their ת״ז, then the PDF (16.5e3)
 Patient (no account) ──(HTTPS)──► public page /rdv/<link>: free slots, booking with a code (16.7)
 Invited patient ──(HTTPS)──► /patient/<link>: their ת״ז + a code sent to the record's contact details; read-only, the patient's Jarvis (17.9, off by default)
```

The server's host is **not chosen yet** (step 14.5; preferably servers in Israel).

## 3. Data map

"Encrypted" = encrypted in the database (Fernet: AES-128 + HMAC, server key). "In clear text" = readable by anyone
who reads the database.

| Data | Where it is kept | Protection | Who can access it | How long |
|---|---|---|---|---|
| Doctor's account: e-mail, name, specialty, practice address and phone, licence number, photo | database | in clear text (photo: in clear text) | the doctor | as long as the account exists |
| Doctor's password | database | scrypt hash (never the password) | nobody | as long as the account exists |
| Two-factor authentication (secret, backup codes), handwritten signature, the AI's writing preferences | database | encrypted | the doctor | as long as the account exists |
| Patient identity: last name, first name, date of birth, sex | database | **in clear text** (used for search) | the patient's doctor | as long as the patient exists (archiving possible) |
| Patient: phone, address, ת״ז, health fund, family doctor, blood group, weight, height | database | encrypted | the patient's doctor | same |
| Permanent record: allergies, history, long-term treatments | database | encrypted | the patient's doctor | same |
| Consultation: transcript, report, prescription, warnings, dated addenda, earlier versions | database | encrypted | the patient's doctor | never erased, except with the patient |
| Patient consent (PDF signed with their typed name) | database | encrypted (content and file name) | the doctor | with the consultation / the patient |
| Live listening audio: 30 s chunks | database | encrypted | nobody (the server only) | **erased as soon as it is transcribed**; listening never resumed: everything transcribed then erased after 7 days (14.3c) |
| Live listening audio: waiting to be sent | **the doctor's browser** (IndexedDB) | encrypted (AES-GCM; a key per doctor, given only to the logged-in doctor, never written on the computer; 14.3b2) | the logged-in doctor | until the server receives it; **48 h at most**; erased on a deliberate logout, after confirmation (14.3b) |
| Audio sent in one piece (old browser) | **the server's disk** (temporary file) | encrypted (random key for each file, encrypted by the server key; 14.3f2); decrypted in memory only, for Whisper | nobody (the server only) | erased after transcription |
| Notes taken live by the AI | database | encrypted | the doctor | erased with the consultation's audio |
| Received documents (PDF), the AI's reading of them | database | encrypted | the patient's doctor | as long as the patient exists |
| Appointments: time | database | in clear text | the doctor | as long as the account exists |
| Appointments: reason, name of a new patient; tasks | database | encrypted | the doctor | same |
| Text messages: number, text | database | encrypted | the doctor | as long as the patient exists |
| Patient: e-mail address (+ HMAC fingerprint to find it), dated consent to e-mails | database | encrypted (fingerprint: not reversible) | the patient's doctor | as long as the patient exists |
| E-mails received in the doctor's mailbox: sender, subject, text (never HTML), checked PDF / JPEG / PNG attachments | database | encrypted | the doctor | attached to a patient: with them; **not attached: 90 days; spam: 30 days** (16.5c) |
| E-mails sent (replies, appointment confirmations and reminders, links to a PDF): recipient, subject, text, state | database | encrypted (the link to a PDF is **masked** in it) | the doctor | like received e-mails |
| Online booking page: booking (first name, last name, mobile, optional e-mail; **no reason**) | database | encrypted; phone: HMAC fingerprint for the limits; request, code and cancellation tokens: fingerprints only | the doctor | request: as long as the account exists; appointment: like the others |
| Link to a PDF sent to the patient | database | **only the SHA-256 fingerprint of the token**; never the PDF (rebuilt at each opening) | the patient who has the link AND their ת״ז | **14 days**, 5 wrong numbers then blocked, revocable (16.5e3) |
| Patient space (17.9, off by default): the patient's access (random address, state, last login), fingerprint of the login code | database | address: not secret; code: **HMAC fingerprint**, 10 min, never the code | the patient who has the address, their ת״ז AND the code received; the doctor sees the state | as long as the patient exists; closed at any time by the doctor |
| Patient space: the patient's messages to the doctor; the patient's questions to Jarvis and the answers | database | encrypted | the patient's doctor (the patient rereads their own) | as long as the patient exists (period to set with the lawyer, question 11) |
| Audit log: who, which action, on what, when | database | in clear text, **without medical content** | the doctor (their own) | **no period set, nothing erased** |
| The server's technical logs | disk / console | without medical data (rule of the code) | server administrator | depends on the host (not settled) |
| Conversation with Jarvis or Zikaron | **the browser page** only | — | the doctor | lost when the page closes; nothing kept on the server |
| Session token | browser (tab) | expires (20 min, renewed if the doctor is active; 12 h at most since login, 14.3e) | the doctor | until the tab closes |
| PDF of the report, the prescription, certificates | built on request | — | the doctor | **not kept** by the server; the download is written in the log |
| Full export of a patient (JSON) | downloaded at the doctor's | — | the doctor | outside the system once downloaded |
| **Export of the whole practice (ZIP, 19.7)** | file on the server's disk (`EXPORT_DIR`), built by the worker | **encrypted** (random key, sealed by the server key), never in clear text on disk | the doctor (logged in) | **24 h** after it is ready, then erased (checked every hour); each request and each download in the log |
| List of Israeli drugs | server | public | everyone | updated every week |
| **Backups** | encrypted copy of the database every night, read back at once (14.4c), 14 copies | encrypted (server key) | `BACKUP_DIR` | folder on a different server from the database, `pg_dump` 16 in the worker image to be checked at the host (14.5) |

Isolation: each doctor sees only their own patients (the same "not found" answer for another doctor's patient
as for a patient who does not exist). There is no secretary or assistant account yet.

## 4. What goes out to Anthropic (the AI, in the United States)

| Feature | What is sent |
|---|---|
| Report and prescription | the consultation transcript + the permanent record (allergies, history, treatments), **without** the patient's name or ת״ז (but the transcript contains what was said, names included) |
| Live notes | the transcript, as the consultation goes on |
| Jarvis | the doctor's message, the name and date of birth of the patient on screen, their record, search results (other patients may appear in them), the history of their validated consultations, validated documents; the doctor's profile |
| Received documents | **the whole PDF** (it contains the name and often the ת״ז) + its text; the record's identity is never sent separately |
| Zikaron | the message and the doctor's archives found by the search |
| Jarvis reads the MedScribe mailbox (16.5f) | only when the doctor asks: up to 10 e-mails (sender, subject, text, 2,000 characters each); never spam |
| Dictation to Jarvis, transcription | **nothing**: Whisper runs on the MedScribe server |

How long Anthropic keeps this data, and the data processing agreement: **not settled today** (question
10.6). The production model chosen (Opus 5.5) was preferred to Fable 5.1 partly because the latter requires 30 days
of retention at Anthropic: final choice with the lawyer.

## 5. Keys and secrets

- Two secrets in the server's `.env` file: the session signing key and the database **encryption key**. They are
  on the **same server** as the database: whoever steals the whole server can read the data.
- Changing the encryption key without loss (old keys read-only, re-encryption of the database) and a backup copy
  of the key (lost = unreadable data): procedure in `keys_en.md` (14.3f).
- Secrets are never written in the code or in the logs.

## 6. Retention periods and erasure (today)

- Deleting a patient erases everything about them (consultations, documents, text messages, appointments, tasks, audio).
  A patient who has validated consultations is **archived** (read-only); archiving erases nothing.
- A validated consultation is never erased on its own; corrections keep the previous version.
- Only audio is erased automatically: as soon as it is transcribed; a listening session never resumed, after 7 days
  (everything is transcribed first); in the browser, after 48 h.
- Mailbox (16.5): e-mails not attached to a patient erased after 90 days, spam after 30 days
  (every night); a link to a PDF dies after 14 days. Proposed periods, to be approved by the lawyer
  (`docs/mailbox_study.md`, §5).
- **No legal retention period is applied yet** (medical record, audit log, text messages, closed accounts): to be set
  with the lawyer (question 10.4) and then programmed (14.4).

## 7. Measures already in place

scrypt passwords; lockout after failures; logout after inactivity; session revocation;
two-factor authentication **mandatory since 14.3e2 (25/10)**; medical data encrypted in the database; isolation
per doctor; audit log of actions and reads (record, consultation, document, archives); strict browser security
policy (CSP); rate limits; patient consent checked by the server and kept
as a PDF; the AI only proposes (nothing enters the record without the doctor's validation); text from outside
documents treated as data, never as instructions (booby-trapped PDFs tested); text messages only with the patient's
dated consent; no real patient until phase 14 is finished.
Mailbox (16.5): sender checked (the provider's SPF / DKIM / DMARC) before any attachment to a patient;
HTML never kept; attachments checked by their content; receiving and sending limits; no medical
data in a sent e-mail; PDF delivered by link (ת״ז, 5 attempts, 14 days) and never as an attachment; the link's
token kept hashed and absent from the logs; Jarvis only reads the mailbox and can no longer change anything after
reading an e-mail (tested with a booby-trapped e-mail); alerts for bursts of e-mails, mass sending and ת״ז attempts (16.5g).

## 8. Risk analysis

| # | Risk | Measure in place | What is missing (step) |
|---|---|---|---|
| R1 | Theft of the database | medical fields encrypted | names and dates of birth in clear text; key on the same server (14.3, 14.5) |
| R2 | Theft of the whole server or its secrets | — | encryption key kept separately (the host's key vault), rotation (14.3, 14.5) |
| R3 | A doctor's account stolen (guessed password, phishing) | lockout, revocable sessions, mandatory 2FA (14.3e2); alerts for bulk access and bursts of failures (14.6) | alert for a login from an unusual place; recovery of an account without phone or codes |
| R4 | The doctor's computer lost or shared | tab session, inactivity; audio waiting encrypted on the computer, 48 h at most (14.3b, 14.3b2) | a tab left open on an unlocked computer gives access to everything: instruction to the doctor to lock their computer (14.5) |
| R5 | AI subcontractor in the United States | nothing identifying sent separately; the AI does not act alone | processing agreement, retention period, transfer outside Israel (14.5, question 10.6) |
| R6 | Data loss (failure, error, ransomware) | nightly encrypted backup, read back at once (14.4c); sealed access log, 7 years (14.4a); forgotten audio erased after 24 h (14.4b) | copies on another server, restore at real scale at the host (14.5) |
| R7 | Abusive access by someone at MedScribe (administrator) | no administration screen | access procedure, log of technical access, separation of roles (14.2, 14.4) |
| R8 | Audit log changed or erased | — | tamper-proof log and retention period (14.4) |
| R9 | Booby-trapped document (hidden text addressed to the AI) | ignored by the AI, flagged to the doctor (tested) | outside penetration test (14.8) |
| R10 | AI error (wrong value, invented drug) | server checks, validation by the doctor | regular evaluations (already done at every change) |
| R11 | Text message sent to the wrong number or medical content by text message | dated consent, fixed templates without numeric results | choice of provider and contract (14.5) |
| R12 | Undetected leak | audit log | detection, alerts, procedure for reporting to the Authority (14.6) |
| R13 | Flaw in the code or a library | automated tests (more than 2,000) | full OWASP-style review, known flaws in dependencies (14.3), penetration test (14.8) |
| R14 | Fake sender, phishing through the MedScribe mailbox | SPF / DKIM / DMARC checks, "not verified" banner, never attached, links never clickable by default (16.5c) | choice of provider and a real domain (✋ 16.5h) |
| R15 | Booby-trapped e-mail addressed to Jarvis ("cancel all appointments") | text = data; no write possible after reading an e-mail (server); eval with a booby-trapped e-mail (16.5f) | penetration test (14.8) |
| R16 | Link to a PDF forwarded, guessed or intercepted | 256-bit token hashed, ת״ז asked, 5 attempts, 14 days, limit per IP address, revocable, alert (16.5e3, 16.5g) | second factor by text message if the lawyer requires it (question 2 of study 16.5a, §5) |
| R17 | Stolen doctor's account sending e-mails in bulk | sending limits per day and per recipient, alert for mass sending (16.5e1, 16.5g) | — |
| R18 | Booking page flooded (fake appointments, blocked slots, costly text messages) | 6-digit code, slot held 10 min, limits per IP address, per phone and per doctor, honeypot field, changeable link, `rafale_demandes_rdv` alert (16.7) | captcha if the attack really happens |
| R19 | Patient space: access by another person (shared phone, swapped SIM, forwarded address); wrong explanation from the AI to the patient | ת״ז + 6-digit code sent to the record's contact details (never to a typed address), 5 attempts per code, blocked after 15 failures, 30 min session with a separate key, closing by the doctor; AI without any tool, rules "explain, never advise", exchanges readable by the doctor; off by default (17.9) | the lawyer's advice (question 11), penetration test (14.8) |

## 9. Target security level

The data is medical: at least the **medium** level of the 2017 regulations. Software sold to many
practices and hosted in the same place may exceed the thresholds of the **high** level (number of people in the
database, number of authorised people). **Recommendation: aim for the high level now**, even if the
lawyer confirms that it is not required.

## 10. Questions for the lawyer

1. Who is the database owner (בעל מאגר) and who holds it (מחזיק): the doctor, the clinic, MedScribe? One
   database per doctor or a single database for all clients? Must it be registered with the Authority?
2. Which level of the 2017 regulations (medium or high) applies, given the thresholds (number of people,
   number of authorised users) and hosting shared by all practices?
3. Is the consent the patient signs by typing their name (Hebrew text provided) enough for recording,
   transcription and reading by an AI? What must be added to it (subcontractor in the United States, retention
   period)?
4. Mandatory retention periods: medical record (under Ministry of Health rules),
   consents, access log, text messages, closed doctors' accounts. What to do with the records of a doctor who leaves
   MedScribe?
5. Do the Ministry of Health circulars (cloud 2/2021, cybersecurity 2022) apply to a private practice
   and to its software provider?
6. Sending medical texts to Anthropic (United States): conditions for the transfer outside Israel (2001 regulations),
   processing agreement, acceptable retention period (zero? 30 days?).
7. Is a data security officer needed at MedScribe, at each doctor's, or both?
8. Can patients' last names, first names and dates of birth stay in clear text in the database (for search)
   if the rest is encrypted, or must everything be encrypted?
9. Two-factor authentication has been mandatory since 25/10 (14.3e2): confirm this choice and the recovery procedure for an account without phone or backup codes.
10. What must the agreement between the doctor and MedScribe contain, and the texts given to the patient (privacy
    policy)?
11. In case of a leak: deadlines and recipients of the report (Authority, patients, Ministry of Health)?
12. Cyber insurance: is it required or only recommended?

## 11. Planned next steps (phase 14)

14.2 documents required by the regulations (database definition, security procedure, inventory, incident);
14.3 full security review of the code; 14.4 tamper-proof access log, retention periods, backups;
14.5 host and subcontractors; 14.6 incidents and leaks; 14.7 texts for clients; 14.8 penetration test
by an outside company. **No real patient before the end of phase 14.**
