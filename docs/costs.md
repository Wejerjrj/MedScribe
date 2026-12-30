# MedScribe: what it costs (step 17.1, 27/10/2026)

> Written when MedScribe was meant to be sold. Since 29/12/2026 it is a portfolio project; the numbers stay as the
> record of what running it for real would cost.

*For the owner, before any commitment. Nothing here is a quote: these are public prices read that day (sources at the
bottom), measurements made on MedScribe, and **estimates** whose assumptions are written down. Rate used: **$1 ≈ ₪3.7**
(the ₪349 selling price ≈ $94). What I could NOT find is said clearly (section 9): I do not invent it.*

## 1. On one page

| Item | Price | Commitment? |
|---|---|---|
| Domain name `.co.il` | ~**$30 to $60 a year** (depending on the seller) | 1 year, cancellable |
| Receiving + sending e-mail (Amazon SES) | **less than $1 per doctor per month** | none (pay as you go) |
| SMS to Israel | **$0.18 to $0.26 per SMS** (≈ ₪0.7 to ₪1) | none (packs or usage) |
| Application server in Israel (AWS Tel Aviv) | **~$35 to $140 a month** | none (hourly), cheaper with a one-year commitment |
| PostgreSQL database in Israel | **~$50 a month and up** (not verified, see 9) | none |
| GPU in Israel (AWS Tel Aviv, `g5.xlarge`) | **$1.18 an hour ≈ $860 a month** if always on | none |
| The AI (Claude Opus 5.5) | **~$60 to $120 per doctor per month** (estimate, section 4) | none (pay as you go) |
| Penetration test | **$5,000 to $35,000** once (+ re-test) | a contract, once |
| Privacy + health lawyer, cyber insurance | **no public price found: quotes needed** | — |

**What to remember (important)**: the AI at the Opus 5.5 level you chose for sale costs on its own **about as much as
the ₪349 (≈ $94) price per doctor**. With the server and the GPU, **at ₪349 we lose money** on an active doctor
(section 6). Nothing is lost: it is a decision to make with the numbers in front of you, before selling.

## 2. A domain
- `.co.il`: the ISOC-IL registry publishes no price in shekels that can be found; sellers show it at **€31.56**
  (anycast), **€46.95** (DonDominio), **$49 to $50** (Instra) and **$59.49** (another seller) a year, **renewal at the
  same price**.
- A rule to know: the holder of a `.co.il` must be a **legal entity** (company) or a person with a full name; ISOC
  checks at random and **deletes the domain** if there is no answer within 21 days.
- For the doctors' addresses I recommend a **subdomain** (e.g. `practice.your-domain.co.il`): one domain to pay for.

## 3. E-mail and SMS
### E-mail (receiving + sending)
- **Amazon SES (recommended, Tel Aviv)**, official prices: sending **$0.10 per 1,000 e-mails**; receiving **$0.10 per
  1,000** + **$0.09 per 1,000 "chunks" of 256 KB**; attachments sent $0.12 per GB. **New since 21/07/2026**: a new
  account starts on the "Essentials" plan at **$0.16 per 1,000** with no subscription (the Pro $105/month and
  Enterprise $500/month plans are of no use to us). **Free credit**: up to **$200** for a new AWS account (6 months).
  A practice: a few hundred e-mails a month → **a few cents**.
- **Brevo**: free plan (**300 e-mails a day**, with the Brevo logo); paid from about **$9 a month** (5,000 e-mails).
  Prices vary between sources (€7 to $9): to check when buying.
### SMS to Israel (the hidden item)
- **Twilio** (official price): **$0.2575 per SMS** (≈ ₪0.95), per 160-character part (70 in Hebrew!); a sending
  number: **$15 a month** (the name "MedScribe" as sender is free).
- **SMSBox** (French seller, 0% VAT outside France): **€0.249 to €0.175** per SMS depending on the pack (100 to
  30,000), credit valid 12 months, no subscription.
- **Brevo SMS**: separate credits; the price for Israel is not public (it needs the country selector on their
  purchase page).
- **Israeli operators** (Inforu, SMS4Free, Vonage Israel…): I found **no public price**; they are probably cheaper
  (they are local) → **ask for a quote** before choosing.
