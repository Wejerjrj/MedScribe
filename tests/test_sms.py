"""Step 11.11: base for sending messages (text messages) to patients, the basis of the reminders (11.12) and of the
results messages (11.13). A single sending point (`app.sms.envoyer_sms`): patient consent ticked by the doctor, mobile
number in international format, bounded text, sending limit, encrypted history, log without content. "Simulation" mode
by default: nothing really goes out as long as no provider is plugged in."""

import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app import sms
from app.config import Settings, get_settings
from app.database import SessionLocal
from app.i18n import t
from app.models import AuditLog, Doctor, Message, Patient
from app.schemas import CHAMPS_DOSSIER
from tests.conftest import TEXTE, make_doctor
from tests.interface import source_js

SOURCE = source_js()


def creer(client, auth, **champs) -> dict:
    corps = {"nom": "Dupont", "prenom": "Jean", "telephone": "054-412-3456", "telephone_pays": "IL", **champs}
    r = client.post("/api/patients", json=corps, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


def envoyer(patient_id: int, texte: str = "Bonjour, rappel de votre rendez-vous demain à 10 h.", type_="rappel_rdv"):
    with SessionLocal() as db:
        p = db.get(Patient, patient_id)
        m = sms.envoyer_sms(db, db.get(Doctor, p.doctor_id), p, texte, type_)
        db.commit()
        return m.id


# ---------- Patient consent and language of the messages (record) ----------

def test_sms_are_refused_by_default(client, auth):
    p = creer(client, auth)
    assert p["sms_accepte"] is False and p["sms_accepte_le"] is None and p["langue_messages"] is None


def test_agreement_is_dated_and_withdrawn(client, auth):
    p = creer(client, auth, sms_accepte=True, langue_messages="he")
    assert p["sms_accepte"] is True and p["sms_accepte_le"] and p["langue_messages"] == "he"
    date_accord = p["sms_accepte_le"]
    meme = client.put(f"/api/patients/{p['id']}", json={**p, "adresse": "1 rue X"}, headers=auth).json()
    # Consent date unchanged as long as it is not withdrawn (SQLite returns the date without the final "Z").
    assert meme["sms_accepte_le"].rstrip("Z") == date_accord.rstrip("Z")
    retire = client.put(f"/api/patients/{p['id']}", json={**p, "sms_accepte": False}, headers=auth).json()
    assert retire["sms_accepte"] is False and retire["sms_accepte_le"] is None
    with SessionLocal() as db:
        assert [a.action for a in db.query(AuditLog).filter(AuditLog.action.like("sms_accord%"))] == \
            ["sms_accord", "sms_accord_retire"]


def test_unknown_message_language_is_refused(client, auth):
    r = client.post("/api/patients", json={"nom": "Dupont", "prenom": "Jean", "langue_messages": "de"}, headers=auth)
    assert r.status_code == 422


def test_jarvis_cannot_tick_the_agreement():
    """The consent is collected from the patient: the doctor ticks it themselves, never Jarvis on the strength of a
    sentence."""
    assert "sms_accepte" not in CHAMPS_DOSSIER and "langue_messages" not in CHAMPS_DOSSIER


# ---------- Sending: checks ----------

def test_simulated_sending_is_recorded_not_sent(client, auth):
    p = creer(client, auth, sms_accepte=True)
    mid = envoyer(p["id"])
    with SessionLocal() as db:
        m = db.get(Message, mid)
        assert m.statut == "simule" and m.destinataire == "+972544123456" and m.segments == 1
        assert m.type == "rappel_rdv" and m.reference is None
        journal = db.query(AuditLog).filter(AuditLog.action == "sms_simule").all()
        assert [(a.entity, a.entity_id) for a in journal] == [("message", mid)]


@pytest.mark.parametrize("champs, cle", [
    ({"sms_accepte": False}, "serveur.sms_sans_accord"),
    ({"sms_accepte": True, "telephone": None}, "serveur.sms_numero_invalide"),
    ({"sms_accepte": True, "telephone": "03-555-1234"}, "serveur.sms_numero_fixe"),  # a landline does not receive text messages
])
def test_sending_is_refused_without_agreement_or_mobile(client, auth, champs, cle):
    p = creer(client, auth, **champs)
    with pytest.raises(sms.EnvoiRefuse, match=re.escape(t(cle))):
        envoyer(p["id"])
    with SessionLocal() as db:
        assert db.query(Message).count() == 0


def test_old_number_without_country_code_is_refused(client, auth):
    p = creer(client, auth, sms_accepte=True)
    with SessionLocal() as db:  # number from before 11.5: never guessed
        db.get(Patient, p["id"]).telephone = "0544123456"
        db.commit()
    with pytest.raises(sms.EnvoiRefuse, match=re.escape(t("serveur.sms_numero_invalide"))):
        envoyer(p["id"])


@pytest.mark.parametrize("texte, attendu", [
    ("a" * 160, 1), ("a" * 161, 2), ("a" * 306, 2), ("a" * 307, 3),  # basic SMS alphabet: 160, then 153 per text message
    ("Résultats à 10 h, merci.", 1),  # é and à are part of the basic SMS alphabet
    ("ש" * 70, 1), ("ש" * 71, 2), ("é" * 10 + "ê", 1),  # Hebrew, "ê": 70 characters, then 67 per text message
    ("{}" * 40, 1), ("{}" * 41, 2),  # { and } count double (alphabet extension)
])
def test_segments_are_counted_like_operators_do(texte, attendu):
    assert sms.segments(texte) == attendu


def test_too_long_or_empty_text_is_refused(client, auth):
    p = creer(client, auth, sms_accepte=True)
    with pytest.raises(sms.EnvoiRefuse, match=re.escape(t("serveur.sms_trop_long", max=sms.SEGMENTS_MAX))):
        envoyer(p["id"], "ש" * (67 * sms.SEGMENTS_MAX + 1))
    with pytest.raises(sms.EnvoiRefuse, match=re.escape(t("serveur.sms_vide"))):
        envoyer(p["id"], "   ")


def test_daily_limit_per_doctor(client, auth, monkeypatch):
    monkeypatch.setattr(get_settings(), "sms_max_par_jour", 2)
    p = creer(client, auth, sms_accepte=True)
    envoyer(p["id"])
    envoyer(p["id"])
    with pytest.raises(sms.EnvoiRefuse, match=re.escape(t("serveur.sms_limite", max=2))):
        envoyer(p["id"])
    with SessionLocal() as db:  # more than 24 h: no longer counts
        for m in db.query(Message):
            m.created_at = datetime.now(UTC) - timedelta(hours=25)
        db.commit()
    envoyer(p["id"])


def test_only_simulation_can_be_configured_for_now():
    """No real provider plugged in: a configuration that would ask for one is refused at start-up."""
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Settings(sms_backend="brevo")
    with pytest.raises(ValidationError):
        Settings(sms_expediteur="NomBeaucoupTropLong")  # 11 characters at most (operators' standard)


# ---------- History, confidentiality ----------

def test_history_is_encrypted_and_listed_newest_first(client, auth):
    p = creer(client, auth, sms_accepte=True)
    premier = envoyer(p["id"], "Premier message", "resultats")  # a reminder would not be listed (12.2)
    second = envoyer(p["id"], "Second message", "resultats")
    with SessionLocal() as db:
        brut = db.execute(text("SELECT texte, destinataire FROM messages WHERE id = :i"), {"i": premier}).one()
    assert "Premier" not in brut[0] and "544123456" not in brut[1]
    liste = client.get(f"/api/patients/{p['id']}/messages", headers=auth).json()
    assert [m["id"] for m in liste] == [second, premier]
    assert liste[0] | {"created_at": None} == {"id": second, "type": "resultats", "statut": "simule", "segments": 1,
                                               "texte": "Second message", "destinataire": "+972 54-412-3456",
                                               "created_at": None, "document_id": None}


def test_history_is_private_hidden_when_archived_and_erased_with_patient(client, auth, fake_llm):
    p = creer(client, auth, sms_accepte=True)
    envoyer(p["id"])
    autre = make_doctor(client, "autre@example.com")
    assert client.get(f"/api/patients/{p['id']}/messages", headers=autre).status_code == 404
    export = client.get(f"/api/patients/{p['id']}/export", headers=auth).json()
    assert export["messages"][0]["statut"] == "simule"
    assert client.delete(f"/api/patients/{p['id']}", headers=auth).json()["resultat"] == "supprime"
    with SessionLocal() as db:
        assert db.query(Message).count() == 0


def test_archived_patient_messages_are_hidden(client, auth, fake_llm):
    p = creer(client, auth, sms_accepte=True)
    envoyer(p["id"])
    c = client.post(f"/api/patients/{p['id']}/consultations/text", json=TEXTE, headers=auth).json()
    client.post(f"/api/consultations/{c['id']}/validate", headers=auth)
    client.delete(f"/api/patients/{p['id']}", headers=auth)
    assert client.get(f"/api/patients/{p['id']}/messages", headers=auth).status_code == 404


def test_interface_says_nothing_is_really_sent(client):
    assert client.get("/api/config").json()["sms_simulation"] is True


# ---------- Interface ----------

def test_form_and_patient_page_have_the_messages_parts():
    debut = SOURCE.index("function formulairePatient(")
    formulaire = SOURCE[debut:SOURCE.index("\n}\n", debut)]
    assert 'type: "checkbox", id: "p-sms"' in formulaire and '"p-langue-messages"' in formulaire
    # Messages sent: their own page since 17.3d, a link from the file.
    debut = SOURCE.index("async function viewMessagesPatient(")
    assert "messagesPatient(" in SOURCE[debut:SOURCE.index("\n}\n", debut)]
    debut = SOURCE.index("function liensFiche(")
    assert '"messages"' in SOURCE[debut:SOURCE.index("\n}\n", debut)]
