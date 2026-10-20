"""Section « examen clinique » du compte-rendu (étape 13.1f2b) : ce que le médecin constate (tension, saturation,
auscultation, ECG fait au cabinet…) a sa place, jamais un chiffre qui n'a pas été dit ; poids et taille mesurés
AUJOURD'HUI vont tout seuls au dossier permanent à la validation (choix du propriétaire du 19/10)."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app import llm, zikaron
from app.database import SessionLocal
from app.i18n import t as traduire
from app.models import AuditLog
from app.schemas import CompteRendu, CompteRenduOut, Extraction, Extrait, Mesures, Ordonnance
from tests.conftest import TEXTE

TRANSCRIPTION = ("Je vous examine. La tension est à 150 sur 85, saturation 94 %. Ça crépite aux deux bases. "
                 "Montez sur la balance : 88 kilos. Je pense à une insuffisance cardiaque.")


def extraction(examen=None, mesures=None, extraits=None, texte=TRANSCRIPTION) -> Extraction:
    return Extraction(
        transcription=texte,
        compte_rendu=CompteRendu(motif_consultation="Essoufflement", symptomes=["Essoufflement"],
                                 examen_clinique=["Tension 150/85", "Saturation 94 %", "Crépitants aux deux bases"]
                                 if examen is None else examen,
                                 diagnostic_presume="Insuffisance cardiaque", mesures=mesures or Mesures(poids_kg=88)),
        ordonnance=Ordonnance(medicaments=[], examens_a_realiser=[], recommandations_generales=""),
        extraits=[Extrait(champ="diagnostic", citation="Je pense à une insuffisance cardiaque"),
                  Extrait(champ="examen_clinique", citation="La tension est à 150 sur 85")]
        if extraits is None else extraits,
    )


# ---------- Schéma ----------

def test_ai_must_fill_the_exam_and_the_measures():
    cr = llm.EXTRACTION_SCHEMA["$defs"]["CompteRendu"]
    assert {"examen_clinique", "mesures"} <= set(cr["required"])
    mesures = llm.EXTRACTION_SCHEMA["$defs"]["Mesures"]
    assert set(mesures["required"]) == {"poids_kg", "taille_cm"} and mesures["additionalProperties"] is False


def test_old_reports_without_the_section_still_read():
    ancien = CompteRenduOut.model_validate({"motif_consultation": "Toux", "symptomes": [], "diagnostic_presume": ""})
    assert ancien.examen_clinique == [] and ancien.mesures.poids_kg is None and ancien.mesures.taille_cm is None


@pytest.mark.parametrize("mesures", [{"poids_kg": 0}, {"poids_kg": 600}, {"taille_cm": 5}, {"taille_cm": 300}])
def test_measures_keep_the_bounds_of_the_patient_record(mesures):
    with pytest.raises(ValueError):
        Mesures.model_validate(mesures)


def test_prompt_asks_for_the_exam_and_todays_measures():
    assert llm.PROMPT_VERSION == "v3.17"
    p = llm.build_system_prompt(None, "fr", "IL")
    assert '"examen_clinique"' in p and '"mesures"' in p and "champ \"examen_clinique\"" in p
    assert "today" in p.split('"mesures"')[1][:400].lower()  # un poids d'il y a un mois ne va pas au dossier


# ---------- Alertes du brouillon ----------

def test_grounded_exam_has_no_alert():
    assert llm.check_grounding(extraction(), "IL") == []


def test_exam_without_citation_is_flagged():
    sans = [Extrait(champ="diagnostic", citation="Je pense à une insuffisance cardiaque")]
    assert traduire("serveur.alerte_examen_sans_citation") in llm.check_grounding(extraction(extraits=sans), "IL")
    assert llm.check_grounding(extraction(examen=[], extraits=sans), "IL") == []  # rien constaté : rien à prouver


def test_number_never_said_is_flagged_in_the_exam_and_the_measures():
    alertes = llm.check_grounding(extraction(examen=["Tension 160/85", "Pouls 7 régulier"],
                                             mesures=Mesures(poids_kg=86.5, taille_cm=None)), "IL")
    assert traduire("serveur.alerte_chiffre_examen_non_dit", chiffre="160") in alertes
    assert traduire("serveur.alerte_chiffre_examen_non_dit", chiffre="86.5") in alertes
    assert not any("85" in a or " 7" in a for a in alertes)  # dits, ou petits nombres souvent dits en lettres


def test_number_written_with_a_comma_matches_the_spoken_one():
    ex = extraction(examen=["Température 37,8"], mesures=Mesures(), texte="Température 37.8 ce matin. " + TRANSCRIPTION)
    assert llm.check_grounding(ex, "IL") == []
    taille = extraction(examen=[], extraits=[], mesures=Mesures(taille_cm=176), texte="Vous mesurez 1,76 m.")
    assert llm.chiffres_non_dits(taille) == []  # 176 cm dits « 1,76 m »


# ---------- Ce que Jarvis et Zikaron lisent ----------

def consultation(cr: dict):
    return SimpleNamespace(id=1, compte_rendu=cr, ordonnance={}, complements=[],
                           validated_at=datetime(2026, 10, 19, tzinfo=UTC), created_at=datetime(2026, 10, 19, tzinfo=UTC))


def test_jarvis_and_zikaron_read_the_exam():
    cr = extraction().compte_rendu.model_dump()
    assert "Examen clinique : Tension 150/85, Saturation 94 %, Crépitants aux deux bases" in \
        llm._resume_consultation(consultation(cr))
    assert "Poids : 88 kg" in llm._resume_consultation(consultation(cr))
    assert "crepitants aux deux bases" in zikaron._texte_cherche(consultation(cr))  # sans accents
    ancien = {"motif_consultation": "Toux", "symptomes": [], "diagnostic_presume": ""}
    assert "Examen clinique : aucun" in llm._resume_consultation(consultation(ancien))


# ---------- PDF (13.1f2b2) ----------

def textes_pdf(monkeypatch, cr: dict) -> list[str]:
    from app import pdf
    from tests.test_pdf_langues import PATIENT, medecin

    vus, original = [], pdf._p
    monkeypatch.setattr(pdf, "_p", lambda text, style: vus.append(text) or original(text, style))
    c = SimpleNamespace(validated_at=datetime(2026, 10, 19, 9, 30, tzinfo=UTC), created_at=None, complements=[],
                        compte_rendu=cr, ordonnance={"medicaments": [], "examens_a_realiser": [],
                                                     "recommandations_generales": ""})
    pdf.render_pdf("cr", medecin("fr"), PATIENT, c)
    return vus


def test_report_pdf_has_the_exam_section_after_the_symptoms(monkeypatch):
    vus = textes_pdf(monkeypatch, extraction().compte_rendu.model_dump())
    i = vus.index("Examen clinique")
    assert vus.index("Symptômes") < i < vus.index("Diagnostic présumé")
    assert vus[i + 1:i + 5] == ["• Tension 150/85", "• Saturation 94 %", "• Crépitants aux deux bases", "Poids : 88 kg"]


def test_old_report_pdf_has_no_empty_exam_section(monkeypatch):
    vus = textes_pdf(monkeypatch, {"motif_consultation": "Toux", "symptomes": [], "diagnostic_presume": ""})
    assert "Examen clinique" not in vus


# ---------- Poids et taille au dossier, à la validation ----------

@pytest.fixture
def brouillon(client, auth, patient, monkeypatch):
    """Un brouillon dont l'examen a mesuré 88 kg ; le dossier du patient pèse 84 kg."""
    etat = {"mesures": Mesures(poids_kg=88)}
    monkeypatch.setattr(llm, "extract_from_text", lambda t, *_: extraction(mesures=etat["mesures"], texte=t))
    client.put(f"/api/patients/{patient['id']}", json={"nom": "Dupont", "prenom": "Jean", "poids_kg": 84,
                                                         "taille_cm": 175}, headers=auth)
    texte = {**TEXTE, "transcription": TRANSCRIPTION}

    def creer(**mesures):
        if mesures:
            etat["mesures"] = Mesures(**mesures)
        return client.post(f"/api/patients/{patient['id']}/consultations/text", json=texte, headers=auth).json()
    return creer


