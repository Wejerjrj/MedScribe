"""Étape 12.9 : Israël, patients et médecin. Carte d'identité du patient (ת״ז, 9 chiffres dont un chiffre de contrôle
vérifié), caisse maladie (קופת חולים : Clalit, Maccabi, Meuhedet, Leumit), numéro de licence du médecin (מ.ר.),
seul identifiant du médecin depuis 13.5b (RPPS et n° Assurance Maladie français retirés)."""

from pathlib import Path

import pytest
from sqlalchemy import text

from app import llm, pdf
from app.database import SessionLocal
from app.i18n import t
from app.models import Doctor
from app.schemas import tz_valide
from tests.conftest import TEXTE
from tests.test_pays import PROFIL_IL, connecter, inscrire

SOURCE = (Path(__file__).parent.parent / "app" / "static" / "app.js").read_text(encoding="utf-8")


# ---------- Carte d'identité israélienne (ת״ז) ----------

@pytest.mark.parametrize("numero, valide", [
    ("123456782", True), ("000000018", True), ("18", True),  # zéros de tête omis, comme sur beaucoup de formulaires
    ("123456789", False), ("1234567821", False), ("12345678a", False), ("", False), ("000000000", False),
])
def test_israeli_id_check_digit(numero, valide):
    assert tz_valide(numero) is valide


def creer(client, auth, **champs):
    return client.post("/api/patients", headers=auth, json={"nom": "Levi", "prenom": "Noa", **champs})


def test_patient_id_is_cleaned_padded_and_encrypted(client, auth):
    r = creer(client, auth, numero_identite="1234-5678 2")
    assert r.status_code == 201, r.text
    assert r.json()["numero_identite"] == "123456782"
    assert creer(client, auth, nom="Cohen", numero_identite="18").json()["numero_identite"] == "000000018"
    with SessionLocal() as db:  # donnée d'identité : jamais en clair en base
        assert "123456782" not in str(db.execute(text("SELECT numero_identite FROM patients")).all())


def test_wrong_patient_id_is_refused_with_a_clear_message(client, auth):
    r = creer(client, auth, numero_identite="123456789")
    assert r.status_code == 422 and t("serveur.tz_invalide") in r.text


# ---------- Caisse maladie (קופת חולים) ----------

@pytest.mark.parametrize("caisse", ["clalit", "maccabi", "meuhedet", "leumit"])
def test_the_four_health_funds(client, auth, caisse):
    r = creer(client, auth, caisse_maladie=caisse)
    assert r.status_code == 201 and r.json()["caisse_maladie"] == caisse


def test_unknown_health_fund_is_refused_and_stored_encrypted(client, auth):
    assert creer(client, auth, caisse_maladie="cpam").status_code == 422
    assert creer(client, auth, caisse_maladie="maccabi").status_code == 201
    with SessionLocal() as db:
        assert "maccabi" not in str(db.execute(text("SELECT caisse_maladie FROM patients")).all())


def test_export_keeps_id_and_health_fund(client, auth):
    pid = creer(client, auth, numero_identite="123456782", caisse_maladie="clalit").json()["id"]
    dossier = client.get(f"/api/patients/{pid}/export", headers=auth).json()
    assert "123456782" in str(dossier) and "clalit" in str(dossier)


# ---------- Licence du médecin (מ.ר.) ----------

@pytest.mark.parametrize("licence, accepte", [("12345", True), ("1-12345", True), ("123", False), ("abc12", False),
                                              ("12345678", False)])
def test_doctor_licence_number(client, licence, accepte):
    r = inscrire(client, **PROFIL_IL, numero_licence=licence)
    assert r.status_code == (201 if accepte else 422), r.text
    if accepte:
        assert client.get("/api/auth/me", headers=connecter(client)).json()["numero_licence"] == licence
    else:
        assert t("serveur.licence_invalide") in r.text


def textes_pdf(client, auth, url, monkeypatch) -> str:
    textes = []
    original = pdf._p
    monkeypatch.setattr(pdf, "_p", lambda texte, style: textes.append(pdf._sans_marques(texte)) or original(texte, style))
    assert client.get(url, headers=auth).status_code == 200
    return chr(10).join(textes)


def consultation_validee(client, auth, pid) -> int:
    cid = client.post(f"/api/patients/{pid}/consultations/text", json=TEXTE, headers=auth).json()["id"]
    assert client.post(f"/api/consultations/{cid}/validate", headers=auth).status_code == 200
    return cid


