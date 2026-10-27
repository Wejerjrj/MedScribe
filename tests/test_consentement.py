"""Étape 7.9 : le consentement du patient (son nom complet, écrit par lui-même, identique au dossier : étape 7.8) est
vérifié par le SERVEUR et journalisé pour chaque consultation. Sans lui, rien n'est envoyé à l'IA ni écrit sur le
disque. Le navigateur ne fait que guider : il peut être contourné."""

import pytest

from app import llm
from tests.conftest import TRANSCRIPTION


def texte(client, auth, patient_id, consentement):
    corps = {"transcription": TRANSCRIPTION}
    if consentement is not None:
        corps["consentement"] = consentement
    return client.post(f"/api/patients/{patient_id}/consultations/text", json=corps, headers=auth)


def audio(client, auth, patient_id, consentement):
    data = {} if consentement is None else {"consentement": consentement}
    return client.post(f"/api/patients/{patient_id}/consultations/audio", data=data,
                       files={"audio": ("a.webm", b"fake-audio", "audio/webm")}, headers=auth)


@pytest.mark.parametrize("saisie", ["Jean Dupont", "Dupont Jean", "  jean   DUPONT ", "JEAN DUPONT"])
def test_full_name_in_either_order_is_accepted(client, auth, patient, fake_llm, saisie):
    assert texte(client, auth, patient["id"], saisie).status_code == 201


@pytest.mark.parametrize("saisie", ["Jean", "Dupont", "Jean Dupond", "Jean-Dupont", "J. Dupont", "Jean Dupont Jr", "",
                                    "   "], ids=lambda s: repr(s))
def test_anything_else_is_refused_before_calling_the_ai(client, auth, patient, monkeypatch, saisie):
    appels = []
    monkeypatch.setattr(llm.compte_rendu, "extract_from_text", lambda *a: appels.append(a))
    r = texte(client, auth, patient["id"], saisie)
    assert r.status_code == 422 and appels == []
    assert client.get(f"/api/patients/{patient['id']}", headers=auth).json()["consultations"] == []


def test_consent_is_required(client, auth, patient, fake_llm):
    assert texte(client, auth, patient["id"], None).status_code == 422
    assert audio(client, auth, patient["id"], None).status_code == 422


def test_accents_must_match_the_record(client, auth, fake_llm):
    p = client.post("/api/patients", json={"nom": "Lefèvre", "prenom": "Hélène"}, headers=auth).json()
    assert texte(client, auth, p["id"], "Helene Lefevre").status_code == 422
    assert texte(client, auth, p["id"], "Hélène Lefèvre").status_code == 201


def test_another_patients_name_is_refused(client, auth, patient, fake_llm):
    client.post("/api/patients", json={"nom": "Martin", "prenom": "Paul"}, headers=auth)
    assert texte(client, auth, patient["id"], "Paul Martin").status_code == 422


def test_refused_audio_is_never_written_to_disk(client, auth, patient, monkeypatch, tmp_path):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "audio_tmp_dir", str(tmp_path))
    assert audio(client, auth, patient["id"], "Quelqu'un d'autre").status_code == 422
    assert list(tmp_path.iterdir()) == []
    assert client.get(f"/api/patients/{patient['id']}", headers=auth).json()["consultations"] == []


def test_valid_audio_consent_is_accepted(client, auth, patient, fake_llm):
    assert audio(client, auth, patient["id"], "Jean Dupont").status_code == 202


def test_consent_is_traced_for_each_consultation(client, auth, patient, fake_llm):
    cid_texte = texte(client, auth, patient["id"], "Jean Dupont").json()["id"]
    cid_audio = audio(client, auth, patient["id"], "Dupont Jean").json()["id"]
    journal = [(a["action"], a["entity"], a["entity_id"]) for a in client.get("/api/audit", headers=auth).json()]
    assert ("consentement", "consultation", cid_texte) in journal
    assert ("consentement", "consultation", cid_audio) in journal
