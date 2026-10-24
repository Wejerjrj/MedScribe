"""Étape 14.3c : l'audio d'une écoute en direct coupée et jamais reprise ne reste pas sans fin sur le serveur.

Au bout de 7 jours sans paquet ni reprise, le serveur fait ce que « Terminer » aurait fait pour l'audio : il transcrit
TOUT ce qui reste (rien d'entendu n'est perdu), puis efface l'audio ; la consultation propose « Relancer la
rédaction » à partir du texte. Whisper en panne : rien n'est effacé, nouvel essai le lendemain (choix recommandé,
fait pendant la nuit du 20 au 21/10, à confirmer)."""

from datetime import UTC, datetime, timedelta

from app import flux, worker
from app.database import SessionLocal
from app.i18n import t
from app.models import AuditLog, Consultation, PaquetAudio
from tests.test_ecoute_directe import direct, envoyer, webm, whisper  # noqa: F401 (fixtures)


def _abandonner(cid: int, jours: int) -> None:
    with SessionLocal() as db:
        c = db.get(Consultation, cid)
        c.flux.mis_a_jour = datetime.now(UTC) - timedelta(days=jours)
        db.commit()


def _coupee_sans_transcription(client, auth, whisper, cid):  # noqa: F811
    """Deux paquets reçus pendant une panne de Whisper : rien n'est transcrit, l'audio attend en base (le premier
    déjà décodé dans `flux.audio`, le second encore en paquet)."""
    whisper.panne = True
    contenu = webm([1, 1, 0, 2, 2, 0])
    milieu = len(contenu) // 2
    assert envoyer(client, auth, cid, 0, contenu[:milieu]).status_code == 202
    assert envoyer(client, auth, cid, 1, contenu[milieu:]).status_code == 202
    with SessionLocal() as db:
        c = db.get(Consultation, cid)
        assert db.query(PaquetAudio).count() == 1 and c.flux.audio and not c.transcription
    whisper.panne = False


def test_abandoned_audio_is_transcribed_then_erased(client, auth, whisper, direct):  # noqa: F811
    cid = direct["id"]
    _coupee_sans_transcription(client, auth, whisper, cid)
    _abandonner(cid, 8)
    with SessionLocal() as db:
        assert flux.purger_abandonnes(db) == 1
    with SessionLocal() as db:
        c = db.get(Consultation, cid)
        assert c.transcription == "parole1 parole2"  # rien d'entendu n'est perdu
        assert db.query(PaquetAudio).count() == 0
        assert c.flux.en_tete is None and c.flux.octets is None and c.flux.audio is None
        assert c.flux.termine and c.status == "error" and c.warnings == [t("serveur.direct_relancer")]
        assert db.query(AuditLog).filter(AuditLog.action == "audio_efface", AuditLog.entity_id == cid).count() == 1


def test_recent_interruption_is_kept_for_resuming(client, auth, whisper, direct):  # noqa: F811
    cid = direct["id"]
    _coupee_sans_transcription(client, auth, whisper, cid)
    _abandonner(cid, 6)
    with SessionLocal() as db:
        assert flux.purger_abandonnes(db) == 0
        c = db.get(Consultation, cid)
        assert db.query(PaquetAudio).count() == 1 and c.flux.audio and not c.flux.termine


def test_whisper_failure_erases_nothing(client, auth, whisper, direct):  # noqa: F811
    cid = direct["id"]
    _coupee_sans_transcription(client, auth, whisper, cid)
    _abandonner(cid, 8)
    whisper.panne = True
    with SessionLocal() as db:
        assert flux.purger_abandonnes(db) == 0
    with SessionLocal() as db:
        assert db.query(PaquetAudio).count() == 1 and db.get(Consultation, cid).flux.audio  # nouvel essai demain
    whisper.panne = False
    with SessionLocal() as db:
        assert flux.purger_abandonnes(db) == 1


def test_relaunch_after_purge_drafts_from_the_text(client, auth, patient, whisper, direct):  # noqa: F811
    """« Relancer la rédaction » (13.1c) : la fiche le propose (plus « Reprendre ») ; le brouillon se rédige à partir de
    la transcription, sans audio."""
    from tests.test_ecoute_directe import lire

    cid = direct["id"]
    _coupee_sans_transcription(client, auth, whisper, cid)
    _abandonner(cid, 8)
    with SessionLocal() as db:
        flux.purger_abandonnes(db)
    resume = client.get(f"/api/patients/{patient['id']}", headers=auth).json()["consultations"][0]
    assert resume["a_relancer"] and not resume["en_direct"]
    assert client.post(f"/api/consultations/{cid}/direct/fin", headers=auth).status_code == 202
    c = lire(client, auth, cid)
    assert c["status"] == "draft" and c["transcription"].split() == ["parole1", "parole2"]


def test_beat_purges_every_day_and_the_task_never_raises(monkeypatch):
    tache = worker.celery_app.conf.beat_schedule["purger-audio-abandonne"]
    assert tache["task"] == "purger_audio_abandonne" and tache["schedule"].hour == {2}
    monkeypatch.setattr(flux, "purger_abandonnes", lambda db: 3)
    assert worker.purger_audio_abandonne_celery() == 3
    monkeypatch.setattr(flux, "purger_abandonnes", lambda db: 1 / 0)
    assert worker.purger_audio_abandonne_celery() == 0
