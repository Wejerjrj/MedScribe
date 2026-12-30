# The day you launch sales: everything in one place (step 18.1, 27/10/2026)

> Written when MedScribe was meant to be sold. Since 29/12/2026 it is a portfolio project and nothing here is planned;
> the document stays as the record of what a real launch would take.

*For you alone, the day you decide to sell MedScribe. In order: the decisions to make, whom to consult and what to ask
them, what to buy (with my advice and the price), what I do next, and the total budget. Nothing is bought today:
everything runs in simulation. Prices were read on 27/10/2026 (sources in `docs/costs.md`): **on launch day I read
them again before you pay for anything** (a free research step). Rate: $1 ≈ ₪3.7.*

This document is the entry point; the detail is in:
`docs/costs.md` (every price) · `docs/security/hosting_en.md` (host, Anthropic) · `docs/mailbox_study.md`
(e-mail) · `docs/security/penetration_test_en.md` (penetration test) · `docs/security/data_map_en.md` (data,
risks, 12 questions for the lawyer) · `docs/clients/` (legal texts to have reviewed) · ROADMAP, phase 15 (GPU).

---

## 0. The path on one page

| When | What | Cost |
|---|---|---|
| **Week 1** | The 4 decisions of section 1; ask for **free quotes**: accountant, lawyer, 3 penetration-testing firms, broker, SMS operator | 0 |
| **Week 1** | Write to **Anthropic** (data processing agreement, zero retention); talk to **2 or 3 pilot doctors** | 0 |
| **Weeks 2 to 4** | Create the **company** (accountant); **lawyer**: reviews our documents and answers the questions of section 2 | accountant + lawyer (quotes) |
| **Week 2** | Buy the **domain** and open the **AWS account** in Tel Aviv ($200 free credit) → I connect real e-mail | ≈ $40/year + a few cents |
| **Weeks 3 to 5** | **GPU**: a one-day trial ($8 to $18), then I redo all of phase 15; I put MedScribe on the Tel Aviv servers | see section 4 |
| **Weeks 5 to 8** | **Penetration test** (14.8) on the online copy, I fix, re-test | $5,000 to $35,000 |
| **Before the 1st patient** | Insurance signed, legal texts approved by the lawyer, contract with the doctors, subscription billing ready | quotes |
| **Then** | Pilot doctors (1 to 3) on real patients, real measurements, price adjusted | see section 5 |

**Golden rule**: no one-year commitment before measuring; everything rented by the hour stops whenever we want.

---

## 1. The 4 decisions to make first (you)

1. **The selling price and the AI model** (step 17.1b, postponed). The key number: with Opus 5.5, the AI alone costs
   **≈ $62 to $121 per active doctor per month** (₪230 to ₪450); **at ₪349 we lose money** (detail: `costs.md` §6).
   The levers: a higher price (**≈ ₪500 to ₪900** to cover Opus), Sonnet 5.5 for the live notes (half the price,
   quality to measure again), a bundle of consultations, SMS as a paid option. **My advice**: a high pilot price for 2
   or 3 trusted doctors, measure the real cost for a month, then set the public price.
2. **The form of the company** (with the accountant): one is needed for the `.co.il` domain (legal entity), the
   contracts (host, Anthropic, doctors), insurance and invoices.
3. **Whom you target first**: private practices (the simplest) or clinics / health funds (קופות חולים): they will
   often require a specific host, a certification (ISO 27001) and a recent penetration test.
4. **How doctors pay**: **nothing exists yet in MedScribe to collect subscriptions** (card payment, Israeli invoices,
   reminders, suspending an unpaid account). To decide with the accountant: an Israeli or international payment
   provider that accepts an Israeli company (to check on launch day), then I integrate it (a new step, ≈ a few days).

---

## 2. Whom to consult, and what to ask them (in this order)

To avoid paying for nothing: **send the documents first, with closed questions, and ask for a fixed price**.

### 2.1 Accountant / tax adviser (first)
- Form of the company (חברה בע״מ or self-employed עוסק) to sell software by subscription; capital; business bank
  account.
- VAT on a subscription sold to doctors (are they exempt themselves?); electronic invoices; the "authorised invoice"
  obligation (חשבונית ישראל) above an amount.
- Costs paid abroad (AWS, Anthropic, in dollars): VAT, deduction, exchange rate.
- The simplest payment provider for a monthly subscription in shekels.
- His price (monthly bookkeeping, creating the company).

