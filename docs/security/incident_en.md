# Security incident and data leak — procedure (step 14.6)

To keep printed. To be reviewed by the lawyer (✋): the deadlines and recipients below must be confirmed.

## 1. How we notice

MedScribe checks every 15 minutes (`app/alertes.py`) and sends a message to `ALERT_WEBHOOK_URL` (to set up: a
channel the owner reads on his phone):

| Alert | What it means | First reflex |
|---|---|---|
| `acces_massif` | a doctor opened 30 or more different records in 15 min | call the doctor: was it them? if not, close their sessions (change their password) |
| `connexions_echouees` | 20 or more failed logins in 15 min | guessing attack: accounts lock themselves; check that no successful login follows (access log) |
| `journal_altere` | the access log no longer reads back | **severe incident**: someone touched the database; cut access, keep a copy of the database as it is, go to §2 |
| `rafale_courriels` | a doctor's MedScribe mailbox received 100 or more e-mails (kept or refused) in 15 min (16.5g) | flooding: the limits already refuse the excess; find the sender ("Mailbox" screen, log) and have it blocked at the e-mail provider |
| `envois_massifs` | a doctor sent 50 or more e-mails in 15 min (16.5g) | account possibly stolen (spam, leak by e-mail): call the doctor; if it was not them, close their sessions (change their password) |
| `essais_liens` | 15 or more wrong ID numbers in 15 min on links to PDFs, all links together (16.5g) | someone is trying to open documents: each link locks after 5 attempts; look at which links (access log, action `lien_echec`) and warn the doctors concerned |
| `rafale_demandes_rdv` | 30 or more appointment requests in 15 min on a doctor's public page (16.7d) | someone is flooding the page or blocking slots: the limits per phone and per IP address already slow it down; if it lasts, turn the page off or change its link (Settings) and warn the doctor |

Other signs: a doctor says they saw a patient who is not theirs, a stolen computer, a suspicious e-mail, a failure
nobody can explain. When in doubt, treat it as an incident.

## 2. The first 5 hours

1. **Write down the time** and who discovered what (an incident notebook: date, time, facts, who, decisions).
2. **Contain**: change `SECRET_KEY` (closes all sessions), block the account concerned, cut the network access
   of the affected machine. Erase nothing: the logs are needed to understand.
3. **Understand**: `python -m app.audit` (is the log intact?), the doctor's access log (`/api/audit`),
   latest backups (`python -m app.sauvegarde controler FILE`).
4. **Decide whether health data may have been seen, copied or lost.** If so: §3.
5. **Restart** only when the cause is understood and closed; if the encryption key is involved:
   `docs/security/keys_en.md` (rotation).

## 3. Who to warn (to be confirmed by the lawyer)

- **The Privacy Protection Authority** (רשות הגנת הפרטיות): a severe security incident affecting a database
  with a medium or high security level must be reported to it **without delay** (2017 data security
  regulations). Health data is at the "high" level in our data map.
- **The client doctors** (they are the "owners" of their databases, MedScribe acts as their processor, see 14.7):
  at once, with what we know. According to the lawyer, they are the ones who warn the patients and the Ministry of
  Health.
- **The patients**: if the risk to them is real, through the doctor, with the lawyer's advice.
- **The cyber insurance** (✋ to take out): often requires notice within a short delay.
- The police (complaint) if the attack is criminal.

Template message to the doctors (to adapt): *"On [date] at [time] we detected [fact]. Data concerned: [list].
Data not concerned: [list]. What we have done: [measures]. What we recommend to you: [measures]. Direct
contact: [phone]."* Say what we know AND what we do not know; promise nothing we cannot keep.

## 4. Afterwards

Written report (cause, duration, data, measures), fix (a failing test then the fix, as for any flaw),
meeting with the lawyer, update of this page.

## 5. Practise

- Every quarter: `python -m app.alertes exercice` (simulated bulk access, checks that an alert goes out and that the
  alert channel receives it, leaves no trace in the log).
- Every quarter too: restore a backup (`python -m app.sauvegarde controler FILE`) and read this document
  aloud with the people concerned; write down what is missing.
