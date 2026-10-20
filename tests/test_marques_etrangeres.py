"""Étape 12.10d : une marque d'un autre pays (« Doliprane » dans un cabinet israélien).

Jarvis n'ajoute rien de lui-même : l'outil refuse, lui donne la molécule sous le nom de la base du cabinet, la
proposition à la même dose et le doublon qu'elle créerait ; il n'ajoute qu'après le « oui » du médecin.
"""

import pytest

from app import llm
from app.routers.medicaments import MarqueEtrangere, marque_etrangere
from tests.conftest import text_reply, texte_systeme
from tests.test_doublons import brouillon_acamol, noms_ordonnance  # noqa: F401 (fixture)
from tests.test_jarvis import chat, jarvis_appelle
from tests.test_jarvis_patients import resultat_outil
from tests.test_medicaments_israel import auth_il  # noqa: F401 (fixture)

# ---------- La marque et sa molécule dans la base du cabinet ----------

@pytest.mark.parametrize("nom, molecules", [
    ("Doliprane 1 g", ["Paracetamol"]),
    ("Dafalgan", ["Paracetamol"]),
    ("Spifen 400 mg", ["Ibuprofen"]),  # « ibuprofène » -> « Ibuprofen »
    ("Clamoxyl 1 g", ["Amoxicillin"]),  # « amoxicilline » -> « Amoxicillin »
    ("Kardégic 75 mg", ["Acetylsalicylic acid"]),  # « acide acétylsalicylique »
    ("Ixprim", ["Paracetamol", "Tramadol"]),
    ("Spasfon", []),  # phloroglucinol : absent du registre israélien
])
def test_french_brand_in_an_israeli_practice(nom, molecules):
    assert marque_etrangere(nom, "IL") == MarqueEtrangere("FR", molecules)


@pytest.mark.parametrize("nom, molecules", [
    ("Acamol 500 mg", ["Paracétamol"]),
    ("Moxypen", ["Amoxicilline"]),
    ("Micropirin", ["Acide acétylsalicylique"]),
    ("Optalgin", []),  # dipyrone (métamizole) : pas vendue en France
])
def test_israeli_brand_in_a_french_practice(nom, molecules):
    assert marque_etrangere(nom, "FR") == MarqueEtrangere("IL", molecules)


@pytest.mark.parametrize("nom, pays", [
    ("Acamol 500 mg", "IL"),  # vendu dans le pays du cabinet : rien d'étranger
    ("Doliprane", "FR"),
    ("Zorglubine 10 mg", "IL"),  # inconnu partout
    ("Zorglubine 10 mg", "FR"),
])
def test_not_a_foreign_brand(nom, pays):
    assert marque_etrangere(nom, pays) is None


# ---------- Outils de Jarvis : rien d'écrit, une proposition à faire au médecin ----------

def test_foreign_brand_is_not_added_and_jarvis_gets_a_proposal(client, auth_il, brouillon_acamol, claude):  # noqa: F811
    patient, cid = brouillon_acamol
    jarvis_appelle(claude, "ajouter_medicament", patient_id=patient["id"], nom="Doliprane 1 g",
                   posologie="3 fois par jour")
    chat(client, auth_il)
    resultat = resultat_outil(claude)
    assert resultat["is_error"]
    assert noms_ordonnance(client, auth_il, cid) == ["Acamol 500 mg", "Nurofen 200 mg"]  # rien d'ajouté
    contenu = resultat["content"]
    assert "base officielle" in contenu and "France" in contenu and "Israël" in contenu
    assert "« Paracetamol 1 g »" in contenu and "accord" in contenu
    # La proposition créerait un doublon avec l'Acamol : 1,5 g + 3 g par jour.
    assert "Paracetamol en double" in contenu and "Acamol 500 mg + Paracetamol 1 g" in contenu
    assert "4,5 g par jour" in contenu


