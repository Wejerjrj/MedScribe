# MedScribe documentation — index

**In English**

| Document | What it is |
|---|---|
| [features.md](features.md) | Every feature, how it was verified, how to try it in the demo |
| [architecture.md](architecture.md) | How the code is built and why: modules, a consultation end to end, security layers, decisions |
| [../README.md](../README.md) | Overview, free demo, evaluation results, limits |
| [../CLAUDE.md](../CLAUDE.md) | The rules I give the Claude Code agents (invariants, method, known pitfalls) |
| [../ROADMAP.md](../ROADMAP.md) | The living plan: phases, steps, what is left |
| [full_trial.md](full_trial.md) | End-to-end trial of 48 journeys with real Whisper and real AI (27/10/2026) |
| [costs.md](costs.md) | What running it would cost (AI, hosting, providers) |
| [launch.md](launch.md) | Everything a real launch would still need: who to consult, what to ask, what it costs |
| [mailbox_study.md](mailbox_study.md), [mailbox_ses.md](mailbox_ses.md) | The doctor's mailbox: study of providers and dangers; connecting real e-mail through Amazon SES |
| [gpu_study.md](gpu_study.md), [ios_study.md](ios_study.md), [import_export_study.md](import_export_study.md) | Studies: GPU vs. online transcription, iPhone app, import/export |
| [app_store.md](app_store.md), [fine_print.md](fine_print.md) | App Store preparation; the help texts of each screen |
| `presentation/` | Presentation PDFs (Hebrew, English) and their sources |
| `faux_rendez_vous.md` | A fictional consultation script in French (a French-speaking doctor), read aloud to test transcription |

**In French and Hebrew.** These were written for the project owner and for an Israeli lawyer, in the project's
working language; they are kept as they are. Tests check that the French and Hebrew versions keep the same plan and
that none of them claims compliance.

| Document | What it is |
|---|---|
| `CARTE_PROJET.md` | Project map: what each screen does and in which files (read by the agents with grep) |
| `securite/carte_des_donnees_{fr,he}.md` | Data map and risk analysis (risks R1–R19), for the lawyer |
| `securite/documents_reglementaires_{fr,he}.md` | Draft templates of the documents required by the 2017 Israeli data security regulations |
| `securite/cles_{fr,he}.md` | Server keys: backup copy and key rotation procedure |
| `securite/incident_{fr,he}.md` | Security incident and data breach procedure |
| `securite/hebergement_{fr,he}.md` | Hosting and subcontractors: decision aid |
| `securite/test_intrusion_fr.md` | Preparation file for an external penetration test |
| `clients/textes_clients_{fr,he}.md` | Draft legal texts for clients (terms, privacy notice), for the lawyer |
