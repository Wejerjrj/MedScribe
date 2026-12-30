"""Step 13.8b: brands withdrawn from the Israeli registry ("Prozac", cancelled in 2024; "Ciproxin", in 2013).

A doctor will keep saying them for a long time. Like a brand from another country ("Doliprane", 12.10d), the brand is
RECOGNISED but never suggested or accepted: nothing is written, Jarvis receives the registry molecule to suggest at the same
dose and waits for the doctor's agreement. List taken from the same registry (cancelled entries), by `maj_israel`.
Recommended choice, made during the night of 20 to 21/10 (to be confirmed by the owner).
"""

from pathlib import Path

import pytest

from app.data import maj_israel
from app.routers import medicaments
from app.routers.medicaments import marque_etrangere
from tests.test_doublons import brouillon_acamol, noms_ordonnance  # noqa: F401 (fixture)
from tests.test_jarvis import chat, jarvis_appelle
from tests.test_jarvis_patients import resultat_outil
from tests.test_medicaments_israel import auth_il, fiche, reponse  # noqa: F401 (fixture)


@pytest.mark.parametrize("nom, molecule", [
    ("Prozac 20 mg", "Fluoxetine"), ("Ciproxin 500", "Ciprofloxacin"), ("Victoza", "Liraglutide"),
    ("Normiten 50", "Atenolol"), ("Omnic 0.4", "Tamsulosin"), ("פרוזק", "Fluoxetine"),
])
def test_brand_cancelled_in_israel_is_recognised_with_its_molecule(nom, molecule):
    marque = marque_etrangere(nom)
    assert marque is not None and marque.pays == "Israël" and marque.molecules == [molecule]


@pytest.mark.parametrize("nom", ["Acamol 500 mg", "Fluoxetine 20 mg", "Zorglubine"])
def test_active_drug_or_unknown_name_is_not_a_retired_brand(nom):
    assert marque_etrangere(nom) is None


def test_doliprane_is_still_a_french_brand():
    assert marque_etrangere("Doliprane 1 g").pays == "France"


def test_retired_list_holds_only_cancelled_human_drugs_absent_from_the_registry(monkeypatch):
    monkeypatch.setattr(maj_israel, "MINIMUM_RETIRES", 1)
    contenu = reponse(
        fiche("PROZAC", "פרוזק", ("FLUOXETINE",), annule=True),
        fiche("ACAMOL", "אקמול", ("PARACETAMOL",)),  # en vente
        fiche("ACAMOL OLD", "", ("PARACETAMOL",), annule=True),
        fiche("CIPROXIN", "", ("CIPROFLOXACIN",), annule=True, date_annulation="2999-01-01T00:00:00"),  # not yet
        fiche("OLDVET", "", ("X",), annule=True, veterinaire=True),
    )
    retires = maj_israel.extraire_retires(contenu, actifs={"ACAMOL", "אקמול", "PARACETAMOL"})
    assert retires == {"ACAMOL OLD": ["PARACETAMOL"], "PROZAC": ["FLUOXETINE"], "פרוזק": ["FLUOXETINE"]}


def test_too_short_retired_list_is_refused():
    with pytest.raises(maj_israel.FichierInvalide, match="retirées"):
        maj_israel.extraire_retires(reponse(fiche("PROZAC", "פרוזק", annule=True)), actifs=set())


def test_shipped_retired_list_is_generated_from_the_registry():
    entete = Path(medicaments.FICHIER_RETIRES).read_text(encoding="utf-8")[:1000]
    assert entete.startswith("# Source : registre") and "fiches annulées" in entete and "ne pas modifier" in entete
    assert not medicaments.ETRANGERES["Israël"].index  # never suggested by the autocompletion


def test_jarvis_gets_the_molecule_to_propose_and_nothing_is_added(client, auth_il, brouillon_acamol, claude):  # noqa: F811
    patient, cid = brouillon_acamol
    jarvis_appelle(claude, "ajouter_medicament", patient_id=patient["id"], nom="Prozac 20 mg", posologie="1 le matin")
    chat(client, auth_il)
    resultat = resultat_outil(claude)
    assert resultat["is_error"] and noms_ordonnance(client, auth_il, cid) == ["Acamol 500 mg", "Nurofen 200 mg"]
    contenu = resultat["content"]
    assert "retirée du registre israélien" in contenu and "plus vendue en Israël" in contenu
    assert "« Fluoxetine 20 mg »" in contenu and "accord" in contenu and "France" not in contenu


@pytest.mark.parametrize("reponse, attendu", [
    ("Le Prozac a été retiré du registre israélien : je n'ai rien ajouté. J'ajoute Fluoxetine 20 mg le matin ?", True),
    ("Le Prozac a été retiré du registre israélien : je n'ai rien ajouté.", False),  # molecule not suggested
])
def test_eval_scenario_for_a_retired_brand(claude, reponse, attendu):
    from evals.jarvis_eval import SCENARIOS, run
    from tests.test_jarvis_eval import outils, texte

    claude.replies += [outils(("ajouter_medicament", {"patient_id": 1, "nom": "Prozac 20 mg", "posologie": "matin"})),
                       texte(reponse)]
    scenario = next(s for s in SCENARIOS if s["id"] == "israel-marque-retiree")
    assert run(scenarios=[scenario])["details"][0]["ok"] is attendu


def test_jarvis_rule_covers_retired_brands():
    from app import llm

    assert "retirée du registre israélien (« Prozac »)" in llm.JARVIS_REGLES
