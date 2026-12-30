"""Step 12.1: full demo of a practice in business for 18 months, so that the owner can try the application like a real doctor
(simulated AI, separate database `demo.db`, started by `python -m tools.demo`).

What is checked: a believable and varied practice is created (patients, consultations over 18 months, the week's calendar,
tasks, received documents with their PDF, text messages already sent...), only once; EVERY screen answers without error for
every patient; the launcher never touches the real database or the real AI; the simulated Jarvis answers clearly.

Step 12.15c: Israeli practice in Hebrew. Step 13.3 (product sold in Israel only): the French practice is removed; the
demo, the sales PDFs and the public demo are Israeli."""

import inspect
import unicodedata
from datetime import timedelta
from itertools import pairwise
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app import demo_cabinet, documents
from app import demo_cabinet_il as israel
from app.config import get_settings
from app.database import SessionLocal, en_utc
from app.demo import DEMO_EMAIL
from app.i18n import t
from app.models import Consultation, Doctor, Fichier, Message, Patient, RendezVous, Tache
from app.routers import agenda
from app.routers.medicaments import est_medicament_valide
from app.schemas import CAISSES_MALADIE, tz_valide

RACINE = Path(__file__).parent.parent
FUSEAU = ZoneInfo("Asia/Jerusalem")
JOURS_FERMES = {4, 5}  # Monday = 0: no consultation on Friday or Saturday (Shabbat)


