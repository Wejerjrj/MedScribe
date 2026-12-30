"""Step 11.8g-1: the server answers in the interface's language (Accept-Language header), with the same dictionaries
(static/langues/*.json); each error carries a stable code (the key), recognised by the interface whatever the language.
Without a header: French (calls without the interface, tests)."""

import re
from pathlib import Path

import pytest

from app import i18n
from app.langues import LANGUES
from app.routers.auth import CODE_REQUIS
from tests.conftest import PROFIL
from tests.test_2fa import MDP, codes_secours, secret  # noqa: F401 — fixtures: two-factor authentication turned on
from tests.test_langues import FR, SOURCE, corps_de, dictionnaire

APP = Path(__file__).parent.parent / "app"
CODE_PYTHON = {p: p.read_text(encoding="utf-8") for p in APP.rglob("*.py")}


@pytest.mark.parametrize("entete, attendu", [
    (None, "fr"), ("", "fr"), ("he", "he"), ("en-GB,en;q=0.9", "en"), ("de-DE,de;q=0.9,ru;q=0.8", "ru"),
    ("AR", "ar"), ("zz", "fr"), ("es-419", "es"),
])
def test_language_of_the_request(entete, attendu):
    assert i18n.langue_demandee(entete) == attendu


def test_translation_replaces_variables_and_falls_back_to_french():
    assert i18n.t("serveur.complements_max", langue="ru", max=20) == "Достигнуто максимальное число дополнений (20)."
    assert i18n.t("serveur.patient_introuvable") == "Patient introuvable."  # outside a request: French
    assert i18n.t("serveur.chevauchement", langue="en", heure="09:00", patient="M. Leroy", duree=20) \
        == "This time slot overlaps the 09:00 appointment (M. Leroy, 20 min)."


@pytest.mark.parametrize("code", LANGUES)
def test_not_found_message_follows_the_interface_language(client, auth, code):
    r = client.get("/api/patients/999999", headers={**auth, "Accept-Language": code})
    assert r.status_code == 404
    assert r.json() == {"detail": dictionnaire(code)["serveur.patient_introuvable"], "code": "serveur.patient_introuvable"}


def test_without_header_the_server_speaks_french(client, auth):
    """Calls without the interface (and the existing tests) keep the earlier French messages."""
    assert client.get("/api/patients/999999", headers=auth).json()["detail"] == "Patient introuvable."


def test_login_error_is_translated_before_login(client):
    """Before login, no account to know the language: that of the screen (Accept-Language)."""
    r = client.post("/api/auth/login", data={"username": "personne@example.com", "password": "x"},
                    headers={"Accept-Language": "he"})
    assert r.status_code == 401 and r.json()["code"] == "serveur.echec_connexion"
    assert r.json()["detail"] == dictionnaire("he")["serveur.echec_connexion"]


@pytest.mark.usefixtures("codes_secours")  # two-factor authentication turned on
@pytest.mark.parametrize("code", LANGUES)
def test_two_factor_code_request_is_recognised_in_every_language(client, code):
    """The interface asked for the two-factor code by comparing the French text: broken in the other languages. It now
    recognises the code, identical everywhere."""
    r = client.post("/api/auth/login", data={"username": "doc@example.com", "password": MDP},
                    headers={"Accept-Language": code})
    assert r.status_code == 401 and r.json()["code"] == CODE_REQUIS
    assert r.json()["detail"] == dictionnaire(code)["serveur.code_requis"]


def test_validation_messages_are_translated(client, auth):
    """Messages from our own checks (phone...): in the interface's language too."""
    corps = {"nom": "Cohen", "prenom": "Dan", "telephone": "0692 12 34 56", "telephone_pays": "FR"}
    r = client.post("/api/patients", json=corps, headers={**auth, "Accept-Language": "es"})
    assert r.status_code == 422
    assert any(dictionnaire("es")["serveur.tel_invalide"] in e["msg"] for e in r.json()["detail"])


def test_forgot_password_answer_is_translated(client):
    r = client.post("/api/auth/password/forgot", json={"email": PROFIL["full_name"] + "@x.fr"},
                    headers={"Accept-Language": "ar"})
    assert r.json() == {"detail": dictionnaire("ar")["serveur.oubli"]}


def test_every_key_used_by_the_server_exists():
    """Every key written in the Python code (ErreurApi, t(), constants) exists in the dictionaries."""
    cles = {cle for code in CODE_PYTHON.values() for cle in re.findall(r"\"((?:serveur|email)\.[a-z0-9_]+)\"", code)}
    assert cles and not cles - FR.keys(), sorted(cles - FR.keys())


def test_every_server_key_is_used():
    cles = {cle for code in CODE_PYTHON.values() for cle in re.findall(r"\"((?:serveur|email)\.[a-z0-9_]+)\"", code)}
    inutiles = {cle for cle in FR if cle.startswith(("serveur.", "email."))} - cles
    assert not inutiles, sorted(inutiles)


def test_no_error_message_written_in_french_in_the_code():
    """A message for the doctor goes through ErreurApi (key), never through HTTPException("hard-coded text")."""
    for chemin, code in CODE_PYTHON.items():
        assert not re.search(r"HTTPException\(\s*[\w.]+,\s*f?\"", code), chemin
        assert not re.search(r"detail=\s*f?\"", code), chemin


def test_interface_sends_its_language_and_reads_error_codes():
    api = corps_de("async function api(")
    assert '"Accept-Language": langue' in api and "code = j.code || null" in api
    assert 'err.code === "serveur.code_requis"' in corps_de("function renderAuth(")
    assert "OTP_REQUIRED" not in SOURCE  # no more comparison with a French text from the server
