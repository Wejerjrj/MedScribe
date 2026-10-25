"""Étape 16.5e3 : le PDF d'une consultation validée remis au patient par un LIEN SÉCURISÉ (choix du propriétaire, 25/10).

Le PDF n'est jamais joint à l'e-mail : l'e-mail (sans aucune information médicale) porte un lien unique ; la page publique
demande le ת״ז du patient ; 5 essais faux et le lien est bloqué ; valable 14 jours ; révocable par le médecin ; chaque
ouverture et chaque échec au journal. Le jeton n'est gardé qu'haché (une copie de la base ne permet pas d'ouvrir les
liens) et n'apparaît jamais dans les journaux du serveur."""

import logging
import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text

from app import courriels, emails
from app.config import get_settings
from app.database import SessionLocal, engine
from app.models import AuditLog, Courriel, LienDocument
from tests.conftest import TEXTE, make_doctor
from tests.test_courriels import choisir
from tests.test_courriels_envoi import FauxSMTP

TZ = "039337423"


@pytest.fixture
def boite(client, auth):
    assert choisir(client, auth, "dr.cohen").status_code == 200


def creer_patient(client, auth, **champs) -> dict:
    corps = {"nom": "Dupont", "prenom": "Jean", "email": "jean.dupont@example.com", "email_accepte": True,
             "numero_identite": TZ, **champs}
    r = client.post("/api/patients", json=corps, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


def consultation(client, auth, pid, valider=True) -> int:
    cid = client.post(f"/api/patients/{pid}/consultations/text", json=TEXTE, headers=auth).json()["id"]
    if valider:
        assert client.post(f"/api/consultations/{cid}/validate", headers=auth).status_code == 200
    return cid


def envoyer(client, auth, cid, kind="cr"):
    return client.post(f"/api/consultations/{cid}/envoi-courriel", json={"kind": kind}, headers=auth)


def dernier_courriel() -> Courriel:
    with SessionLocal() as db:
        return db.scalars(select(Courriel).where(Courriel.sens == "envoye").order_by(Courriel.id.desc())).first()


PARTIS: list[str] = []  # textes réellement remis au fournisseur (celui gardé dans « Envoyés » masque le lien)


@pytest.fixture(autouse=True)
def facteur(monkeypatch):
    PARTIS.clear()
    original = courriels._transmettre

    def transmettre(msg, expediteur, destinataire):
        PARTIS.append(msg.get_content())
        return original(msg, expediteur, destinataire)

    monkeypatch.setattr(courriels, "_transmettre", transmettre)


def jeton_envoye() -> str:
    (lien,) = re.findall(r"https?://\S+/document/([A-Za-z0-9_-]+)", PARTIS[-1])
    return lien


@pytest.fixture
def lien(client, auth, boite, fake_llm) -> str:
    p = creer_patient(client, auth)
    r = envoyer(client, auth, consultation(client, auth, p["id"]))
    assert r.status_code == 201, r.text
    return jeton_envoye()


def ouvrir(client, jeton, tz=TZ):
    return client.post(f"/api/public/document/{jeton}", json={"numero_identite": tz})


def actions() -> list[str]:
    with SessionLocal() as db:
        return [a.action for a in db.scalars(select(AuditLog).where(AuditLog.entity == "lien").order_by(AuditLog.id))]


# ---------- Envoi par le médecin ----------

def test_the_email_carries_a_link_and_no_medical_information(client, auth, boite, fake_llm):
    p = creer_patient(client, auth)
    r = envoyer(client, auth, consultation(client, auth, p["id"]))
    assert r.status_code == 201, r.text
    assert r.json()["envoi"] == "simule" and r.json()["lien"]["etat"] == "valide"
    c = dernier_courriel()
    assert c.genre == "document" and c.patient_id == p["id"] and c.destinataire == "jean.dupont@example.com"
    tout = (c.sujet + c.texte).lower()
    assert "jean" in tout and "http://localhost:8000/document/" in PARTIS[-1] and jeton_envoye() not in c.texte
    for medical in ("toux", "fièvre", "bronchite", "ordonnance", "compte-rendu", "amoxicilline"):
        assert medical not in tout
    with SessionLocal() as db:
        (ld,) = db.scalars(select(LienDocument)).all()
        assert ld.patient_id == p["id"] and ld.genre == "cr" and ld.courriel_id == c.id
        assert timedelta(days=13, hours=23) < ld.expire_le.replace(tzinfo=UTC) - datetime.now(UTC) <= timedelta(days=14)


def test_the_token_is_only_kept_hashed(client, auth, lien):
    with engine.connect() as conn:
        lignes = conn.execute(text("SELECT * FROM liens_documents")).all()
    assert lien not in repr(lignes)
    garde = dernier_courriel().texte  # l'historique de « Envoyés » montre le lien masqué
    assert lien not in garde and "/document/•••" in garde


@pytest.mark.parametrize("champs, code", [({"email_accepte": False}, "serveur.courriel_sans_accord"),
                                          ({"numero_identite": None}, "serveur.lien_sans_identite")])
def test_sending_needs_the_agreement_and_the_patient_id(client, auth, boite, fake_llm, champs, code):
    p = creer_patient(client, auth, **champs)
    r = envoyer(client, auth, consultation(client, auth, p["id"]))
    assert r.status_code == 409 and r.json()["code"] == code
    with SessionLocal() as db:
        assert db.scalars(select(LienDocument)).all() == []


def test_only_a_validated_consultation_is_sent(client, auth, boite, fake_llm):
    p = creer_patient(client, auth)
    r = envoyer(client, auth, consultation(client, auth, p["id"], valider=False))
    assert r.status_code == 409 and r.json()["code"] == "serveur.pdf_non_valide"


def test_another_doctor_cannot_send_or_revoke(client, auth, boite, fake_llm):
    p = creer_patient(client, auth)
    cid = consultation(client, auth, p["id"])
    assert envoyer(client, auth, cid).status_code == 201
    autre = make_doctor(client, "autre@example.com")
    choisir(client, autre, "dr.levi")
    assert envoyer(client, autre, cid).status_code == 404
    assert client.get(f"/api/consultations/{cid}/liens", headers=autre).status_code == 404
    lid = client.get(f"/api/consultations/{cid}/liens", headers=auth).json()[0]["id"]
    assert client.post(f"/api/liens/{lid}/revoquer", headers=autre).status_code == 404


def test_a_failed_email_revokes_its_link(client, auth, boite, fake_llm, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "courriel_envoi", "smtp")
    monkeypatch.setattr(s, "smtp_host", "smtp.exemple.co.il")
    monkeypatch.setattr(emails.smtplib, "SMTP", FauxSMTP)
    FauxSMTP.remis, FauxSMTP.enveloppes, FauxSMTP.panne = [], [], True
    p = creer_patient(client, auth)
    r = envoyer(client, auth, consultation(client, auth, p["id"]))
    assert r.status_code == 201 and r.json()["envoi"] == "echec" and r.json()["lien"]["etat"] == "revoque"
    assert ouvrir(client, jeton_envoye()).status_code == 410


# ---------- Page publique ----------

def test_public_state_names_the_doctor_but_not_the_patient(client, lien):
    r = client.get(f"/api/public/document/{lien}")
    assert r.status_code == 200
    etat = r.json()
    assert etat["etat"] == "valide" and etat["essais_restants"] == 5 and etat["medecin"] == "Dr Test Docteur"
    assert etat["langue"] == "fr" and "Jean" not in r.text and "Dupont" not in r.text
    assert r.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("saisie", [TZ, "039-337-423", " 039 337 423 ", "39337423"])
def test_the_right_id_opens_the_pdf(client, lien, saisie):
    r = ouvrir(client, lien, saisie)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    assert r.headers["content-disposition"].startswith("attachment;")
    assert r.headers["cache-control"] == "no-store"
    assert actions()[-1] == "lien_ouvert"


def test_five_wrong_ids_block_the_link(client, lien):
    for restants in (4, 3, 2, 1):
        r = ouvrir(client, lien, "000000018")
        assert r.status_code == 403 and r.json()["essais_restants"] == restants
    r = ouvrir(client, lien, "000000018")
    assert r.status_code == 410 and r.json()["etat"] == "bloque"
    assert ouvrir(client, lien).status_code == 410  # même le bon numéro : le lien est mort
    assert client.get(f"/api/public/document/{lien}").json()["etat"] == "bloque"
    assert actions().count("lien_echec") == 5 and actions()[-1] == "lien_bloque"


def test_expired_link(client, lien):
    with SessionLocal() as db:
        for ld in db.scalars(select(LienDocument)):
            ld.expire_le = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
    r = ouvrir(client, lien)
    assert r.status_code == 410 and r.json()["etat"] == "expire"


def test_doctor_revokes_the_link(client, auth, lien):
    with SessionLocal() as db:
        ld = db.scalars(select(LienDocument)).one()
        cid, lid = ld.consultation_id, ld.id
    r = client.post(f"/api/liens/{lid}/revoquer", headers=auth)
    assert r.status_code == 200 and r.json()["etat"] == "revoque"
    assert ouvrir(client, lien).status_code == 410
    (ligne,) = client.get(f"/api/consultations/{cid}/liens", headers=auth).json()
    assert ligne["etat"] == "revoque" and ligne["ouvertures"] == 0 and ligne["envoi"] == "simule"
    assert "lien_revoque" in actions()


def test_list_counts_openings(client, auth, lien):
    ouvrir(client, lien)
    ouvrir(client, lien)
    ouvrir(client, lien, "000000018")
    with SessionLocal() as db:
        cid = db.scalars(select(LienDocument)).one().consultation_id
    (ligne,) = client.get(f"/api/consultations/{cid}/liens", headers=auth).json()
    assert ligne["ouvertures"] == 2 and ligne["essais_rates"] == 1 and ligne["derniere_ouverture"] is not None


def test_archived_patient_or_consultation_closes_the_link(client, auth, lien):
    with SessionLocal() as db:
        ld = db.scalars(select(LienDocument)).one()
        ld.consultation.archived_at = datetime.now(UTC)
        db.commit()
    assert ouvrir(client, lien).status_code == 410


@pytest.mark.parametrize("jeton", ["inconnu", "a" * 43, "x" * 300])
def test_unknown_token(client, jeton):
    assert client.get(f"/api/public/document/{jeton}").status_code == 404
    assert ouvrir(client, jeton).status_code == 404


def test_the_page_is_the_same_for_every_token_and_never_cached(client, lien):
    a, b = client.get(f"/document/{lien}"), client.get("/document/inconnu")
    assert a.status_code == b.status_code == 200 and a.text == b.text
    assert a.headers["cache-control"] == "no-store" and "text/html" in a.headers["content-type"]
    assert '<script src="/static/document.js"' in a.text and "<script>" not in a.text


def test_the_token_never_reaches_the_server_logs(client, lien, caplog):
    with caplog.at_level(logging.INFO):
        client.get(f"/document/{lien}")
        client.get(f"/api/public/document/{lien}")
        ouvrir(client, lien)
    # Journaux du serveur seulement : « httpx » est le client des tests (il écrit l'adresse qu'il appelle), absent en
    # production.
    journal = " ".join(r.getMessage() for r in caplog.records if not r.name.startswith("httpx"))
    assert "/api/public/document/" in journal and lien not in journal


def test_access_log_of_uvicorn_hides_the_token():
    from app import journaux

    record = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d',
                               ("1.2.3.4", "GET", "/document/SECRET-jeton?x=1", "1.1", 200), None)
    journaux._nettoyer(record)
    assert "SECRET" not in record.getMessage() and "/document/" in record.getMessage()


def test_public_page_script_is_valid_and_safe():
    from pathlib import Path

    import esprima

    source = (Path(__file__).parent.parent / "app" / "static" / "document.js").read_text(encoding="utf-8")
    esprima.parseScript(re.sub(r"catch\s*\{", "catch (_e) {", source))
    for dangereux in (".innerHTML", ".outerHTML", "insertAdjacentHTML", "document.write", "localStorage"):
        assert dangereux not in source
