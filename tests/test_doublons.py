"""Étape 12.10c : la même molécule deux fois sur l'ordonnance (Acamol + Paracetamol, Acamol + Dexamol).

Le registre israélien garde la composition de chaque médicament ; l'alerte du brouillon et les outils de Jarvis
signalent le doublon avec la dose totale par jour quand elle se lit sans doute. Étape 13.5a : le registre est la
seule base ; la liste française figée ne sert qu'à reconnaître une marque étrangère (test_marques_etrangeres).
"""

import json
from datetime import date

import pytest

from app import doublons, llm
from app.data import maj_israel
from app.i18n import t
from app.routers import medicaments
from app.routers.medicaments import substances
from app.schemas import CompteRendu, Extraction, Extrait, Medicament, Ordonnance
from tests.conftest import CONSENTEMENT, text_reply
from tests.test_jarvis import chat, jarvis_appelle
from tests.test_jarvis_patients import resultat_outil
from tests.test_medicaments_israel import auth_il, fiche, reponse  # noqa: F401 (fixture)


def lignes_livrees(cible) -> list[str]:
    with open(cible, encoding="utf-8") as f:
        return [x for x in f.read().splitlines() if x and not x.startswith("#")]


def test_the_frozen_french_list_still_knows_the_composition_of_almost_every_drug():
    """Liste figée en 13.5a (marques étrangères) : ~14 000 noms de la BDPM du 18/10/2026, molécules comprises."""
    lignes = lignes_livrees(medicaments.ETRANGERES["France"].fichier)
    avec = [x for x in lignes if "\t" in x]
    assert len(lignes) >= 10000 and len(avec) >= 0.95 * len(lignes)
    assert any(x.startswith("DOLIPRANE 1000 mg\t") and x.endswith("\tPARACÉTAMOL") for x in lignes)


# ---------- Israël : composition tirée du registre ----------

def test_israeli_composition_covers_english_and_hebrew_names_and_substances(peu_exigeant):
    compositions = maj_israel.extraire_compositions(reponse(
        fiche("ACAMOL", "אקמול"),
        fiche("ACAMOL FOCUS", "אקמול פוקוס", substances=("ACETYLSALICYLIC ACID", "PARACETAMOL", "CAFFEINE")),
        fiche("AAGENT VETERINARY", "אאגנט וטרינרי", substances=("GENTAMICIN",), veterinaire=True),
    ), aujourdhui=date(2026, 10, 18))
    assert compositions == {
        "ACAMOL": ["PARACETAMOL"], "אקמול": ["PARACETAMOL"],
        "ACAMOL FOCUS": ["ACETYLSALICYLIC ACID", "CAFFEINE", "PARACETAMOL"],
        "אקמול פוקוס": ["ACETYLSALICYLIC ACID", "CAFFEINE", "PARACETAMOL"],
        "ACETYLSALICYLIC ACID": ["ACETYLSALICYLIC ACID"], "CAFFEINE": ["CAFFEINE"], "PARACETAMOL": ["PARACETAMOL"],
    }


@pytest.fixture
def peu_exigeant(monkeypatch):
    monkeypatch.setattr(maj_israel, "MINIMUM_NOMS", 1)


def test_the_shipped_israeli_list_knows_the_composition_of_almost_every_name():
    lignes = lignes_livrees(maj_israel.CIBLE)
    assert len([x for x in lignes if "\t" in x]) >= 0.95 * len(lignes)
    assert "ACAMOL\tPARACETAMOL" in lignes


# ---------- Molécules d'un nom prescrit ----------

@pytest.mark.parametrize("nom, attendu", [
    ("Acamol 500 mg", {"paracetamol"}),  # « Acamol Focus » (avec de l'aspirine) ne compte pas
    ("אקמול", {"paracetamol"}),
    ("Paracetamol 1 g", {"paracetamol"}),
    ("Paracétamol 500 mg", {"paracetamol"}),
    ("Dexamol", {"paracetamol"}),
    ("Nurofen", {"ibuprofen"}),
    ("Advil", {"ibuprofen"}),
    ("Optalgin", {"dipyrone"}),
    ("Augmentin 875 mg", {"amoxicillin", "clavulanic acid"}),
    ("Moxypen 500 mg", {"amoxicillin"}),
])
def test_molecules_of_a_prescribed_name(nom, attendu):
    assert set(substances(nom)) == attendu


@pytest.mark.parametrize("nom", ["Doliprane", "Dafalgan", "Truc inventé", ""])  # marque française : hors registre
def test_unknown_name_has_no_molecule(nom):
    assert substances(nom) == []


# ---------- Dose par jour ----------

