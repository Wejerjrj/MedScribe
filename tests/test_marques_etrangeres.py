"""Step 12.10d: a brand from another country ("Doliprane" said by a French-speaking doctor in Israel).

Jarvis adds nothing by itself: the tool refuses, gives it the molecule under the Israeli registry's name, the suggestion at
the same dose and the duplicate it would create; it adds only after the doctor's "yes".
Step 13.5a (owner's choice): the French list (BDPM) is kept ONLY for that, frozen: no more French autocompletion or checks,
no more updates.
"""

import os
from pathlib import Path

import pytest

from app.routers import medicaments
from app.routers.medicaments import MarqueEtrangere, marque_etrangere
from tests.conftest import text_reply, texte_systeme
from tests.test_doublons import brouillon_acamol, noms_ordonnance  # noqa: F401 (fixture)
from tests.test_jarvis import chat, jarvis_appelle
from tests.test_jarvis_patients import resultat_outil
from tests.test_medicaments_israel import auth_il  # noqa: F401 (fixture)

# ---------- The brand and its molecule in the Israeli registry ----------

@pytest.mark.parametrize("nom, molecules, origine", [
    ("Doliprane 1 g", ["Paracetamol"], ["Paracétamol"]),
    ("Dafalgan", ["Paracetamol"], ["Paracétamol"]),
    ("Spifen 400 mg", ["Ibuprofen"], ["Ibuprofène"]),  # "ibuprofène" -> "Ibuprofen"
    ("Clamoxyl 1 g", ["Amoxicillin"], ["Amoxicilline"]),  # « amoxicilline » -> « Amoxicillin »
    ("Kardégic 75 mg", ["Acetylsalicylic acid"], ["Acide acétylsalicylique"]),
    ("Ixprim", ["Paracetamol", "Tramadol"], ["Paracétamol", "Tramadol"]),
    ("Spasfon", [], ["Phloroglucinol"]),  # not in the Israeli registry
])
def test_french_brand_and_its_molecule_in_the_registry(nom, molecules, origine):
    assert marque_etrangere(nom) == MarqueEtrangere("France", molecules, origine)


@pytest.mark.parametrize("nom", [
    "Acamol 500 mg",  # sold in Israel: nothing foreign
    "Paracétamol",  # registry molecule, even written the French way
    "Zorglubine 10 mg",  # inconnu partout
    "Source", "Médicaments",  # words of the French list's header
    "",
])
def test_not_a_foreign_brand(nom):
    assert marque_etrangere(nom) is None


def test_the_french_list_is_frozen_and_only_used_for_foreign_brands():
    """No more update script; the file says what it is; never French autocompletion."""
    france = medicaments.ETRANGERES["France"]
    entete = Path(france.fichier).read_text(encoding="utf-8")[:2000]
    assert entete.startswith("# Source : BDPM") and "figée" in entete and "maj_bdpm" not in entete
    assert not france.index and france.debuts_de_noms
    assert not os.path.exists(os.path.join(medicaments.DOSSIER_DATA, "maj_bdpm.py"))


# ---------- Jarvis's tools: nothing written, a suggestion to make to the doctor ----------

def test_foreign_brand_is_not_added_and_jarvis_gets_a_proposal(client, auth_il, brouillon_acamol, claude):  # noqa: F811
    patient, cid = brouillon_acamol
    jarvis_appelle(claude, "ajouter_medicament", patient_id=patient["id"], nom="Doliprane 1 g",
                   posologie="3 fois par jour")
    chat(client, auth_il)
    resultat = resultat_outil(claude)
    assert resultat["is_error"]
    assert noms_ordonnance(client, auth_il, cid) == ["Acamol 500 mg", "Nurofen 200 mg"]  # nothing added
    contenu = resultat["content"]
    assert "registre israélien" in contenu and "vendu en France" in contenu
    assert "« Paracetamol 1 g »" in contenu and "accord" in contenu
    # The suggestion would create a duplicate with Acamol: 1.5 g + 3 g a day.
    assert "Paracetamol en double" in contenu and "Acamol 500 mg + Paracetamol 1 g" in contenu
    assert "4,5 g par jour" in contenu


def test_proposal_without_duplicate_says_nothing_about_one(client, auth_il, brouillon_acamol, claude):  # noqa: F811
    patient, _cid = brouillon_acamol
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
    # The Nurofen would be replaced: the duplicate is computed with Acamol alone ("if pain" dose unreadable).
    assert "« Paracetamol 500 mg »" in resultat["content"] and "Acamol 500 mg + Paracetamol 500 mg" in resultat[
        "content"] and "dose totale" in resultat["content"] and "Nurofen 200 mg +" not in resultat["content"]



# ---------- Instruction: translating a molecule's language yes, replacing a brand no ----------

def test_jarvis_is_told_to_ask_before_replacing_a_foreign_brand(client, auth_il, claude):  # noqa: F811
    claude.replies.append(text_reply("Bonjour."))
    chat(client, auth_il, "Bonjour")
    systeme = texte_systeme(claude.requests[0])
    assert "Doliprane" in systeme and "ne remplace jamais" in systeme.casefold() and "accord" in systeme

