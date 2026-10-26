"""Médicament ajouté à la main dans l'ordonnance (défaut trouvé en 18.3) : l'écran exigeait le libellé exact de la liste
proposée (« ACAMOL ») ; « acamol » ou « Acamol 500 mg » tapé vite était refusé (« introuvable »). Le serveur juge
maintenant avec la même règle que les alertes du brouillon et Jarvis (`est_medicament_valide`), et dit la molécule d'une
marque d'un autre pays (« Doliprane » → Paracetamol). L'exemple du champ n'est plus une marque refusée en Israël."""

import json
from pathlib import Path

import pytest

LANGUES = Path(__file__).resolve().parent.parent / "app" / "static" / "langues"


@pytest.mark.parametrize("nom", ["acamol", "Acamol 500 mg", "ACAMOL", "  moxypen forte "])
def test_registry_name_is_accepted_whatever_the_case_or_the_dose(client, auth, nom):
    r = client.get("/api/medicaments/verifier", params={"nom": nom}, headers=auth)
    assert r.status_code == 200
    assert r.json() == {"valide": True, "molecules": []}


def test_foreign_brand_is_refused_with_its_molecule(client, auth):
    r = client.get("/api/medicaments/verifier", params={"nom": "Doliprane 1 g"}, headers=auth).json()
    assert r == {"valide": False, "molecules": ["Paracetamol"]}


def test_unknown_name_is_refused_without_proposal(client, auth):
    r = client.get("/api/medicaments/verifier", params={"nom": "Zorglubine"}, headers=auth).json()
    assert r == {"valide": False, "molecules": []}


def test_reserved_to_doctors_and_bounded(client, auth):
    assert client.get("/api/medicaments/verifier", params={"nom": "acamol"}).status_code == 401
    assert client.get("/api/medicaments/verifier", params={"nom": "x" * 201}, headers=auth).status_code == 422
    assert client.get("/api/medicaments/verifier", params={"nom": ""}, headers=auth).status_code == 422


def test_example_of_the_field_is_sold_in_israel():
    from app.routers.medicaments import est_medicament_valide

    for fichier in LANGUES.glob("*.json"):
        texte = json.loads(fichier.read_text(encoding="utf-8"))["med.recherche"]
        assert "Doliprane" not in texte and "Acamol" in texte, fichier.name
    assert est_medicament_valide("Acamol")
