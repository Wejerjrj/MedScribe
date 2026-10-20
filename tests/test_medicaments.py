"""Étape 13.5a : le registre israélien est la SEULE base des médicaments (produit vendu en Israël seulement)."""

import pytest

from app.routers.medicaments import est_medicament_valide


@pytest.mark.parametrize("nom", [
    # Ce que dit réellement un médecin : marque ou molécule, avec ou sans dosage, accents et casse quelconques
    "Acamol", "acamol 500 mg", "Paracétamol", "Paracetamol 1 g", "PARACETAMOL 500mg",
    "Amoxicillin", "Amoxicillin 500 mg", "Ibuprofen 400 mg", "Metformin", "Augmentin", "Advil", "Xanax",
    "Ventolin spray", "Moxypen Forte 250 mg",  # mot en plus après un nom reconnu
    "Vitamin D", "Vitamin D3", "Codeine", "Insulin",
    "ACAMOL",  # libellé exact du registre
])
def test_real_drugs_are_recognised(nom):
    assert est_medicament_valide(nom)


@pytest.mark.parametrize("nom", [
    "Doliprane", "Dafalgan", "Spasfon", "Kardégic", "Ventoline spray",  # marques françaises : pas vendues en Israël
    "Amoxicilline",  # molécule écrite en français : le registre l'écrit « Amoxicillin »
    "Paracetamolix", "Acamolix 500 mg", "Xyzoline",  # inventés
    "Acid", "Acid inventix",  # mot générique seul ou suivi d'un mot inconnu
    "A",  # mot trop court
    "", "500 mg",  # pas de nom
    "Pastilles pour la gorge", "Repos", "Sport",  # recommandations, pas des médicaments
    "Cream", "Ointment", "Drops", "Syrup", "טבליות",  # forme galénique seule : on ne sait pas quel médicament
])
def test_invented_vague_or_foreign_names_are_flagged(nom):
    assert not est_medicament_valide(nom)
