"""Étape 11.11 : socle d'envoi de messages (SMS) aux patients, base des rappels (11.12) et des messages de résultats
(11.13). Un seul point d'envoi (`app.sms.envoyer_sms`) : accord du patient coché par le médecin, numéro de portable au
format international, texte borné, limite d'envoi, historique chiffré, journal sans contenu. Mode « simulation » par
défaut : rien ne part réellement tant qu'aucun fournisseur n'est branché."""

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text

from app import sms
from app.config import Settings, get_settings
from app.database import SessionLocal
from app.i18n import t
from app.models import AuditLog, Doctor, Message, Patient
from app.schemas import CHAMPS_DOSSIER
from tests.conftest import TEXTE, make_doctor

SOURCE = (Path(__file__).parent.parent / "app" / "static" / "app.js").read_text(encoding="utf-8")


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


# ---------- Accord du patient et langue des messages (dossier) ----------

def test_sms_are_refused_by_default(client, auth):
    p = creer(client, auth)
    assert p["sms_accepte"] is False and p["sms_accepte_le"] is None and p["langue_messages"] is None


def test_agreement_is_dated_and_withdrawn(client, auth):
    p = creer(client, auth, sms_accepte=True, langue_messages="he")
    assert p["sms_accepte"] is True and p["sms_accepte_le"] and p["langue_messages"] == "he"
    date_accord = p["sms_accepte_le"]
    meme = client.put(f"/api/patients/{p['id']}", json={**p, "adresse": "1 rue X"}, headers=auth).json()
    # Date de l'accord inchangée tant qu'il n'est pas retiré (SQLite rend la date sans le « Z » final).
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
    """L'accord se recueille auprès du patient : le médecin le coche lui-même, jamais Jarvis sur une phrase."""
    assert "sms_accepte" not in CHAMPS_DOSSIER and "langue_messages" not in CHAMPS_DOSSIER


# ---------- Envoi : contrôles ----------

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
    ({"sms_accepte": True, "telephone": "03-555-1234"}, "serveur.sms_numero_fixe"),  # un fixe ne reçoit pas de SMS
])
def test_sending_is_refused_without_agreement_or_mobile(client, auth, champs, cle):
    p = creer(client, auth, **champs)
    with pytest.raises(sms.EnvoiRefuse, match=re.escape(t(cle))):
        envoyer(p["id"])
    with SessionLocal() as db:
        assert db.query(Message).count() == 0


def test_old_number_without_country_code_is_refused(client, auth):
    p = creer(client, auth, sms_accepte=True)
    with SessionLocal() as db:  # numéro d'avant 11.5 : jamais deviné
        db.get(Patient, p["id"]).telephone = "0544123456"
        db.commit()
    with pytest.raises(sms.EnvoiRefuse, match=re.escape(t("serveur.sms_numero_invalide"))):
        envoyer(p["id"])


@pytest.mark.parametrize("texte, attendu", [
    ("a" * 160, 1), ("a" * 161, 2), ("a" * 306, 2), ("a" * 307, 3),  # alphabet SMS de base : 160, puis 153 par SMS
    ("Résultats à 10 h, merci.", 1),  # é et à font partie de l'alphabet SMS de base
    ("ש" * 70, 1), ("ש" * 71, 2), ("é" * 10 + "ê", 1),  # hébreu, « ê » : 70 caractères, puis 67 par SMS
    ("{}" * 40, 1), ("{}" * 41, 2),  # { et } comptent double (extension de l'alphabet)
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
    with SessionLocal() as db:  # plus de 24 h : ne compte plus
        for m in db.query(Message):
            m.created_at = datetime.now(UTC) - timedelta(hours=25)
        db.commit()
    envoyer(p["id"])


def test_only_simulation_can_be_configured_for_now():
    """Aucun fournisseur réel branché : une configuration qui en demanderait un est refusée au démarrage."""
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Settings(sms_backend="brevo")
    with pytest.raises(ValidationError):
        Settings(sms_expediteur="NomBeaucoupTropLong")  # 11 caractères au plus (norme des opérateurs)


# ---------- Historique, confidentialité ----------

def test_history_is_encrypted_and_listed_newest_first(client, auth):
    p = creer(client, auth, sms_accepte=True)
    premier = envoyer(p["id"], "Premier message", "resultats")  # un rappel ne serait pas listé (12.2)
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
    # Messages envoyés : leur propre page depuis 17.3d, un lien depuis la fiche.
    debut = SOURCE.index("async function viewMessagesPatient(")
    assert "messagesPatient(" in SOURCE[debut:SOURCE.index("\n}\n", debut)]
    debut = SOURCE.index("function liensFiche(")
    assert '"messages"' in SOURCE[debut:SOURCE.index("\n}\n", debut)]