def connexion(client) -> dict:
    r = client.post("/api/auth/login", data={"username": DEMO_EMAIL, "password": get_settings().demo_password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def cabinet(client):
    with SessionLocal() as db:
        demo_cabinet.remplir(db)
    return connexion(client)


def compter(modele, *conditions) -> int:
    with SessionLocal() as db:
        return db.query(modele).filter(*conditions).count()


def hebreu(texte: str | None) -> bool:
    return any(unicodedata.bidirectional(c) == "R" for c in texte or "")


# ---------- A believable practice ----------

def test_only_the_israeli_cabinet_remains():
    """Step 13.3: no more French practice (Paris), no country choice when filling it, nor in the public demo."""
    assert list(inspect.signature(demo_cabinet.remplir).parameters) == ["db"]
    assert not hasattr(demo_cabinet, "CABINETS")
    for module in ("demo_cabinet", "demo_cabinet_il", "demo"):
        source = (RACINE / "app" / f"{module}.py").read_text(encoding="utf-8")
        assert not [mot for mot in ("Paris", "Vasseur", "rpps", "75001") if mot in source], module


def test_reports_show_a_clinical_exam(cabinet):
    """"Clinical examination" section (13.1f2b2) visible in the demo: some consultations fill it, in Hebrew, and one
    carries the measured weight."""
    with SessionLocal() as db:
        examens = [c.compte_rendu for c in db.query(Consultation) if (c.compte_rendu or {}).get("examen_clinique")]
    assert len(examens) >= 2
    assert all(hebreu(" ".join(cr["examen_clinique"])) for cr in examens)
    assert any((cr.get("mesures") or {}).get("poids_kg") for cr in examens)


def test_a_busy_practice_is_created(cabinet):
    assert compter(Patient, Patient.archived_at.is_(None)) >= 15
    assert compter(Patient, Patient.archived_at.is_not(None)) == 1  # a patient who left (archived)
    assert compter(Consultation, Consultation.archived_at.is_not(None)) == 1  # a consultation archived on its own
    assert compter(Consultation, Consultation.status == "validated") >= 40
    assert compter(Consultation, Consultation.status == "draft") >= 2
    assert compter(Consultation, Consultation.source == "manuel") == 1  # without recording (step 12.4)
    assert compter(Consultation, Consultation.modifiee_le.is_not(None)) == 1  # corrected after validation (12.5)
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


def test_israeli_practice_is_set_in_israel(cabinet):
    """Step 12.15c: a Tel Aviv practice, as the sign-up of an Israeli doctor creates it."""
    with SessionLocal() as db:
        doctor = db.query(Doctor).filter(Doctor.email == DEMO_EMAIL).one()
        assert (doctor.fuseau, doctor.langue) == ("Asia/Jerusalem", "he")
        assert doctor.numero_licence and len(doctor.code_postal) == 7
        assert hebreu(doctor.full_name) and hebreu(doctor.prompt_personnalise)  # writing preferences
        assert doctor.telephone.startswith("+972")
        actifs = db.query(Patient).filter(Patient.archived_at.is_(None)).all()
        tous = db.query(Patient).all()
        assert all(hebreu(p.nom) and hebreu(p.prenom) for p in tous)
        assert all(tz_valide(p.numero_identite) and p.caisse_maladie in CAISSES_MALADIE for p in tous)
        assert len({p.numero_identite for p in tous}) == len(tous)  # never the same ת״ז twice
        telephones = [p.telephone or "" for p in actifs]
        assert sum(n.startswith("+9725") for n in telephones) >= 12  # Israeli mobiles
        assert any(n.startswith("+9723") for n in telephones)  # a Tel Aviv landline: no text messages
        assert any(n.startswith("+33") for n in telephones)  # a French number: text message refused (step 12.8)
        assert any(n and not n.startswith("+") for n in telephones)  # old number to check
        langues = {p.langue_messages for p in actifs if p.sms_accepte}
        assert {"ar", "ru", "en", "fr"} <= langues and None in langues  # None: the doctor's language (Hebrew)
        assert any(not p.sms_accepte for p in actifs) and any(p.allergies for p in actifs)
        assert any(p.date_naissance.year > 2012 for p in actifs) and any(p.date_naissance.year < 1945 for p in actifs)


def test_israeli_reports_are_in_hebrew_with_drugs_of_the_israeli_registry(cabinet):
    """Reports and prescriptions in Hebrew (the doctor's language), Israeli registry names in Latin letters (as the prompt
    of an Israeli practice asks); consultations spoken in several languages."""
    with SessionLocal() as db:
        consultations = db.query(Consultation).all()
        assert all(hebreu(c.compte_rendu["motif_consultation"]) for c in consultations)
        medicaments = [m["nom"] for c in consultations for m in c.ordonnance["medicaments"]]
        assert len(medicaments) >= 25
        assert [m for m in medicaments if not est_medicament_valide(m)] == []
        assert not [m for m in medicaments if hebreu(m)]
        assert {"he", "ar", "ru", "en", "fr"} <= {c.langue_source for c in consultations if c.source == "audio"}
        assert all(hebreu(c.transcription) for c in consultations)  # the doctor speaks Hebrew


def test_israeli_documents_consents_and_sms_are_in_hebrew(cabinet):
    with SessionLocal() as db:
        recus = db.query(Fichier).filter(Fichier.categorie == "document").all()
        assert recus and all(hebreu(documents.lire_pdf(f.contenu)[0]) for f in recus)
        assert all(hebreu(f.analyse["titre"]) and f.analyse["langue_document"] == "he" for f in recus)
        consentement = db.query(Fichier).filter(Fichier.categorie == "consentement").first()
        assert hebreu(documents.lire_pdf(consentement.contenu)[0])  # legal text of the practice's country (12.11)
        messages = db.query(Message).all()
        assert any(m.type == "resultats" and hebreu(m.texte) for m in messages)
        assert any(m.type == "rappel_rdv" for m in messages)
        francais = [p.id for p in db.query(Patient) if (p.telephone or "").startswith("+33")]
        assert not [m for m in messages if m.patient_id in francais]  # text messages only in the practice's country


def test_agenda_of_the_week_is_busy_and_without_overlap(cabinet):
    aujourd_hui = agenda.maintenant(FUSEAU).date()
    with SessionLocal() as db:
        rdvs = sorted(db.query(RendezVous).all(), key=lambda r: r.debut)
    du_jour = [r for r in rdvs if en_utc(r.debut).astimezone(FUSEAU).date() == aujourd_hui]
    assert len(du_jour) >= 6 and any(r.nom_libre for r in rdvs)  # a new patient without a record
    for a, b in pairwise(rdvs):
        assert en_utc(a.debut) + timedelta(minutes=a.duree_minutes) <= en_utc(b.debut)


def test_no_appointment_or_consultation_on_a_closed_day_except_today(cabinet):
    fuseau = FUSEAU
    aujourd_hui = agenda.maintenant(fuseau).date()
    with SessionLocal() as db:
        jours = [en_utc(r.debut).astimezone(fuseau).date() for r in db.query(RendezVous)]
        jours += [en_utc(c.created_at).astimezone(fuseau).date() for c in db.query(Consultation)
                  if c.status == "validated"]
        jours += jours_des_taches(db, fuseau)
    assert not [j for j in jours if j.weekday() in JOURS_FERMES and j != aujourd_hui]


def jours_des_taches(db, fuseau) -> list:
    """Step 12.15d2: due date, creation and "done" date of the tasks (a task on Saturday, seen at the review of 12.15d, is
    not believable for an Israeli practice)."""
    jours = []
    for tache in db.query(Tache):
        jours.append(tache.echeance)
        jours += [en_utc(m).astimezone(fuseau).date() for m in (tache.created_at, tache.faite_le) if m]
    return jours


@pytest.mark.parametrize("jour", ["2026-10-16", "2026-10-17", "2026-10-18", "2026-10-19"])  # Friday to Monday
def test_practice_is_sound_whatever_the_day(client, monkeypatch, jour):
    """The dates are computed from "now": the demo must stay right whatever the day it is started."""
    from datetime import datetime

    fuseau = FUSEAU
    moment = datetime.fromisoformat(f"{jour}T10:00:00").replace(tzinfo=fuseau)
    monkeypatch.setattr(agenda, "maintenant", lambda f: moment.astimezone(f))
    with SessionLocal() as db:
        demo_cabinet.remplir(db)
        rdvs = sorted(db.query(RendezVous).all(), key=lambda r: en_utc(r.debut))
        taches = jours_des_taches(db, fuseau)
        en_retard = [t for t in db.query(Tache) if t.faite_le is None and t.echeance < moment.date()]
    for a, b in pairwise(rdvs):
        assert en_utc(a.debut) + timedelta(minutes=a.duree_minutes) <= en_utc(b.debut)
    jours = [en_utc(r.debut).astimezone(fuseau).date() for r in rdvs]
    assert not [j for j in jours + taches if j.weekday() in JOURS_FERMES and j != moment.date()]
    assert en_retard  # the overdue task stays overdue once shifted
    assert sum(j == moment.date() for j in jours) >= 6  # today never moves, even on a closed day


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


# ---------- Every screen answers ----------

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
            # The consent PDF opens from the recorded consultation; a manual consultation has none (17.4: no more PDF of the
            # reason).
            if r.json()["status"] == "validated":
                assert bool(r.json()["consentement_id"]) == (r.json()["source"] != "manuel"), c
                assert client.get(f"/api/consultations/{c['id']}/pdf?kind=cr", headers=cabinet).status_code == 200
    # "Archives" space (step 12.13): the patient who left and the consultation archived on its own can be read.
    archives = client.get("/api/archives", headers=cabinet).json()
    for p in archives["patients"]:
        dossier = client.get(f"/api/archives/patients/{p['id']}", headers=cabinet).json()
        assert dossier["consultations"] and dossier["fichiers"]
        for c in dossier["consultations"]:
            assert client.get(f"/api/archives/consultations/{c['id']}", headers=cabinet).status_code == 200
    for c in archives["consultations"]:
        assert client.get(f"/api/archives/consultations/{c['id']}/pdf", headers=cabinet).status_code == 200


# ---------- Launcher and simulated Jarvis ----------

def test_launcher_never_touches_the_real_base_or_the_real_ai():
    from tools import demo

    env = demo.environnement()
    assert env["DATABASE_URL"].endswith("/demo.db") and "medscribe.db" not in env["DATABASE_URL"]
    assert env["LLM_BACKEND"] == "stub" and env["ANTHROPIC_API_KEY"] == "" and env["DEMO_MODE"] == "true"
    assert env["AUDIO_TRAITEMENT_LOCAL"] == "true" and demo.PORT == 8001
    for nom in ("Lancer la démo.bat", "Remettre la démo à zéro.bat"):
        contenu = (RACINE / nom).read_text(encoding="utf-8")
        assert "tools.demo" in contenu and ".venv" in contenu


def test_a_fresh_clone_without_env_file_gets_its_own_stable_demo_keys(tmp_path, monkeypatch):
    """29/12: on a fresh clone (an interviewer trying the project) there is no .env, and the demo stopped at once
    (SECRET_KEY / ENCRYPTION_KEY missing). The demo now makes its own random keys once, next to its base, and reuses
    them on the next launch, so demo.db stays readable."""
    from cryptography.fernet import Fernet

    from tools import demo

    for nom in ("SECRET_KEY", "ENCRYPTION_KEY"):
        monkeypatch.delenv(nom, raising=False)
    base = tmp_path / "demo.db"
    cles = demo.cles_de_demo(base, fichier_env=tmp_path / ".env")
    assert set(cles) == {"SECRET_KEY", "ENCRYPTION_KEY"} and len(cles["SECRET_KEY"]) >= 32
    Fernet(cles["ENCRYPTION_KEY"].encode())  # a valid Fernet key
    assert (tmp_path / "demo.keys").exists()
    assert demo.cles_de_demo(base, fichier_env=tmp_path / ".env") == cles  # same keys at the next launch


def test_demo_keeps_the_keys_of_an_existing_env_file(tmp_path, monkeypatch):
    """On the owner's computer the .env already has both keys: nothing changes for his demo.db."""
    from tools import demo

    for nom in ("SECRET_KEY", "ENCRYPTION_KEY"):
        monkeypatch.delenv(nom, raising=False)
    env = tmp_path / ".env"
    env.write_text("SECRET_KEY=abc\nENCRYPTION_KEY=def\n", encoding="utf-8")
    assert demo.cles_de_demo(tmp_path / "demo.db", fichier_env=env) == {}
    assert not (tmp_path / "demo.keys").exists()
    env.write_text("SECRET_KEY=abc\nENCRYPTION_KEY=\n", encoding="utf-8")  # an empty key does not count
    assert set(demo.cles_de_demo(tmp_path / "demo.db", fichier_env=env)) == {"SECRET_KEY", "ENCRYPTION_KEY"}


def test_demo_interface_language_can_be_chosen_for_a_visitor(client):
    """29/12: an interviewer may not read Hebrew. `--langue en` opens the same Israeli clinic with the interface in
    English (the data stays Hebrew, like a real Israeli clinic); Hebrew stays the default."""
    from app.models import Doctor
    from tools import demo

    assert demo.arguments([]).langue == "he" and demo.arguments(["--langue", "en"]).langue == "en"
    with pytest.raises(SystemExit):
        demo.arguments(["--langue", "xx"])
    with SessionLocal() as db:
        demo_cabinet.remplir(db)
        demo.choisir_langue(db, "en")
    with SessionLocal() as db:
        assert db.query(Doctor).filter_by(email=DEMO_EMAIL).one().langue == "en"
    r = client.get("/api/auth/me", headers=connexion(client))
    assert r.status_code == 200 and r.json()["langue"] == "en"


def test_demo_keys_file_is_never_committed():
    ignores = (RACINE / ".gitignore").read_text(encoding="utf-8").split()
    assert "*.keys" in ignores


def test_launcher_has_no_country_choice_any_more():
    """Step 13.3: "Start the demo" opens the only practice, the Israeli one; `--pays` no longer exists."""
    from tools import demo

    assert not hasattr(demo.arguments([]), "pays") and demo.arguments(["--reset"]).reset
    with pytest.raises(SystemExit):
        demo.arguments(["--pays", "FR"])


def test_launcher_replaces_an_old_french_demo(tmp_path):
    """A demo.db created before 12.15d (or with `--pays FR`) contains the French practice: `remplir` would not touch it
    (only once), the owner would still see Paris. The launcher recognises it by the city of the demo account (the
    `pays` column disappeared in 13.5d) and recreates it; the Israeli demo is kept."""
    import sqlite3
    from contextlib import closing

    from tools import demo

    base = tmp_path / "demo.db"
    assert not demo.cabinet_a_remplacer(base)  # no demo yet: nothing to replace
    with closing(sqlite3.connect(base)) as cx:
        cx.execute("CREATE TABLE doctors (email TEXT, ville TEXT)")
    assert not demo.cabinet_a_remplacer(base)  # database without the demo account: it will be filled
    with closing(sqlite3.connect(base)) as cx, cx:
        cx.execute("INSERT INTO doctors VALUES (?, 'Paris')", (DEMO_EMAIL,))
    assert demo.cabinet_a_remplacer(base)
    with closing(sqlite3.connect(base)) as cx, cx:
        cx.execute("UPDATE doctors SET ville = ?", (israel.MEDECIN["ville"],))
    assert not demo.cabinet_a_remplacer(base)
    (tmp_path / "vide.db").write_bytes(b"")
    assert not demo.cabinet_a_remplacer(tmp_path / "vide.db")  # new database, not migrated yet


def test_simulated_jarvis_says_so_clearly(client, cabinet, monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_backend", "stub")
    r = client.post("/api/copilot/chat", json={"message": "תוסיפי Acamol למרים כהן"}, headers=cabinet)
    assert r.status_code == 200 and r.json()["reply"] == t("serveur.jarvis_demo", "he")  # the doctor's language


def test_launcher_can_use_another_port_and_base(tmp_path):
    """Night of 27/10: old servers held port 8001 and `demo.db` (file locked on Windows); a new demo must be able to start
    elsewhere without touching them. By default: port 8001 and `demo.db`, as before."""
    from tools import demo

    defaut = demo.arguments([])
    assert defaut.port == demo.PORT == 8001 and defaut.base == demo.BASE
    autre = demo.arguments(["--port", "8010", "--base", str(tmp_path / "essai.db")])
    assert autre.port == 8010
    assert demo.environnement(autre.base)["DATABASE_URL"] == f"sqlite:///{(tmp_path / 'essai.db').as_posix()}"


def test_the_demo_has_one_patient_space_already_open_with_a_message_and_a_jarvis_exchange(client, cabinet):
    """17.9e: the demo patient's space is open (fixed address, ת״ז of the record) to try it right away."""
    from app.models import AccesPatient, DemandePatient, EchangePatient

    assert compter(AccesPatient) == compter(DemandePatient) == compter(EchangePatient) == 1
    lien = israel.ESPACE["lien"]
    tz = next(d["tz"] for d in israel.PATIENTS if d["nom"] == israel.ESPACE["nom"])
    assert tz_valide(tz) and len(lien) == 16
    reglages = get_settings()
    reglages.demo_mode = True
    try:
        r = client.post(f"/api/public/patient/{lien}/code", json={"canal": "sms"})
        assert r.status_code == 200 and r.json()["code_demo"]  # in the demo, the code is shown: no text message goes out
        c = client.post(f"/api/public/patient/{lien}/connexion", json={"numero_identite": tz, "code": r.json()["code_demo"]})
        assert c.status_code == 200, c.text
        d = client.get("/api/patient/dossier", headers={"Authorization": "Bearer " + c.json()["token"]}).json()
        assert d["patient"]["prenom"] == "מרים" and len(d["demandes"]) == 1 and d["consultations"]
        echanges = client.get("/api/patient/jarvis", headers={"Authorization": "Bearer " + c.json()["token"]}).json()
        assert len(echanges) == 1
    finally:
        reglages.demo_mode = False
