"""Étape 12.1 : démo complète d'un cabinet en activité depuis 18 mois, pour que le propriétaire teste l'application
comme un vrai médecin (IA simulée, base séparée `demo.db`, lancée par `python -m tools.demo`).

Ce qui est vérifié : un cabinet crédible et varié est créé (patients, consultations sur 18 mois, agenda de la semaine,
tâches, documents reçus avec leur PDF, SMS déjà partis...), une seule fois ; CHAQUE écran répond sans erreur pour
chaque patient ; le lanceur ne touche jamais la vraie base ni la vraie IA ; Jarvis simulé répond clairement.

Étape 12.15c : deux cabinets, le cabinet français (tests, PDF de vente en français) et un cabinet israélien en hébreu
(la démo, PDF de vente en hébreu et en anglais) ; les tests communs sont joués pour les deux."""

import unicodedata
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app import demo_cabinet, documents
from app.config import get_settings
from app.database import SessionLocal
from app.demo import DEMO_EMAIL
from app.i18n import t
from app.models import Consultation, Doctor, Fichier, Message, Patient, RendezVous, Tache
from app.routers import agenda
from app.routers.medicaments import est_medicament_valide
from app.schemas import CAISSES_MALADIE, tz_valide

RACINE = Path(__file__).parent.parent
FUSEAUX = {"FR": ZoneInfo("Europe/Paris"), "IL": ZoneInfo("Asia/Jerusalem")}
# Jours sans consultation (lundi = 0) : le dimanche en France ; le vendredi et le samedi (chabbat) en Israël.
JOURS_FERMES = {"FR": {6}, "IL": {4, 5}}