### 2.2 An Israeli lawyer in privacy and digital health (not a generalist)
**Send him**: `docs/security/` (data map, regulatory documents, hosting, keys, incident), `docs/clients/` (texts for
doctors and patients, in draft), `docs/mailbox_study.md`, the consent text (in the application).
**Ask for a fixed quote** to: review these documents, answer the questions below, write the doctor ↔ MedScribe
contract and the privacy policy. The questions (closed, grouped):

*Roles and obligations*
1. Is MedScribe the "owner" (בעל מאגר) or the "holder" (מחזיק) of each doctor's database? One database per doctor or
   one in all? Must it be registered with the Privacy Protection Authority?
2. Which level of the 2017 data security regulations applies (medium or high), with hosting shared by all practices?
   (we aim for "high")
3. Is a data security officer needed at MedScribe, at each doctor, or both?
4. Do the Ministry of Health circulars (cloud 2/2021, cybersecurity 2022) apply to a private practice and to its
   software supplier?

*The AI in the United States (Anthropic)*
5. Is sending the text of consultations to Anthropic (United States) allowed (2001 regulations on transfer outside
   Israel)? With what consent from the patient and what information from the doctor?
6. Is 30-day retention at Anthropic acceptable if zero retention is refused? (the Fable 5.1 model requires it)
7. Which clauses must the contracts with the host and with Anthropic contain (amendment 13, in force since August
   2025)?

*The patient*
8. Is the consent the patient gives by typing their name (Hebrew text provided) enough for recording, transcription
   and reading by an AI? What must be added?
9. Handing over a medical PDF through a secure link + ת״ז (14 days, 5 attempts): enough, or is a second factor (code
   by SMS) needed?
