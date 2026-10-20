"""Étape 11.5 : numéro de téléphone avec le pays (indicatif).

Le médecin choisit le pays (France par défaut) ; le serveur vérifie que le numéro existe pour CE pays (bibliothèque
de référence `phonenumbers`) et l'enregistre au format international E.164 (+33612345678), indispensable avant
d'envoyer des messages aux patients (11.11 à 11.13 : un mauvais numéro = fuite de données de santé). Les anciens
numéros sans indicatif ne sont PAS devinés (« 05 41 23 45 67 » : fixe français ou portable israélien ?) : affichés tels
quels et signalés à vérifier."""

import pytest

from app import telephones
from app.database import SessionLocal
from app.models import Doctor, Patient
from tests.conftest import PROFIL, make_doctor
from tests.test_jarvis import chat, jarvis_appelle
from tests.test_jarvis_patients import resultat_outil

# ---------- Règles ----------


@pytest.mark.parametrize("saisie, pays, attendu", [
    ("06 12 34 56 78", "FR", "+33612345678"),
    ("054.765.4321", None, "+972547654321"),  # sans pays : Israël (13.5c)
    ("054-412-3456", "IL", "+972544123456"),
    ("+972 54 412 3456", "FR", "+972544123456"),  # indicatif écrit : il l'emporte sur le pays choisi
    ("0033 6 12 34 56 78", "IL", "+33612345678"),  # « 00 » = préfixe international
    ("0692 12 34 56", "RE", "+262692123456"),  # La Réunion
    ("02 623 4567", "il", "+97226234567"),  # minuscules tolérées
    ("  ", "FR", None),
])
def test_number_is_stored_in_international_format(saisie, pays, attendu):
    assert telephones.normaliser(saisie, pays) == attendu


@pytest.mark.parametrize("saisie, pays", [
    ("0692 12 34 56", "FR"),  # numéro de La Réunion avec la France choisie : refusé, pas transformé
    ("12", "FR"),
    ("appelez-moi", "FR"),
    ("06 12 34 56 78", "XX"),  # pays inconnu
    ("06 12 34 56 78 90 12", "FR"),
    ("+999 123 456", None),
])
def test_number_that_does_not_exist_for_the_country_is_refused(saisie, pays):
    with pytest.raises(telephones.TelephoneInvalide):
        telephones.normaliser(saisie, pays)


def test_description_for_display_and_editing():
    assert telephones.decrire("+972544123456") == {"pays": "IL", "indicatif": "+972", "national": "054-412-3456",
                                                    "affiche": "+972 54-412-3456"}
    assert telephones.decrire("+33612345678")["affiche"] == "+33 6 12 34 56 78"


@pytest.mark.parametrize("ancien", ["05 41 23 45 67", "0612345678", "n'importe quoi", "", None])
def test_old_numbers_without_country_are_not_guessed(ancien):
    assert telephones.decrire(ancien) is None
    assert telephones.affiche(ancien) == ancien  # affiché tel quel


# ---------- Dossier patient ----------

def creer(client, auth, **champs):
    return client.post("/api/patients", json={"nom": "Levy", "prenom": "Noa", **champs}, headers=auth)


def test_patient_phone_with_country(client, auth):
    r = creer(client, auth, telephone="054-412-3456", telephone_pays="IL")
    assert r.status_code == 201
    p = client.get(f"/api/patients/{r.json()['id']}", headers=auth).json()
    assert p["telephone"] == "+972544123456"
    assert p["telephone_infos"]["pays"] == "IL" and p["telephone_infos"]["affiche"] == "+972 54-412-3456"
    assert "telephone_pays" not in p


def test_invalid_patient_phone_is_refused_with_a_clear_message(client, auth):
    r = creer(client, auth, telephone="0692 12 34 56", telephone_pays="FR")
    assert r.status_code == 422
    assert "pays" in r.text and "Levy" not in [p["nom"] for p in client.get("/api/patients", headers=auth).json()]