def connexion(client) -> dict:
    r = client.post("/api/auth/login", data={"username": DEMO_EMAIL, "password": get_settings().demo_password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(params=["FR", "IL"])
def pays(request):
    return request.param


@pytest.fixture
def cabinet(client, pays):
    with SessionLocal() as db:
        demo_cabinet.remplir(db, pays)
    return connexion(client)


def compter(modele, *conditions) -> int:
    with SessionLocal() as db:
        return db.query(modele).filter(*conditions).count()


def hebreu(texte: str | None) -> bool:
    return any(unicodedata.bidirectional(c) == "R" for c in texte or "")


# ---------- Un cabinet crédible ----------

def test_reports_show_a_clinical_exam(cabinet, pays):
    """Section « examen clinique » (13.1f2b2) visible dans la démo : des consultations la remplissent, dans la langue
    du cabinet, et une porte le poids mesuré."""
    with SessionLocal() as db:
        examens = [c.compte_rendu for c in db.query(Consultation) if (c.compte_rendu or {}).get("examen_clinique")]
    assert len(examens) >= 2
    assert all(hebreu(" ".join(cr["examen_clinique"])) == (pays == "IL") for cr in examens)
    assert any((cr.get("mesures") or {}).get("poids_kg") for cr in examens)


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


def test_history_spans_eighteen_months(cabinet, pays):
    maintenant = agenda.maintenant(FUSEAUX[pays])
    with SessionLocal() as db:
        dates = [c.created_at for c in db.query(Consultation)]
    plus_ancienne = min(d if d.tzinfo else d.replace(tzinfo=FUSEAUX[pays]) for d in dates)
    assert maintenant - plus_ancienne > timedelta(days=450)


def test_french_patients_cover_every_feature(client):
    with SessionLocal() as db:
        demo_cabinet.remplir(db)  # le cabinet français reste celui par défaut (tests, PDF de vente en français)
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
        assert doctor.pays == "FR" and doctor.langue == "fr"


def test_israeli_practice_is_set_in_israel(client):
    """Étape 12.15c : un cabinet de Tel-Aviv, comme l'inscription d'un médecin israélien le crée."""
    with SessionLocal() as db:
        demo_cabinet.remplir(db, "IL")
        doctor = db.query(Doctor).filter(Doctor.email == DEMO_EMAIL).one()
        assert (doctor.pays, doctor.fuseau, doctor.langue) == ("IL", "Asia/Jerusalem", "he")
        assert doctor.numero_licence and not doctor.rpps and len(doctor.code_postal) == 7
        assert hebreu(doctor.full_name) and hebreu(doctor.prompt_personnalise)
        assert doctor.telephone.startswith("+972")
        actifs = db.query(Patient).filter(Patient.archived_at.is_(None)).all()
        tous = db.query(Patient).all()
        assert all(hebreu(p.nom) and hebreu(p.prenom) for p in tous)
        assert all(tz_valide(p.numero_identite) and p.caisse_maladie in CAISSES_MALADIE for p in tous)
        assert not any(p.numero_secu for p in tous)
        assert len({p.numero_identite for p in tous}) == len(tous)  # jamais deux fois la même ת״ז
        telephones = [p.telephone or "" for p in actifs]
        assert sum(n.startswith("+9725") for n in telephones) >= 12  # des portables israéliens
        assert any(n.startswith("+9723") for n in telephones)  # un fixe de Tel-Aviv : pas de SMS
        assert any(n.startswith("+33") for n in telephones)  # un numéro français : SMS refusé (étape 12.8)
        assert any(n and not n.startswith("+") for n in telephones)  # ancien numéro à vérifier
        langues = {p.langue_messages for p in actifs if p.sms_accepte}
        assert {"ar", "ru", "en", "fr"} <= langues and None in langues  # None : la langue du médecin (hébreu)
        assert any(not p.sms_accepte for p in actifs) and any(p.allergies for p in actifs)
        assert any(p.date_naissance.year > 2012 for p in actifs) and any(p.date_naissance.year < 1945 for p in actifs)


def test_israeli_reports_are_in_hebrew_with_drugs_of_the_israeli_registry(client):
    """Comptes-rendus et ordonnances en hébreu (la langue du médecin), noms du registre israélien en lettres latines
    (comme le demande le prompt d'un cabinet israélien) ; consultations parlées en plusieurs langues."""
    with SessionLocal() as db:
        demo_cabinet.remplir(db, "IL")
        consultations = db.query(Consultation).all()
        assert all(hebreu(c.compte_rendu["motif_consultation"]) for c in consultations)
        medicaments = [m["nom"] for c in consultations for m in c.ordonnance["medicaments"]]
        assert len(medicaments) >= 25
        assert [m for m in medicaments if not est_medicament_valide(m, "IL")] == []
        assert not [m for m in medicaments if hebreu(m)]
        assert {"he", "ar", "ru", "en", "fr"} <= {c.langue_source for c in consultations if c.source == "audio"}
        assert all(hebreu(c.transcription) for c in consultations)  # le médecin parle hébreu


def test_israeli_documents_consents_and_sms_are_in_hebrew(client):
    with SessionLocal() as db:
        demo_cabinet.remplir(db, "IL")
        recus = db.query(Fichier).filter(Fichier.categorie == "document").all()
        assert recus and all(hebreu(documents.lire_pdf(f.contenu)[0]) for f in recus)
        assert all(hebreu(f.analyse["titre"]) and f.analyse["langue_document"] == "he" for f in recus)
        consentement = db.query(Fichier).filter(Fichier.categorie == "consentement").first()
        assert hebreu(documents.lire_pdf(consentement.contenu)[0])  # texte juridique du pays du cabinet (12.11)
        messages = db.query(Message).all()
        assert any(m.type == "resultats" and hebreu(m.texte) for m in messages)
        assert any(m.type == "rappel_rdv" for m in messages)
        francais = [p.id for p in db.query(Patient) if (p.telephone or "").startswith("+33")]
        assert not [m for m in messages if m.patient_id in francais]  # SMS seulement dans le pays du cabinet


def test_agenda_of_the_week_is_busy_and_without_overlap(cabinet, pays):
    aujourd_hui = agenda.maintenant(FUSEAUX[pays]).date()
    with SessionLocal() as db:
        rdvs = sorted(db.query(RendezVous).all(), key=lambda r: r.debut)
    du_jour = [r for r in rdvs if agenda._depuis_base(r.debut).astimezone(FUSEAUX[pays]).date() == aujourd_hui]
    assert len(du_jour) >= 6 and any(r.nom_libre for r in rdvs)  # un nouveau patient sans dossier
    for a, b in zip(rdvs, rdvs[1:], strict=False):
        assert agenda._depuis_base(a.debut) + timedelta(minutes=a.duree_minutes) <= agenda._depuis_base(b.debut)


def test_no_appointment_or_consultation_on_a_closed_day_except_today(cabinet, pays):
    fuseau = FUSEAUX[pays]
    aujourd_hui = agenda.maintenant(fuseau).date()
    with SessionLocal() as db:
        jours = [agenda._depuis_base(r.debut).astimezone(fuseau).date() for r in db.query(RendezVous)]
        jours += [agenda._depuis_base(c.created_at).astimezone(fuseau).date() for c in db.query(Consultation)
                  if c.status == "validated"]
        jours += jours_des_taches(db, fuseau)
    assert not [j for j in jours if j.weekday() in JOURS_FERMES[pays] and j != aujourd_hui]


def jours_des_taches(db, fuseau) -> list:
    """Étape 12.15d2 : échéance, création et date « faite » des tâches (une tâche le samedi, vue à la visite de 12.15d,
    n'est pas crédible pour un cabinet israélien)."""
    jours = []
    for tache in db.query(Tache):
        jours.append(tache.echeance)
        jours += [agenda._depuis_base(m).astimezone(fuseau).date() for m in (tache.created_at, tache.faite_le) if m]
    return jours


@pytest.mark.parametrize("pays", ["FR", "IL"])
@pytest.mark.parametrize("jour", ["2026-10-16", "2026-10-17", "2026-10-18", "2026-10-19"])  # vendredi à lundi
def test_practice_is_sound_whatever_the_day(client, monkeypatch, jour, pays):
    """Les dates sont calculées depuis « maintenant » : la démo doit rester juste quel que soit le jour du lancement."""
    from datetime import datetime

    fuseau = FUSEAUX[pays]
    moment = datetime.fromisoformat(f"{jour}T10:00:00").replace(tzinfo=fuseau)
    monkeypatch.setattr(agenda, "maintenant", lambda f: moment.astimezone(f))
    with SessionLocal() as db:
        demo_cabinet.remplir(db, pays)
        rdvs = sorted(db.query(RendezVous).all(), key=lambda r: agenda._depuis_base(r.debut))
        taches = jours_des_taches(db, fuseau)
        en_retard = [t for t in db.query(Tache) if t.faite_le is None and t.echeance < moment.date()]
    for a, b in zip(rdvs, rdvs[1:], strict=False):
        assert agenda._depuis_base(a.debut) + timedelta(minutes=a.duree_minutes) <= agenda._depuis_base(b.debut)
    jours = [agenda._depuis_base(r.debut).astimezone(fuseau).date() for r in rdvs]
    assert not [j for j in jours + taches if j.weekday() in JOURS_FERMES[pays] and j != moment.date()]
    assert en_retard  # la tâche en retard le reste une fois décalée
    assert sum(j == moment.date() for j in jours) >= 6  # aujourd'hui ne bouge jamais, même un jour fermé


def test_received_documents_have_real_pdfs_matching_their_values(cabinet):
    with SessionLocal() as db:
        for f in db.query(Fichier).filter(Fichier.categorie == "document"):
            texte = documents.lire_pdf(f.contenu)[0]
            for r in (f.analyse or {}).get("resultats", []):
                assert documents.compact(r["valeur"]) in documents.compact(texte), (f.nom, r)


def test_filling_twice_changes_nothing(cabinet, pays):
    avant = compter(Consultation)
    with SessionLocal() as db:
        demo_cabinet.remplir(db, pays)
    assert compter(Consultation) == avant and compter(Doctor) == 1


# ---------- Chaque écran répond ----------

def test_every_screen_answers_for_every_patient(client, cabinet, pays):
    aujourd_hui = agenda.maintenant(FUSEAUX[pays]).date()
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


def test_launcher_opens_the_israeli_cabinet_unless_asked_otherwise():
    """Étape 12.15d : « Lancer la démo » ouvre le cabinet israélien (choix du propriétaire) ; le français reste
    possible avec `--pays FR`."""
    from tools import demo

    assert demo.arguments([]).pays == "IL"
    assert demo.arguments(["--pays", "FR"]).pays == "FR"
    assert demo.arguments(["--reset"]).reset and demo.arguments(["--reset"]).pays == "IL"
    with pytest.raises(SystemExit):
        demo.arguments(["--pays", "DE"])  # seuls les cabinets qui existent


def test_launcher_replaces_a_demo_of_another_country(tmp_path):
    """Une demo.db créée avant 12.15d contient le cabinet français : `remplir` ne la toucherait pas (une seule fois),
    le propriétaire verrait encore Paris. Le lanceur la reconnaît et la recrée ; une démo du bon pays est gardée."""
    import sqlite3
    from contextlib import closing

    from tools import demo

    base = tmp_path / "demo.db"
    assert not demo.cabinet_a_remplacer(base, "IL")  # pas encore de démo : rien à remplacer
    with closing(sqlite3.connect(base)) as cx:
        cx.execute("CREATE TABLE doctors (email TEXT, pays TEXT)")
    assert not demo.cabinet_a_remplacer(base, "IL")  # base sans le compte de démo : elle sera remplie
    with closing(sqlite3.connect(base)) as cx, cx:
        cx.execute("INSERT INTO doctors VALUES (?, 'FR')", (DEMO_EMAIL,))
    assert demo.cabinet_a_remplacer(base, "IL")
    assert not demo.cabinet_a_remplacer(base, "FR")
    (tmp_path / "vide.db").write_bytes(b"")
    assert not demo.cabinet_a_remplacer(tmp_path / "vide.db", "IL")  # base neuve, pas encore migrée


def test_simulated_jarvis_says_so_clearly(client, cabinet, pays, monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_backend", "stub")
    r = client.post("/api/copilot/chat", json={"message": "Ajoute du Doliprane à Martin"}, headers=cabinet)
    langue = {"FR": "fr", "IL": "he"}[pays]  # dans la langue du médecin
    assert r.status_code == 200 and r.json()["reply"] == t("serveur.jarvis_demo", langue)
