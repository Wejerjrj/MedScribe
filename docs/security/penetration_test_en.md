# Penetration test by an outside company — preparation file (step 14.8)

Prepared on 25/10/2026. **What cannot be done for the owner**: choosing the company, signing the contract, giving it
access. What is ready: everything it will ask for.

## 1. Choosing the company (✋ owner)

- An Israeli penetration testing ("pentest") company that has already worked for healthcare or finance; ask for 2 references.
- Scope: **web application + API** (grey box: it receives test accounts and this document), on a copy of
  production (**never** on real patients).
- Deliverable: a report with the severity of each flaw (CVSS), steps to reproduce it, the advised fix, then
  **a free re-test, or one included in the contract**, after the fix, and an attestation letter usable with clinics.
- Contract: confidentiality, date range, IP addresses it attacks from, a contact person in case of failure, a ban
  on any denial of service, destruction of its copies at the end. Price to compare across 3 quotes.
- Have the contract reviewed by the lawyer. Warn the host if its contract requires it (14.5).

## 2. What we give it

| Item | Content |
|---|---|
| Target | a copy of production at a test address, with its own keys (throwaway `SECRET_KEY`, `ENCRYPTION_KEY`) |
| Accounts | 2 test doctors (to try to read each other's data), with mandatory two-factor authentication (14.3e2) |
| Data | fake patients only (`python -m tools.demo` or accounts created by hand) |
| AI mode | `LLM_BACKEND=stub` (no paid call) unless it wants to test Jarvis: then a key with a limited budget |
| Documentation | `docs/security/data_map_en.md` (data, risks), `docs/CARTE_PROJET.md` (routes), this file |
| Forbidden | denial of service, social engineering on people, access to anything other than the test copy |

## 3. What it should target (our most sensitive points)

1. **Isolation between doctors**: reading / changing another doctor's patient, consultation, file or archive through
   a guessed id (44 routes and 22 Jarvis tools already checked in 14.3d: try to get around them).
2. **Authentication**: password, lockout, two-factor authentication (replay, bypassing 14.3e2), forgotten
   password, tokens (12 h session, revocation).
3. **Jarvis**: prompt injection through a received document or a consultation text to make it
   read or change another record, or leak data.
4. **Files**: upload of booby-trapped PDFs / audio, size, type, path.
5. **Live listening**: forged chunks, fake resume, lock (14.3g), audio from another consultation.
6. **Headers and browser**: CSP, XSS (the front end never uses `innerHTML`), CSRF, token storage, audio kept on
   the computer (encrypted IndexedDB, 14.3b2).
7. **Secrets and backups**: leaks through the logs (14.3f), encryption key, encrypted backup (14.4c).
8. **Infrastructure**: open ports, Redis, PostgreSQL, containers, TLS.

## 4. Before starting (done on the owner's signal)

- Run the free automatic checks (`ruff`, tests, dependency audit): the company will redo even those.
- Freeze a version (commit) to test.

## 5. Afterwards

Each flaw = a failing test, then the fix (usual method); re-test by the company; report + letter
filed next to `docs/security/`; **the first real patient comes in only after this successful re-test and the
lawyer's review (14.5, 14.7)**. Later, if a clinic or a health fund asks for it: ISO 27001 / 27799.
