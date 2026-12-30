# MedScribe — legal texts for clients (draft for the lawyer) — English version

**Status: draft written by the technical side, not legal advice.** What is between square brackets [ ] is a choice or
information to be filled in by the lawyer or the owner. The technical description matches the code as of 25/10/2026
(see `docs/security/`). **The reference version is the Hebrew one** (`client_texts_he.md`); this one is for the owner
to review. Nothing is to be published before the lawyer's approval.

Three texts: (A) data processing agreement doctor ↔ MedScribe, (B) terms of use, (C) privacy
policy.

## A. Data processing agreement (the doctor = "database owner"; [company] = "processor")

1. **Roles.** The doctor is responsible for their patients' data. MedScribe processes it on their behalf, following their
   instructions (the use of the software). [Lawyer: qualification of the roles under amendment no. 13 and the 2017
   security regulations.]
2. **Purpose.** Medical documentation: recording and transcription, draft report and prescription, calendar,
   documents, the Jarvis assistant. No other use. **Patient data is never used to train models**,
   and is neither sold nor shared for commercial purposes.
3. **Data.** Patient identity (name, date of birth, ת״ז, phone), medical data, documents, the doctor's data.
   **High** sensitivity.
4. **Security (current state).** Medical data encrypted in the database; documents and audio waiting encrypted on disk
   (AES-256-GCM); scrypt passwords; two-factor authentication available [mandatory? step 14.3e2]; session of 12 h
   at most; full isolation between doctors; **sealed access log** (HMAC chain) kept 7 years [to confirm];
   daily encrypted backup read back at once; alerts on abnormal access; encryption key kept separately; audio
   waiting erased after 24 h; outside penetration test before any real patient [14.8].
5. **Subcontractors.** (1) Host: [name, place in Israel]. (2) Anthropic (AI), subcontractor in the United States: receives the
   text of the consultation and the useful record, **never the audio** (Whisper runs on our side); retention [zero / 30 days
   depending on the agreement obtained]. (3) Text message provider: [name]. (4) E-mail provider: [name]. List kept up to date; a change
   is announced [30] days in advance, the doctor may object to it.
6. **Retention and erasure.** As long as the account is active and according to the legal periods for medical records [7 years?].
   Raw audio is not kept after transcription (abandoned listening: transcribed then erased after 7 days). At the end of the
   contract: full export (already exists) then erasure within [90] days, except backups (14 rotating copies).
7. **Incident.** MedScribe warns the doctor **without delay** and helps them report to the Privacy Protection
   Authority and to the patients (procedure: `docs/security/incident_en.md`). [Contractual deadline: __ hours.]
8. **Patients' rights.** MedScribe helps the doctor (access, correction: available in the software).
9. **Audit.** The doctor may ask for the security measures and a summary of the penetration test.
10. **Liability** [lawyer]. **Governing law**: Israeli; courts of [city].

## B. Terms of use

1. **The service.** MedScribe helps with documentation. **It is not a doctor** and makes no diagnosis or treatment. Every
   draft (report, prescription, drug warning) is a proposal: **the doctor rereads, corrects and validates it**
   before locking and signing. They remain responsible for the validated content.
2. **Who.** A doctor licensed in Israel [licence number]. Personal account, password not shared. The doctor secures their
   computer (locking, updates).
3. **Patient consent.** The doctor collects consent to recording and processing BEFORE recording.
   The software requires it and produces the PDF form in Hebrew; nothing is recorded without it.
4. **Forbidden.** Data of people who are not their patients, getting around security, non-medical use, lending
   access.
5. **Availability.** [Service level __ %], announced maintenance; no guarantee of continuity. The doctor keeps a
   fallback way to document in case of failure.
6. **Price, payment** [to fill in]. **Termination** at any time; export then erasure (A, art. 6).
7. **Ownership.** The data belongs to the doctor and their patients; the software to MedScribe.
8. **Liability, warranties** [lawyer]. 9. **Changes**: [30] days' notice. 10. **Law**: Israeli.

## C. Privacy policy (doctors and patients)

**Who we are.** [Company, address, e-mail of the privacy officer if required.] The doctor is responsible for the
database; we process it for them.

**Which data.** From the doctor: name, licence, e-mail, phone, practice address, signature, preferences. From patients
(through the doctor): identity, medical data, consultation recordings (with their consent). Technical: access
log (who did what, when; never medical content), IP address to protect against guessing attacks.

**Why.** For the documentation the doctor asks for, security and our legal obligations. Never for
advertising, sale or model training.

**With whom.** Only the subcontractors of the agreement (A, art. 5), the minimum necessary. The AI is at Anthropic
(United States): text only, never the audio; [retention: __]. [Lawyer: legal basis for the transfer outside Israel and
information to the patient.]

**How long.** Record: as long as the doctor holds it and as the law requires. Recording: erased after
transcription (7 days at most if cut off). Access log: 7 years. Backups: the last 14.

**E-mails from the practice (patients).** With your consent (given to the doctor, dated), the practice may write to you from its
MedScribe address: appointment confirmation and reminder, link to a document. These e-mails contain no
medical information; a document (report, prescription) is never attached: you open it through a personal link
by typing your ID number (valid [14] days). The e-mails you send to the practice are kept encrypted; if they
are not attached to any record, they are erased after [90] days. The doctor may ask the AI assistant to
read or summarise them (text sent to Anthropic, as above). [Lawyer: form of the consent and periods.]

**How it is protected.** Encryption, isolation between doctors, authentication, sealed log, monitoring,
encrypted backup, penetration tests (details in A, art. 4).

**Your rights.** Patient: access, correct, erase their data: contact the doctor, whom we help. Doctor:
export the record, delete the account. **Incident**: we warn the doctor without delay, who reports as required.
**Contact**: [e-mail]. **Last updated**: [date].

---

## What is still missing for these texts to be usable (continuation of 14.7)

- ✋ Review by the Israeli lawyer, all the [ ] filled in, signed Hebrew reference version.
- Integration in the application (acceptance of the terms at sign-up, link to the policy): **not done**,
  to decide after the lawyer (the texts may change).
