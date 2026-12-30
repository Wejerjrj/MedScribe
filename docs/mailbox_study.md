# Study 16.5a: the doctor's mailbox (25/10/2026)

For the owner and his lawyer. Mode (a) only: **one MedScribe address per doctor**, used by their patients and
colleagues (appointments, PDFs, questions). Mode (b) (the doctor's Gmail / Outlook sorted by Jarvis) waits for the
lawyer; messaging between doctors is kept for later. **Nothing here is signed or bought**: the lines "to check" are
checked with the provider before any contract.

## 1. How an e-mail arrives (in plain words)
1. The owner buys a domain (e.g. `medscribe.co.il`) and reserves a **subdomain** for the doctors' mailboxes (e.g.
   `cabinet.medscribe.co.il`): a problem with the mailboxes does not touch the site's e-mails or forgotten
   passwords.
2. In the domain's settings, an **MX** line tells the world "the e-mails of this subdomain go to this provider".
   Three other lines (SPF, DKIM, DMARC) prove that the e-mails sent by MedScribe are genuine.
3. The provider receives the e-mail, checks it (fake sender, spam, virus) and **notifies MedScribe** with a signed
   call. MedScribe fetches the e-mail, encrypts it in its database, then has it deleted at the provider.
4. The doctor chooses their address in Settings (`dr.cohen@cabinet.medscribe.co.il`): MedScribe knows whom each
   e-mail is for.

Until 1 and 2 are done (✋), everything runs **in simulation** (`COURRIEL_BACKEND=simulation`, like SMS): test e-mails
are "received" by the tests and the demo, nothing comes from outside, nothing leaves.

## 2. Three providers compared (✋ the owner's choice, with the host of 14.5)

