"""Phase 10 : les mains de Jarvis sur les dossiers patients.

10.1 — créer un patient : uniquement ce que le médecin a dit (rien d'inventé : ni date, ni allergie, ni sexe déduit du
prénom) ; un homonyme existant bloque la création tant que le médecin n'a pas confirmé qu'il s'agit d'une autre
personne ; mêmes contrôles que le formulaire ; journalisé.
"""

import pytest

from app import llm
from tests.conftest import make_doctor
from tests.test_jarvis import appel_outil, chat, jarvis_appelle, journal, tour_outils, tour_texte

PAUL = {"nom": "Martin", "prenom": "Paul", "date_naissance": "1980-03-03", "sexe": "", "allergies": "Pénicilline",
        "antecedents": "", "traitements_fond": "", "confirmer_homonyme": False}


def resultat_outil(claude) -> dict:
    """Ce que Claude a reçu en retour de l'outil."""
    return claude.last["body"]["messages"][-1]["content"][0]


def patients(client, auth) -> list[dict]:
    return client.get("/api/patients", headers=auth).json()


def test_tool_is_offered_and_strict(client, auth, claude):
    claude.replies.append(tour_texte("Bonjour"))
    chat(client, auth, "Bonjour")
    outil = next(o for o in claude.last["body"]["tools"] if o["name"] == "creer_patient")
    assert outil["strict"] is True
    assert set(outil["input_schema"]["required"]) == set(PAUL)


def test_jarvis_creates_a_patient(client, auth, claude):
    jarvis_appelle(claude, "creer_patient", **PAUL)
    r = chat(client, auth, "Crée Paul Martin, né le 3 mars 1980, allergique à la pénicilline")
    (cree,) = patients(client, auth)
    assert (cree["nom"], cree["prenom"], cree["date_naissance"]) == ("Martin", "Paul", "1980-03-03")
    dossier = client.get(f"/api/patients/{cree['id']}", headers=auth).json()
    assert dossier["allergies"] == "Pénicilline" and dossier["sexe"] is None and dossier["antecedents"] is None
    assert r["status"] == "action" and r["action"] == "creer_patient" and r["payload"]["patient_id"] == cree["id"]
    assert ("jarvis_creer_patient", "patient", cree["id"]) in [
        (a["action"], a["entity"], a["entity_id"]) for a in journal(client, auth)]


def test_unknown_values_stay_empty(client, auth, claude):
    jarvis_appelle(claude, "creer_patient", **{**PAUL, "date_naissance": "", "allergies": "  "})
    chat(client, auth, "Crée un dossier pour Paul Martin")
    (cree,) = patients(client, auth)
    dossier = client.get(f"/api/patients/{cree['id']}", headers=auth).json()
    assert dossier["date_naissance"] is None and dossier["allergies"] is None


def test_homonym_blocks_creation_until_confirmed(client, auth, claude):
    client.post("/api/patients", json={"nom": "MARTIN", "prenom": "paul", "date_naissance": "1955-01-20"}, headers=auth)
    jarvis_appelle(claude, "creer_patient", **PAUL)
    chat(client, auth, "Crée Paul Martin")
    assert len(patients(client, auth)) == 1  # rien créé
    retour = resultat_outil(claude)
    assert not retour.get("is_error") and "existe déjà" in retour["content"] and "20/01/1955" in retour["content"]
    # Le médecin confirme : c'est une autre personne.
    jarvis_appelle(claude, "creer_patient", **{**PAUL, "confirmer_homonyme": True})
    chat(client, auth, "Oui, c'est un autre Paul Martin, crée-le")
    assert len(patients(client, auth)) == 2


def test_other_doctors_patients_are_not_homonyms(client, auth, claude):
    autre = make_doctor(client, "autre@example.com")
    client.post("/api/patients", json={"nom": "Martin", "prenom": "Paul"}, headers=autre)
    jarvis_appelle(claude, "creer_patient", **PAUL)
    chat(client, auth, "Crée Paul Martin")
    assert len(patients(client, auth)) == 1  # le Paul Martin d'un autre cabinet n'empêche rien
    retour = resultat_outil(claude)
    assert not retour.get("is_error") and "existe déjà" not in retour["content"]


@pytest.mark.parametrize("modif", [{"date_naissance": "03/03/1980"}, {"date_naissance": "2999-01-01"}, {"sexe": "X"},
                                   {"nom": ""}], ids=["format_date", "futur", "sexe", "sans_nom"])
def test_invalid_values_are_refused(client, auth, claude, modif):
    claude.replies += [tour_outils(appel_outil("creer_patient", **{**PAUL, **modif})), tour_texte("Erreur.")]
    chat(client, auth, "Crée-le")
    assert patients(client, auth) == [] and resultat_outil(claude)["is_error"]


def test_created_patient_is_in_jarvis_context_for_the_next_action(client, auth, claude):
    """Créer puis enchaîner (ex. « crée-le et ajoute du Doliprane ») : Claude reçoit l'ID du dossier créé."""
    jarvis_appelle(claude, "creer_patient", **PAUL)
    chat(client, auth, "Crée Paul Martin")
    (cree,) = patients(client, auth)
    assert f"ID {cree['id']}" in claude.requests[-1]["body"]["messages"][-1]["content"][0]["content"]


def test_rule_forbids_inventing_values():
    assert "invente" in llm.JARVIS_TOOLS[[o["name"] for o in llm.JARVIS_TOOLS].index("creer_patient")]["description"]
