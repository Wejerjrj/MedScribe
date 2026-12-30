# MedScribe: full trial from A to Z (step 18.3, night of 26–27/10/2026)

For you (the owner): what was tried, what works, what was fixed, how to check it yourself, and what I would improve so
that the product is the best. Also the basis of the features summary (17.10, now `docs/features.md`).

The Hebrew labels below are the buttons of the Hebrew interface used for the trial.

## 1. How the trial was done

- **A robot drives the real site in Chrome**, like a doctor: it clicks, types, records with a fake microphone,
  downloads the PDFs. On a **throwaway copy of the rich Hebrew demo** (63 patients, ~250 consultations, a 5-week
  calendar, e-mails): nothing real, and your demo is not touched.
- **Simulated AI** for the whole trial (free). Then **a small trial with the real AI** (Haiku, the cheapest model),
  with your approval for the night: 3 messages to Jarvis and 1 report. **Real cost: ≈ $0.004.**
- **Real Whisper** (transcription, on your PC, free): 4.5 min of Hebrew audio through the whole listening chain.
- **Realistic load**: 2,068 patients (an Israeli family doctor has ~2,000).
- **The automated tests**: 2,822 tests, all green before the fixes (and after).

| Part | Result |
|---|---|
| Every page of the site (home, calendar over 6 months and 14 days, 6 mailbox folders, 24 e-mails, settings, account, archives, the 63 files, their "history", "messages" and "edit" pages, ~250 consultations) | **526 pages × 2 widths** (large screen 1440 px and phone 390 px): **0 JavaScript error, 0 server error, 0 overflow**, average time **29 ms** per page (the slowest: 155 ms) |
| Doctor's journeys (48, detailed in §2) | **48 / 48 work** after the fixes |
| 2,068 patients | menu, search, home, mailbox: **10 to 26 ms** per screen |
| Real Whisper (Hebrew, 4.5 min) | **4% of words misheard**, 3/3 drugs right, 0 invented number; 3 numbers written as words ("שלוש ימים"); slower than real time on your laptop (already planned in phase 15, GPU) |
| Real AI (Haiku) | Jarvis 3/3 (appointment, dosage, allergy in Hebrew); report 100% (drugs, symptoms, tests, nothing invented) |

## 2. Each function: result and how to check it yourself

