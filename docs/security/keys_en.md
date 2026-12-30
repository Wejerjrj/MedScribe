# MedScribe — server keys: backup copy and key change (step 14.3f)

*Version of 24/10/2026. Internal procedure of MedScribe (which runs the server), to be included in the security
procedure (regulatory documents, 14.2, `regulatory_documents_en.md`) and to be reviewed by the lawyer with
the rest. The passages between "[ ]" are to be filled in. This is not legal advice.*

## 1. The keys and what they protect

| Setting (`.env`) | What it protects | If it is lost | If it leaks |
|---|---|---|---|
| `ENCRYPTION_KEY` | all health data encrypted in the database (record, consultations, files, audio, two-factor authentication…) | **data unreadable forever**: no way to recover it | whoever also has a copy of the database reads everything → change the key (section 4) |
| `ENCRYPTION_OLD_KEYS` | old keys, for reading only, for the duration of a key change | same, for what they encrypted | same |
| `SECRET_KEY` | session signing (doctors' logins) | no data lost: everyone logs in again | someone can pretend to be a doctor → change it at once (section 5) |

They are read from the server's `.env` file (later: the host's key vault, 14.5). Never in
the code, in git, in an e-mail or a chat app, or in the logs.

## 2. Backup copy of the encryption key

1. Create the key on a trusted computer:
   `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
2. Keep **two copies outside the server**, in two different places: the password manager of the
   security officer, and a paper copy in a sealed envelope in a safe [place to fill in].
3. **Never next to the database backups**: a backup stolen with its key means all the data is readable.
4. Two people at most have access to it: [security officer] and [deputy]; every access is written down (date,
   person, reason).
5. Each copy carries the key's date and its role ("current key since …"); an old key keeps its
   copy as long as a backup made with it exists (section 4).
6. Once a year, and at every key change, check the copy: restore a backup on a test machine
   with the key copied from the backup copy (restore test, 14.4).

## 3. When to change the encryption key

- Suspected leak (server, `.env` file or backup copy exposed): at once.
- Departure of a person who knew the key.
- Otherwise, once a year [period to confirm with the lawyer].

## 4. Changing the encryption key without losing anything

1. Create the new key and make its two backup copies (section 2) **before** touching the server.
2. In `.env`: `ENCRYPTION_KEY` = the new key, `ENCRYPTION_OLD_KEYS` = the old one (several: separated by
   commas).
3. Restart **the API and the worker** (both read the database): everything written is encrypted with the new
   key, the old one reads the rest.
4. Run `python -m app.rotation_cles` (with Docker: `docker compose exec api python -m app.rotation_cles`):
   all data is re-encrypted, in batches, while the doctors work; it can be run again without
   risk (a value changed in the meantime is never overwritten).
5. Run `python -m app.rotation_cles --verifier`: it must answer that the old key "can be removed"
   (exit code 0). Otherwise, follow what it writes; if it reports **unreadable** values, remove no key.
6. Wait until the audio analyses in progress are finished (a few minutes: audio waiting for the worker is
   encrypted with the key of the moment, 14.3f2), then remove the old key from `ENCRYPTION_OLD_KEYS`, restart the API and
   the worker, and run `--verifier` again.
7. Keep the old key in the backup copy as long as there are backups made before the change
   (backup retention period: 14.4); then destroy its copies and write it down.

- In case of a leak: backups made before the change stay readable with the leaked key; protect them
  (encrypted backups, 14.4) or destroy them if the law allows it.

## 5. Changing the session key (`SECRET_KEY`)

- New value (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) in `.env`, then restart
  the API: all sessions close, each doctor logs in again. No data lost, no old key to
  keep.
- To do at once if a leak is suspected, and when a person who knew it leaves.

## 6. What the server never writes in clear text outside the database (checked by tests)

- **Logs** (API, worker, tools): method, path and status of requests, never their parameters
  (`/api/patients?q=…` is written `/api/patients`) or their content; for an error, its type and the place in the code,
  never its message (it may contain data); a database error does not write its parameters. Tests:
  `tests/test_cles_chiffrement.py`.
- **Redis** (not encrypted): only numbers (consultation, doctor), the path of a temporary audio file with a
  random name, and "route + IP address" counters for rate limits; no task result
  is kept there.
- **Audio** of a consultation sent as a single file: it waits for the worker **encrypted** on the server's
  disk (a random key for each file, itself encrypted by `ENCRYPTION_KEY`; AES-GCM in
  chunks: a changed or truncated file is refused), is decrypted only in memory, for Whisper, then it is
  erased. A dictation to Jarvis is never written to disk (14.3f2). Tests: `tests/test_audio_chiffre.py`.
