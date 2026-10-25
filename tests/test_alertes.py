"""Étape 14.6 : détection d'incidents de sécurité. Trois signaux : un médecin qui ouvre une quantité anormale de
dossiers en peu de temps (compte volé, extraction), une rafale de connexions échouées (tentative de devinette), un
journal des accès altéré (14.4a). Une alerte = une ligne d'erreur dans les journaux + une ligne du journal des accès
+ un message à `ALERT_WEBHOOK_URL` s'il est réglé. Jamais un nom, un patient ni un contenu médical."""

import json
import urllib.request
from datetime import UTC, datetime, timedelta

from app import alertes, audit
from app.config import get_settings
from app.database import SessionLocal
from app.models import AuditLog


def ajouter(n, action="view", entity="patient", doctor_id=1, il_y_a_min=1, distincts=True):
    with SessionLocal() as db:
        for i in range(n):
            db.add(AuditLog(doctor_id=doctor_id, action=action, entity=entity, entity_id=i if distincts else 1,
                            created_at=datetime.now(UTC) - timedelta(minutes=il_y_a_min)))
        db.commit()


def detecter():
    with SessionLocal() as db:
        return alertes.detecter(db)


def test_normal_activity_raises_nothing(client):
    ajouter(10)
    ajouter(5, action="login_failed", entity="auth", doctor_id=None)
    assert detecter() == []


def test_mass_access_by_one_doctor_is_detected(client, caplog):
    ajouter(40)
    with caplog.at_level("ERROR"):
        trouvees = detecter()
    assert [a["type"] for a in trouvees] == ["acces_massif"]
    assert "ALERTE SÉCURITÉ" in caplog.text and "acces_massif" in caplog.text


def test_reading_the_same_dossier_again_and_again_is_not_mass_access(client):
    ajouter(80, distincts=False)
    assert detecter() == []


def test_old_accesses_do_not_count(client):
    ajouter(40, il_y_a_min=120)
    assert detecter() == []


def test_mass_access_is_per_doctor(client):
    ajouter(20, doctor_id=1)
    ajouter(20, doctor_id=2)
    assert detecter() == []


def test_failed_login_burst_is_detected(client):
    ajouter(25, action="login_failed", entity="auth", doctor_id=None)
    assert [a["type"] for a in detecter()] == ["connexions_echouees"]


def test_an_altered_journal_is_detected(client):
    ajouter(4, il_y_a_min=10)
    with SessionLocal() as db:
        audit.sceller(db)
        db.query(AuditLog).filter(AuditLog.entity_id == 2).one().action = "x"
        db.commit()
    assert [a["type"] for a in detecter()] == ["journal_altere"]


def test_the_same_alert_is_not_repeated_every_hour(client):
    ajouter(40)
    assert len(detecter()) == 1
    assert detecter() == []
    with SessionLocal() as db:
        assert db.query(AuditLog).filter(AuditLog.action == "alerte_securite").count() == 1


def test_webhook_gets_a_message_without_any_personal_data(client, monkeypatch):
    envoyes = []

    def faux(req, timeout=None):
        envoyes.append((req.full_url, json.loads(req.data), timeout))

        class R:
            def __enter__(s): return s
            def __exit__(s, *a): return False
        return R()

    monkeypatch.setattr(urllib.request, "urlopen", faux)
    monkeypatch.setenv("ALERT_WEBHOOK_URL", "https://alertes.example/hook")
    get_settings.cache_clear()
    try:
        ajouter(40, doctor_id=7)
        detecter()
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
    url, corps, timeout = envoyes[0]
    assert url == "https://alertes.example/hook" and timeout <= 10
    assert corps["type"] == "acces_massif" and corps["medecin"] == 7 and corps["nombre"] >= 40
    assert set(corps) <= {"type", "medecin", "nombre", "quand", "text"}


def test_webhook_down_never_breaks_detection(client, monkeypatch):
    def casse(req, timeout=None):
        raise OSError("réseau")

    monkeypatch.setattr(urllib.request, "urlopen", casse)
    monkeypatch.setenv("ALERT_WEBHOOK_URL", "https://alertes.example/hook")
    get_settings.cache_clear()
    try:
        ajouter(40)
        assert len(detecter()) == 1
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_detection_task_is_scheduled_and_never_raises(client, monkeypatch):
    from app.worker import celery_app, detecter_incidents_celery

    assert "detecter-incidents" in celery_app.conf.beat_schedule
    ajouter(40)
    assert detecter_incidents_celery() == 1
    monkeypatch.setattr(alertes, "detecter", lambda db: (_ for _ in ()).throw(RuntimeError("x")))
    assert detecter_incidents_celery() == 0


def test_the_drill_triggers_the_alarm_and_leaves_no_trace(client):
    """L'exercice (`python -m app.alertes exercice`) simule un accès en masse, vérifie que l'alerte part, puis retire ses
    lignes : on s'entraîne sans polluer le journal."""
    with SessionLocal() as db:
        assert alertes.exercice(db) is True
        assert db.query(AuditLog).count() == 0


# ---------- Messagerie (étape 16.5g) ----------

def test_a_burst_of_received_emails_is_detected_per_doctor(client):
    ajouter(70, action="courriel_recu", entity="courriel")
    ajouter(40, action="courriel_refuse", entity="courriel")  # refusés par les limites : comptent aussi
    ajouter(90, action="courriel_recu", entity="courriel", doctor_id=2)  # un autre médecin, sous le seuil
    (alerte,) = detecter()
    assert alerte["type"] == "rafale_courriels" and alerte["medecin"] == 1 and alerte["nombre"] == 110


def test_mass_sending_by_one_doctor_is_detected(client):
    ajouter(30, action="courriel_envoye", entity="courriel")
    ajouter(25, action="courriel_simule", entity="courriel")
    (alerte,) = detecter()
    assert alerte["type"] == "envois_massifs" and alerte["medecin"] == 1 and alerte["nombre"] == 55


def test_guessing_ids_on_document_links_is_detected(client):
    ajouter(8, action="lien_echec", entity="lien", doctor_id=1)
    ajouter(8, action="lien_echec", entity="lien", doctor_id=2)  # tous liens et médecins confondus
    (alerte,) = detecter()
    assert alerte["type"] == "essais_liens" and alerte["medecin"] is None and alerte["nombre"] == 16


def test_normal_mail_activity_raises_nothing(client):
    ajouter(60, action="courriel_recu", entity="courriel")
    ajouter(20, action="courriel_envoye", entity="courriel")
    ajouter(4, action="lien_echec", entity="lien")
    assert detecter() == []


def test_mail_alerts_are_documented_in_the_incident_procedure():
    from pathlib import Path

    for nom in ("incident_fr.md", "incident_he.md"):
        texte = (Path(__file__).parent.parent / "docs" / "securite" / nom).read_text(encoding="utf-8")
        assert all(f"`{t}`" in texte for t in ("rafale_courriels", "envois_massifs", "essais_liens",
                                               "rafale_demandes_rdv")), nom


def test_a_burst_of_booking_requests_is_detected(client):
    """16.7d : 30 demandes de code en 15 min sur la page d'un médecin (inondation, créneaux bloqués)."""
    ajouter(35, action="prise_rdv_demande", entity="demande_rdv")
    (alerte,) = detecter()
    assert alerte["type"] == "rafale_demandes_rdv" and alerte["medecin"] == 1 and alerte["nombre"] == 35
