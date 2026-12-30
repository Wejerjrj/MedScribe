# MedScribe on the App Store: what is ready in advance (step 18.7f, prepared on the night of 28–29/10/2026)

For the owner and for the lawyer. **Nothing is sent to Apple**: the iPhone app itself (18.7d) needs an Apple account
as an organisation and a Mac (18.7c ✋). Here: everything that can be written in advance, so as not to lose time on
the day. The texts (Hebrew and English above all) are to be **reviewed by native speakers**; the "privacy" part is to
be **approved by the lawyer** (no compliance is claimed).

## 1. A point to settle BEFORE sending the app (found while preparing this sheet)
**Apple's rule 5.1.1(v)**: an app that lets you create an account must let you **request the deletion of the account
from the app**. MedScribe did not have this function yet (the doctor could only edit their profile or sign out). It
is also a personal right. **New step proposed: 18.7h "Closing the account"** (🤖 Opus, to decide with the lawyer;
since done in `app/fermeture.py`, with nothing erased until the lawyer answers):
- Settings → "My account" → "Close my account": password + 2FA code; **practice export offered first** (already
  coded, 19.7);
- immediate effect: no more sign-in, sessions and patient spaces closed; **a 30-day grace period** (can be undone),
  then erasing of everything that belongs to the doctor;
- ✋ **question for the lawyer**: must the medical record be kept after closing (retention obligation, who keeps it:
  the doctor or MedScribe)? Automatic erasing must NEVER be coded before that answer (risk of data loss).

## 2. The app's sheet

| Field | Proposed content |
|---|---|
| Name | **MedScribe** (30 characters at most) |
| Subtitle (30) | EN: *Consultation notes, done for you* · HE: *סיכומי ביקור, בלי להקליד* · FR: *Vos comptes-rendus rédigés* |
| Category | Primary: **Medical**; secondary: Productivity |
| Age | 17+ advised (sensitive medical information); the app is aimed only at healthcare professionals |
| Price | Free to download: **a MedScribe doctor account is required** (subscription managed outside the app, on the site: no in-app purchase) |
| Languages of the sheet | Hebrew, English, French (then Arabic, Russian, Spanish) |
| Support / privacy URL | `https://<domain>/help`, `https://<domain>/privacy` ✋ (pages to write with the lawyer; starting texts: `docs/clients/`) |
| Keywords (100 characters) | `consultation,report,doctor,prescription,transcription,patient record,calendar,hebrew,physician` |

### Description (English, starting text)
> MedScribe writes your consultation notes for you. Talk to your patient: MedScribe listens (with the patient's
> written consent), drafts the report and the prescription in your language, and shows the quote behind every item.
> You review, correct and validate — nothing is final without you.
>
> • Live recording up to an hour, even if the network drops — nothing is lost
> • Drugs checked against the Israeli Ministry of Health registry; allergy and duplicate warnings
> • Jarvis, an assistant that manages records, appointments, tasks and letters at your word
> • Calendar, online booking, secure PDF links for patients, notifications
> • Hebrew, Arabic, Russian, English, French, Spanish
> • Two-factor authentication, encrypted data, an audit log of every access
>
> For licensed healthcare professionals. A MedScribe account is required.

### Description (Hebrew, starting text, to review)
> MedScribe כותב את סיכומי הביקור במקומכם. אתם מדברים עם המטופל; MedScribe מקשיב (בהסכמה בכתב של המטופל), מנסח את הסיכום והמרשם בשפה שלכם ומראה את הציטוט שמאחורי כל פריט. אתם בודקים, מתקנים ומאשרים — שום דבר אינו סופי בלי אישורכם.
>
> • הקלטה חיה עד שעה, גם אם הרשת נופלת — שום דבר לא הולך לאיבוד
> • בדיקת תרופות מול מאגר משרד הבריאות; התראות על אלרגיה ועל כפילות
> • Jarvis, עוזר שמנהל תיקים, תורים, משימות ומכתבים לפי בקשתכם
> • יומן, קביעת תורים באינטרנט, קישורי PDF מאובטחים למטופלים, התראות
> • עברית, ערבית, רוסית, אנגלית, צרפתית, ספרדית
> • אימות דו-שלבי, מידע מוצפן, יומן גישות
>
> לאנשי מקצוע מורשים בתחום הבריאות. נדרש חשבון MedScribe.

### What must NOT be written (ROADMAP tests: "never compliant")
"Compliant", "certified", "validated by a lawyer", "100% secure", "replaces the official prescription"; do not
suggest that the AI makes a diagnosis (it is a **draft that the doctor validates**). Medical device status: to
confirm with the regulation adviser (`docs/launch.md` §2.3) **before** choosing the "Medical" category and the words
of the sheet.

## 3. App Store privacy ("labels"): starting answers, to be approved by the lawyer
| Data | Collected? | Linked to identity? | Use |
|---|---|---|---|
| Health and fitness information (consultations, patient records) | yes | yes | app functionality; **never advertising, never tracking** |
| Contact details (e-mail, phone of the doctor and the patients) | yes | yes | app functionality |
| User content (audio recordings, text) | yes (the audio is erased after transcription) | yes | app functionality |
| Identifiers (the doctor's account) | yes | yes | authentication |
| Usage data, location, purchases, phone contacts | **no** | — | — |
Tracking: **no**. Sharing with third parties: the text is sent to an AI provider (Anthropic, United States) to draft
the report; e-mail and SMS providers for the messages to patients: ✋ to describe exactly with the lawyer (questions 5
to 7 of `docs/launch.md`).

## 4. Notes for Apple's tester ("Review notes" field)
> MedScribe is a documentation tool for licensed physicians in Israel. To review it without real patient data, log in
> with the demo account below (fictitious data only, AI simulated): e-mail `demo@medscribe.dev` — password: shown on
> the login screen of the demo site `https://<demo>`.
> Microphone use: recording a consultation, only after the patient typed their name as written consent. Background
> audio is used so a recording continues while the screen is locked. Face ID unlocks the app. Push notifications: new
> online booking, new e-mail, report ready.
> Account deletion: Settings → My account → Close my account (18.7h).
✋ So an **online demo** is needed (6.2, host) before sending; and a demo account kept up to date with 2FA switched off
for the tester (`DEMO_MODE`).

## 5. Screenshots to take (6.7″ iPhone and 13″ iPad)
1. Today's home · 2. Recording in progress (active bar) · 3. Draft with quotes · 4. Prescription and alerts · 5. Jarvis
· 6. Calendar · 7. Mailbox · 8. The same screen in Hebrew.
Take them with `python -m tools.apercu_ui` (390 px screenshots) then on the iPhone for the exact sizes; **fictional
data only**.

## 6. What is ready on the site for the shell (18.7d) and what remains
Ready: installable site (manifest, icons), live listening in MP4/AAC and WebM, Web Push notifications (RFC 8291),
offline page. To do on the Mac: a Capacitor project that loads the site, a recording module that continues with the
screen locked (`AVAudioSession` category `playAndRecord`, mode `UIBackgroundModes: audio`), Face ID
(`LocalAuthentication`) on reopening, APNs notifications, permission texts (`NSMicrophoneUsageDescription`: "to record
the consultation, with the patient's agreement"), account deletion (18.7h). The plan and the risks are in
`docs/ios_study.md` (§4 and §6).