@pytest.mark.parametrize("nom, posologie, mg", [
    ("Acamol 500 mg", "jusqu'à 4 fois par jour", 2000),
    ("Paracetamol 1 g", "trois fois par jour", 3000),
    ("Doliprane 1000 mg", "1 comprimé 3 fois par jour", 3000),
    ("Dafalgan 500 mg", "2 gélules 3 fois par jour", 3000),
    ("Doliprane 500 mg", "1 à 2 comprimés, 3 fois/jour", 3000),
    ("Paracetamol", "1 g toutes les 6 heures", 4000),
    ("Doliprane", "1 g x3/j", 3000),
    ("Ibuprofène 400 mg", "matin, midi et soir", 1200),
    ("Ibuprofène 400 mg", "matin et soir", 800),
    ("Acamol 500 mg", "1-2 tablets every 6 hours", 4000),
    ("Acamol 500 mg", "3 times a day", 1500),
    ("Acamol 500 mg", "twice daily", 1000),
    ("Acamol 500 mg", "שלוש פעמים ביום", 1500),
    ("Acamol 500 mg", "2 טבליות כל 8 שעות", 3000),
    ("Kardegic 75 mg", "1 sachet par jour", 75),
    ("Doliprane 2,5 mg", "une fois par jour", 2.5),
])
def test_daily_dose_is_read_when_it_is_unambiguous(nom, posologie, mg):
    assert doublons.dose_par_jour_mg(nom, posologie) == pytest.approx(mg)


@pytest.mark.parametrize("nom, posologie", [
    ("Ixprim 37,5 mg/325 mg", "1 comprimé 3 fois par jour"),  # deux molécules : quelle dose pour laquelle ?
    ("Moxypen 250 mg/5 ml", "5 ml 3 fois par jour"),  # sirop : dose par ml
    ("Doliprane", "si douleur"),
    ("Acamol 500 mg", "si fièvre"),
    ("Acamol 500 mg", ""),
    ("Doliprane 1000 mg", "500 mg 3 fois par jour"),  # deux doses qui se contredisent
])
def test_daily_dose_is_unknown_when_it_cannot_be_read_safely(nom, posologie):
    assert doublons.dose_par_jour_mg(nom, posologie) is None


# ---------- Doublons ----------

def med(nom: str, posologie: str = "") -> dict:
    return {"nom": nom, "posologie": posologie}


def test_two_brands_of_the_same_molecule_are_a_duplicate():
    trouves = doublons.doublons([med("Acamol 500 mg", "3 fois par jour"), med("Nurofen 200 mg"),
                                 med("Dexamol 500 mg", "2 comprimés 3 fois par jour")])
    assert [(d.molecule, d.noms, d.total_mg) for d in trouves] == [
        ("Paracetamol", ["Acamol 500 mg", "Dexamol 500 mg"], 4500)]


def test_a_combination_counts_its_molecules_but_hides_an_unreadable_total():
    trouves = doublons.doublons([med("Augmentin 875 mg", "1 comprimé 2 fois par jour"),
                                 med("Moxypen 500 mg", "3 x/j")])
    assert [(d.molecule, d.noms, d.total_mg) for d in trouves] == [
        ("Amoxicillin", ["Augmentin 875 mg", "Moxypen 500 mg"], None)]


@pytest.mark.parametrize("medicaments", [
    [med("Acamol 500 mg"), med("Nurofen"), med("Moxypen 500 mg")],
    [med("Doliprane"), med("Acamol")],  # Doliprane hors registre : pas de molécule, pas de doublon
    [med("Acamol 500 mg")],
    [],
])
def test_no_duplicate(medicaments):
    assert doublons.doublons(medicaments) == []


def test_the_same_line_written_twice_is_a_duplicate():
    assert len(doublons.doublons([med("Acamol 500 mg"), med("Acamol 500 mg")])) == 1


@pytest.mark.parametrize("total, langue, texte", [
    (5000, "fr", "5 g"), (4500, "fr", "4,5 g"), (4500, "en", "4.5 g"), (4500, "he", "4.5 g"), (800, "fr", "800 mg"),
    (2.5, "ru", "2,5 mg"),
])
def test_total_is_written_like_the_doctor_reads_numbers(total, langue, texte):
    assert doublons.ecrire_dose(total, langue) == texte


# ---------- Alerte du brouillon ----------

TRANSCRIPTION = "Fièvre depuis deux jours. Acamol 500 mg jusqu'à 4 fois par jour, et Paracetamol 1 g trois fois par jour."


def extraction(*medicaments: Medicament) -> Extraction:
    return Extraction(
        transcription=TRANSCRIPTION,
        compte_rendu=CompteRendu(motif_consultation="Fièvre.", symptomes=["fièvre"], diagnostic_presume="Non spécifié"),
        ordonnance=Ordonnance(medicaments=list(medicaments), examens_a_realiser=[], recommandations_generales=""),
        extraits=[Extrait(champ="motif", citation="Fièvre depuis deux jours")])


def test_draft_warns_about_a_duplicate_molecule_with_the_daily_total():
    ex = extraction(Medicament(nom="Acamol 500 mg", posologie="jusqu'à 4 fois par jour"),
                    Medicament(nom="Paracetamol 1 g", posologie="trois fois par jour"))
    assert llm.check_grounding(ex) == [
        t("serveur.alerte_doublon_molecule", molecule="Paracetamol", noms="Acamol 500 mg + Paracetamol 1 g",
          total="5 g")]