def dossier(client, auth, patient) -> dict:
    return client.get(f"/api/patients/{patient['id']}", headers=auth).json()


def test_weight_measured_today_goes_to_the_record_at_validation(client, auth, patient, brouillon):
    c = brouillon()
    assert c["compte_rendu"]["mesures"] == {"poids_kg": 88, "taille_cm": None}
    assert dossier(client, auth, patient)["poids_kg"] == 84  # brouillon : rien au dossier
    r = client.post(f"/api/consultations/{c['id']}/validate", headers=auth).json()
    assert r["dossier_mis_a_jour"] == [{"champ": "poids_kg", "avant": 84, "apres": 88}]
    p = dossier(client, auth, patient)
    assert p["poids_kg"] == 88 and p["taille_cm"] == 175  # la taille non mesurée ne change pas
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog).where(AuditLog.action == "dossier_mesures")) is not None


def test_doctor_corrects_the_weight_before_validating(client, auth, patient, brouillon):
    c = brouillon()
    cr = {**c["compte_rendu"], "mesures": {"poids_kg": 87.5, "taille_cm": 176}}
    client.patch(f"/api/consultations/{c['id']}", json={"compte_rendu": cr, "ordonnance": c["ordonnance"]},
                 headers=auth)
    r = client.post(f"/api/consultations/{c['id']}/validate", headers=auth).json()
    assert r["dossier_mis_a_jour"] == [{"champ": "poids_kg", "avant": 84, "apres": 87.5},
                                       {"champ": "taille_cm", "avant": 175, "apres": 176}]
    p = dossier(client, auth, patient)
    assert (p["poids_kg"], p["taille_cm"]) == (87.5, 176)


def test_nothing_measured_or_same_value_changes_nothing(client, auth, patient, brouillon):
    for mesures in ({"poids_kg": None}, {"poids_kg": 84}):
        c = brouillon(**mesures)
        r = client.post(f"/api/consultations/{c['id']}/validate", headers=auth).json()
        assert r["status"] == "validated" and r["dossier_mis_a_jour"] == []
    assert dossier(client, auth, patient)["poids_kg"] == 84
    autre = client.get(f"/api/consultations/{c['id']}", headers=auth).json()
    assert autre["dossier_mis_a_jour"] == []  # seulement dans la réponse de la validation


def test_out_of_bounds_measure_is_refused_by_the_correction(client, auth, brouillon):
    c = brouillon()
    cr = {**c["compte_rendu"], "mesures": {"poids_kg": 880, "taille_cm": None}}
    r = client.patch(f"/api/consultations/{c['id']}", json={"compte_rendu": cr, "ordonnance": c["ordonnance"]},
                     headers=auth)
    assert r.status_code == 422
