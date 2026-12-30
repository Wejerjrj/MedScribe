"""Step 7.2: the (permanent) patient record is separate from the (one-off) consultation.

The record carries the identity (including sex and ת״ז; no more French NIR since 13.5c) and the lasting medical information:
allergies (separate from the history), history, long-term treatments, weight, height, blood group, attending doctor. The
report keeps only the day's consultation (no more duplicate "history" field). The AI, the pharmacological check and Jarvis
read the record.
"""

import sqlite3

import pytest

from app import llm, pdf
from app.database import SessionLocal
from app.models import Consultation
from tests.conftest import TEXTE, texte_systeme
from tests.test_jarvis import chat, historique_renvoye, jarvis_appelle, tour_texte

DOSSIER = {
    "nom": "Martin", "prenom": "Paul", "date_naissance": "1951-02-10", "sexe": "M",
    "numero_identite": "039337423", "caisse_maladie": "clalit", "allergies": "Pénicilline (urticaire en 2019)",
    "antecedents": "Diabète de type 2", "traitements_fond": "Metformine 1000 mg matin et soir",
    "poids_kg": 82.5, "taille_cm": 176, "groupe_sanguin": "A+", "medecin_traitant": "Dr Lemoine (Paris 11e)",
}


def creer(client, auth, **modifs):
    return client.post("/api/patients", json={**DOSSIER, **modifs}, headers=auth)


# ---------- The record ----------

def test_full_record_is_stored_and_returned(client, auth):
    r = creer(client, auth)
    assert r.status_code == 201, r.text
    p = client.get(f"/api/patients/{r.json()['id']}", headers=auth).json()
    for champ, valeur in DOSSIER.items():
        assert p[champ] == valeur, champ


def test_record_fields_are_optional(client, auth):
    p = client.post("/api/patients", json={"nom": "Petit", "prenom": "Zoé"}, headers=auth).json()
    assert p["allergies"] is None and p["numero_identite"] is None and p["poids_kg"] is None


def test_french_social_security_number_is_no_longer_kept(client, auth):
    """13.5c: the NIR is no longer asked for or returned; sent by an old screen, it is ignored. 13.5d: no more column to
    keep it in."""
    from app.models import Patient

    r = creer(client, auth, numero_secu="1 51 02 46 102 043 25")
    assert r.status_code == 201 and "numero_secu" not in r.json()
    assert "numero_secu" not in Patient.__table__.columns


@pytest.mark.parametrize("champ,valeur", [("sexe", "Z"), ("groupe_sanguin", "C+"), ("poids_kg", 0), ("poids_kg", 600),
                                          ("taille_cm", 10), ("taille_cm", 300), ("allergies", "x" * 4001)],
                         ids=lambda v: str(v)[:12])
def test_record_values_are_checked(client, auth, champ, valeur):
    assert creer(client, auth, **{champ: valeur}).status_code == 422


def test_record_can_be_updated(client, auth):
    pid = creer(client, auth).json()["id"]
    r = client.put(f"/api/patients/{pid}", json={**DOSSIER, "poids_kg": 79, "allergies": None}, headers=auth)
    assert r.status_code == 200
    p = client.get(f"/api/patients/{pid}", headers=auth).json()
    assert p["poids_kg"] == 79 and p["allergies"] is None


def test_medical_record_is_encrypted_at_rest(client, auth):
    creer(client, auth)
    from app.database import engine

    ligne = sqlite3.connect(engine.url.database).execute(
        "select numero_identite, allergies, traitements_fond, poids_kg, taille_cm, groupe_sanguin, medecin_traitant "
        "from patients").fetchone()
    for clair, stocke in zip(("039337423", "Pénicilline", "Metformine", "82.5", "176", "A+", "Lemoine"), ligne,
                             strict=True):
        assert clair not in stocke


def test_export_includes_the_full_record(client, auth):
    pid = creer(client, auth).json()["id"]
    exporte = client.get(f"/api/patients/{pid}/export", headers=auth).json()["patient"]
    assert exporte["allergies"] == DOSSIER["allergies"] and exporte["numero_identite"] == "039337423"
    assert "numero_secu" not in exporte


# ---------- The AI reads the record ----------

def test_dossier_medical_summary():
    from types import SimpleNamespace as NS

    p = NS(allergies="Pénicilline", antecedents="Diabète", traitements_fond=None)
    assert llm.dossier_medical(p) == ("Allergies : Pénicilline. Antécédents : Diabète. "
                                     "Traitements de fond : non renseignés.")
    vide = NS(allergies=None, antecedents=None, traitements_fond=None)
    assert llm.dossier_medical(vide) == ""


