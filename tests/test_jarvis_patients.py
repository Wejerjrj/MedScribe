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


# ---------- 10.2 : mettre à jour le dossier ----------
# Ajouter complète sans rien effacer ; remplacer (donc retirer / effacer) un élément médical (allergies, antécédents,
# traitements de fond) n'est appliqué qu'après la confirmation du médecin, via PATCH /api/patients/{id}/dossier.

@pytest.fixture
def alice(client, auth) -> dict:
    return client.post("/api/patients", json={"nom": "Durand", "prenom": "Alice", "allergies": "Pénicilline"},
                       headers=auth).json()


def dossier(client, auth, pid) -> dict:
    return client.get(f"/api/patients/{pid}", headers=auth).json()


def modifier(claude, pid, champ, operation, valeur):
    jarvis_appelle(claude, "modifier_dossier", patient_id=pid, champ=champ, operation=operation, valeur=valeur)


def test_update_tool_is_offered_and_strict(client, auth, claude):
    claude.replies.append(tour_texte("Bonjour"))
    chat(client, auth, "Bonjour")
    outil = next(o for o in claude.last["body"]["tools"] if o["name"] == "modifier_dossier")
    assert outil["strict"] is True and set(outil["input_schema"]["required"]) == {"patient_id", "champ", "operation", "valeur"}


def test_adding_an_allergy_keeps_the_others(client, auth, alice, claude):
    modifier(claude, alice["id"], "allergies", "ajouter", "Aspirine (œdème)")
    r = chat(client, auth, "Alice Durand est aussi allergique à l'aspirine")
    assert dossier(client, auth, alice["id"])["allergies"] == "Pénicilline ; Aspirine (œdème)"
    assert r["status"] == "action" and r["action"] == "modifier_dossier"
    assert r["payload"] == {"patient_id": alice["id"], "champ": "allergies"}
    assert ("jarvis_modifier_dossier", "patient", alice["id"]) in [
        (a["action"], a["entity"], a["entity_id"]) for a in journal(client, auth)]


def test_adding_twice_does_not_duplicate(client, auth, alice, claude):
    modifier(claude, alice["id"], "allergies", "ajouter", "pénicilline")
    chat(client, auth, "Elle est allergique à la pénicilline")
    assert dossier(client, auth, alice["id"])["allergies"] == "Pénicilline"
    assert "déjà" in resultat_outil(claude)["content"].lower()


def test_adding_to_an_empty_field(client, auth, alice, claude):
    modifier(claude, alice["id"], "traitements_fond", "ajouter", "Kardegic 75 mg le matin")
    chat(client, auth, "Elle prend du Kardegic")
    assert dossier(client, auth, alice["id"])["traitements_fond"] == "Kardegic 75 mg le matin"


@pytest.mark.parametrize("champ,valeur", [("allergies", ""), ("allergies", "Aspirine"), ("antecedents", "Asthme"),
                                          ("traitements_fond", "Rien")], ids=["effacer", "remplacer", "antecedents",
                                                                              "traitements"])
def test_replacing_medical_text_needs_confirmation(client, auth, alice, claude, champ, valeur):
    avant = dossier(client, auth, alice["id"])
    modifier(claude, alice["id"], champ, "remplacer", valeur)
    r = chat(client, auth, "Corrige son dossier")
    assert dossier(client, auth, alice["id"]) == avant  # rien n'a changé
    assert r["status"] == "confirmation" and r["action"] == "modifier_dossier"
    assert r["payload"]["champ"] == champ and r["payload"]["avant"] == avant[champ]
    assert r["payload"]["apres"] == (valeur or None) and r["payload"]["patient_id"] == alice["id"]
    assert ("jarvis_propose_modif_dossier", "patient", alice["id"]) in [
        (a["action"], a["entity"], a["entity_id"]) for a in journal(client, auth)]


def test_confirmed_change_goes_through_the_audited_route(client, auth, alice):
    r = client.patch(f"/api/patients/{alice['id']}/dossier", json={"champ": "allergies", "valeur": None}, headers=auth)
    assert r.status_code == 200 and r.json()["allergies"] is None
    assert ("update", "patient", alice["id"]) in [(a["action"], a["entity"], a["entity_id"]) for a in journal(client, auth)]


@pytest.mark.parametrize("corps", [{"champ": "nom", "valeur": "X"}, {"champ": "poids_kg", "valeur": "lourd"},
                                   {"champ": "groupe_sanguin", "valeur": "Z+"}], ids=["champ_interdit", "poids", "groupe"])
def test_confirmation_route_checks_its_input(client, auth, alice, corps):
    assert client.patch(f"/api/patients/{alice['id']}/dossier", json=corps, headers=auth).status_code == 422


def test_confirmation_route_is_private(client, alice):
    autre = make_doctor(client, "autre@example.com")
    r = client.patch(f"/api/patients/{alice['id']}/dossier", json={"champ": "allergies", "valeur": None}, headers=autre)
    assert r.status_code == 404


@pytest.mark.parametrize("champ,valeur,attendu", [("poids_kg", "82,5", 82.5), ("taille_cm", "176 cm", 176),
                                                  ("groupe_sanguin", "O+", "O+"),
                                                  ("medecin_traitant", "Dr Lemoine", "Dr Lemoine")])
def test_simple_values_are_updated_directly(client, auth, alice, claude, champ, valeur, attendu):
    modifier(claude, alice["id"], champ, "remplacer", valeur)
    chat(client, auth, "Note-le")
    assert dossier(client, auth, alice["id"])[champ] == attendu


@pytest.mark.parametrize("champ,operation,valeur", [("poids_kg", "remplacer", "lourd"),
                                                    ("groupe_sanguin", "remplacer", "Z+"),
                                                    ("poids_kg", "ajouter", "82"), ("nom", "remplacer", "X")],
                         ids=["poids", "groupe", "ajouter_un_nombre", "champ_interdit"])
def test_invalid_updates_are_refused(client, auth, alice, claude, champ, operation, valeur):
    avant = dossier(client, auth, alice["id"])
    claude.replies += [tour_outils(appel_outil("modifier_dossier", patient_id=alice["id"], champ=champ,
                                               operation=operation, valeur=valeur)), tour_texte("Erreur.")]
    chat(client, auth, "Note-le")
    assert dossier(client, auth, alice["id"]) == avant and resultat_outil(claude)["is_error"]


def test_update_on_another_doctors_patient_is_refused(client, alice, claude):
    autre = make_doctor(client, "autre@example.com")
    modifier(claude, alice["id"], "allergies", "ajouter", "Aspirine")
    chat(client, autre, "Ajoute une allergie")
    assert resultat_outil(claude)["is_error"] and "Durand" not in resultat_outil(claude)["content"]


def test_french_elision_in_messages():
    assert llm.de("Alice Durand") == "d'Alice Durand" and llm.de("Jean Dupont") == "de Jean Dupont"
    assert llm.de("Hélène Petit") == "d'Hélène Petit" and llm.de("Émile Roux") == "d'Émile Roux"
