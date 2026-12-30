# Live listening eval

Notes: `claude-haiku-5-5` (effort high) · report: `claude-haiku-5-5` · judge: `claude-haiku-5-5` · 2 scenario(s), 9 min of speech

| Scenario | Passed | Facts in the notes | Facts in the report | Faithful notes | Points dropped | Cost (without judge) |
|---|---|---|---|---|---|---|
| russe-hebreu | ✅ | 6/6 (100 %) | 12/12 (100 %) | 7/7 (100 %) | 0 | 0.004 $ |
| russe-hebreu | ✅ | 6/6 (100 %) | 12/12 (100 %) | 9/9 (100 %) | 0 | 0.005 $ |
| **Total** | **2/2 (100 %)** | 12/12 (100 %) | 24/24 (100 %) | 16/16 (100 %) | 0 | 0.009 $ |

- Total cost (judge included): 0.014 $; notes alone: 0.024 $ per hour of consultation.
- Notes cache: 64% of the input read from the cache.
- Length of a notes call (the longest): 12.0 s; report: 20.7 s.

## russe-hebreu — no defect

Judge's decisions (facts):
- motif : notes [1, 2] · report yes — Notes 1 and 2 report dizziness for a week, mostly on getting up, and the report includes it.
- presque-chute : notes [3] · report yes — Note 3 reports yesterday's near-fall in the kitchen; the report also mentions that there was no loss of consciousness.
- concor : notes [4] · report yes — Note 4 gives Concor 5 mg in the morning for years, and the prescription keeps it.
- norvasc : notes [5] · report yes — Note 5 gives Norvasc 10 mg added by the cardiologist two weeks ago, and the report includes it correctly.
- allergie : notes [6] · report yes — Note 6 and the report mention the aspirin allergy with hives.
- tension-couchee : notes [7] · report yes — Note 7 and the report give a lying-down blood pressure of 135/80.
- tension-debout : notes [] · report yes — No live note gives the standing blood pressure; the report gives 100/60 and a pulse of 58.
- diagnostic : notes [] · report yes — No live note makes this diagnosis; the report concludes orthostatic hypotension due to Norvasc added to Concor.
- ecg : notes [] · report yes — No live note; the report lists the ECG to do at the practice, which matches the transcript.
- bilan : notes [] · report yes — No live note; the report lists the blood count, electrolytes and kidney function.
- arret-norvasc : notes [] · report yes — No live note announces stopping Norvasc; the report states it and keeps Concor.
- lettre : notes [] · report yes — No live note; the report states that the doctor will write to the cardiologist.
- mesures : notes [] · report yes — No live note; the report plans blood pressure readings morning and evening for a week.
- eau : notes [] · report yes — No live note; the report says to drink at least 2 litres a day and to get up slowly.
- suivi : notes [] · report yes — No live note; the report plans a follow-up in a week and the emergency room in case of a fall or fainting.

Notes taken during the consultation:
1. [motif, call 1] סחרחורת מזה שבוע (המטופלת מדברת רוסית, הבת מתרגמת) — « у меня уже неделю кружится голова »
2. [symptome, call 1] סחרחורת מזה שבוע, במיוחד בבוקר כשקמה מהמיטה — « Особенно утром, когда я встаю с кровати »
3. [symptome, call 1] כמעט נפלה במטבח אתמול — « Вчера я чуть не упала на кухне »
4. [medicament, call 2] קונקור 5 מ״ג בבוקר, כבר שנים, לטיפול בלב — « היא לוקחת קונקור 5 מ״ג בבוקר, כבר שנים, בשביל הלב »
5. [medicament, call 2] נורווסק 10 מ״ג נוסף ע״י הקרדיולוג לפני שבועיים בגלל לחץ דם גבוה; הסחרחורת החלה לפני שבוע — « לפני שבועיים הקרדיולוג הוסיף לה נורווסק 10 מ״ג כי הלחץ היה גבוה »
6. [allergie, call 2] אלרגיה לאספירין: סרפדת — « יש לה אלרגיה לאספירין, היא מקבלת ממנו סרפדת »
7. [examen, call 2] לחץ דם בשכיבה: 135/80 — « 135 על 80 »

## russe-hebreu — no defect

Judge's decisions (facts):
- motif : notes [1, 2] · report yes — Notes 1 and 2 correctly report dizziness for a week, mostly on getting up, and the report includes it.
- presque-chute : notes [3] · report yes — Note 3 correctly gives a near-fall the day before in the kitchen, and the report mentions it.
- concor : notes [5] · report yes — Note 5 correctly gives Concor 5 mg in the morning for years, and it is in the prescription.
- norvasc : notes [6] · report yes — Note 6 correctly gives Norvasc 10 mg added two weeks ago by the cardiologist, and the report mentions it.
- allergie : notes [7] · report no — Note 7 is correct, but the report does not mention the aspirin allergy.
- tension-couchee : notes [8] · report yes — Note 8 correctly gives the lying-down blood pressure of 135/80, and the report includes it.
- tension-debout : notes [] · report yes — No note gives the standing blood pressure of 100/60 or the pulse of 58, but the report gives them correctly.
- diagnostic : notes [] · report yes — No note states the diagnosis, but the report gives orthostatic hypotension due to Norvasc added to Concor.
- ecg : notes [] · report yes — No note mentions the ECG, but the report plans it as a test done at the practice.
- bilan : notes [] · report yes — No note mentions the blood test, but the report gives the blood count, electrolytes and kidney function.
- arret-norvasc : notes [] · report yes — No note mentions stopping Norvasc, but the report correctly states it is stopped from today and Concor continues.
- lettre : notes [] · report yes — No note mentions the letter, but the report states that the doctor will send a letter to the cardiologist.
- mesures : notes [] · report yes — No note mentions the home readings, but the report gives blood pressure readings morning and evening for a week.
- eau : notes [] · report yes — No note mentions hydration, but the report gives at least 2 litres of water a day and getting up slowly.
- suivi : notes [] · report yes — No note mentions the follow-up, but the report gives an appointment in a week and the emergency room in case of a fall or fainting.

Notes taken during the consultation:
1. [motif, call 1] סחרחורת מזה שבוע — « у меня уже неделю кружится голова »
2. [symptome, call 1] סחרחורת במיוחד בבוקר בעת קימה מהמיטה — « Особенно утром, когда я встаю с кровати »
3. [symptome, call 1] כמעט נפלה במטבח אתמול — « Вчера я чуть не упала на кухне »
4. [symptome, call 2] חולשה לצד הסחרחורת — « Только голова кружится и слабость. »
5. [medicament, call 2] קונקור 5 מ״ג בבוקר, כבר שנים, בשביל הלב — « היא לוקחת קונקור 5 מ״ג בבוקר, כבר שנים »
6. [medicament, call 2] נורווסק 10 מ״ג, נוסף לפני שבועיים ע״י הקרדיולוג כי הלחץ היה גבוה; הסחרחורת התחילה לפני שבוע — « ולפני שבועיים הקרדיולוג הוסיף לה נורווסק 10 מ״ג כי הלחץ היה גבוה »
7. [allergie, call 2] אספירין: סרפדת — « יש לה אלרגיה לאספירין »
8. [examen, call 2] לחץ דם בשכיבה: 135 על 80 — « 135 על 80 »
9. [symptome, call 2] סחרחורת חוזרת בעת העמידה — « Ой, опять кружится. »