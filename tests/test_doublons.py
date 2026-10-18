"""Étape 12.10c : la même molécule deux fois sur l'ordonnance (Acamol + Paracetamol, Doliprane + Dafalgan).

Les deux bases officielles gardent la composition de chaque médicament ; l'alerte du brouillon et les outils de
Jarvis signalent le doublon avec la dose totale par jour quand elle se lit sans doute.
"""

import json
from datetime import date

import pytest

from app import doublons, llm
from app.data import maj_bdpm, maj_israel
from app.i18n import t
from app.routers.medicaments import substances
from app.schemas import CompteRendu, Extraction, Extrait, Medicament, Ordonnance
from tests.conftest import CONSENTEMENT, text_reply
from tests.test_bdpm import fichier, ligne
from tests.test_jarvis import chat, jarvis_appelle
from tests.test_jarvis_patients import resultat_outil
from tests.test_medicaments_israel import auth_il, fiche, reponse  # noqa: F401 (fixture)

# ---------- France : composition tirée de la BDPM ----------

def ligne_cis(cis: str, nom: str, statut: str = "Autorisation active") -> str:
    colonnes = ligne(nom, statut).split("\t")
    return "\t".join([cis, *colonnes[1:]])


def ligne_compo(cis: str, substance: str, nature: str = "SA", liaison: str = "1", dosage: str = "500 mg") -> str:
    """Une ligne au format CIS_COMPO_bdpm.txt (8 colonnes) : nature SA (substance active) ou FT (fraction
    thérapeutique, la molécule qui agit), reliées par le numéro de liaison."""
    return "\t".join([cis, "comprimé", "01234", substance, dosage, "un comprimé", nature, liaison])


@pytest.fixture
def bdpm_peu_exigeante(monkeypatch):
    monkeypatch.setattr(maj_bdpm, "MINIMUM_NOMS", 1)


def test_french_composition_uses_the_therapeutic_fraction_and_drops_salts(bdpm_peu_exigeante):
    cis = fichier(ligne_cis("1", "DOLIPRANE 1000 mg, comprimé"),
                  ligne_cis("2", "AUGMENTIN 1 g/125 mg, poudre"),
                  ligne_cis("3", "IXPRIM 37,5 mg/325 mg, comprimé"),
                  ligne_cis("4", "TOPALGIC 50 mg, gélule"),
                  ligne_cis("5", "MEDIATOR 150 mg, comprimé", "Autorisation retirée"))
    compo = fichier(ligne_compo("1", "PARACÉTAMOL"),
                    ligne_compo("2", "AMOXICILLINE TRIHYDRATÉE"), ligne_compo("2", "AMOXICILLINE ANHYDRE", "FT"),
                    ligne_compo("2", "CLAVULANATE DE POTASSIUM", liaison="2"),
                    ligne_compo("2", "ACIDE CLAVULANIQUE", "FT", "2"),
                    ligne_compo("3", "PARACÉTAMOL", liaison="2"), ligne_compo("3", "CHLORHYDRATE DE TRAMADOL"),
                    ligne_compo("4", "TRAMADOL (CHLORHYDRATE DE)"),
                    ligne_compo("5", "BENFLUOREX"))
    assert maj_bdpm.extraire_compositions(cis, compo) == {
        "DOLIPRANE 1000 mg": ["PARACÉTAMOL"],
        "AUGMENTIN 1 g/125 mg": ["ACIDE CLAVULANIQUE", "AMOXICILLINE"],
        "IXPRIM 37": ["PARACÉTAMOL", "TRAMADOL"],  # nom coupé à la virgule, comme la liste des noms
        "TOPALGIC 50 mg": ["TRAMADOL"],
    }  # le Mediator (retiré) n'est pas dans la liste


@pytest.mark.parametrize("substance, attendu", [
    ("ACÉTYLSALICYLIQUE (ACIDE)", "ACIDE ACÉTYLSALICYLIQUE"),  # Aspirine Upsa : nom écrit à l'envers
    ("CLAVULANIQUE (ACIDE)", "ACIDE CLAVULANIQUE"),
    ("AMILORIDE (CHLORHYDRATE D') ANHYDRE", "AMILORIDE"),
    ("IBUPROFÈNE SODIQUE DIHYDRATÉ", "IBUPROFÈNE"),
    ("LÉVOTHYROXINE SODIQUE", "LÉVOTHYROXINE"),
    ("CHLORURE DE SODIUM", "CHLORURE DE SODIUM"),  # un sel minéral n'est pas une molécule à « nettoyer »
    ("IMMUNOGLOBULINE HUMAINE NORMALE (PLASMATIQUE)", "IMMUNOGLOBULINE HUMAINE NORMALE (PLASMATIQUE)"),
])
def test_french_substance_names_are_brought_back_to_the_molecule(substance, attendu):
    assert maj_bdpm.molecule(substance) == attendu