- **Order of magnitude**: 5 reminders a day × 22 days = 110 SMS/month ≈ **$20 to $28 per doctor per month** at the
  prices above. Hence my rule (already done in 16.5e2): **reminder by e-mail when the patient agrees, SMS only
  otherwise**.

## 4. The AI (Anthropic): the biggest item
Official prices per million tokens: **Opus 5.5: $4 input / $20 output**; Sonnet 5.5: $2 / $10; Haiku 5.5: $0.10 /
$0.50 (half these prices with batch processing).
**Measurements made on MedScribe** (Opus 5.5, synthetic scenarios): live notes **$0.40 per hour** of consultation
(short scenarios) to **$0.88 per hour** (a full hour in Hebrew); one Jarvis message: **$0.04** (prompt cache
included).
**Estimate** (not measured on this point): drafting the report ≈ **$0.10 to $0.25** per consultation.

Assumptions for 1 active doctor: **10 consultations a day × 22 days = 220 a month**, **15 minutes** on average, **20
messages to Jarvis a day**.

| | Live notes | Report | Jarvis | **Total / month** |
|---|---|---|---|---|
| Opus 5.5 (current choice) | $22 to $48 | $22 to $55 | $18 | **≈ $62 to $121** (≈ ₪230 to ₪450) |
| Sonnet 5.5 (half price) | $11 to $24 | $11 to $28 | $9 | ≈ $31 to $61 (≈ ₪115 to ₪225) |
| Haiku 5.5 | a few $ | a few $ | ~$2 | < $10, but **lower measured quality** (defects found in 13.1f2 / 13.1f3) |

A busier doctor (20 consultations a day) **doubles** these numbers. They will be measured again in 15.8 on realistic
consultations.

## 5. Hosting in Israel (law: Ministry of Health circular 2/2021, the lawyer's advice)
**AWS Tel Aviv (`il-central-1`)**, hourly prices (third-party sources, to confirm in the AWS calculator):
- `t3.medium` (2 cores, 4 GB) **$0.0479/h ≈ $35/month**; `m6i.large` (2 cores, 8 GB) **$0.1124/h ≈ $82/month**;
  `c6i.xlarge` (4 cores) **$0.1915/h ≈ $140/month**.
- **GPUs available in Tel Aviv**: the `g5` family (A10G card) from **$1.18/h** (`g5.xlarge`, ≈ **$860/month** always
  on) to $19/h; a single `p4de` model at $35.6/h.
- Managed PostgreSQL (RDS): **price for Tel Aviv not found**; the same `db.t4g.medium` model is **$0.065/h ≈
  $47/month** in another region (region not stated) → count **$50 to $100/month** with storage, and double for an
  automatic standby database.
- Azure Israel Central exists (not priced here: the price pages do not give the region).
- **Outside Israel (to compare, not for patients' audio without the lawyer's advice)**: RTX 4090 **$0.34/h** (RunPod,
  community) to **$0.74/h**; L4 **$0.44 to $0.49/h**; A100 ~$2/h (Lambda) → $250 to $540/month for a card on all day.
- **One-day trial (step 15.2)**: $8 to $18 for a 4090 or an L4 rented for 24 h (it touches no patient data: synthetic
  voices).

## 6. The cost of a doctor, month by month (estimate)
Assumptions: those of section 4; application server + database ≈ $150 to $250/month for 1 to 3 doctors (Whisper on
the CPU); **from 10 doctors, a shared `g5.xlarge` GPU** ($860/month; the number of simultaneous consultations per card
will be measured in 15.9); e-mail ≈ $1; SMS: $0 (e-mail) to $28.

| | 1 doctor (pilot) | 10 doctors | 50 doctors |
|---|---|---|---|
| AI (Opus, $62 to $121 each) | $62 to $121 | $620 to $1,210 | $3,100 to $6,050 |
| Servers + database + GPU | $150 to $250 | ~$1,050 | ~$2,000 to $2,500 |
| E-mail / SMS | $1 to $29 | $10 to $290 | $50 to $1,450 |
| **Total per month** | **≈ $215 to $400** | **≈ $1,700 to $2,550** | **≈ $5,150 to $10,000** |
| **Per doctor** | **≈ ₪800 to ₪1,500** | **≈ ₪630 to ₪940** | **≈ ₪380 to ₪740** |
| Revenue at ₪349 per doctor | ₪349 | ₪3,490 | ₪17,450 |

