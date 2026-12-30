"""Step 13.5a: the Israeli registry is the ONLY drug database (product sold in Israel only)."""

import pytest

from app.routers.medicaments import est_medicament_valide


@pytest.mark.parametrize("nom", [
    # What a doctor really says: brand or molecule, with or without the strength, any accents and case
    "Acamol", "acamol 500 mg", "Paracétamol", "Paracetamol 1 g", "PARACETAMOL 500mg",
    "Amoxicillin", "Amoxicillin 500 mg", "Ibuprofen 400 mg", "Metformin", "Augmentin", "Advil", "Xanax",
    "Ventolin spray", "Moxypen Forte 250 mg",  # extra word after a recognised name
    "Vitamin D", "Vitamin D3", "Codeine", "Insulin",
    "ACAMOL",  # exact label from the registry
])
def test_real_drugs_are_recognised(nom):
    assert est_medicament_valide(nom)


@pytest.mark.parametrize("nom", [
    "Doliprane", "Dafalgan", "Spasfon", "Kardégic", "Ventoline spray",  # French brands: not sold in Israel
    "Amoxicilline",  # molecule written in French: the registry writes it "Amoxicillin"
    "Paracetamolix", "Acamolix 500 mg", "Xyzoline",  # made up
    "Acid", "Acid inventix",  # generic word alone or followed by an unknown word
    "A",  # mot trop court
    "", "500 mg",  # pas de nom
    "Pastilles pour la gorge", "Repos", "Sport",  # recommendations, not drugs
    "Cream", "Ointment", "Drops", "Syrup", "טבליות",  # dosage form alone: we do not know which drug
])
def test_invented_vague_or_foreign_names_are_flagged(nom):
    assert not est_medicament_valide(nom)
