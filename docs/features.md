# MedScribe — every feature, with its proof and how to try it

Each feature is described in plain words, with how it was verified and how to check it yourself in the free demo.

Legend: ✅ tried by an automated browser on the real demo site · 🧪 covered by automated tests (~3,250, no paid
service) · 👤 needs real hardware or accounts (real microphone, real phone, real e-mail / SMS) · ✋ waits for a
decision or a purchase that a real launch would need.

**Start the demo**: `python -m tools.demo --riche --langue en` (Windows: double-click `Lancer la démo.bat`), then open
http://localhost:8001. The login is shown on the login page: `demo@medscribe.dev` / `demo-medscribe`. It is an
Israeli practice (63 fictional patients, ~250 consultations, a full calendar) with a **simulated** AI: nothing is
paid, nothing leaves the machine. `python -m tools.demo --reset` starts over. Without `--langue en` the interface
opens in Hebrew; the language can also be changed in the settings.

---

## 1. What MedScribe is

A medical documentation assistant for **doctors in Israel**. The doctor speaks (or types) during the consultation;
MedScribe **transcribes** it, has an **AI write a draft** report and prescription, which the doctor **corrects and
then validates** (the document is then locked); **PDFs** come out of it. Around it: the patient's permanent record,
the calendar, the mailbox, reminders, and two AI assistants (**Jarvis**, which acts on records at the doctor's
request, and **Zikaron**, which searches the archives). Patients can also have **their own read-only space** (off by
default until a lawyer reviews it).

**Guardrails (what the product never does)**, all covered by tests:
- The AI **never validates anything**: the doctor does; a validated document is never modified (it gets addenda or a
  correction, with the previous version kept).
- The AI **does not make things up**: every quote in the draft must be found word for word in the transcript; a
  drug must exist in the **Israeli registry** (~11,000 names); a number that was never said is flagged.
- **A doctor never sees another doctor's patients** (same "not found" answer as an id that does not exist): tested
  route by route.
- **No health data in clear text** in the database, the server logs or the access log.
- The patient never receives **a diagnosis or a result by SMS or e-mail** (only "a document is waiting for you" + a
  protected link).
- **No real patient** has ever been entered. A lawyer was consulted on one question only (consent to record
  patients); a full legal review would come first, and nothing claims to be "compliant".
- 6 languages: Hebrew and Arabic (right to left), French, English, Russian, Spanish; no untranslated sentence (test).

---

# PART A — The doctor: account, patients, consultation

### A1. Account and login
| Feature | What it does | Proof |
|---|---|---|
| Sign-up | full professional profile (address, licence, phone) required; then the **signature** page ("Later" possible) | ✅ 🧪 |
| Login, session | short token (20 min, renewed while you are active, **12 h at most**); logged out after 15 min of inactivity | ✅ 🧪 |
| **Mandatory two-factor authentication** | 6-digit code (authenticator app) + 10 backup codes; without it, nothing else opens (the demo account is exempt) | ✅ 🧪 👤 |
| Forgotten password | the same e-mail whether the account exists or not (nothing can be guessed) | ✅ 🧪 |
| Photo, signature, writing preferences | the signature (background removed, ink only) is placed on your PDFs; preferences guide the AI | ✅ 🧪 |
| **Close the account** | password + 2FA code: access is cut immediately, nothing is erased before 30 days | 🧪 |
| Site colour, light / dark theme | a rainbow of 72 hues, all readable (contrast tested on 360 hues) | ✅ 🧪 |

### A2. Patients
| Feature | What it does | Proof |
|---|---|---|
| List and search | pages of 100; word-by-word search; 2,068 patients: 10 to 26 ms per screen | ✅ 🧪 |
| Patient file | Israeli ID (check digit verified), health fund, +972 phone, e-mail, dated SMS / e-mail consents, allergies in a **red banner**, photo, age | ✅ 🧪 |
| Permanent record | allergies, history, long-term treatments, weight, height, blood group: read by the AI at every consultation | ✅ 🧪 |
| Medical summary PDF | one page for the patient (in their language) | ✅ 🧪 |
| Archive, delete | a patient with validated consultations is **archived** (never erased); otherwise erased with everything about them | ✅ 🧪 |
| Import / export | ZIP of the whole practice (in the background, encrypted, 24 h); import of a CSV of patients; duplicates recognised | ✅ 🧪 |