**Honest reading**: at the current price of ₪349, **each doctor costs more than they bring in**, even at 50 doctors
(unless they are not very active). Three levers (I do not choose for you): (a) **raise the price** (your decision of
18/10: "the best model whatever the cost, he will raise the price"; it would take about **₪500 to ₪900**); (b)
**Sonnet 5.5** for the live notes (half the price, quality to measure again); (c) a **bundle** (number of
consultations per month) and **SMS as a paid option**. I can price each lever with you.

## 7. Once
- **Penetration test (14.8)**: public prices of foreign firms: from **$4,800 to $5,000** (a small application, one
  type of account), **$5,000 to $15,000** (a simple product), **$15,000 to $35,000** (SaaS with several types of
  accounts and an API, which is MedScribe); the **re-test** after fixes is often billed separately. That is **≈
  ₪18,000 to ₪130,000**. **Prices of Israeli firms: none public found** → ask for 3 quotes with a written scope (my
  file `docs/security/penetration_test_en.md` is the basis).
- **Israeli lawyer (privacy + health)**: **no public rate found** (only an indication from 2009 for large firms, of no
  value today). To limit the expense: ask for a **fixed quote** for precise work (review my documents in
  `docs/security/` and `docs/clients/` and answer my closed questions), rather than an hourly rate with no cap (the
  cap on hours is negotiated in writing).
- **Cyber insurance + professional liability**: **no public price found**; a broker is needed. The only information:
  cyber premiums rose 28% in one quarter for companies (old source, Bizportal).

## 8. How not to commit too fast
1. **Nothing is required to keep developing**: everything runs in simulation, without a paid account.
2. The **first useful purchase** (and the least risky): an **AWS** account ($200 free credit, e-mail ≈ free) to try
   real e-mail; the domain (≈ $40/year) is only needed to receive real e-mail.
3. **No one-year commitment** before measuring (15.2 and 15.9): hourly, we stop whenever we want.
4. **Free quotes** to ask for: lawyer (fixed price), 2 or 3 penetration-testing firms, 1 insurance broker, 1 Israeli
   SMS operator.
5. The **order of cost**: first decide the selling price and the AI model (section 6), only then the big purchases.

## 9. What I did not find (so did not invent)
Price of an Israeli privacy lawyer; price of cyber insurance in Israel; price of a penetration test by an Israeli
firm; prices of Israeli SMS operators; official price of `.co.il` in shekels; price of managed PostgreSQL in Tel Aviv;
price of Brevo SMS for Israel; the real cost of a consultation's report on Opus (estimated, not measured). All will be
replaced by real numbers once you have the quotes or I have measured (15.8 and 15.9).

## Sources (read on 27/10/2026)
Amazon SES: https://aws.amazon.com/ses/pricing/ · Twilio Israel: https://www.twilio.com/en-us/sms/pricing/il · SMSBox
Israel: https://www.smsbox.net/en/pricing-sending-sms-il · Brevo (third-party guides):
https://ecommerce-platforms.com/email-marketing-services-reviews/sendinblue-pricing · Anthropic:
https://claude.com/pricing · AWS Tel Aviv (third party): https://aws-pricing.com/il-central-1.html · GPU 2026:
https://www.hostinger.com/tutorials/?p=158956 · `.co.il`: https://anycast.io/domains/co.il,
https://dondominio.com/en/products/domains/il, https://instra.com/en/domain-names/israel/domain-transfer/co-il,
https://www.safenames.net/domain-names/domain-name-regulations/IL · Penetration test:
https://getautonoma.com/blog/penetration-testing-cost,
https://www.blazeinfosec.com/post/how-much-does-penetration-testing-cost/, https://www.synack.com/?p=27316 · Circular
2/2021: https://gkh-law.com/israeli-healthcare-legal-update-february-2021-2 · Insurance:
https://www.bizportal.co.il/globalmarkets/news/article/809029 · MedScribe measurements: the full work-plan notes, `git show 2143cf6:ROADMAP_archive.md` (13.1f3,
the Opus eval step of 20/10) and `evals/jarvis_results.json` (26/10).