def test_proposal_without_duplicate_says_nothing_about_one(client, auth_il, brouillon_acamol, claude):  # noqa: F811
    patient, cid = brouillon_acamol
    jarvis_appelle(claude, "ajouter_medicament", patient_id=patient["id"], nom="Clamoxyl 1 g", posologie="2 x/j")
    chat(client, auth_il)
    contenu = resultat_outil(claude)["content"]
    assert "« Amoxicillin 1 g »" in contenu and "double" not in contenu


def test_foreign_brand_without_equivalent(client, auth_il, brouillon_acamol, claude):  # noqa: F811
    patient, cid = brouillon_acamol
    jarvis_appelle(claude, "ajouter_medicament", patient_id=patient["id"], nom="Spasfon", posologie="2 x/j")
    chat(client, auth_il)
    resultat = resultat_outil(claude)
    assert resultat["is_error"] and noms_ordonnance(client, auth_il, cid) == ["Acamol 500 mg", "Nurofen 200 mg"]
    assert "Phloroglucinol" in resultat["content"] and "aucun équivalent" in resultat["content"]


def test_unknown_name_keeps_the_usual_refusal(client, auth_il, brouillon_acamol, claude):  # noqa: F811
    patient, _ = brouillon_acamol
    jarvis_appelle(claude, "ajouter_medicament", patient_id=patient["id"], nom="Zorglubine 10 mg", posologie="1/j")
    chat(client, auth_il)
    resultat = resultat_outil(claude)
    assert resultat["is_error"] and "vérifier le nom" in resultat["content"] and "France" not in resultat["content"]


def test_change_to_a_foreign_brand_is_refused_with_a_proposal(client, auth_il, brouillon_acamol, claude):  # noqa: F811
    patient, cid = brouillon_acamol
    jarvis_appelle(claude, "modifier_medicament", patient_id=patient["id"], nom_actuel="Nurofen",
                   nouveau_nom="Doliprane 500 mg", nouvelle_posologie="si douleur")
    chat(client, auth_il)
    resultat = resultat_outil(claude)
    assert resultat["is_error"] and noms_ordonnance(client, auth_il, cid) == ["Acamol 500 mg", "Nurofen 200 mg"]
    # Le Nurofen serait remplacé : le doublon se calcule avec l'Acamol seul (dose « si douleur » illisible).
    assert "« Paracetamol 500 mg »" in resultat["content"] and "Acamol 500 mg + Paracetamol 500 mg" in resultat[
        "content"] and "dose totale" in resultat["content"] and "Nurofen 200 mg +" not in resultat["content"]


def test_israeli_brand_in_a_french_practice_gets_the_french_name(client, auth_fr, claude):
    auth = auth_fr
    patient = client.post("/api/patients", json={"nom": "Martin", "prenom": "Paul"}, headers=auth).json()
    client.post(f"/api/patients/{patient['id']}/consultations/manuelle", json={"raison": "refus"}, headers=auth)
    jarvis_appelle(claude, "ajouter_medicament", patient_id=patient["id"], nom="Acamol 500 mg", posologie="3/j")
    chat(client, auth)
    resultat = resultat_outil(claude)
    assert resultat["is_error"] and "Israël" in resultat["content"] and "« Paracétamol 500 mg »" in resultat["content"]


# ---------- Consigne : traduire la langue d'une molécule oui, remplacer une marque non ----------

def test_jarvis_is_told_to_ask_before_replacing_a_foreign_brand(client, auth_il, claude):  # noqa: F811
    claude.replies.append(text_reply("Bonjour."))
    chat(client, auth_il, "Bonjour")
    systeme = texte_systeme(claude.requests[0])
    assert "Doliprane" in systeme and "ne remplace jamais" in systeme.casefold() and "accord" in systeme


def test_french_practice_prompt_and_shared_rules_are_unchanged():
    assert "Doliprane" not in llm.JARVIS_REGLES and "israélien" not in llm.JARVIS_REGLES
