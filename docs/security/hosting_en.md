# Hosting and subcontractors — decision aid (step 14.5)

Written on 25/10/2026 for the owner and his lawyer. **Nothing here is decided**: it is the list of what must be
chosen or obtained, with what has been checked and what has not. The research done that night is short;
every "to check" line must be checked with the provider or the lawyer before signing anything.

## 1. Where to put the servers (✋ owner's choice)

MedScribe runs in containers (API, worker, PostgreSQL 16, Redis): any host that can run
containers will do. The criteria: servers **in Israel** (health data of Israeli patients does not leave
the country), disk encryption, backups on another server, the ability to take away from the application the right to
change or erase the log table (14.4a), a data processing contract.

| Option | What is established | To check |
|---|---|---|
| AWS, Tel Aviv region (`il-central-1`) | opened in August 2023, 3 zones; ECS available | RDS PostgreSQL 16 in this region, price, AWS data processing addendum (DPA) |
| Google Cloud, Tel Aviv (`me-west1`) | opened in November 2022 | Cloud SQL PostgreSQL 16, Cloud Run, price |
| Azure, "Israel Central" | region listed by a pricing site (secondary source) | whether it really exists and which services are available, clinics already clients |
| Local Israeli host | not studied | certifications (ISO 27001), contract, who has access to the machines |

**Recommendation**: AWS or Google Cloud in Tel Aviv (large standard contracts, ready-made backup and alerting
tools), unless the lawyer or a client clinic requires an Israeli host. A managed database (managed PostgreSQL) avoids
having to handle patches and backups yourself, but **it has to be tried**: `app/sauvegarde.py` (14.4c) was
tested on SQLite; the PostgreSQL backup (`pg_dump` version 16 in the worker image) has not been tried.

## 2. Anthropic (the AI that writes) — the most important point

- Anthropic's documentation says that, for the API, Anthropic is the **processor** and that data is not
  kept after the answer, except for legal obligations or abuse prevention. **Zero retention** (ZDR) is a separate
  agreement, subject to Anthropic's approval, for API customers. (Source: Anthropic documentation "API and
  data retention".)
- The default retention period is **contradictory between the sources** found (7 days or 30 days): to
  ask Anthropic in writing.
- The Fable 5.1 model requires 30 days of retention (see 13.1d): incompatible with zero retention. The choice of the
  production model therefore depends on what Anthropic grants. Opus 5.5 is measured everywhere (131/132 facts, 18/18 Jarvis).
- To obtain: the signed data processing agreement (DPA), zero retention if possible, the list of Anthropic's
  subcontractors, the place of processing (the data leaves Israel for the United States: a question for the lawyer).
- What goes to Anthropic: the text of the consultation, the useful medical record, the text of received documents.
  Never the audio (Whisper runs on our side).

## 3. Other providers

| Service | Role | Data that goes through it | To decide |
|---|---|---|---|
| Text messages (appointment reminders) | lets the patient know | number, time, name of the practice | Israeli provider? contract; the text contains no medical reason |
| E-mail (forgotten password, 2FA) | messages to the doctor | the doctor's address, link | provider; no medical content |
| Backup host | encrypted copies | encrypted database (unreadable without the key) | a different server from the database |
| Monitoring / alerts | warns in case of failure | no health data (logs without data, 14.3f) | tool |

## 4. Questions for the lawyer (in addition to the 12 of the data map)

1. Which clauses must the contract with the host and with Anthropic contain under the 2017 regulations and
   amendment no. 13 (in force since August 2025)?
2. Is sending medical text to Anthropic (United States) allowed, with what patient consent and what
   information for the doctor?
3. Is MedScribe the "owner" or the "processor" of the database for each doctor? (determines 14.7)
4. Is a 30-day retention at Anthropic acceptable if zero retention is refused?
5. Retention period of the access log (7 years planned, adjustable: `AUDIT_CONSERVATION_ANS`).

## 5. Done so that this step goes smoothly

The technical side is ready to change host: everything is set by environment variables (`DATABASE_URL`,
`REDIS_URL`, `BACKUP_DIR`, `ANTHROPIC_MODEL`…), secrets come from `.env`, the encryption key and its backup
copy are described in `keys_en.md`.