def test_israeli_pdf_shows_the_licence_and_the_patient_id(client, fake_llm, monkeypatch):
    """Cabinet israélien (ici en français pour lire le PDF) : licence, pas de RPPS ni de n° AM ; ת״ז et caisse du
    patient sous son nom."""
    assert inscrire(client, **PROFIL_IL, langue="fr", numero_licence="1-12345").status_code == 201
    auth = connecter(client)
    pid = creer(client, auth, nom="Dupont", prenom="Jean", numero_identite="123456782",  # nom du consentement de TEXTE
                caisse_maladie="clalit").json()["id"]
    cid = consultation_validee(client, auth, pid)
    tout = textes_pdf(client, auth, f"/api/consultations/{cid}/pdf?kind=ordonnance", monkeypatch)
    assert t("pdf.licence", "fr", numero="1-12345") in tout and "RPPS" not in tout
    assert t("pdf.tz", "fr", numero="123456782") in tout and t("caisse.clalit", "fr") in tout
    resume = textes_pdf(client, auth, f"/api/patients/{pid}/resume-medical", monkeypatch)
    assert t("pdf.tz", "fr", numero="123456782") in resume and t("caisse.clalit", "fr") in resume


def anciens_numeros_francais(email="doc@example.com"):
    """RPPS et n° AM restés sur un ancien compte (colonnes retirées en 13.5d) : plus jamais lus (13.5b)."""
    with SessionLocal() as db:
        db.execute(text("UPDATE doctors SET rpps = '10101010101', numero_am = '751234567', numero_licence = '12345' "
                        "WHERE email = :e"), {"e": email})
        db.commit()


def test_an_old_french_account_pdf_shows_the_licence_never_rpps(client, auth_fr, fake_llm, monkeypatch):
    anciens_numeros_francais()
    pid = creer(client, auth_fr, nom="Dupont", prenom="Jean").json()["id"]
    cid = consultation_validee(client, auth_fr, pid)
    tout = textes_pdf(client, auth_fr, f"/api/consultations/{cid}/pdf?kind=ordonnance", monkeypatch)
    assert t("pdf.licence", "fr", numero="12345") in tout
    assert "RPPS" not in tout and "10101010101" not in tout and "751234567" not in tout
    assert t("pdf.tz", "fr", numero="").strip() not in tout  # patient sans ת״ז : rien d'écrit


def test_rpps_and_am_number_are_no_longer_part_of_the_profile(client, auth_fr):
    """Inscription / « Mon compte » : champs ignorés s'ils sont encore envoyés, jamais renvoyés par l'API."""
    anciens_numeros_francais()
    me = client.get("/api/auth/me", headers=auth_fr).json()
    assert "rpps" not in me and "numero_am" not in me and me["numero_licence"] == "12345"
    assert inscrire(client, **PROFIL_IL, rpps="10101010101", numero_am="751234567").status_code == 201
    with SessionLocal() as db:
        nouveau = db.query(Doctor).filter_by(email="il@example.com").one()
        assert (nouveau.rpps, nouveau.numero_am) == (None, None)


def test_jarvis_knows_the_licence_of_an_israeli_doctor(client):
    assert inscrire(client, **PROFIL_IL, numero_licence="12345").status_code == 201
    with SessionLocal() as db:
        bloc = llm.bloc_medecin(db.query(Doctor).one())
    assert "N° de licence (Israël) : 12345" in bloc and "RPPS" not in bloc


def test_jarvis_is_given_the_licence_even_for_an_old_french_account(client, auth_fr):
    anciens_numeros_francais()
    with SessionLocal() as db:
        bloc = llm.bloc_medecin(db.query(Doctor).one())
    assert "N° de licence (Israël) : 12345" in bloc
    assert "RPPS" not in bloc and "Assurance Maladie" not in bloc and "751234567" not in bloc


# ---------- Interface ----------

def test_patient_form_always_shows_id_and_health_fund():
    """13.5c : ת״ז et caisse maladie toujours affichées, plus de NIR, plus de choix selon le pays du cabinet."""
    form = SOURCE[SOURCE.index("function formulairePatient"):SOURCE.index("function viewNewPatient")]
    assert 'tr("dossier.tz")' in form and 'tr("dossier.caisse")' in form
    for caisse in ("clalit", "maccabi", "meuhedet", "leumit"):
        assert f'tr("caisse.{caisse}")' in SOURCE
    assert "paysDuCabinet" not in form and "israel" not in form and "numero_secu" not in form


def test_patient_summary_shows_id_and_health_fund():
    resume = SOURCE[SOURCE.index("function resumeDossier"):SOURCE.index("function bandeauAllergies")]
    assert "p.numero_identite" in resume and "p.caisse_maladie" in resume


def test_profile_asks_only_the_israeli_licence():
    champs = SOURCE[SOURCE.index("function champsProfil"):SOURCE.index("function profilPanel")]
    assert 'tr("profil.licence")' in champs and "numero_licence" in champs
    assert "rpps" not in champs and "numero_am" not in champs and "idFrance" not in champs
