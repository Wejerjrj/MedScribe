# Connecting real e-mail: Amazon SES in Tel Aviv (step 16.5h)

For the owner. **The code is ready and tested** (`app/ses_reception.py`, 58 tests with a fake AWS and a real RSA; the
S3 signature is checked against AWS's official example). What remains is ✋: buying, clicking at AWS, trying with a
real e-mail. Until it is done, `COURRIEL_BACKEND=simulation` and nothing arrives from outside.
Study of the choices and dangers: `mailbox_study.md`. Expected cost: **less than $1 per doctor per month**.

**To check when clicking**: the exact names of AWS's screens change, and e-mail receiving in Tel Aviv must still be
in the official list of regions (it was on 25/10, `mailbox_study.md`). Follow AWS's documentation "Receiving email
with Amazon SES"; what matters for MedScribe are the 8 lines of the `.env` (step 10) and the principle below.

## What happens, in one sentence
A patient writes to `dr.cohen@cabinet.your-domain.co.il` → SES checks (sender, spam, virus) and stores the e-mail in
an S3 bucket → AWS notifies MedScribe with a **signed** notification → MedScribe checks the signature, reads the
e-mail again in S3, encrypts it in its database, then **deletes** it from S3. A MedScribe e-mail never leaves Tel
Aviv.

## The steps (in order, everything in the **il-central-1** region)
1. **Domain**: buy a domain (e.g. `medscribe.co.il`); reserve a subdomain for the doctors
   (`cabinet.medscribe.co.il`): if the mailboxes have a problem, the site's e-mails are not touched.
2. **AWS account** (Tel Aviv). Enable the *Israel (Tel Aviv)* region in "Account → AWS Regions".
3. **SES → Verified identities**: add the subdomain, copy the 3 **DKIM** lines at the domain's provider, add an
   **SPF** line (`v=spf1 include:amazonses.com ~all`) and a **DMARC** line
   (`_dmarc`: `v=DMARC1; p=quarantine; rua=mailto:security@your-domain.co.il`).
4. **MX line** of the subdomain: `10 inbound-smtp.il-central-1.amazonaws.com`.
5. **S3 bucket** `medscribe-courriels-recus` (name **without a dot**): encryption enabled, public access fully
   blocked, **an expiry rule at 1 day** (a safety net: MedScribe already deletes each e-mail as soon as it has it).
   Bucket policy: allow the `ses.amazonaws.com` service to write (`s3:PutObject`) only for **your** account
   (condition `aws:SourceAccount`).
6. **SNS topic** `medscribe-courriels` (type *Standard*). Note its ARN
   (`arn:aws:sns:il-central-1:<account>:medscribe-courriels`). Advised option: *Signature version 2* (SHA-256);
   MedScribe also accepts version 1.
7. **SES → Email receiving → Rule set**: one rule for the subdomain with **a single action, *S3***: the bucket above,
   and in the "SNS topic" field **of that same action** the `medscribe-courriels` topic (MedScribe then reads the
   e-mail in S3; the "SNS" action alone is refused by the code: it is capped at 150 KB and carries the e-mail in the
   notification). Enable *Scan* (spam and virus). Activate the rule set.
8. **IAM user** `medscribe-courriels` with a single policy: `ses:SendEmail` (sending), `s3:GetObject` and
   `s3:DeleteObject` on `medscribe-courriels-recus/*` **only**. Create its access key. Never an "administrator" key.
9. **Subscribe MedScribe to the topic**: SNS → Subscriptions → **HTTPS** protocol, address
   `https://<your site>/api/courriels/entrant`. MedScribe confirms on its own (it checks that the request really comes
   from your topic). So the site must be online over HTTPS (host, phase 14).
10. **Production `.env`**:
    ```
    COURRIEL_BACKEND=ses
    MESSAGERIE_DOMAINE=cabinet.medscribe.co.il
    SES_REGION=il-central-1
    SES_ACCESS_KEY_ID=...
    SES_SECRET_ACCESS_KEY=...
    SES_SNS_RUBRIQUE=arn:aws:sns:il-central-1:<account>:medscribe-courriels
    SES_SEAU=medscribe-courriels-recus
    COURRIEL_ENVOI=ses
    ```
    MedScribe refuses to start if one of these lines is missing.
11. **Leave the "sandbox"**: SES first sends only to verified addresses; request production access (AWS form,
    describe: e-mails from a medical practice to its patients, with no medical data in the text).

## Checking that it works (real trial)
1. In Settings → Mailbox, choose an address (`dr.test`).
2. From your Gmail, write to `dr.test@cabinet.medscribe.co.il`: the e-mail appears in the **Mailbox** screen in less
   than a minute; the sender is "verified" (Gmail signs its e-mails).
3. In the S3 console, the bucket is **empty** (MedScribe deleted the e-mail).
4. Reply from MedScribe: the e-mail arrives in Gmail, "signed-by" = your domain (SPF, DKIM, DMARC correct).
5. Write from an address that is in no patient record: the e-mail goes to **Unknown**.
6. If nothing arrives: SNS → Subscriptions must show *Confirmed*; SES → *Email receiving* must show the rule active;
   MedScribe's logs say "SNS notification refused (signature / topic / ...)" with the reason (never the content).

## What MedScribe checks on its own (and why)
| Danger | The code's answer |
|---|---|
| Someone forges a notification | RSA signature checked with AWS's certificate, downloaded **only** from `sns.il-central-1.amazonaws.com` over HTTPS |
| A topic of another AWS customer (also signed by AWS) | the notification must come from **our** topic (`SES_SNS_RUBRIQUE`) |
| A replayed notification | refused beyond 2 days; a message already kept is a duplicate; the e-mail is deleted from S3 |
| A notification naming another bucket or a trapped path (`..`) | refused before any read |
| A huge e-mail | reading cut at `COURRIEL_MAX_MB` (25 MB), refused and deleted |
| S3 down | answer 502: AWS retries, the e-mail stays in the bucket |
| Failed deletion | noted; the next notification of the same e-mail is a duplicate and then deletes; otherwise the expiry rule (1 day) |
| Fake sender, virus, spam, HTML, attachments | `courriels.recevoir` (identical for every provider) |

## If we change provider
Write a small class that fills `CourrielEntrant` (like `ses_reception.courriel_depuis_mime`) and checks its
provider's signature; `courriels.recevoir` and everything else do not change (`webhook` mode: an HMAC secret).