### A3. The consultation (the core of the product)
| Feature | What it does | Proof |
|---|---|---|
| **Consent** | the patient **types their full name** under a consent sentence (draft wording, ✋ lawyer); a consent PDF is filed | ✅ 🧪 |
| **Live listening** (up to 1 h) | 30-second chunks sent while you speak; network or page loss: **nothing is lost**, "Resume"; audio encrypted in the browser, **deleted as soon as it is transcribed** | ✅ (fake microphone) 🧪 👤 |
| Recording continues across pages | bar at the top (running time); "Finish" from the bar | ✅ 🧪 |
| **Live notes** | the AI notes key points during the consultation (each with the sentence it heard) | ✅ 🧪 |
| **Local** transcription (Whisper) | on your server, nothing leaves; two models (Hebrew: ivrit.ai; other languages: turbo); language of each passage detected | 🧪 ✅ (4 % word error rate on 4.5 min of Hebrew) |
| **Draft** | report (reason, symptoms, examination, measurements, presumed diagnosis) + prescription (registry drugs, tests, advice); quotes verified; **warnings** (allergy, dangerous interaction, duplicate molecule) | ✅ 🧪 |
| Correct, validate | everything editable before validation; then **locked**; the day's weight and height update the record | ✅ 🧪 |
| Drug added by hand | registry autocomplete; "Doliprane" (a French brand) refused with the Israeli molecule suggested | ✅ 🧪 |
| **Frequent drugs** | your usual drugs in one click, with your usual dosage | ✅ 🧪 |
| **Renew a prescription** | a new consultation with the same drugs, to review | ✅ 🧪 |
| Consultation **without recording** | you type the notes yourself; no consent PDF | ✅ 🧪 |
| Dated addenda | add (results received…) without touching the validated document | ✅ 🧪 |
| Correction after validation | the previous version is **kept**, with the reason | ✅ 🧪 |
| PDF | report, prescription, consent, with your letterhead and signature | ✅ 🧪 |

---

# PART B — Documents, Jarvis, Zikaron, calendar, tasks

### B1. Received documents (lab results, imaging, letters)
| Feature | What it does | Proof |
|---|---|---|
| Upload a PDF | checked (real PDF, size), then **read by the AI**: type, date, sender, values, conclusion; every value must be found in the text, otherwise a **warning**; a document that gives orders to the AI is flagged and ignored (prompt injection) | ✅ (simulated AI) 🧪 |
| Review and validate | you correct and validate: the document enters the record (and the medical summary) | ✅ 🧪 |
| Tell the patient about results | **you** decide "fine" or "to discuss" (never Jarvis); fixed text, **no value and no diagnosis**; nothing is sent without your click | ✅ (simulated SMS) 🧪 👤 |

### B2. Jarvis, the doctor's assistant (🤖 button)
It understands a sentence (typed or dictated) and **acts** on your records with **29 tools**: create / find a patient,
edit their record, add or remove a drug, symptom, test, diagnosis, advice; complete, renew or summarise a
consultation; read the whole history; create or tick a task; create, move or cancel an appointment; prepare the
results message; write a document (certificate, letter); read the mailbox; open a page; delete a patient (**always
after your confirmation**).
- It answers **in the language of your message**, never shows internal ids ("ID 3"), refuses a drug that is not in
  the registry, checks allergies and duplicates.
- **An e-mail never makes it act**: after reading the mailbox it cannot write anything during the same turn (tested
  with a booby-trapped e-mail).
- Proof: 🧪 (hundreds of tests with a fake Claude server); real AI evaluation: 30/30 messages on Opus (see the
  README). ✅ simulated in the demo.
