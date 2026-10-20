"""Étape 12.10d : une marque d'un autre pays (« Doliprane » dit par un médecin francophone en Israël).

Jarvis n'ajoute rien de lui-même : l'outil refuse, lui donne la molécule sous le nom du registre israélien, la
proposition à la même dose et le doublon qu'elle créerait ; il n'ajoute qu'après le « oui » du médecin.
Étape 13.5a (choix du propriétaire) : la liste française (BDPM) est gardée SEULEMENT pour cela, figée : plus
d'autocomplétion ni de contrôle français, plus de mise à jour.
"""

import os

import pytest

from app.routers import medicaments
from app.routers.medicaments import MarqueEtrangere, marque_etrangere
from tests.conftest import text_reply, texte_systeme
from tests.test_doublons import brouillon_acamol, noms_ordonnance  # noqa: F401 (fixture)
from tests.test_jarvis import chat, jarvis_appelle
from tests.test_jarvis_patients import resultat_outil
from tests.test_medicaments_israel import auth_il  # noqa: F401 (fixture)

# ---------- La marque et sa molécule dans le registre israélien ----------

@pytest.mark.parametrize("nom, molecules, origine", [
    ("Doliprane 1 g", ["Paracetamol"], ["Paracétamol"]),
    ("Dafalgan", ["Paracetamol"], ["Paracétamol"]),
    ("Spifen 400 mg", ["Ibuprofen"], ["Ibuprofène"]),  # « ibuprofène » -> « Ibuprofen »
    ("Clamoxyl 1 g", ["Amoxicillin"], ["Amoxicilline"]),  # « amoxicilline » -> « Amoxicillin »
    ("Kardégic 75 mg", ["Acetylsalicylic acid"], ["Acide acétylsalicylique"]),
    ("Ixprim", ["Paracetamol", "Tramadol"], ["Paracétamol", "Tramadol"]),
    ("Spasfon", [], ["Phloroglucinol"]),  # absent du registre israélien
])
def test_french_brand_and_its_molecule_in_the_registry(nom, molecules, origine):
    assert marque_etrangere(nom) == MarqueEtrangere("France", molecules, origine)


@pytest.mark.parametrize("nom", [
    "Acamol 500 mg",  # vendu en Israël : rien d'étranger
    "Paracétamol",  # molécule du registre, même écrite à la française
    "Zorglubine 10 mg",  # inconnu partout
    "Source", "Médicaments",  # mots de l'en-tête de la liste française
    "",
])
def test_not_a_foreign_brand(nom):
    assert marque_etrangere(nom) is None


def test_the_french_list_is_frozen_and_only_used_for_foreign_brands():
    """Plus de script de mise à jour ; le fichier dit ce qu'il est ; jamais d'autocomplétion française."""
    france = medicaments.ETRANGERES["France"]
    entete = open(france.fichier, encoding="utf-8").read(2000)
    assert entete.startswith("# Source : BDPM") and "figée" in entete and "maj_bdpm" not in entete
    assert not france.index and france.debuts_de_noms
    assert not os.path.exists(os.path.join(medicaments.DOSSIER_DATA, "maj_bdpm.py"))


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
    assert "registre israélien" in contenu and "vendu en France" in contenu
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


def test_an_old_french_account_gets_the_same_refusal(client, auth_fr, claude):
    """13.5a : le registre israélien vaut pour tous les comptes (les comptes « FR » passent en Israël en 13.5d)."""
    patient = client.post("/api/patients", json={"nom": "Martin", "prenom": "Paul"}, headers=auth_fr).json()
    client.post(f"/api/patients/{patient['id']}/consultations/manuelle", json={"raison": "refus"}, headers=auth_fr)
    jarvis_appelle(claude, "ajouter_medicament", patient_id=patient["id"], nom="Doliprane 500 mg", posologie="3/j")
    chat(client, auth_fr)
    resultat = resultat_outil(claude)
    assert resultat["is_error"] and "registre israélien" in resultat["content"]
    assert "« Paracetamol 500 mg »" in resultat["content"]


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



# ---------- Consigne : traduire la langue d'une molécule oui, remplacer une marque non ----------

def test_jarvis_is_told_to_ask_before_replacing_a_foreign_brand(client, auth_il, claude):  # noqa: F811
    claude.replies.append(text_reply("Bonjour."))
    chat(client, auth_il, "Bonjour")
    systeme = texte_systeme(claude.requests[0])
    assert "Doliprane" in systeme and "ne remplace jamais" in systeme.casefold() and "accord" in systeme

