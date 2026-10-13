import pytest

from app.routers.medicaments import est_medicament_valide


@pytest.mark.parametrize("nom", [
    # Ce que dit réellement un médecin : nom commercial ou molécule, avec ou sans dosage, accents et casse quelconques
    "Doliprane", "doliprane 1000 mg", "Paracétamol", "Paracétamol 1 g", "PARACETAMOL 500mg",
    "Amoxicilline", "Amoxicilline 500 mg", "Ibuprofène 400 mg", "Metformine", "Augmentin",
    "Spasfon", "Spasfon Lyoc", "Ventoline spray",  # mot en plus après un nom reconnu
    "Acide acétylsalicylique", "Amoxicilline/acide clavulanique",
    "Vitamine D", "Vitamine D3", "Codéine", "Insuline", "Xanax",
    "DOLIPRANE 1000 mg",  # libellé exact de la base
])
def test_real_drugs_are_recognised(nom):
    assert est_medicament_valide(nom)


@pytest.mark.parametrize("nom", [
    "Paracetamolix", "Dolipranol 500 mg", "Xyzoline",  # inventés
    "Acide", "Acide inventix",  # mot générique seul ou suivi d'un mot inconnu
    "A",  # mot trop court
    "", "500 mg",  # pas de nom
    "Pastilles pour la gorge", "Repos", "Sport",  # recommandations, pas des médicaments
    "Crème", "Pommade", "Collyre", "Sirop", "Tisane",  # forme galénique seule : on ne sait pas quel médicament
])
def test_invented_or_vague_names_are_flagged(nom):
    assert not est_medicament_valide(nom)