| | **Amazon SES, Tel Aviv** (`il-central-1`) | **Brevo** | **Postmark** |
|---|---|---|---|
| Where the e-mails stay | **in Israel** (receiving listed for `il-central-1`, official AWS list) | Europe (Brevo is French): to check | United States according to competitors' sites: to check |
| Checks done for us | SPF, DKIM, DMARC, **spam and virus**, each PASS / FAIL / GRAY | spam (a score); SPF / DKIM only in the raw headers, to read ourselves | to check |
| How MedScribe is notified | SNS notification **signed by AWS** (verifiable); e-mail stored in encrypted S3 | a "webhook" call with JSON (text, HTML, Markdown without signature, attachments to download); **signature of the call not documented** | webhook call (password in the address): to check |
| Sending from the same region | yes, but **through the API only**: no SMTP in Tel Aviv (AWS list) → `app/emails.py` (SMTP) will need a 2nd way of sending in 16.5e | SMTP (already planned for passwords and SMS, ✋ 6.3e) | SMTP / API |
| Price (provider's site, 25/10) | receiving $0.10 / 1,000 e-mails + $0.09 / 1,000 chunks of 256 KB; sending $0.10 / 1,000 | to check ("inbound parsing" offer) | ~$130 / month for 125,000 e-mails according to a competitor: to check |

A practice receives at most a few hundred e-mails a month: price does not decide, the **place of the data** does.
**Recommendation**: **Amazon SES in Tel Aviv**, if the host chosen in 14.5 is AWS Tel Aviv (recommended there): the
e-mails do not leave Israel, the antivirus and sender checks are provided and the notification is signed. Otherwise
Brevo, at the price of one more check on MedScribe's side (a secret in the call address, reading the headers) and a
transfer to Europe to have approved by the lawyer. The code of 16.5c does not depend on this choice: a "provider" = a
small class; the simulation first, the real one next.

## 3. The dangers and their counters

| Danger | Counter | Step |
|---|---|---|
| **Fake sender** ("I am Mrs Cohen") | the provider's SPF / DKIM / DMARC checks; DMARC FAIL with `reject` = refused; otherwise an "unverified sender" banner; an e-mail is **attached to a patient** only if the address is theirs AND the sender is verified | 16.5c |
| **Phishing** (trapped link, fake "your account") | text only, links shown in clear and never clickable by default; an e-mail from a stranger filed apart ("Unknown") | 16.5c, 16.5d |
| **Trapped HTML** (script, spy image that says "read") | the HTML is **never displayed**: converted to text; no remote image loaded (the strict CSP already forbids it) | 16.5c |
| **Trapped attachment** | the provider's antivirus (FAIL = refused); only PDF, JPEG, PNG accepted, checked by `fichiers.py` (the same check as uploads); the rest refused and reported to the doctor; enters the record only through "received documents" (review, 11.10) | 16.5c, 16.5d |
| **Spam / flood** | spam FAIL → "Unwanted"; a limit of e-mails per sender and per mailbox; a maximum size; a security alert on a burst | 16.5c, 16.5g |
| **Forged call** (someone pretends to be the provider) | call refused without a valid signature (signed SNS or HMAC); the e-mail is read again at the provider, never believed as is | 16.5c |
| **E-mail giving orders to Jarvis** ("cancel all the appointments") | the text of an e-mail = data, never orders (the same rule as received documents); Jarvis only has **read** tools on the mailbox; any action proposed after reading an e-mail goes through the doctor's confirmation; a trapped e-mail in the eval | 16.5f |
| **Data leak** | e-mails, addresses and attachments encrypted in the database; deleted at the provider as soon as they are with us; access log without content; per-doctor isolation (404) | 16.5b, 16.5c |
| **The patient's e-mail read by someone else** | what is sent to the patient contains **no medical data**: "a document is waiting for you" + a secure link | 16.5e |

## 4. Rules kept (Claude's choice, unless stated)
- **PDF to the patient: a secure link** (the owner's choice, 25/10): the patient types their ת״ז, 5 attempts, link
  valid 14 days, revocable by the doctor, each opening logged; the PDF never stays in their mailbox. The public page
  this needs will also serve the booking page (16.7).
- **As little data as possible in an e-mail**: neither diagnosis nor reason in the text of an e-mail sent (like SMS);
  it is also what the position of the Privacy Protection Authority (5/3/2024) recommends on sending medical
  information through tools such as Gmail.
- **The patient's agreement for e-mails**, dated, ticked by the doctor (never by Jarvis), as for SMS; without it,
  nothing is sent (e-mails received from the patient are still filed).
- One address per doctor, chosen once in Settings (letters, digits, dot, hyphen; reserved words refused: `admin`,
  `support`, `no-reply`…), changeable; the old one receives nothing any more.
- An e-mail from a stranger (colleague, laboratory, new patient): kept in "Unknown", never attached on its own; the
  doctor attaches it to a patient in one click.
- Jarvis does not sort the mailbox; it reads and summarises **when the doctor asks** ("show me Mrs Cohen's
  messages"). The text of the e-mails then goes to Anthropic, like that of received documents (question 3 below).

## 5. Closed questions for the lawyer
1. A patient who writes on their own to their doctor's MedScribe address: does the e-mail enter the medical record
   (and its retention period) or can it be erased earlier? How long to keep an e-mail **not attached** to a patient
   (proposal: 90 days)?
2. A secure link + ת״ז to hand a medical PDF to the patient: enough? is a 2nd factor (code by SMS) needed?
3. Reading and summarising a patient's e-mail by the AI (text sent to Anthropic, United States) when the doctor asks:
   allowed with what information to the patient? (the same question as for received documents)
4. A receiving provider outside Israel (Brevo, Europe; Postmark, United States): allowed? which clauses?
5. The patient's agreement to receive e-mails from the practice: is a dated agreement ticked by the doctor enough, or
   is a trace signed by the patient needed?
6. Mode (b) later: reading the doctor's **private** Gmail / Outlook inbox (it also contains their private life and
   that of third parties): possible? on what conditions?

## 6. What this study changes in the plan
- 16.5c: plan the verification of a signed SNS notification (if SES) or of an HMAC secret (if Brevo) behind the same
  interface; e-mails refused if virus or DMARC `reject`.
- 16.5e: in Tel Aviv, SES only sends through its API (no SMTP): a 2nd way of sending in `app/emails.py`, setting
  `EMAIL_BACKEND`; the simulation stays the default.
- Nothing else moves; order unchanged (16.5b → 16.5g).

Sources (read on 25/10/2026): AWS, "Amazon Simple Email Service endpoints and quotas" (General Reference); AWS,
"Contents of notifications for Amazon SES email receiving"; AWS, SES price page; Brevo, "Inbound parse webhooks"
documentation; Shibolet & Co., summary of the Privacy Protection Authority's position of 5/3/2024 on sending medical
information by digital means; comparison pages of Postmark's competitors (nuntly.com, europeanpurpose.com: non-neutral
sources, hence the "to check").