10. The patient's agreement to receive SMS and e-mail: is a dated agreement ticked by the doctor enough?
11. **The patient space** (step 17.9, written and tested, **switched off** until you have the answer: setting
    `ESPACE_PATIENT`): the patient reads online what the doctor validated, writes to the doctor and asks an AI assistant
    that explains their record without ever giving medical advice (rules: `app/llm/jarvis_patient.py`). Closed
    questions:
    a. Can the report, the presumed diagnosis and the prescription appear for the patient as soon as they are
       validated, without the doctor having told them? If not: a delay, or a "do not show to the patient" button (to
       code if so).
    b. Sign-in with ת״ז + a code received by SMS or e-mail at the contact details of the record (5 attempts, locked
       after 15 failures, 30-minute session, 8 hours at most): a sufficient level of identification for health data?
    c. Minors and people under guardianship: the invitation goes to the phone of the record (often a parent's). From
       what age does the child get their own access? Who can open a child's?
    d. The AI assistant facing the patient: allowed? Mandatory notices ("does not replace your doctor", 101 in an
       emergency: already shown)? Who is responsible for a wrong explanation? The exchanges (kept encrypted, readable
       by the doctor): how long to keep them?
    e. Their questions go to Anthropic (United States): what information or agreement of the patient should be added?
    f. Do the patient's messages to the practice enter the medical record (so kept like it)? Must the log of what the
       patient opened (kept 7 years, without content) be shown to them?
    g. Right of correction: is the "request a change" button (the doctor reads, then corrects) enough? Response time?

*Retention and incidents*
12. Mandatory retention periods (the doctor can now **close their account**: access cut, nothing erased for 30 days;
    then?): medical record, consents, access log (7 years planned), SMS, e-mail (an unattached e-mail: 90 days
    proposed), closed doctor accounts; what to do with the records of a doctor who leaves MedScribe?
13. Can last names, first names and dates of birth stay in clear text (for search) if everything else is encrypted?
14. In case of a leak: deadlines and recipients of the notification (Authority, patients, Ministry of Health)?
15. Mandatory two-factor authentication and the procedure to unlock a doctor who lost their phone and codes: in line
    with the rules?
16. Is cyber insurance required or only recommended?

*Later*
17. Jarvis reading the doctor's private Gmail / Outlook inbox (mode b): possible? on what conditions?
18. Review the contract of the penetration-testing firm.

### 2.3 Medical device regulation adviser (Ministry of Health, אמ״ר): **before selling**
- MedScribe writes drafts that the doctor validates, and **flags** allergies, interactions and duplicate molecules:
  is it **software as a medical device** (SaMD) in Israel? Which class?
- Is registration mandatory before selling? Time and cost?
- If so: which functions would have to be removed or presented differently so that it is not a medical device (e.g.
  alerts presented as a "reminder" rather than "decision support")? *I do not decide: to have confirmed in writing.*

### 2.4 Ministry of Health and Privacy Protection Authority (in writing, often free)
- The lawyer of 2.2 knows the way in; ask questions 2, 4 and 5 in writing to get an official answer.

### 2.5 Anthropic (by e-mail, free): **the most important point**
- The signed data processing agreement (DPA); **zero data retention** (ZDR) for our account; the default retention
  period (contradictory sources: 7 or 30 days); the list of their sub-processors; the place of processing.
- The selling model depends on it: Opus 5.5 (measured everywhere; no known retention requirement, to confirm with
  them) or Fable 5.1 (30 days of retention required).

### 2.6 Penetration-testing firms (3 quotes)
- Send them the scope: `docs/security/penetration_test_en.md`.
- Ask for: experience in health or finance (2 references), a **fixed** price with **re-test included**, dates, an
  attestation letter usable with clinics, a report with severity (CVSS) and fixes, denial of service forbidden.

### 2.7 Insurance broker
- **Cyber** insurance (data leak, ransomware, patient notification costs, legal costs) and **professional liability**
  (an error of medical software).
- Ask for: limits, deductibles, exclusions, what they require (we have: mandatory 2FA, encryption, encrypted backups
  read back every night, sealed log, incident procedure, penetration test to come).

### 2.8 Pilot doctors (2 or 3, trusted: 1 GP + 1 specialist)
- "Would you use it every day? What is missing? How much would you pay per month?"
- Their equipment (PC, Mac, iPad, microphone), their current software (for the import), their consultation languages.
- Would they agree to be pilots for 1 month (real patients, after the end of phase 14 and the lawyer's advice)?

### 2.9 Israel Medical Association (Histadrut harefuah / IMA)
- Their view on recording consultations and on the patient's consent (text provided).

### 2.10 Israeli SMS operators (quotes)
- Price per SMS to Israeli mobiles (Hebrew = 70 characters per SMS), sender name "MedScribe", API, contract, where the
  messages are stored. Compare with Twilio ($0.2575/SMS + $15/month).

---

## 3. The purchases, in order, with my advice

| No. | What | My advice | Price (27/10/2026) | Commitment |
|---|---|---|---|---|
| 1 | Company + business bank account | per the accountant (2.1) | accountant's quote | — |
| 2 | **Domain name** `.co.il` | in the company's name; one domain, the doctors on a subdomain (`practice.your-domain.co.il`) | **≈ $30 to $60/year** | 1 year |
| 3 | **AWS account, Tel Aviv region** | one provider for everything: e-mail (SES), servers, PostgreSQL database, backups, GPU, all in Israel. Alternative: Google Cloud Tel Aviv | **$200 free credit** (new account, 6 months) | none (hourly) |
| 4 | **E-mail: Amazon SES** (in that account) | receiving + sending, signed and verified (already coded, 16.5e) | **< $1 per doctor per month** | none |
| 5 | **Anthropic, organisation API account** | Opus 5.5 for sale; DPA + zero retention requested (2.5); a monthly spending limit set in their console | **≈ $62 to $121 per active doctor / month** | none |
| 6 | **SMS** | e-mail first (already the rule: SMS only if the patient has no e-mail); an Israeli operator if its quote is better, otherwise Twilio | **≈ ₪0.7 to ₪1 per SMS**; ≈ $0 to $28/doctor/month | none / packs |
| 7 | **Application server** (pilot, 1 to 3 doctors) | AWS Tel Aviv, 4 cores (`c6i.xlarge`): transcription runs on the CPU at first | **≈ $140/month** | none |
| 8 | **Managed PostgreSQL** (RDS) | with automatic backup; + our encrypted backups (14.4c) in another storage | **≈ $50 to $100/month** (×2 with a standby database) | none |
| 9 | **GPU** | first **a one-day trial** (15.2); then `g5.xlarge` (A10G card) **in Tel Aviv**, as soon as several doctors work at the same time. **Tip**: switch it on only during opening hours (≈ 12 h × 22 days ≈ $310/month instead of $860). Never outside Israel for patients' audio without the lawyer's advice | trial **$8 to $18**; **$1.18/h** (≈ $310 to $860/month) | none (hourly); a one-year commitment only after measuring (15.9) |
| 10 | **Penetration test** | an Israeli firm with references in health (2.6) | **$5,000 to $35,000** (≈ ₪18,000 to ₪130,000) | a contract |
| 11 | **Lawyer** | fixed price (2.2), written cap on hours | quote | — |
| 12 | **Insurance** cyber + professional liability | through a broker (2.7) | quote | 1 year |
| 13 | **Subscription billing** | provider chosen with the accountant (section 1, no. 4) | quote (fee per payment) | — |
| 14 | *Later*: **Apple developer** account (iOS app, 18.7) | only once the iOS app exists | $99/year | 1 year |

**Why AWS Tel Aviv**: health data stays in Israel (circular 2/2021, to confirm with the lawyer); SES, servers, managed
PostgreSQL and GPUs are in the **same region** (one contract, one data processing agreement, one invoice); the $200
credit covers the trials. Google Cloud Tel Aviv is a good alternative if the lawyer or a clinic prefers it.

**Why no GPU right away**: for 1 to 3 doctors, transcription on the CPU roughly keeps up with real time (measured:
0.87 on the laptop); the card becomes useful when several consultations happen at the same time, and for the best
quality (larger models, phase 15). We rent it for a day first to measure the real gain.

---

## 4. What I do next, technically (as you buy)

| After… | I do | Step |
|---|---|---|
| the domain + AWS | connect real e-mail: MX, SPF, DKIM, DMARC, SES receiving → S3, SNS signature verified; real trial | 16.5h |
| the SMS operator | connect real sending (simulated today), trial with your phone | phase 11 |
| the servers | put MedScribe online: containers (API, worker, Redis), managed PostgreSQL, HTTPS certificate, encrypted backups to another storage, alerts (`ALERT_WEBHOOK_URL`), production settings; a backup restore trial | 2.3, 5.4, 14.4c |
| the GPU | all of phase 15: one-day trial, Whisper on the card, better models, every laptop setting measured again, final evals on the selling model, load (how many doctors per server) | 15.1 to 15.10 |
| the penetration-testing firm | a production copy for them, test accounts, then fixing each flaw and re-testing | 14.8 |
| the lawyer's advice | update the legal texts, the consent, the retention periods, the patient space | 14.7, 17.9 |
| the payment provider | subscriptions, invoices, reminders, account suspended if unpaid | new step |
| the selling price | sales PDF in Hebrew and English with the real measured speeds | 17.1b, 12.15e |

---

## 5. The budget

### Once (before the first patient)
| Item | Amount |
|---|---|
| Domain | ≈ $40 |
| GPU trial (1 day) | $8 to $18 |
| Penetration test | **$5,000 to $35,000** (the biggest item) |
| Lawyer, accountant (creating the company), insurance (1st year) | quotes (no reliable public price found) |
| **Known total** | **≈ $5,050 to $35,060** + quotes |

### Every month (estimate, assumptions in `costs.md` §4 and §6)
| | 1 doctor (pilot) | 10 doctors | 50 doctors |
|---|---|---|---|
| AI (Opus 5.5) | $62 to $121 | $620 to $1,210 | $3,100 to $6,050 |
| Servers + database (+ GPU from 10 doctors) | $150 to $250 | ≈ $1,050 (≈ $500 if the card is off at night) | ≈ $2,000 to $2,500 |
| E-mail / SMS | $1 to $29 | $10 to $290 | $50 to $1,450 |
| **Total** | **≈ $215 to $400** | **≈ $1,700 to $2,550** | **≈ $5,150 to $10,000** |
| **Per doctor** | ≈ ₪800 to ₪1,500 | ≈ ₪630 to ₪940 | ≈ ₪380 to ₪740 |

+ accountant, insurance, billing (quotes). **Honest reading**: the selling price must above all cover the AI; that is
decision no. 1.

---

## 6. Already ready, without paying anything
- The whole product runs in **simulation** (e-mail, SMS, no payment): everything can be shown to the pilots and the
  lawyer.
- Written files: security (`docs/security/`, in English and Hebrew), legal texts in draft (`docs/clients/`),
  penetration test scope, mailbox study, costs.
- Code ready for production: SES signed by hand (no AWS library), encrypted backups, sealed log, alerts, mandatory
  2FA, key rotation. **Your encryption key** (`ENCRYPTION_KEY`): make its backup copy (ROADMAP, ✋ list).

## 7. What I could not put a price on (so not invented)
Lawyer, insurance, accountant, penetration test by an Israeli firm, Israeli SMS operators, payment provider, managed
PostgreSQL in Tel Aviv, real cost of the report on Opus (estimated ≈ $0.10 to $0.25). All replaced by real numbers as
soon as the quotes arrive or the measurements are made (15.8, 15.9).
