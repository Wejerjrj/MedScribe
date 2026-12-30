# Study 15.1: a GPU or an online transcription service? (night of 28–29/10/2026)

For the owner. **Nothing is bought or rented.** AWS Tel Aviv prices come from `costs.md` (read on 24/10); those of the
online services come from comparison blogs read on 28/10: **to check again on each provider's site before deciding**
(the blogs do not agree with each other). Speeds are **to be measured** in 15.2 (one-day trial) and 15.9 (load).

## 1. The two ways

| | **A. Whisper on our side, on a GPU in Tel Aviv** | **B. Online transcription service** |
|---|---|---|
| Where the patient's audio goes | stays in Israel, on OUR server | goes to a third party (often outside Israel): **the lawyer's advice is required** |
| Quality of medical Hebrew | the **ivrit.ai** model (trained on Hebrew): the best measured so far; we measure it with our own scenarios (`--comparer`) | to measure: Amazon Transcribe announces Hebrew (he-IL, batch and live); Deepgram, AssemblyAI: **Hebrew not confirmed** |
| Price | `g5.xlarge` (A10G card) in Tel Aviv: **$1.18/h**, i.e. ≈ $310/month on during opening hours (12 h × 22 days) or ≈ $860/month always on | blogs: ≈ $0.26 to $0.37 per hour of English audio (Deepgram, OpenAI's Whisper, AssemblyAI); Whisper at Groq $0.04 to $0.11/h; **Amazon Transcribe: price for Hebrew not found** |
| For a doctor recording 6 h a day, 22 days (132 h of audio a month) | the card is shared: ≈ **$30 per doctor** with 10 doctors at the same time, less beyond | 132 h × $0.26 to $0.37 ≈ **$35 to $50 per doctor** (English; Hebrew may cost more) |
| Live listening (a pass every 30 s) | yes, the card is on: low latency | depends on the service ("streaming" mode is more expensive: ≈ $0.0058/min = $0.35/h at Deepgram) |
| Risks | a machine to manage, card failure, a queue if too many doctors | dependence on a third party, unknown Hebrew quality, contract and transfer to validate |

## 2. What public measurements show (to take with caution)
- The **ivrit.ai** models lower the error by up to 29% compared with the original Whisper (Interspeech 2025 paper); on
  a test of a few phone calls of Israeli companies, a blog measures **25% errors for ivrit.ai against 53 to 61% for
  GPT-4o transcribe and 65 to 70% for Gemini** (small sample, a single author). The same models make ≈ 5% on a clean
  podcast: **the channel matters more than the model** (the phone is much worse than a practice microphone).
- I found no direct comparison of Google Cloud Speech-to-Text or Amazon Transcribe with ivrit.ai on the same data: it
  would have to be done (our 10 consultation scenarios, 15.2).

## 3. Advice
1. **Way A** (a card in Tel Aviv, the ivrit.ai model): the choice that keeps the data in Israel AND gives the best
   known quality; a reasonable cost from 5 to 10 doctors. Before that, **one doctor at a time: the CPU alone** is
   enough (`launch.md`).
2. Try way B (Amazon Transcribe, he-IL) only **to compare** during the one-day trial (15.2), if the lawyer accepts AWS
   as a sub-processor: the same account as the rest, so no new contract; then check that it is available in Tel Aviv.
3. Final decision (✋ you) after 15.2 and 15.9: quality measured on our scenarios, speed, number of doctors per card.

## 4. To measure before choosing (already planned in phase 15)
Speed of Whisper turbo and ivrit.ai on an A10G (times real time), one-hour consultations at the same time per card,
the card's memory, delay of the first live pass, real cost per doctor, quality (`python -m evals.ecoute_eval
--comparer`).

Sources read on 28/10/2026: AWS, *Amazon Transcribe — supported languages* (Hebrew he-IL); 2026 price comparisons
(dev.to, apicostcalc.com, activepieces.com: Deepgram, Whisper, AssemblyAI); the paper *Marmor et al., Interspeech
2025* (ivrit.ai); Times of Israel blog *What AI really hears when Israelis call*; ivrit.ai's Hebrew leaderboard
(Hugging Face).