- Try: 🤖 → "Book an appointment for Dana Cohen on Thursday at 10"; 🎤 to dictate.

### B3. Zikaron, the archives agent
In the archives you ask in natural language ("Mrs Cohen's consultation of Thursday the 11th"): it **searches, reads,
opens** and can **suggest a restore** (only your click does it). It only sees **your** archives and writes nothing.
✅ (simulated) 🧪

### B4. Calendar, tasks
| Feature | What it does | Proof |
|---|---|---|
| Appointments | add, move, cancel; overlaps refused; Israel time (never shifted); appointment **without a record**, then the record created from it | ✅ 🧪 |
| Today's home page | timeline of the day ("in progress", "in 25 min"), "Start" button, task panel | ✅ 🧪 |
| Month / week calendar | online bookings marked 🌐 **with a badge** until you have seen them | ✅ 🧪 |
| Tasks | add, tick, untick, delete; linked to a patient or not | ✅ 🧪 |
| **SMS reminders** 24 h before | automatic, fixed text without the reason; SMS **simulated** until a provider is connected | ✅ 🧪 👤 |

---

# PART C — Mailbox, sending to patients, notifications

| Feature | What it does | Proof |
|---|---|---|
| **MedScribe mailbox** | each doctor has an address; patients' e-mails arrive in the ✉️ screen; **never any HTML** (text only), PDF / JPEG / PNG attachments checked, spoofed senders flagged | ✅ 🧪 (simulated); **Amazon SES adapter ready** |
| Read, reply, attach to a patient | an e-mail is attached to a record only if the sender is **verified** AND the address is the patient's | ✅ 🧪 |
| Attachment → received documents | a PDF from an e-mail goes through review (nothing enters without your validation) | ✅ 🧪 |
| **PDF to the patient by secure link** | e-mail without any medical data + a unique link; the patient types their ID (5 attempts, 14 days, revocable); the PDF is never attached | ✅ 🧪 |
| Appointment confirmation and reminder by e-mail | when SMS cannot be sent | 🧪 |
| **Notifications** (phone, computer) | online booking, new e-mail, report ready, **message from a patient**; fixed text, **never a name or any data** | 🧪 👤 |
| **Installable on iPhone** (PWA) | "Share → Add to Home Screen": full screen, icon; live listening works in Safari | 🧪 ✅ 👤 |
| **Online booking page** | a random address per doctor; calendar of free days, the hours of the chosen day; 6-digit code by SMS or e-mail; no reason asked | ✅ 🧪 |

---

# PART D — Settings and tools

- **Language** (6), **theme**, **colour**; **my account** (profile, signature, password, 2FA, **access log**) ✅ 🧪
- **Practice export** as an encrypted ZIP (in the background, with a progress bar) and **import** (duplicates
  recognised) ✅ 🧪; **CSV import** of patients ✅ 🧪
- **Demo**: `python -m tools.demo --riche`; **automatic preview** of every screen at 4 widths + dark mode:
  `python -m tools.apercu_ui`; of the patient space: `python -m tools.apercu_espace`

---

# PART E — The patient

### E1. Three public pages (no account)
1. **Book an appointment** (`/rdv/<address>`), see part C. The patient receives a confirmation with a cancel link.
2. **Open a PDF** (`/document/<link>`): their ID, then the PDF; 5 wrong attempts and the link is blocked. ✅ 🧪
3. **Their space** (`/patient/<link>`), below. **Off by default** (`ESPACE_PATIENT`); on in the demo.

