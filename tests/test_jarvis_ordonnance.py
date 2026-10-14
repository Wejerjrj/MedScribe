"""Étape 10.3 : Jarvis tient l'ordonnance entière du brouillon (jamais d'une consultation validée).

retirer_medicament, modifier_medicament (base officielle revérifiée si le produit change), modifier_examens (atomique :
un examen à retirer introuvable = rien n'est modifié), ecrire_recommandations (compléter ou réécrire).
"""

import pytest

from tests.conftest import TEXTE, make_doctor
from tests.test_jarvis import appel_outil, chat, jarvis_appelle, journal, tour_outils, tour_texte
from tests.test_jarvis_patients import resultat_outil


@pytest.fixture
def brouillon(client, auth, patient, fake_llm) -> int:
    """Consultation en brouillon : ordonnance « Paracétamol 1 g — 3 fois par jour », sans examen ni recommandation."""
    return client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth).json()["id"]

NOUVEAUX_OUTILS = {"retirer_medicament": {"patient_id", "nom"},
                   "modifier_medicament": {"patient_id", "nom_actuel", "nouveau_nom", "nouvelle_posologie"},
                   "modifier_examens": {"patient_id", "ajouter", "retirer"},
                   "ecrire_recommandations": {"patient_id", "operation", "texte"}}


def ordonnance(client, auth, cid) -> dict:
    return client.get(f"/api/consultations/{cid}", headers=auth).json()["ordonnance"]


def preparer(client, auth, cid, **ordo):
    c = client.get(f"/api/consultations/{cid}", headers=auth).json()
    client.patch(f"/api/consultations/{cid}", headers=auth,
                 json={"compte_rendu": c["compte_rendu"], "ordonnance": {**c["ordonnance"], **ordo}})


def echec(client, auth, claude, outil, **arguments):
    """Jarvis appelle l'outil, qui refuse : Claude reçoit une erreur et conclut."""
    claude.replies += [tour_outils(appel_outil(outil, **arguments)), tour_texte("Impossible.")]
    return chat(client, auth, "Fais-le")


def test_new_tools_are_offered_and_strict(client, auth, claude):
    claude.replies.append(tour_texte("Bonjour"))
    chat(client, auth, "Bonjour")
    outils = {o["name"]: o for o in claude.last["body"]["tools"]}
    for nom, requis in NOUVEAUX_OUTILS.items():
        assert outils[nom]["strict"] is True and set(outils[nom]["input_schema"]["required"]) == requis


# ---------- Médicaments ----------

def test_remove_a_medication(client, auth, patient, brouillon, claude):
    jarvis_appelle(claude, "retirer_medicament", patient_id=patient["id"], nom="paracétamol")
    r = chat(client, auth, "Retire le paracétamol")
    assert ordonnance(client, auth, brouillon)["medicaments"] == []
    assert r["action"] == "retirer_medicament" and r["payload"] == {"patient_id": patient["id"], "nom": "Paracétamol 1 g"}
    assert ("jarvis_retirer_medicament", "consultation", brouillon) in [
        (a["action"], a["entity"], a["entity_id"]) for a in journal(client, auth)]


def test_unknown_medication_is_reported(client, auth, patient, brouillon, claude):
    echec(client, auth, claude, "retirer_medicament", patient_id=patient["id"], nom="Amoxicilline")
    assert len(ordonnance(client, auth, brouillon)["medicaments"]) == 1
    retour = resultat_outil(claude)
    assert retour["is_error"] and "Paracétamol 1 g" in retour["content"]  # Claude voit ce qu'il y a vraiment


def test_ambiguous_medication_asks_which_one(client, auth, patient, brouillon, claude):
    preparer(client, auth, brouillon, medicaments=[{"nom": "Paracétamol 1 g", "posologie": "matin"},
                                                    {"nom": "Paracétamol 500 mg", "posologie": "soir"}])
    echec(client, auth, claude, "retirer_medicament", patient_id=patient["id"], nom="paracétamol")
    assert len(ordonnance(client, auth, brouillon)["medicaments"]) == 2
    contenu = resultat_outil(claude)["content"]
    assert "Paracétamol 1 g" in contenu and "Paracétamol 500 mg" in contenu


def test_change_dosage_instructions(client, auth, patient, brouillon, claude):
    jarvis_appelle(claude, "modifier_medicament", patient_id=patient["id"], nom_actuel="paracétamol", nouveau_nom="",
                   nouvelle_posologie="1 comprimé matin et soir pendant 5 jours")
    r = chat(client, auth, "Passe le paracétamol à matin et soir")
    assert ordonnance(client, auth, brouillon)["medicaments"] == [
        {"nom": "Paracétamol 1 g", "posologie": "1 comprimé matin et soir pendant 5 jours"}]
    assert r["payload"] == {"patient_id": patient["id"], "ancien": "Paracétamol 1 g", "nom": "Paracétamol 1 g",
                            "posologie": "1 comprimé matin et soir pendant 5 jours"}