def test_patient_without_phone(client, auth):
    p = creer(client, auth).json()
    assert p["telephone"] is None and p["telephone_infos"] is None


def ancien_numero(pid: int, valeur: str) -> None:
    with SessionLocal() as db:
        db.get(Patient, pid).telephone = valeur
        db.commit()


def test_old_number_still_opens_and_does_not_block_other_changes(client, auth):
    """Dossier saisi avant 11.5 : il s'ouvre (pas d'erreur 500), le numéro est signalé, et une allergie confirmée
    (Jarvis, PATCH du dossier) s'enregistre sans exiger de corriger d'abord le téléphone."""
    pid = creer(client, auth).json()["id"]
    ancien_numero(pid, "05 41 23 45 67")
    p = client.get(f"/api/patients/{pid}", headers=auth).json()
    assert p["telephone"] == "05 41 23 45 67" and p["telephone_infos"] is None
    r = client.patch(f"/api/patients/{pid}/dossier", json={"champ": "allergies", "valeur": "Pénicilline"},
                     headers=auth)
    assert r.status_code == 200 and r.json()["telephone"] == "05 41 23 45 67"
    assert client.get(f"/api/patients/{pid}/export", headers=auth).status_code == 200


def test_jarvis_must_give_the_country_code(client, auth, claude):
    """« Son numéro est le 054-412-3456 » : sans indicatif, Jarvis ne devine pas le pays (ce serait un numéro
    français valide mais faux) : il doit demander, puis écrire +972..."""
    pid = creer(client, auth).json()["id"]
    jarvis_appelle(claude, "modifier_dossier", patient_id=pid, champ="telephone", operation="remplacer",
                   valeur="054-412-3456")
    chat(client, auth, "Le numéro de Noa Levy est le 054-412-3456")
    retour = resultat_outil(claude)
    assert retour.get("is_error") and "indicatif" in str(retour["content"])
    assert client.get(f"/api/patients/{pid}", headers=auth).json()["telephone"] is None
    jarvis_appelle(claude, "modifier_dossier", patient_id=pid, champ="telephone", operation="remplacer",
                   valeur="+972 54 412 3456")
    chat(client, auth, "C'est un numéro israélien")
    assert client.get(f"/api/patients/{pid}", headers=auth).json()["telephone"] == "+972544123456"


# ---------- Téléphone du cabinet ----------

def test_practice_phone_with_country(client):
    corps = {**PROFIL, "telephone": "03-555-1234", "telephone_pays": "IL", "email": "il@example.com",
             "password": "motdepasse-solide"}
    assert client.post("/api/auth/register", json=corps).status_code == 201
    with SessionLocal() as db:
        assert db.query(Doctor).filter_by(email="il@example.com").one().telephone == "+97235551234"


def test_practice_phone_must_exist_for_the_country(client):
    corps = {**PROFIL, "telephone": "06 12 34 56 78", "telephone_pays": "IL", "email": "x@example.com",
             "password": "motdepasse-solide"}
    assert client.post("/api/auth/register", json=corps).status_code == 422


def test_profile_shows_the_phone_description(client):
    auth = make_doctor(client)
    me = client.get("/api/auth/me", headers=auth).json()
    assert me["telephone"] == "+97236091234" and me["telephone_infos"]["affiche"] == "+972 3-609-1234"


def test_pdf_header_and_jarvis_show_the_readable_number(client):
    from app import llm
    from app.pdf import _entete, _styles

    d = Doctor(full_name="Claire Martin", specialty="Médecine générale", telephone="+33123456789")
    textes = " ".join(p.text for p in _entete(_styles(), d, None, "14/10/2026") if hasattr(p, "text"))
    assert "Tél. +33 1 23 45 67 89" in textes
    assert "+33 1 23 45 67 89" in llm.bloc_medecin(d)