def test_pharmaco_audit_reads_allergies_and_treatments_from_the_record(client, auth, fake_llm, monkeypatch):
    recu = []
    monkeypatch.setattr(llm.pharmaco, "audit_pharmacologique", lambda ordonnance, dossier, langue="fr": recu.append(dossier))
    pid = creer(client, auth).json()["id"]
    client.post(f"/api/patients/{pid}/consultations/text", json={**TEXTE, "consentement": "Paul Martin"}, headers=auth)
    assert "Allergies : Pénicilline" in recu[0] and "Metformine" in recu[0] and "Diabète" in recu[0]


def test_jarvis_sees_allergies_of_the_displayed_patient(client, auth, claude):
    pid = creer(client, auth).json()["id"]
    claude.replies.append(tour_texte("OK"))
    client.post("/api/copilot/chat", json={"message": "Prescris de l'amoxicilline", "patient_id": pid}, headers=auth)
    assert "Allergies : Pénicilline (urticaire en 2019)" in texte_systeme(claude.last)
    assert "Metformine" in texte_systeme(claude.last)


def test_jarvis_search_and_history_include_the_record(client, auth, claude):
    pid = creer(client, auth).json()["id"]
    jarvis_appelle(claude, "rechercher_patient_par_nom", recherche="Paul Martin")
    chat(client, auth, "Moxypen pour Paul Martin")
    assert "Allergies : Pénicilline" in claude.last["body"]["messages"][-1]["content"][0]["content"]
    jarvis_appelle(claude, "consulter_historique", patient_id=pid)
    chat(client, auth, "Historique ?")
    assert "Allergies : Pénicilline" in historique_renvoye(claude)["content"]


# ---------- The consultation keeps only that day ----------

def test_report_no_longer_has_a_history_field(client, auth, patient, fake_llm):
    assert "historique_medical" not in llm.EXTRACTION_SCHEMA["$defs"]["CompteRendu"]["properties"]  # the AI's schema
    cid = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth).json()["id"]
    assert client.get(f"/api/consultations/{cid}", headers=auth).json()["compte_rendu"]["historique_medical"] is None
    with SessionLocal() as db:
        assert "historique_medical" not in db.get(Consultation, cid).compte_rendu


def test_legacy_validated_report_keeps_its_history_section(client, auth, patient, fake_llm, monkeypatch):
    """A consultation validated BEFORE step 7.2 must not lose what was validated (text, PDF)."""
    cid = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth).json()["id"]
    client.post(f"/api/consultations/{cid}/validate", headers=auth)
    with SessionLocal() as db:
        c = db.get(Consultation, cid)
        c.compte_rendu = {**c.compte_rendu, "historique_medical": "Asthme dans l'enfance"}
        db.commit()
    assert client.get(f"/api/consultations/{cid}", headers=auth).json()["compte_rendu"]["historique_medical"] == \
        "Asthme dans l'enfance"
    textes = []
    original = pdf._p
    monkeypatch.setattr(pdf, "_p", lambda text, style: textes.append(pdf._sans_marques(text)) or original(text, style))
    client.get(f"/api/consultations/{cid}/pdf?kind=cr", headers=auth)
    assert "Asthme dans l'enfance" in textes


def test_new_report_pdf_has_no_history_section(client, auth, patient, fake_llm, monkeypatch):
    cid = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth).json()["id"]
    client.post(f"/api/consultations/{cid}/validate", headers=auth)
    textes = []
    original = pdf._p
    monkeypatch.setattr(pdf, "_p", lambda text, style: textes.append(pdf._sans_marques(text)) or original(text, style))
    client.get(f"/api/consultations/{cid}/pdf?kind=cr", headers=auth)
    assert "Antécédents" not in textes


# ---------- Step 8.2: the patient list carries only what it shows ----------

def test_patient_list_only_carries_what_the_menu_shows(client, auth):
    creer(client, auth)
    (patient,) = client.get("/api/patients", headers=auth).json()
    assert set(patient) == {"id", "nom", "prenom", "date_naissance", "sexe"}  # neither allergies, nor social security number, nor address
    complet = client.get(f"/api/patients/{patient['id']}", headers=auth).json()
    assert complet["allergies"] == DOSSIER["allergies"]  # the full record stays available on opening



@pytest.mark.parametrize("date_naissance", ["2999-01-01", "1850-06-01"], ids=["futur", "trop_ancienne"])
def test_birth_date_must_be_plausible(client, auth, date_naissance):
    assert creer(client, auth, date_naissance=date_naissance).status_code == 422