### E2. The patient space
| Feature | What it does | Proof |
|---|---|---|
| **Invitation** | from the patient file: by SMS or e-mail, only if the patient consented and has an ID; the button says why it is greyed out | ✅ 🧪 |
| **Login** | their **ID + a 6-digit code** sent to the contact details **of the record** (never to a typed address); 5 attempts per code, blocked after 15 failures, 30 min session (8 h at most), closed after 10 min idle | ✅ 🧪 |
| **What they see** | identity, medical record, **validated consultations** (report, prescription, addenda) with PDFs, validated documents, upcoming appointments. **Never** the transcript, drafts, AI warnings, notes, tasks or e-mails | ✅ 🧪 (allow-list tested) |
| **They change nothing** | "Request a change" = a **message to the doctor**; the doctor marks it read then handled, the patient sees its status | ✅ 🧪 |
| **Patient-side Jarvis** | explains their record in simple words, **without any medical advice** ("ask your doctor"), **no tools**, emergency number, 40 questions per day; every exchange is stored encrypted and **readable by the doctor** | ✅ (simulated) 🧪 |
| 6 languages, Hebrew and Arabic right to left, in the practice's colours, phone first | | ✅ |

**Try it now**: `python -m tools.demo --riche` prints the address of the patient space of a demo patient (already
opened, with a message and a question to Jarvis). On that page: "Get my code" → **in the demo the code is shown on
screen** → ID **208660241** (fictional) → the tabs.

---

# PART F — Security and data (what the server does on its own)

| Protection | In plain words |
|---|---|
| **Encryption** | every piece of health data is encrypted in the database; **key rotation** without losing anything |
| **Audio** | encrypted in the browser, deleted as soon as it is transcribed; never clear audio on the server's disk |
| **Access log** | who did what (never the content); **sealed** by a chain of signatures (a modified line shows); kept 7 years |
| **Alerts** | bulk access, bursts of failed logins, tampered log, flooded booking page: a log line + a webhook message |
| **Backups** | encrypted copy every night, **read back immediately**, 14 copies |
| **Limits** | rate limit per IP address, attempts per code, daily quotas (e-mails, SMS, patient Jarvis) |
| **Isolation** | a doctor never sees another doctor's patients; a patient never sees another patient's record (tested route by route) |
| **Public pages** | random links (256 or 96 bits depending on use), never in logs; strict headers, no inline script |
| **Dependencies** | known vulnerabilities of every library are checked (`pip-audit`) |
| **Received e-mails** | text only, links never clickable by default, attachments checked on their **content**; Amazon SES notifications verified (signature, our topic, our bucket) |

Documents written for a lawyer review: `docs/securite/` (data map and risk analysis R1 to R19, keys, incident
response, hosting), in French and Hebrew. **Nothing is claimed "compliant"**: that would need a full legal review (so far
a lawyer was consulted only on recording consent) and an external penetration test.

---

# PART G — Simulation, limits and verification

### G1. What runs SIMULATED (nothing is sent, nothing is paid)
| What | Why | To make it real |
|---|---|---|
| Received and sent e-mails | no domain or AWS account | `docs/messagerie_ses_fr.md` (code ready, 58 tests) |
| SMS (codes, reminders, invitations) | no provider | choose a provider (Brevo, Twilio…) |
| AI in the demo | free | outside the demo: `LLM_BACKEND=anthropic` + `ANTHROPIC_API_KEY` |
| Patient space | lawyer | `ESPACE_PATIENT=true` |
| Subscription billing | does not exist | not built |

### G2. What automated checks cannot cover
A **real microphone** · a **real phone** for 2FA · **real e-mails and SMS** · **Safari on an iPhone** (notifications,
lock screen) · a native iOS app · **legal advice** · above all **a real doctor** using it for a day.

### G3. How it was verified
- **~3,250 automated tests**, all green, with a fake Claude server: tests never call the paid API.
- **Automatic preview of every screen** (`tools.apercu_ui`): a real browser drives the site, takes screenshots at
  several widths (390 px phone to 1440 px desktop, dark mode) and flags broken text, raw translation keys, overflow
  and JavaScript errors.
- **Patient journey** (`tools.apercu_espace`): link → code → ID → tabs → message to the doctor → question to Jarvis →
  Hebrew → the doctor's screen.
- **End-to-end trial** (27/10/2026, `docs/essai_complet_fr.md`): 48 journeys out of 48, real Whisper (4 % word error
  rate), real AI on Haiku (≈ $0.004).