Start the demo (double-click **"Lancer la démo.bat"**, then http://localhost:8001, credentials shown on the page).
✅ = tried by the robot and works. 👤 = can only be tried by you (real microphone, real phone, real sending).

### Sign-in and account
| Function | Result | To check it yourself |
|---|---|---|
| Sign-in | ✅ | Sign-in page → "התחברות" (credentials already filled in in the demo). |
| Forgotten password | ✅ (simulated e-mail) | Sign out → "שכחת את הסיסמה?" → your e-mail → the same message whether the account exists or not. |
| Sign-up of a doctor | ✅ → signature page | "יצירת חשבון" → full profile → the page asks for your signature ("Later" possible). |
| Two-factor authentication | ✅ enabled, sign-in again with a code, disabled with a recovery code | Settings → "הפעלת אימות דו-שלבי" → scan the QR with Google Authenticator → code → keep the 10 codes. 👤 with your real phone. |
| Change the password | ✅ | Settings → bottom of the page → old + new twice. |
| Sign-out after 15 min without touching anything | ✅ (clear message) | Leave the tab for 15 min. |
| Profile, doctor's photo, drawn signature | ✅ | Account menu → "החשבון שלי" → save the profile, add a photo, draw the signature. |

### Patients
| Function | Result | To check it yourself |
|---|---|---|
| Patient menu, search | ✅ (fixed in 18.3a, see §3) | Type "כהן" in "חיפוש מטופל". |
| New patient (ת״ז, health fund, +972, e-mail, SMS / e-mail consents, allergies…) | ✅ | "+ מטופל חדש" → fill in everything → the file shows "+972", "SMS ✓", the red allergy banner. |
| Edit the record | ✅ | File → "עריכת התיק". |
| Patient photo | ✅ | Click the 📷 badge of the file. |
| Medical summary PDF for the patient | ✅ (48 KB) | File → "סיכום רפואי (PDF)". |
| Delete: archived if it has validated consultations, otherwise erased | ✅ | File → "מחיקה"; find it again in Settings → Archives. |
| Archives: read, restore; Zikaron | ✅ (Zikaron simulated in the demo) | Settings → "🗄️ כניסה לארכיון" → type a name → open → "שחזור התיק". |

### Consultation
| Function | Result | To check it yourself |
|---|---|---|
| Consent (the patient types their name) | ✅ | File → type "first name last name" under the Hebrew sentence → "✓ ההסכמה התקבלה". |
| Live recording → "Finish" → draft | ✅ (fake microphone) | "התחלת הקלטה" → speak → "סיום". 👤 **with your real microphone** (the robot only has a fake sound). |
| Recording that continues when changing page (bar at the top) | ✅ | While recording, open the calendar → "הקלטה פעילה" bar → "סיום" from the bar → "פתיחה". |
| Correct the draft, drug from the registry | ✅ (fixed in 18.3b) | Type "acamol" in "חיפוש תרופה" → Enter. Type "Doliprane": refused, with "Paracetamol". |
| Validate (locked) | ✅ | "נבדק — אישור" → nothing can be changed any more. |
| PDF report, prescription, consent | ✅ (47–49 KB) | Validated consultation → "PDF סיכום ביקור", "PDF מרשם", "הסכמה". |
| Dated addenda | ✅ | Validated consultation → write → "הוספת התוספת". |
| Correction after validation (old version kept) | ✅ | "עריכה" → reason → save → "היסטוריית שינויים (1)". |
| Manual consultation (without a recording) | ✅ | File → "ידני" tab → "התחלת הביקור". |
| Send the PDF to the patient through a secure link; revoke | ✅ (simulated e-mail) | Validated consultation → "שליחת הקישור למטופל" → the list shows the link → "ביטול". 👤 real e-mail: once the provider is connected (16.5h). |
| Patient page: they type their ת״ז → PDF; 5 wrong attempts → link locked | ✅ | (Link received by e-mail: only with a real provider.) |

### Documents, messages, mailbox
| Function | Result | To check it yourself |
|---|---|---|
| Upload a received PDF (lab report) → review → validate | ✅ (read by the simulated AI in the demo) | File → "הוספת PDF". |
| Tell the patient about their results (SMS) | ✅ (simulated) | Validated document → "להודיע למטופל" → "הכנת ההודעה" → proposed text → send. 👤 real SMS: provider to choose (phase 11). |
| "History" and "sent messages" pages | ✅ | File → the two buttons on the right. |
| Mailbox: read, attach / detach a patient, reply, unread | ✅ (simulated sending) | ✉️ menu. |
| Attachment → downloaded → the patient's "received documents" | ✅ (added to the rich demo in 18.3c) | E-mail "תוצאות בדיקות דם" → "הורדה" → "הוספה למסמכים שהתקבלו". |

### Calendar, tasks, online booking
| Function | Result | To check it yourself |
|---|---|---|
| Add, move, cancel an appointment; overlap refused | ✅ ("חופף לתור של 08:00…") | Home → "+ תור"; calendar → a day → "עריכה". |
| Appointment "without a record" → create the record from the appointment | ✅ (the appointment follows the record) | Calendar → tick "מטופל חדש (עדיין אין תיק)" → open → "פתיחת תיק". |
| Tasks: add, tick, untick, delete | ✅ (fixed in 18.3d) | Home, left column. |
| Public page: switch on, link, a patient picks day + time, 6-digit code → appointment in your calendar (🌐) | ✅ | Settings → "זימון תורים מקוון" → tick → save → open the link in another tab. In the demo the code is shown on screen; 👤 real SMS / e-mail later. |

### Settings and Jarvis
| Function | Result | To check it yourself |
|---|---|---|
| Dark / light / automatic theme | ✅ | Settings → "מראה". |
| Site colour (rainbow) | ✅ | Settings → drag → "שמירה" → "הצבע המקורי". |
| The 6 languages (Hebrew and Arabic right to left) | ✅ no untranslated sentence | Settings → language. |
| Practice export (ZIP) and its import (duplicates recognised) | ✅ (43 MB, 11 s for the rich demo) | Settings → "📦". |
| Import patients from an Excel file (CSV) | ✅ | Settings → "הורדת קובץ דוגמה" → choose it in "ייבוא מטופלים". |
| Jarvis: message, microphone dictation, ⚙️ preferences | ✅ (simulated in the demo); real AI: 3/3 | 🤖 at the bottom → write; 🎤; ⚙️. 👤 with the real AI: the site must run outside the demo (cost per message ~$0.03 on Opus). |

### What the robot cannot try (for you, already in your ✋ list in the ROADMAP)
Your real microphone (17.5), a real phone for 2FA, real e-mail and SMS (providers not chosen yet), Safari on iPhone,
Docker, and above all **a real doctor** using it for a day.

## 3. Defects found and fixed that night (one commit each)

| # | Defect | What it did to the doctor | Fix |
|---|---|---|---|
| 18.3a | The menu stopped at **100 patients** and showed "מטופלים (100)" for 2,000 | Patients after the 100th (alphabetical order) only appeared through the search, and the number was wrong | Real total + "להציג עוד" (pages of 100, no duplicate) |
| 18.3b | "acamol" or "Acamol 500 mg" typed by hand → "התרופה לא נמצאה" | You had to click exactly "ACAMOL" in the list; typing fast was refused. The field's example was "Doliprane", a drug refused in Israel | The server judges the name as in the draft; "Doliprane" refused with its molecule; Enter = add; example "Acamol" |
| 18.3c | Rich demo: 14 non-existent phone numbers, no e-mail with an attachment | "יש לבדוק את המדינה" on demo files; impossible to try "received documents" | Real numbers; 2 PDF lab reports attached |
| 18.3d | The patient's name split in two in the tasks | "סמאר" at the end of a line, "ביטון" below | The name wraps as one block |

## 4. What I would improve so that MedScribe is the best (ranked by value for the doctor)

None of this is started: each idea would become a ROADMAP step **if you want it**. ✋ = a choice that is yours
(product, price, law).

**Very high value: what saves time every day**
1. **"Renew the prescription" in one click** (on a validated consultation or through Jarvis): in family medicine in
   Israel, a large share of visits are renewals of a chronic treatment. A manual consultation pre-filled with the same
   drugs, to review and validate.
2. **My frequent drugs**: the 20 the doctor prescribes most, offered first with their usual dosage (learned from HIS
   validated prescriptions, nothing invented).
3. **"Secretary" role** ✋: a second account of the practice that manages the calendar, online booking and the
   mailbox without seeing the medical content. Essential to sell to practices of more than one person.
4. **Health funds' digital prescription (מרשם דיגיטלי)** ✋: send the prescription straight to the system of the
   patient's health fund rather than a PDF; needs an agreement with the funds (Clalit, Maccabi…). A huge selling
   point, long to obtain.

**High value: comfort and trust**
5. **Practice export in the background**: today the ZIP is built during the request (11 s for the demo; for 2,000
   patients × 10 consultations, ~20 minutes: the browser or the server would cut it before). To do before selling:
   built by the worker, a progress bar, an encrypted download link.
6. **A calmer home screen when there are many tasks**: 17 tasks make the home screen much longer; group "late / today
   / later" and fold beyond 5.
7. **Notification of an appointment booked online** (a badge like the mailbox's): today the doctor only sees it by
   opening the calendar.
8. **A less exposed "Delete" button on the file**: it is next to "Edit"; put it in a "⋯" menu (deletion already asks
   for confirmation, but one click too many is still possible on a phone).
9. **Offer sending to the patient only if they gave their e-mail consent** (otherwise explain why the button is grey).

**Medium value: for sale**
10. **Receipts / invoices (קבלה, חשבונית)** ✋ for private doctors (Israeli tax rules).
11. **Dashboard**: consultations per week, new patients, online bookings, time saved.
12. **"Search everywhere" keyboard shortcut** (Ctrl+K: patient, consultation, document).
13. **Patient space (17.9)** and **iOS app (18.7)**, already planned.

**For the speed of development work (18.5)**
14. **A test suite 3 times faster**: each test recreates the whole database (~0.4 s × 2,822 tests ≈ 19 of the 25
    min); creating the database once and emptying the tables would be enough.

## 5. Cost of the night
Real AI: 3 messages to Jarvis (≈ $0.003) + 1 report (≈ $0.001) on Haiku = **≈ $0.004** (of your $0.10). Everything else
was free (simulated AI, Whisper on your PC).
