# MedScribe — templates of the documents required by the 2017 regulations (step 14.2)

*Version of 21/10/2026. **Templates to be reviewed and completed by the lawyer**: they follow the requirements of the
Privacy Protection (Data Security) Regulations 2017 as summarised by law
firms, without quoting articles; article numbers, thresholds and deadlines must be checked against the official
Hebrew text. The passages between "[ ]" are to be filled in. They are based on the data map (14.1,
`data_map_en.md`). This is not legal advice.*

## 1. Database definition document (to be filled in by each client practice, pre-filled by MedScribe)

- **Name of the database**: medical records of the practice [name of the practice], kept with the MedScribe software.
- **Owner (בעל המאגר)**: [name of the doctor or the clinic, licence number, address]. **The one who holds it
  (מחזיק)**: MedScribe [legal form, address], under the signed processing agreement (14.7).
- **Purpose**: care of the practice's patients (consultations, permanent record, prescriptions, received documents,
  appointments, text message reminders with their consent). No other use (no advertising, no resale, no
  AI training).
- **Types of data**: patient identity (last name, first name, date of birth, sex, ת״ז, contact details, health
  fund), health data (allergies, history, treatments, consultations, transcripts, reports,
  prescriptions, received documents), audio recordings (erased after transcription), consents, text messages,
  access log. "Highly sensitive" data within the meaning of amendment 13.
- **Data subjects**: the practice's patients; the doctor (user account).
- **Sources**: the doctor themselves (typing, dictation, recording of the consultation with the patient's consent),
  documents handed over by the patient or sent by laboratories and colleagues.
- **Transfers**: subcontractors listed in section 4 (one of them outside Israel: Anthropic, United States).
- **Authorised people**: the doctor who holds the account [and: a list to keep if secretary accounts are
  added later]; at MedScribe, only the people listed in section 3, for maintenance.
- **Security level**: [medium / high: to be set with the lawyer; recommendation: high].
- **Main risks**: see the data map, section 8 (13 risks).
- Reviewed at least once a year and at every important change; date of the last review: [ ].

## 2. Data security procedure (MedScribe)

1. **Access**: each doctor accesses only their own patients (checked by the server at every request). At MedScribe,
   technical access to the database and the keys is reserved for the people of section 3, each with a personal account,
   mandatory two-factor authentication, removed on the day they leave.
2. **Identification**: passwords of at least [10] characters, scrypt hash; lockout after failures;
   logout after [15] minutes of inactivity; two-factor authentication [mandatory / offered: to decide, 10.9].
3. **Encryption**: health data encrypted in the database; connections over HTTPS (TLS); keys kept outside the
   database [the host's key vault, 14.5]; key rotation [every … / after any incident].
4. **Access log**: every read and every change of a record is written down (who, what, when), without
   medical content; log protected against changes and kept [legal period to confirm] (14.4); reviewed
   [every month] to spot abnormal access.
5. **Backups**: encrypted copy [every day], kept [ ] days in another place; restore tested
   [every quarter] (14.4).
6. **Updates and flaws**: dependencies checked against known flaws [every month] and at every
   release; urgent fixes applied within [72 h]; automated tests passed before anything goes online.
7. **Development**: never real patient data in trials (made-up data); code review
   for security (14.3); no secret in the code.
8. **Workstations**: computers of the people of section 3 encrypted, locked, up to date; no patient
   data copied to a computer or a USB stick.
9. **Subcontractors**: only those of section 4, under a written contract, reviewed [every year].
10. **Audits**: internal review [every year]; penetration test by an outside company before the first
    patient, then [every 18 months, to check for the high level] (14.8).
11. **Incidents**: section 5.
12. **Training**: the people of section 3 read and sign this procedure, once a year.

## 3. Data security officer (ממונה על אבטחת מידע)

- **Appointed**: [name], [position]; **deputy**: [name]. For MedScribe today, a single person: [the
  owner] — to confirm with the lawyer whether an outside officer is required (10.7).
- **Role**: keep this file up to date (definition, procedure, inventory); check that it is applied; follow the
  access log; lead incident handling (section 5); prepare the audits and the penetration test;
  report [every year] to management; be consulted before any new subcontractor or any new
  feature that touches the data.
- **Independence**: they do not check their own development work without a second pair of eyes [to organise].
- **Authorised people at MedScribe** (technical access): [name, role, access date, removal date].

## 4. Inventory of systems and subcontractors

| Item | Role | Where | Data | Note |
|---|---|---|---|---|
| Application server (API) | the software's interface and rules | [host, country] | all | 14.5 |
| Worker | Whisper transcription, scheduled tasks | [host, country] | audio, transcripts | Whisper on the server |
| PostgreSQL database | storage | [host, country] | all (medical fields encrypted) | backups to set up |
| Redis | task queue, rate limits | [host, country] | task numbers, no medical content | to check in 14.3 |
| The doctor's browser | use | the doctor's computer | session token, audio waiting | audio waiting encrypted (14.3b2) |
| Anthropic | AI (writing, reading documents, assistants) | United States | medical texts and PDFs | processing agreement and retention period to settle (10.6) |
| Text message provider | reminders, results | [to choose] | number, text of the message | simulated today |
| E-mail provider | new password link | [to choose] | the doctor's e-mail | no patient data |
| Ministry of Health drug registry | official list, every week | Israel | none (public download) | — |
| Source code | development | [private repository] | no patient data | never a secret in the repository |

## 5. Procedure in case of a security incident

1. **Detect**: automatic alert (14.6), report from a doctor, a patient or a subcontractor. Any
   person of section 3 warns the officer **immediately**.
2. **Contain**: cut the access concerned (accounts, keys, server), revoke sessions, change the secrets,
   keep the traces (logs) intact.
3. **Assess**: which data, how many patients, which practices, since when; "severe" incident or not
   [criteria of the text to check].
4. **Report**: to the Privacy Protection Authority [deadline and form to check, 10.11]; to the practices
   that own the affected databases; to patients if [conditions to check]; to the Ministry of Health if required.
5. **Fix**: repair the cause, a test that proves the repair, a check by a second person.
6. **Keep the incident register**: date, description, data affected, measures, reports, lessons; kept
   [period to check].
7. **Drill**: a simulation [every year] (14.6).