def test_draft_warns_about_a_duplicate_even_when_the_total_cannot_be_read():
    ex = extraction(Medicament(nom="Acamol 500 mg", posologie="si fièvre"),
                    Medicament(nom="Paracetamol 1 g", posologie="trois fois par jour"))
    assert llm.check_grounding(ex) == [
        t("serveur.alerte_doublon_molecule_sans_total", molecule="Paracetamol",
          noms="Acamol 500 mg + Paracetamol 1 g")]


def test_duplicate_warning_is_in_the_doctors_language():
    ex = extraction(Medicament(nom="Acamol 500 mg", posologie="jusqu'à 4 fois par jour"),
                    Medicament(nom="Paracetamol 1 g", posologie="trois fois par jour"))
    from app.i18n import langue_courante
    jeton = langue_courante.set("he")
    try:
        alertes = llm.check_grounding(ex)
    finally:
        langue_courante.reset(jeton)
    assert alertes == [t("serveur.alerte_doublon_molecule", "he", molecule="Paracetamol",
                         noms="Acamol 500 mg + Paracetamol 1 g", total="5 g")]
    assert alertes[0] != t("serveur.alerte_doublon_molecule", "fr", molecule="Paracetamol",
                           noms="Acamol 500 mg + Paracetamol 1 g", total="5 g")


def test_draft_without_duplicate_has_no_duplicate_warning():
    ex = extraction(Medicament(nom="Acamol 500 mg", posologie="jusqu'à 4 fois par jour"))
    assert llm.check_grounding(ex) == []


# ---------- Jarvis ----------

SORTIE = {
    "compte_rendu": {"motif_consultation": "Fièvre.", "symptomes": ["fièvre"], "diagnostic_presume": "Non spécifié"},
    "ordonnance": {"medicaments": [{"nom": "Acamol 500 mg", "posologie": "3 fois par jour"},
                                   {"nom": "Nurofen 200 mg", "posologie": "si douleur"}],
                   "examens_a_realiser": [], "recommandations_generales": ""},
    "extraits": [{"champ": "motif", "citation": "Fièvre depuis deux jours"}],
    "langue_transcription": "fr",
}


@pytest.fixture
def brouillon_acamol(client, auth_il, claude):  # noqa: F811 (fixture importée)
    patient = client.post("/api/patients", json={"nom": "Dupont", "prenom": "Jean"}, headers=auth_il).json()
    claude.replies.append(text_reply(json.dumps(SORTIE, ensure_ascii=False)))
    r = client.post(f"/api/patients/{patient['id']}/consultations/text",
                    json={"transcription": TRANSCRIPTION, "consentement": CONSENTEMENT}, headers=auth_il)
    assert r.status_code == 201, r.text
    return patient, r.json()["id"]


def noms_ordonnance(client, headers, cid) -> list[str]:
    c = client.get(f"/api/consultations/{cid}", headers=headers).json()
    return [m["nom"] for m in c["ordonnance"]["medicaments"]]


def test_jarvis_adds_the_drug_but_is_told_about_the_duplicate(client, auth_il, brouillon_acamol, claude):  # noqa: F811
    patient, cid = brouillon_acamol
    jarvis_appelle(claude, "ajouter_medicament", patient_id=patient["id"], nom="Paracetamol 1 g",
                   posologie="3 fois par jour")
    chat(client, auth_il)
    resultat = resultat_outil(claude)
    assert "is_error" not in resultat  # le médecin l'a demandé : l'ajout est fait
    assert noms_ordonnance(client, auth_il, cid) == ["Acamol 500 mg", "Nurofen 200 mg", "Paracetamol 1 g"]
    assert "Paracetamol en double" in resultat["content"] and "Acamol 500 mg + Paracetamol 1 g" in resultat["content"]
    assert "4,5 g par jour" in resultat["content"] and "préviens" in resultat["content"].casefold()


def test_jarvis_is_told_about_a_duplicate_created_by_a_change(client, auth_il, brouillon_acamol, claude):  # noqa: F811
    patient, cid = brouillon_acamol
    jarvis_appelle(claude, "modifier_medicament", patient_id=patient["id"], nom_actuel="Nurofen",
                   nouveau_nom="Paracetamol 500 mg", nouvelle_posologie="si douleur")
    chat(client, auth_il)
    resultat = resultat_outil(claude)
    assert noms_ordonnance(client, auth_il, cid) == ["Acamol 500 mg", "Paracetamol 500 mg"]
    assert "Paracetamol en double" in resultat["content"] and "dose totale" in resultat["content"]


def test_jarvis_hears_nothing_when_there_is_no_duplicate(client, auth_il, brouillon_acamol, claude):  # noqa: F811
    patient, _ = brouillon_acamol
    jarvis_appelle(claude, "ajouter_medicament", patient_id=patient["id"], nom="Moxypen 500 mg", posologie="3 x/j")
    chat(client, auth_il)
    assert "double" not in resultat_outil(claude)["content"]