def test_change_product_is_checked_against_the_official_base(client, auth, patient, brouillon, claude):
    jarvis_appelle(claude, "modifier_medicament", patient_id=patient["id"], nom_actuel="paracétamol",
                   nouveau_nom="Doliprane 500 mg", nouvelle_posologie="")
    chat(client, auth, "Remplace par du Doliprane 500")
    assert ordonnance(client, auth, brouillon)["medicaments"] == [
        {"nom": "Doliprane 500 mg", "posologie": "3 fois par jour"}]
    echec(client, auth, claude, "modifier_medicament", patient_id=patient["id"], nom_actuel="doliprane",
          nouveau_nom="Médicamentinventé 20 mg", nouvelle_posologie="")
    assert ordonnance(client, auth, brouillon)["medicaments"][0]["nom"] == "Doliprane 500 mg"
    assert "base officielle" in resultat_outil(claude)["content"]


def test_change_with_nothing_to_change_is_refused(client, auth, patient, brouillon, claude):
    echec(client, auth, claude, "modifier_medicament", patient_id=patient["id"], nom_actuel="paracétamol",
          nouveau_nom="", nouvelle_posologie="")
    assert resultat_outil(claude)["is_error"]


# ---------- Examens ----------

def test_add_and_remove_exams(client, auth, patient, brouillon, claude):
    jarvis_appelle(claude, "modifier_examens", patient_id=patient["id"], ajouter=["NFS", "CRP", " "], retirer=[])
    r = chat(client, auth, "Demande une NFS et une CRP")
    assert ordonnance(client, auth, brouillon)["examens_a_realiser"] == ["NFS", "CRP"]
    assert r["payload"] == {"patient_id": patient["id"], "ajoutes": ["NFS", "CRP"], "retires": []}
    jarvis_appelle(claude, "modifier_examens", patient_id=patient["id"], ajouter=["crp", "Radio du thorax"],
                   retirer=["nfs"])
    chat(client, auth, "Retire la NFS, ajoute une radio")
    assert ordonnance(client, auth, brouillon)["examens_a_realiser"] == ["CRP", "Radio du thorax"]  # doublon ignoré


def test_removing_an_unknown_exam_changes_nothing(client, auth, patient, brouillon, claude):
    preparer(client, auth, brouillon, examens_a_realiser=["NFS"])
    echec(client, auth, claude, "modifier_examens", patient_id=patient["id"], ajouter=["CRP"], retirer=["Scanner"])
    assert ordonnance(client, auth, brouillon)["examens_a_realiser"] == ["NFS"]  # pas d'ajout partiel
    assert "NFS" in resultat_outil(claude)["content"]


def test_exam_list_is_capped(client, auth, patient, brouillon, claude):
    echec(client, auth, claude, "modifier_examens", patient_id=patient["id"],
          ajouter=[f"Examen {i}" for i in range(31)], retirer=[])
    assert ordonnance(client, auth, brouillon)["examens_a_realiser"] == []


# ---------- Recommandations ----------

def test_recommendations_add_then_replace(client, auth, patient, brouillon, claude):
    jarvis_appelle(claude, "ecrire_recommandations", patient_id=patient["id"], operation="ajouter",
                   texte="Repos 3 jours.")
    chat(client, auth, "Ajoute repos")
    jarvis_appelle(claude, "ecrire_recommandations", patient_id=patient["id"], operation="ajouter",
                   texte="Bien s'hydrater.")
    r = chat(client, auth, "Et l'hydratation")
    assert ordonnance(client, auth, brouillon)["recommandations_generales"] == "Repos 3 jours.\nBien s'hydrater."
    assert r["payload"] == {"patient_id": patient["id"], "texte": "Repos 3 jours.\nBien s'hydrater."}
    jarvis_appelle(claude, "ecrire_recommandations", patient_id=patient["id"], operation="remplacer", texte="Repos.")
    chat(client, auth, "Réécris : repos")
    assert ordonnance(client, auth, brouillon)["recommandations_generales"] == "Repos."


def test_recommendations_are_capped(client, auth, patient, brouillon, claude):
    echec(client, auth, claude, "ecrire_recommandations", patient_id=patient["id"], operation="remplacer",
          texte="x" * 4001)
    assert ordonnance(client, auth, brouillon)["recommandations_generales"] == ""


# ---------- Périmètre ----------

@pytest.mark.parametrize("outil,arguments", [
    ("retirer_medicament", {"nom": "paracétamol"}),
    ("modifier_examens", {"ajouter": ["NFS"], "retirer": []}),
    ("ecrire_recommandations", {"operation": "ajouter", "texte": "Repos."}),
], ids=["retirer", "examens", "recommandations"])
def test_validated_consultation_is_never_touched(client, auth, patient, brouillon, claude, outil, arguments):
    client.post(f"/api/consultations/{brouillon}/validate", headers=auth)
    avant = ordonnance(client, auth, brouillon)
    echec(client, auth, claude, outil, patient_id=patient["id"], **arguments)
    assert ordonnance(client, auth, brouillon) == avant and "brouillon" in resultat_outil(claude)["content"]


def test_other_doctors_draft_is_refused(client, patient, brouillon, claude):
    pirate = make_doctor(client, "pirate@example.com")
    echec(client, pirate, claude, "retirer_medicament", patient_id=patient["id"], nom="paracétamol")
    assert resultat_outil(claude)["is_error"] and "Dupont" not in resultat_outil(claude)["content"]