def test_same_name_in_two_forms_keeps_only_the_shared_molecules(bdpm_peu_exigeante):
    cis = fichier(ligne_cis("1", "DOLIPRANE 500 mg, comprimé"), ligne_cis("2", "DOLIPRANE 500 mg, gélule"))
    compo = fichier(ligne_compo("1", "PARACÉTAMOL"), ligne_compo("2", "PARACÉTAMOL"),
                    ligne_compo("2", "ACIDE ASCORBIQUE", liaison="2"))
    assert maj_bdpm.extraire_compositions(cis, compo) == {"DOLIPRANE 500 mg": ["PARACÉTAMOL"]}


@pytest.mark.parametrize("compo, motif", [
    (b"<!DOCTYPE html><html>404</html>", "HTML"),
    (fichier("1\tcomprimé\tPARACÉTAMOL"), "colonnes"),
])
def test_suspicious_composition_file_is_refused(compo, motif, bdpm_peu_exigeante):
    with pytest.raises(maj_bdpm.FichierInvalide, match=motif):
        maj_bdpm.extraire_compositions(fichier(ligne_cis("1", "DOLIPRANE 1000 mg, comprimé")), compo)


def test_composition_file_for_too_few_drugs_is_refused():
    with pytest.raises(maj_bdpm.FichierInvalide, match="composition"):
        maj_bdpm.extraire_compositions(fichier(ligne_cis("1", "DOLIPRANE 1000 mg, comprimé")),
                                       fichier(ligne_compo("1", "PARACÉTAMOL")))


def test_refused_composition_file_leaves_the_list_untouched(tmp_path, capsys, bdpm_peu_exigeante):
    avant = maj_bdpm.CIBLE.read_bytes()
    cis, compo = tmp_path / "CIS_bdpm.txt", tmp_path / "CIS_COMPO_bdpm.txt"
    cis.write_bytes(fichier(ligne_cis("1", "DOLIPRANE 1000 mg, comprimé")))
    compo.write_bytes(b"<html>erreur</html>")
    assert maj_bdpm.main(["--fichier", str(cis), "--compo", str(compo)]) == 1
    assert maj_bdpm.CIBLE.read_bytes() == avant and "refusé" in capsys.readouterr().err


def test_written_list_carries_the_composition_after_a_tab(tmp_path):
    cible = tmp_path / "medicaments.txt"
    maj_bdpm.ecrire(["DOLIPRANE 1000 mg", "IXPRIM 37,5 mg/325 mg", "SANS COMPO"], cible,
                    {"DOLIPRANE 1000 mg": ["PARACÉTAMOL"], "IXPRIM 37,5 mg/325 mg": ["PARACÉTAMOL", "TRAMADOL"]})
    lignes = cible.read_text(encoding="utf-8").splitlines()
    assert "CIS_COMPO_bdpm.txt" in lignes[0]
    assert lignes[-3:] == ["DOLIPRANE 1000 mg\tPARACÉTAMOL", "IXPRIM 37,5 mg/325 mg\tPARACÉTAMOL + TRAMADOL",
                           "SANS COMPO"]


def lignes_livrees(cible) -> list[str]:
    return [x for x in cible.read_text(encoding="utf-8").splitlines() if x and not x.startswith("#")]


def test_the_shipped_french_list_knows_the_composition_of_almost_every_drug():
    lignes = lignes_livrees(maj_bdpm.CIBLE)
    avec = [x for x in lignes if "\t" in x]
    assert len(lignes) >= maj_bdpm.MINIMUM_NOMS and len(avec) >= 0.95 * len(lignes)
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

