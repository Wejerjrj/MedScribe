"""Étape 12.1 : démo complète d'un cabinet en activité depuis 18 mois, pour que le propriétaire teste l'application
comme un vrai médecin (IA simulée, base séparée `demo.db`, lancée par `python -m tools.demo`).

Ce qui est vérifié : un cabinet crédible et varié est créé (patients, consultations sur 18 mois, agenda de la semaine,
tâches, documents reçus avec leur PDF, SMS déjà partis...), une seule fois ; CHAQUE écran répond sans erreur pour
chaque patient ; le lanceur ne touche jamais la vraie base ni la vraie IA ; Jarvis simulé répond clairement."""

from datetime import timedelta
from pathlib import Path

import pytest

from app import demo_cabinet, documents
from app.config import FUSEAU, get_settings
from app.database import SessionLocal
from app.demo import DEMO_EMAIL
from app.i18n import t
from app.models import Consultation, Doctor, Fichier, Message, Patient, RendezVous, Tache
from app.routers import agenda

RACINE = Path(__file__).parent.parent


@pytest.fixture
def cabinet(client):
    with SessionLocal() as db:
        demo_cabinet.remplir(db)
    r = client.post("/api/auth/login", data={"username": DEMO_EMAIL, "password": get_settings().demo_password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def compter(modele, *conditions) -> int:
    with SessionLocal() as db:
        return db.query(modele).filter(*conditions).count()


# ---------- Un cabinet crédible ----------

def test_a_busy_practice_is_created(cabinet):
    assert compter(Patient, Patient.archived_at.is_(None)) >= 15
    assert compter(Patient, Patient.archived_at.is_not(None)) == 1  # un patient parti (archivé)
    assert compter(Consultation, Consultation.archived_at.is_not(None)) == 1  # une consultation archivée à part
    assert compter(Consultation, Consultation.status == "validated") >= 40
    assert compter(Consultation, Consultation.status == "draft") >= 2
    assert compter(Consultation, Consultation.source == "manuel") == 1  # sans enregistrement (étape 12.4)
    assert compter(Consultation, Consultation.modifiee_le.is_not(None)) == 1  # corrigée après validation (12.5)
    assert compter(Tache) >= 6 and compter(Tache, Tache.faite_le.is_not(None)) >= 1
    assert compter(Fichier, Fichier.categorie == "document", Fichier.statut == "valide") >= 3
    assert compter(Fichier, Fichier.categorie == "document", Fichier.statut == "a_relire") == 1
    assert compter(Message, Message.type == "rappel_rdv") >= 1 and compter(Message, Message.type == "resultats") >= 1


def test_history_spans_eighteen_months(cabinet):
    maintenant = agenda.maintenant(FUSEAU)
    with SessionLocal() as db:
        dates = [c.created_at for c in db.query(Consultation)]
    plus_ancienne = min(d if d.tzinfo else d.replace(tzinfo=FUSEAU) for d in dates)
    assert maintenant - plus_ancienne > timedelta(days=450)


def test_patients_cover_every_feature(cabinet):
    with SessionLocal() as db:
        patients = db.query(Patient).all()
        langues = {p.langue_messages for p in patients if p.sms_accepte}
        assert {"he", "ar", "es", "ru"} <= langues and any(p.sms_accepte and p.langue_messages is None for p in patients)
        assert any(not p.sms_accepte for p in patients)
        assert any(p.telephone and p.telephone.startswith("+331") for p in patients)  # un fixe : pas de SMS
        assert any(p.telephone and not p.telephone.startswith("+") for p in patients)  # ancien numéro à vérifier
        assert any(p.allergies for p in patients) and any(p.date_naissance and p.date_naissance.year > 2012
                                                          for p in patients)  # un enfant
        doctor = db.query(Doctor).filter(Doctor.email == DEMO_EMAIL).one()
        assert doctor.prompt_personnalise  # préférences de rédaction


def test_agenda_of_the_week_is_busy_and_without_overlap(cabinet):
    aujourd_hui = agenda.maintenant(FUSEAU).date()
    with SessionLocal() as db:
        rdvs = sorted(db.query(RendezVous).all(), key=lambda r: r.debut)
    du_jour = [r for r in rdvs if agenda._depuis_base(r.debut).astimezone(FUSEAU).date() == aujourd_hui]
    assert len(du_jour) >= 6 and any(r.nom_libre for r in rdvs)  # un nouveau patient sans dossier
    for a, b in zip(rdvs, rdvs[1:], strict=False):
        assert agenda._depuis_base(a.debut) + timedelta(minutes=a.duree_minutes) <= agenda._depuis_base(b.debut)


def test_no_appointment_or_consultation_on_sunday_except_today(cabinet):
    aujourd_hui = agenda.maintenant(FUSEAU).date()
    with SessionLocal() as db:
        jours = [agenda._depuis_base(r.debut).astimezone(FUSEAU).date() for r in db.query(RendezVous)]
        jours += [agenda._depuis_base(c.created_at).astimezone(FUSEAU).date() for c in db.query(Consultation)
                  if c.status == "validated"]
    assert not [j for j in jours if j.weekday() == 6 and j != aujourd_hui]


@pytest.mark.parametrize("jour", ["2026-10-17", "2026-10-18", "2026-10-19"])  # samedi, dimanche, lundi
def test_practice_is_sound_whatever_the_day(client, monkeypatch, jour):
    """Les dates sont calculées depuis « maintenant » : la démo doit rester juste quel que soit le jour du lancement."""
    from datetime import datetime

    moment = datetime.fromisoformat(f"{jour}T10:00:00+02:00")
    monkeypatch.setattr(agenda, "maintenant", lambda fuseau: moment.astimezone(fuseau))
    with SessionLocal() as db:
        demo_cabinet.remplir(db)
        rdvs = sorted(db.query(RendezVous).all(), key=lambda r: agenda._depuis_base(r.debut))
    for a, b in zip(rdvs, rdvs[1:], strict=False):
        assert agenda._depuis_base(a.debut) + timedelta(minutes=a.duree_minutes) <= agenda._depuis_base(b.debut)
    assert all(agenda._depuis_base(r.debut).astimezone(FUSEAU).date().weekday() != 6
               or agenda._depuis_base(r.debut).astimezone(FUSEAU).date() == moment.date() for r in rdvs)


def test_received_documents_have_real_pdfs_matching_their_values(cabinet):
    with SessionLocal() as db:
        for f in db.query(Fichier).filter(Fichier.categorie == "document"):
            texte = documents.lire_pdf(f.contenu)[0]
            for r in (f.analyse or {}).get("resultats", []):
                assert documents.compact(r["valeur"]) in documents.compact(texte), (f.nom, r)


def test_filling_twice_changes_nothing(cabinet):
    avant = compter(Consultation)
    with SessionLocal() as db:
        demo_cabinet.remplir(db)
    assert compter(Consultation) == avant and compter(Doctor) == 1


# ---------- Chaque écran répond ----------

def test_every_screen_answers_for_every_patient(client, cabinet):
    aujourd_hui = agenda.maintenant(FUSEAU).date()
    for url in ("/api/auth/me", "/api/patients", "/api/archives", "/api/rdv/prochains", "/api/taches",
                f"/api/rdv?debut={aujourd_hui - timedelta(days=7)}&fin={aujourd_hui + timedelta(days=7)}"):
        assert client.get(url, headers=cabinet).status_code == 200, url
    for p in client.get("/api/patients?limit=200", headers=cabinet).json():
        for suffixe in ("", "/documents", "/messages", "/export", "/resume-medical"):
            assert client.get(f"/api/patients/{p['id']}{suffixe}", headers=cabinet).status_code == 200, (p, suffixe)
        assert client.get(f"/api/rdv/patient/{p['id']}", headers=cabinet).status_code == 200
        for c in client.get(f"/api/patients/{p['id']}", headers=cabinet).json()["consultations"]:
            r = client.get(f"/api/consultations/{c['id']}", headers=cabinet)
            assert r.status_code == 200, c
            if r.json()["status"] == "validated":
                assert r.json()["consentement_id"]  # le PDF de consentement s'ouvre depuis la consultation
                assert client.get(f"/api/consultations/{c['id']}/pdf?kind=cr", headers=cabinet).status_code == 200
    # Espace « Archives » (étape 12.13) : la patiente partie et la consultation archivée à part se lisent.
    archives = client.get("/api/archives", headers=cabinet).json()
    for p in archives["patients"]:
        dossier = client.get(f"/api/archives/patients/{p['id']}", headers=cabinet).json()
        assert dossier["consultations"] and dossier["fichiers"]
        for c in dossier["consultations"]:
            assert client.get(f"/api/archives/consultations/{c['id']}", headers=cabinet).status_code == 200
    for c in archives["consultations"]:
        assert client.get(f"/api/archives/consultations/{c['id']}/pdf", headers=cabinet).status_code == 200


# ---------- Lanceur et Jarvis simulé ----------

def test_launcher_never_touches_the_real_base_or_the_real_ai():
    from tools import demo

    env = demo.environnement()
    assert env["DATABASE_URL"].endswith("/demo.db") and "medscribe.db" not in env["DATABASE_URL"]
    assert env["LLM_BACKEND"] == "stub" and env["ANTHROPIC_API_KEY"] == "" and env["DEMO_MODE"] == "true"
    assert env["AUDIO_TRAITEMENT_LOCAL"] == "true" and demo.PORT == 8001
    for nom in ("Lancer la démo.bat", "Remettre la démo à zéro.bat"):
        contenu = (RACINE / nom).read_text(encoding="utf-8")
        assert "tools.demo" in contenu and ".venv" in contenu


def test_simulated_jarvis_says_so_clearly(client, cabinet, monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_backend", "stub")
    r = client.post("/api/copilot/chat", json={"message": "Ajoute du Doliprane à Martin"}, headers=cabinet)
    assert r.status_code == 200 and r.json()["reply"] == t("serveur.jarvis_demo")
