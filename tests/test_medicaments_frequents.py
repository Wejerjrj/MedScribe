"""Étape 19.2 (amélioration n° 2 de l'essai complet 18.3) : « Mes médicaments fréquents ».

Les médicaments que CE médecin prescrit le plus (au moins deux fois, dans ses consultations validées), proposés en
premier dans l'ordonnance avec la posologie qu'il écrit le plus souvent. Appris de ses ordonnances seulement : rien
d'inventé, rien d'un autre médecin, jamais un brouillon ni un médicament sorti du registre depuis."""

from tests.conftest import TEXTE, make_doctor
from tests.interface import source_js

URL = "/api/medicaments/frequents"


def prescrire(client, auth, patient, *medicaments, valider=True) -> None:
    r = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth)
    assert r.status_code == 201, r.text
    c = r.json()
    ordonnance = {**c["ordonnance"], "medicaments": [{"nom": n, "posologie": p} for n, p in medicaments]}
    assert client.patch(f"/api/consultations/{c['id']}", headers=auth,
                        json={"compte_rendu": c["compte_rendu"], "ordonnance": ordonnance}).status_code == 200
    if valider:
        assert client.post(f"/api/consultations/{c['id']}/validate", headers=auth).status_code == 200


def test_the_most_prescribed_come_first_with_the_usual_dosage(client, auth, patient, fake_llm):
    for _ in range(3):
        prescrire(client, auth, patient, ("Acamol 500 mg", "3 fois par jour"), ("Augmentin 875 mg", "2 fois par jour"))
    prescrire(client, auth, patient, ("acamol 500 mg ", "si douleur"), ("Augmentin 875 mg", "2 fois par jour"))
    prescrire(client, auth, patient, ("Nurofen 400 mg", "matin et soir"))  # une seule fois : pas « fréquent »
    r = client.get(URL, headers=auth)
    assert r.status_code == 200, r.text
    assert r.json()["medicaments"] == [
        {"nom": "Acamol 500 mg", "posologie": "3 fois par jour", "fois": 4},  # majuscules et espaces : le même
        {"nom": "Augmentin 875 mg", "posologie": "2 fois par jour", "fois": 4},
    ]


def test_drafts_other_doctors_and_withdrawn_drugs_are_never_proposed(client, auth, patient, fake_llm):
    for _ in range(2):
        prescrire(client, auth, patient, ("Prozac 20 mg", "1 le matin"))  # retiré du registre israélien (13.8b)
        prescrire(client, auth, patient, ("Ventolin", "2 bouffées si besoin"), valider=False)  # brouillons
    autre = make_doctor(client, "autre@example.com")
    p = client.post("/api/patients", json={"nom": "Dupont", "prenom": "Jean"}, headers=autre).json()
    for _ in range(2):
        prescrire(client, autre, p, ("Eltroxin 50 mcg", "1 le matin"))
    assert client.get(URL, headers=auth).json()["medicaments"] == []
    assert [m["nom"] for m in client.get(URL, headers=autre).json()["medicaments"]] == ["Eltroxin 50 mcg"]


def test_at_most_twenty(client, auth, patient, fake_llm):
    noms = ["Acamol", "Optalgin", "Nurofen", "Moxypen", "Augmentin", "Eltroxin", "Glucomin", "Ventolin", "Concor",
            "Paracetamol", "Amoxicillin", "Ibuprofen", "Metformin", "Dexamol", "Advil", "Losec", "Omepradex", "Norvasc",
            "Lipitor", "Simvastatin", "Aspirin", "Cipro"]
    for _ in range(2):
        prescrire(client, auth, patient, *[(n, "") for n in noms])
    assert len(client.get(URL, headers=auth).json()["medicaments"]) == 20


def test_needs_a_login(client):
    assert client.get(URL).status_code == 401


def test_the_prescription_offers_the_frequent_drugs():
    from tests.test_frontend import _fonction
    source = source_js()
    corps = _fonction(source, "function medsField(")
    assert "medicamentsFrequents(" in corps and 'tr("med.frequents")' in corps
    assert '"/medicaments/frequents"' in _fonction(source, "async function medicamentsFrequents(")
