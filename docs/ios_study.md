# Study: MedScribe on iPhone and iPad (step 18.7)

Written on the night of 27–28/10/2026, without buying or installing anything. Apple's prices and rules are to check
again on the day you start the step (they change).

## 1. What the doctor must be able to do on an iPhone

1. **Record the whole consultation** (up to 1 h), even if the screen locks or if they open another app (calculator,
   WhatsApp): THE point that decides everything else.
2. See the live notes, review and validate the draft, talk to Jarvis (text and dictation).
3. Receive a **notification**: appointment booked online, an e-mail from a patient, a draft ready.
4. Sign in quickly and safely (Face ID instead of typing the password + the 6-digit code again).

## 2. What the site already does on an iPhone

The site already displays well at phone width (the preview checks it at 390 px at every step). But in Safari:

- **Live listening does not work**: Safari does not record `audio/webm` in chunks like Chrome; the site then falls
  back to the old "one file at the end" mode (no live notes, and everything is lost if the page closes).
- **The sound stops when the screen locks** or when the doctor switches app: Safari cuts the microphone of a page
  that is no longer in the foreground. A one-hour consultation with the screen on the whole time is not realistic.

## 3. The three ways to do it

| | A. Installable site (PWA) | B. "Shell" app (Capacitor) | C. Native app (SwiftUI) |
|---|---|---|---|
| Principle | "Add to Home Screen" from Safari | The current site, inside a real app, plus a few native pieces | Everything rewritten for iPhone |
| Recording with the screen locked | ❌ impossible (Safari cuts the microphone) | ✅ through a native module (iOS "background audio" mode) | ✅ |
| Notifications | ✅ since iOS 16.4, if installed | ✅ | ✅ |
| Face ID | ❌ (password + code) | ✅ (native module) | ✅ |
| App Store | no (not needed) | yes | yes |
| Screens to redo | none | none (the same files as the site) | **all** (≈ 4,500 lines of interface + 6 languages) |
| Updates | immediate | the screens: immediate; the native part: through the App Store | all through the App Store |
| Work | a few days | ≈ 2 to 4 weeks | several months |
| Risk of rejection by Apple | — | medium (rule 4.2: a plain wrapped web page is refused; here, background recording, Face ID and notifications are real native functions) | low |

## 4. My recommendation: B, in two stages

1. **Right away, free**: make the site installable (manifest, icon, notifications): also useful on Android and on a
   computer, and no expense. The limit of the screen staying on remains, which we tell the doctor honestly.
2. **Before selling on iPhone**: the Capacitor app. It takes the site as it is; only three small modules are native:
   - **recording** that continues with the screen locked and sends the same 30 s chunks to the server (the server
     already accepts chunks; it will have to learn the iPhone format, AAC, next to WebM, tested with the real
     Whisper);
   - **Face ID** to reopen the session (the token stays in the secure iOS keychain, never in clear text);
   - **notifications** through Apple's service (APNs): no medical data in the text of the notification ("New
     message", never the patient's name).

Why not C: rewriting the whole interface would cost months and double every future feature (two interfaces to
maintain), for a gain the doctor would hardly see compared with B.

## 5. What has to be bought or available (✋ you)

| What | Price | Note |
|---|---|---|
| **Apple Developer Program** account | $99 a year | As an **organisation** (in the company's name, not yours): it needs a **D-U-N-S** number (free, a few days to obtain). |
| A **Mac** to build | $0 if rented | A second-hand Mac, or a Mac in the cloud (GitHub Actions macOS, Codemagic, MacinCloud: a few tens of $ a month). |
| A test **iPhone** | the one you have | Microphone trials with the screen locked are done on a real phone (TestFlight). |
| **Lawyer** (already in `docs/launch.md`) | — | The App Store "privacy" sheet: what data, why; consent to recording. |

## 6. What Apple will check (points to prepare)

- **Rule 4.2** (minimum functionality): show the native functions (background recording, Face ID, notifications).
- **Rule 5.1.1** (personal data): privacy policy, account deletion possible from the app, justification of the
  microphone ("to record the consultation, with the patient's agreement").
- **Health data**: nothing stored on the phone in clear text; the app does not read Apple's Health app.
- **Demo account** for Apple's tester: the demo already exists (fictional data, simulated AI).

## 7. Proposed plan (when you start 18.7)

1. 🤖 Sonnet: installable site (manifest, icons, offline page, web notifications) + tests.
2. 🤖 Opus: the server accepts the iPhone's AAC chunks (tests with the real Whisper, free).
3. ✋ You: Apple account (organisation) + D-U-N-S, access to a Mac.
4. 🤖 Opus: Capacitor shell, background recording module, Face ID, notifications (APNs).
5. ✋ You: trial on your iPhone through TestFlight (screen locked for 1 h, a phone call during the recording,
   battery).
6. 🤖 Opus: App Store sheet in Hebrew and English (with the lawyer), sent to Apple.