@pytest.mark.parametrize("nom, pays, attendu", [
    ("Doliprane 1000 mg", "FR", {"paracetamol"}),
    ("Dafalgan", "FR", {"paracetamol"}),
    ("Paracétamol 500 mg", "FR", {"paracetamol"}),
    ("Ixprim", "FR", {"paracetamol", "tramadol"}),
    ("Augmentin 1 g", "FR", {"amoxicilline", "acide clavulanique"}),
    ("Amoxicilline 500 mg", "FR", {"amoxicilline"}),
    ("Advil", "FR", {"ibuprofene"}),
    ("Acamol 500 mg", "IL", {"paracetamol"}),  # « Acamol Focus » (avec de l'aspirine) ne compte pas
    ("אקמול", "IL", {"paracetamol"}),
    ("Paracetamol 1 g", "IL", {"paracetamol"}),
    ("Nurofen", "IL", {"ibuprofen"}),
    ("Optalgin", "IL", {"dipyrone"}),
    ("Augmentin 875 mg", "IL", {"amoxicillin", "clavulanic acid"}),
])
def test_molecules_of_a_prescribed_name(nom, pays, attendu):
    assert set(substances(nom, pays)) == attendu


@pytest.mark.parametrize("nom, pays", [("Doliprane", "IL"), ("Acamol", "FR"), ("Truc inventé", "FR"), ("", "FR")])
def test_unknown_name_has_no_molecule(nom, pays):
    assert substances(nom, pays) == []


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
    trouves = doublons.doublons([med("Doliprane 1000 mg", "3 fois par jour"), med("Ibuprofène 400 mg"),
                                 med("Dafalgan 500 mg", "2 gélules 3 fois par jour")], "FR")
    assert [(d.molecule, d.noms, d.total_mg) for d in trouves] == [
        ("Paracétamol", ["Doliprane 1000 mg", "Dafalgan 500 mg"], 6000)]


def test_a_combination_counts_its_molecules_but_hides_an_unreadable_total():
    trouves = doublons.doublons([med("Ixprim", "1 comprimé 3 fois par jour"), med("Doliprane 1000 mg", "3 x/j")],
                                "FR")
    assert [(d.molecule, d.noms, d.total_mg) for d in trouves] == [("Paracétamol", ["Ixprim", "Doliprane 1000 mg"],
                                                                    None)]


@pytest.mark.parametrize("medicaments, pays", [
    ([med("Doliprane 1000 mg"), med("Ibuprofène 400 mg"), med("Amoxicilline 1 g")], "FR"),
    ([med("Acamol 500 mg"), med("Nurofen")], "IL"),
    ([med("Doliprane"), med("Acamol")], "IL"),  # Doliprane inconnu en Israël : pas de molécule, pas de doublon
    ([med("Doliprane 1000 mg")], "FR"),
    ([], "FR"),
])
def test_no_duplicate(medicaments, pays):
    assert doublons.doublons(medicaments, pays) == []


def test_the_same_line_written_twice_is_a_duplicate():
    assert len(doublons.doublons([med("Doliprane 1000 mg"), med("Doliprane 1000 mg")], "FR")) == 1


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
    assert llm.check_grounding(ex, "IL") == [
        t("serveur.alerte_doublon_molecule", molecule="Paracetamol", noms="Acamol 500 mg + Paracetamol 1 g",
          total="5 g")]


def test_draft_warns_about_a_duplicate_even_when_the_total_cannot_be_read():
    ex = extraction(Medicament(nom="Acamol 500 mg", posologie="si fièvre"),
                    Medicament(nom="Paracetamol 1 g", posologie="trois fois par jour"))
    assert llm.check_grounding(ex, "IL") == [
        t("serveur.alerte_doublon_molecule_sans_total", molecule="Paracetamol",
          noms="Acamol 500 mg + Paracetamol 1 g")]


def test_duplicate_warning_is_in_the_doctors_language():
    ex = extraction(Medicament(nom="Acamol 500 mg", posologie="jusqu'à 4 fois par jour"),
                    Medicament(nom="Paracetamol 1 g", posologie="trois fois par jour"))
    from app.i18n import langue_courante
    jeton = langue_courante.set("he")
    try:
        alertes = llm.check_grounding(ex, "IL")
    finally:
        langue_courante.reset(jeton)
    assert alertes == [t("serveur.alerte_doublon_molecule", "he", molecule="Paracetamol",
                         noms="Acamol 500 mg + Paracetamol 1 g", total="5 g")]
    assert alertes[0] != t("serveur.alerte_doublon_molecule", "fr", molecule="Paracetamol",
                           noms="Acamol 500 mg + Paracetamol 1 g", total="5 g")


def test_draft_without_duplicate_has_no_duplicate_warning():
    ex = extraction(Medicament(nom="Acamol 500 mg", posologie="jusqu'à 4 fois par jour"))
    assert llm.check_grounding(ex, "IL") == []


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
