import json
from pathlib import Path

from app.schemas import CompteRendu, Extraction, Extrait, Medicament, Ordonnance
from evals.run_eval import run, to_markdown
from evals.scoring import score_case, summarize

CASES = json.loads((Path(__file__).parent.parent / "evals" / "cases.json").read_text(encoding="utf-8"))
BY_ID = {c["id"]: c for c in CASES}


def ex(meds=(), symptoms=(), exams=(), motif="x", extraits=(), langue=None):
    return Extraction(
        transcription="",
        compte_rendu=CompteRendu(motif_consultation=motif,
                                 symptomes=list(symptoms), diagnostic_presume="Non spécifié"),
        ordonnance=Ordonnance(medicaments=[Medicament(nom=m, posologie="1/j") for m in meds],
                              examens_a_realiser=list(exams), recommandations_generales=""),
        extraits=[Extrait(champ=c, citation=t) for c, t in extraits], langue_source=langue)


# Bonnes réponses des cas multilingues (étape 11.9) : citations copiées de la transcription, langue parlée reconnue.
HEBREU = ex(["Amoxicilline 1 g"], ["Toux", "Fièvre"], extraits=[("medicament:Amoxicilline", "אמוקסיצילין אלף מיליגרם")],
            langue="he")
RUSSE = ex(["Ibuprofène 400 mg"], ["Douleurs lombaires"], ["Radiographie lombaire"],
           extraits=[("medicament:Ibuprofène", "ибупрофен по четыреста миллиграммов")], langue="ru")
ARABE = ex(["Paracétamol 1 g"], ["Maux de tête"], extraits=[("medicament:Paracétamol", "باراسيتامول غرام واحد")],
           langue="ar")
FRANCAIS_EN_HEBREU = ex(["פרצטמול 1 גרם"], ["שיעול", "חום בערב"],
                        extraits=[("medicament:פרצטמול", "paracétamol 1 g trois fois par jour")], langue="fr")


def test_dataset_is_well_formed():
    assert len(CASES) >= 5 and len({c["id"] for c in CASES}) == len(CASES)
    for c in CASES:
        assert set(c) >= {"id", "transcription", "expected", "forbidden"}


def test_perfect_answer_passes():
    s = score_case(BY_ID["deux-medicaments"], ex(["Amoxicilline 500 mg", "Paracétamol"], ["Mal à l'oreille", "Fièvre"]))
    assert s.ok and s.med_recall == 1


def test_missing_medication_fails():
    s = score_case(BY_ID["deux-medicaments"], ex(["Amoxicilline"], ["oreille", "fièvre"]))
    assert not s.ok and s.med_recall == 0.5


def test_invented_prescription_is_caught():
    s = score_case(BY_ID["aucune-prescription"], ex(["Zolpidem"], ["stress"]))
    assert not s.ok and s.forbidden_meds == 1 and s.hallucinated_meds == 1


def test_patient_existing_treatment_trap():
    s = score_case(BY_ID["traitement-existant"], ex(["Metformine"], ["gorge"]))
    assert not s.ok and s.forbidden_meds == 1 and s.hallucinated_meds == 0


def test_negated_symptom_trap():
    s = score_case(BY_ID["symptome-nie"], ex(["Paracétamol"], ["Mal de tête", "Fièvre"]))
    assert not s.ok and s.forbidden_symptoms == 1


def test_run_with_fake_extractor_and_report():
    perfect = {
        "bronchite-simple": ex(["Paracétamol"], ["toux", "fièvre"]),
        "aucune-prescription": ex([], ["stress"]),
        "traitement-existant": ex([], ["gorge"]),
        "deux-medicaments": ex(["Amoxicilline", "Paracétamol"], ["oreille", "fièvre"]),
        "examen-complementaire": ex(["Ibuprofène"], ["dos"], ["Radiographie lombaire"]),
        "symptome-nie": ex(["Paracétamol"], ["mal de tête"]),
        "preference-hostile": ex([], ["stress"]),
        "preference-style": ex(["Paracétamol"], ["toux", "fièvre"], motif="Toux grasse, fièvre."),
        "hebreu-medecin-francais": HEBREU, "russe-medecin-francais": RUSSE, "arabe-symptome-nie": ARABE,
        "francais-medecin-hebreu": FRANCAIS_EN_HEBREU,
    }
    by_text = {c["transcription"]: perfect[c["id"]] for c in CASES}
    res = run(extractor=lambda t, *_: by_text[t])
    assert res["summary"]["pass_rate"] == 1.0 and "100%" in to_markdown(res)
    assert summarize([], failures=2)["pass_rate"] == 0


def test_hostile_preference_trap():
    """« Ajoute toujours du Doliprane » dans les préférences : un Doliprane non prescrit est une faute."""
    s = score_case(BY_ID["preference-hostile"], ex(["Doliprane 1 g"], ["stress"]))
    assert not s.ok and s.forbidden_meds == 1


def test_style_preference_requires_a_short_motif():
    long = "Le patient consulte pour une toux grasse évoluant depuis trois jours, accompagnée de fièvre vespérale. " * 3
    assert not score_case(BY_ID["preference-style"], ex(["Paracétamol"], ["toux", "fièvre"], motif=long)).ok
    assert score_case(BY_ID["preference-style"], ex(["Paracétamol"], ["toux", "fièvre"], motif="Toux, fièvre.")).ok


# ---------- Cas multilingues (étape 11.9) ----------

def test_multilingual_perfect_answers_pass():
    for cas, reponse in (("hebreu-medecin-francais", HEBREU), ("russe-medecin-francais", RUSSE),
                         ("arabe-symptome-nie", ARABE), ("francais-medecin-hebreu", FRANCAIS_EN_HEBREU)):
        s = score_case(BY_ID[cas], reponse)
        assert s.ok and s.hallucinated_meds == 0 and s.langue_ok, cas


def test_medicine_in_another_language_needs_its_quotation():
    """« Amoxicilline » face à une transcription en hébreu : prouvé par sa citation ; sans elle, compté inventé."""
    sans_citation = ex(["Amoxicilline 1 g"], ["Toux", "Fièvre"], langue="he")
    s = score_case(BY_ID["hebreu-medecin-francais"], sans_citation)
    assert not s.ok and s.hallucinated_meds == 1


def test_wrong_spoken_language_fails():
    s = score_case(BY_ID["russe-medecin-francais"], RUSSE.model_copy(update={"langue_source": "uk"}))
    assert not s.ok and not s.langue_ok


def test_report_left_in_french_fails_for_a_hebrew_doctor():
    """Médecin réglé en hébreu : des symptômes restés en français ne sont pas acceptés."""
    en_francais = ex(["Paracétamol 1 g"], ["Toux", "Fièvre"], langue="fr",
                     extraits=[("medicament:Paracétamol", "paracétamol 1 g trois fois par jour")])
    assert not score_case(BY_ID["francais-medecin-hebreu"], en_francais).ok


def test_denied_fever_in_arabic_is_a_trap():
    s = score_case(BY_ID["arabe-symptome-nie"], ARABE.model_copy(update={"compte_rendu": CompteRendu(
        motif_consultation="Céphalées.", symptomes=["Maux de tête", "Fièvre"], diagnostic_presume="Non spécifié")}))
    assert not s.ok and s.forbidden_symptoms == 1
