"""Étape 10.8 : recherche dans la patientèle (« mes patients sous metformine », « qui n'est pas venu depuis 6 mois »).

Les données médicales sont chiffrées en base : le serveur déchiffre les dossiers DU médecin et cherche dedans
(accents et majuscules ignorés). Seuls les dossiers permanents et les consultations VALIDÉES comptent ; jamais les
brouillons, les archives ni les patients d'un autre médecin. Résultat compact (où le terme a été trouvé), 30 au plus.
"""

from datetime import UTC, datetime, timedelta

import pytest

from app.database import SessionLocal
from app.models import Consultation
from tests.conftest import TEXTE, make_doctor
from tests.test_jarvis import appel_outil, chat, jarvis_appelle, journal, tour_outils, tour_texte
from tests.test_jarvis_patients import resultat_outil

CRITERES = {"terme": "", "champ": "tout", "sans_visite_depuis_jours": 0}


def creer(client, auth, nom, prenom, **dossier) -> int:
    return client.post("/api/patients", json={"nom": nom, "prenom": prenom, **dossier}, headers=auth).json()["id"]


def consultation(client, auth, pid, consentement, valider=True, il_y_a_jours=0, **ordo) -> int:
    cid = client.post(f"/api/patients/{pid}/consultations/text", json={**TEXTE, "consentement": consentement},
                      headers=auth).json()["id"]
    if ordo:
        c = client.get(f"/api/consultations/{cid}", headers=auth).json()
        client.patch(f"/api/consultations/{cid}", headers=auth,
                     json={"compte_rendu": c["compte_rendu"], "ordonnance": {**c["ordonnance"], **ordo}})
    if valider:
        client.post(f"/api/consultations/{cid}/validate", headers=auth)
        with SessionLocal() as db:
            c = db.get(Consultation, cid)
            c.validated_at = c.created_at = datetime.now(UTC) - timedelta(days=il_y_a_jours)
            db.commit()
    return cid


def rechercher(client, auth, claude, **criteres) -> tuple[str, dict]:
    jarvis_appelle(claude, "rechercher_patientele", **{**CRITERES, **criteres})
    r = chat(client, auth, "Cherche")
    return resultat_outil(claude)["content"], r


@pytest.fixture
def cabinet(client, auth, fake_llm) -> dict:
    ids = {
        "paul": creer(client, auth, "Martin", "Paul", traitements_fond="Metformine 1000 mg matin et soir"),
        "marie": creer(client, auth, "Durand", "Marie", allergies="Pénicilline (urticaire)"),
        "luc": creer(client, auth, "Petit", "Luc", antecedents="Asthme"),
        "zoe": creer(client, auth, "Roux", "Zoé"),
    }
    consultation(client, auth, ids["marie"], "Marie Durand", il_y_a_jours=200,
                 medicaments=[{"nom": "Metformine 500 mg", "posologie": "1 matin"}])
    consultation(client, auth, ids["luc"], "Luc Petit", il_y_a_jours=10)
    consultation(client, auth, ids["zoe"], "Zoé Roux", valider=False,  # brouillon : ne compte pas
                 medicaments=[{"nom": "Metformine 850 mg", "posologie": "midi"}])
    return ids


def test_tool_is_offered(client, auth, claude):
    claude.replies.append(tour_texte("Bonjour"))
    chat(client, auth, "Bonjour")
    outil = next(o for o in claude.last["body"]["tools"] if o["name"] == "rechercher_patientele")
    assert set(outil["input_schema"]["required"]) == set(CRITERES)  # lecture seule : non strict (test_jarvis)


def test_search_a_treatment_in_records_and_validated_consultations(client, auth, claude, cabinet):
    texte, r = rechercher(client, auth, claude, terme="metformine", champ="traitements")
    assert "Paul MARTIN" in texte and "Marie DURAND" in texte and "Zoé ROUX" not in texte  # brouillon ignoré
    assert "traitements de fond" in texte and "Metformine 500 mg" in texte  # où le terme a été trouvé
    assert r["action"] == "resultats_patients"
    assert sorted(p["id"] for p in r["payload"]["patients"]) == sorted([cabinet["paul"], cabinet["marie"]])


def test_search_ignores_accents_and_case(client, auth, claude, cabinet):
    texte, _ = rechercher(client, auth, claude, terme="PENICILLINE", champ="allergies")
    assert "Marie DURAND" in texte and "Paul MARTIN" not in texte


def test_field_restriction(client, auth, claude, cabinet):
    texte, _ = rechercher(client, auth, claude, terme="metformine", champ="allergies")
    assert "Aucun patient" in texte


def test_search_in_diagnostics(client, auth, claude, cabinet):
    texte, _ = rechercher(client, auth, claude, terme="bronchite", champ="diagnostics")
    assert "Marie DURAND" in texte and "Luc PETIT" in texte  # « Bronchite virale » (consultations validées)


def test_patients_not_seen_for_a_while(client, auth, claude, cabinet):
    texte, _ = rechercher(client, auth, claude, sans_visite_depuis_jours=180)
    assert "Marie DURAND" in texte and "Luc PETIT" not in texte  # vue il y a 10 jours
    assert "Paul MARTIN" not in texte  # jamais vu en consultation validée : pas « perdu de vue »


def test_criteria_combine(client, auth, claude, cabinet):
    texte, _ = rechercher(client, auth, claude, terme="metformine", champ="tout", sans_visite_depuis_jours=180)
    assert "Marie DURAND" in texte and "Paul MARTIN" not in texte


def test_a_criterion_is_required(client, auth, claude):
    claude.replies += [tour_outils(appel_outil("rechercher_patientele", **CRITERES)), tour_texte("?")]
    chat(client, auth, "Cherche")
    assert resultat_outil(claude)["is_error"]


def test_archived_and_other_doctors_patients_are_excluded(client, auth, claude, cabinet):
    consultation(client, auth, cabinet["paul"], "Paul Martin")
    client.delete(f"/api/patients/{cabinet['paul']}", headers=auth)  # consultation validée : archivé
    autre = make_doctor(client, "autre@example.com")
    creer(client, autre, "Bernard", "Louis", traitements_fond="Metformine")
    texte, _ = rechercher(client, auth, claude, terme="metformine")
    assert "Paul MARTIN" not in texte and "Louis BERNARD" not in texte and "Marie DURAND" in texte


def test_results_are_capped(client, auth, claude, monkeypatch):
    from app import llm

    monkeypatch.setattr(llm, "PATIENTELE_MAX", 2)
    for i in range(3):
        creer(client, auth, f"Patient{i}", "Test", antecedents="Hypertension")
    texte, r = rechercher(client, auth, claude, terme="hypertension")
    assert "3 patients" in texte and "les 2 premiers" in texte and len(r["payload"]["patients"]) == 2


def test_search_is_traced(client, auth, claude, cabinet):
    rechercher(client, auth, claude, terme="asthme")
    assert "jarvis_recherche_patientele" in [a["action"] for a in journal(client, auth)]
