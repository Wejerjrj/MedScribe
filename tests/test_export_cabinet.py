"""Étape 16.2a : export du cabinet entier en ZIP (décision 16.1) : `donnees.json` (format MedScribe versionné),
`patients.csv` (lisible dans Excel), un dossier par patient avec un PDF par consultation validée et les fichiers reçus.

Étape 19.7 : le ZIP est fabriqué par le worker (2 000 patients : ~20 minutes, trop long pour une requête), chiffré sur le
disque, avec sa progression ; le médecin le télécharge ensuite (authentifié), pendant 24 h, puis il est effacé."""

import csv
import io
import json
import zipfile

from app.database import SessionLocal
from app.models import AuditLog
from tests.conftest import make_doctor
from tests.interface import source_js
from tests.test_archives import archiver_patient, consultation
from tests.test_fichiers import ajouter


def telecharger(client, auth):
    """Demande un export (fait aussitôt : Celery tourne dans le processus des tests) puis télécharge le ZIP."""
    r = client.post("/api/export/cabinet", headers=auth)
    assert r.status_code == 202, r.text
    assert r.json()["statut"] == "pret", r.json()
    return client.get(f"/api/export/cabinet/{r.json()['id']}/zip", headers=auth)


def exporter(client, auth) -> zipfile.ZipFile:
    r = telecharger(client, auth)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/zip"
    assert "attachment" in r.headers["content-disposition"] and ".zip" in r.headers["content-disposition"]
    return zipfile.ZipFile(io.BytesIO(r.content))


def test_zip_holds_data_csv_readme_and_one_pdf_per_validated_consultation(client, auth, patient, fake_llm):
    cid = consultation(client, auth, patient["id"])
    brouillon = consultation(client, auth, patient["id"], valider=False)
    fid = ajouter(patient["id"])
    z = exporter(client, auth)
    noms = z.namelist()
    assert {"donnees.json", "patients.csv", "LISEZ-MOI.txt"} <= set(noms)
    dossier = [n for n in noms if n.startswith("patients/")]
    assert any(n.endswith(f"consultation_{cid}_compte_rendu.pdf") for n in dossier)
    assert any(n.endswith(f"consultation_{cid}_ordonnance.pdf") for n in dossier)
    assert not any(f"consultation_{brouillon}_" in n for n in dossier)  # un brouillon n'est pas un PDF du dossier
    assert any(f"fichier_{fid}_" in n for n in dossier)
    for n in dossier:
        if n.endswith(".pdf"):
            assert z.read(n).startswith(b"%PDF")

    donnees = json.loads(z.read("donnees.json"))
    assert donnees["format"] == "medscribe-cabinet" and donnees["version"] == 1
    assert [p["patient"]["id"] for p in donnees["patients"]] == [patient["id"]]
    p = donnees["patients"][0]
    assert p["archive"] is False
    assert {c["id"] for c in p["consultations"]} == {cid, brouillon}
    assert p["fichiers"][0]["contenu_base64"]


def test_csv_is_readable_in_excel_with_hebrew_and_accents(client, auth, fake_llm):
    client.post("/api/patients", json={"nom": "כהן", "prenom": "Noémie", "sexe": "F", "allergies": "Pénicilline"},
                headers=auth)
    brut = telecharger(client, auth).content
    z = zipfile.ZipFile(io.BytesIO(brut))
    csv_brut = z.read("patients.csv")
    assert csv_brut.startswith(b"\xef\xbb\xbf")  # BOM : Excel lit l'UTF-8 (hébreu, accents)
    lignes = list(csv.DictReader(io.StringIO(csv_brut.decode("utf-8-sig"))))
    assert lignes[0]["nom"] == "כהן" and lignes[0]["prenom"] == "Noémie" and lignes[0]["allergies"] == "Pénicilline"
    assert lignes[0]["archive"] == "non"


def test_csv_cells_cannot_run_formulas_in_excel(client, auth, fake_llm):
    """Un nom comme « =HYPERLINK(...) » ne doit pas devenir une formule à l'ouverture du CSV."""
    client.post("/api/patients", json={"nom": "=HYPERLINK(\"http://x\")", "prenom": "+cmd", "allergies": "@SUM(A1)"},
                headers=auth)
    z = exporter(client, auth)
    ligne = next(csv.DictReader(io.StringIO(z.read("patients.csv").decode("utf-8-sig"))))
    for champ in ("nom", "prenom", "allergies"):
        assert ligne[champ][0] == "'", champ


def test_archived_patients_are_in_the_export(client, auth, patient, fake_llm):
    consultation(client, auth, patient["id"])
    archiver_patient(client, auth, patient["id"])
    z = exporter(client, auth)
    assert json.loads(z.read("donnees.json"))["patients"][0]["archive"] is True
    assert next(csv.DictReader(io.StringIO(z.read("patients.csv").decode("utf-8-sig"))))["archive"] == "oui"


def test_folder_names_are_safe_to_extract(client, auth, fake_llm):
    """Pas de « ../ » ni de séparateur dans les noms de dossiers (extraction sur le disque du médecin)."""
    p = client.post("/api/patients", json={"nom": "../../Evil", "prenom": "a\\b/c"}, headers=auth).json()
    consultation(client, auth, p["id"], consentement=p["prenom"] + " " + p["nom"])
    ajouter(p["id"], nom="../../évil\\x.pdf")
    z = exporter(client, auth)
    for n in z.namelist():
        assert ".." not in n and "\\" not in n and not n.startswith("/"), n
        assert n.count("/") <= 2, n


def test_export_is_private_to_each_doctor_and_needs_a_login(client, auth, patient, fake_llm):
    consultation(client, auth, patient["id"])
    autre = make_doctor(client, "autre@example.com")
    z = exporter(client, autre)
    assert json.loads(z.read("donnees.json"))["patients"] == []
    assert len(z.read("patients.csv").decode("utf-8-sig").strip().splitlines()) == 1  # l'en-tête seulement
    assert not [n for n in z.namelist() if n.startswith("patients/")]
    assert client.post("/api/export/cabinet").status_code == 401


def test_export_is_audited_without_health_data(client, auth, patient, fake_llm):
    exporter(client, auth)
    with SessionLocal() as db:
        lignes = db.query(AuditLog).filter(AuditLog.action == "export_cabinet").all()
    assert len(lignes) == 1 and lignes[0].entity == "cabinet"



def test_settings_offer_the_cabinet_export_button():
    """Réglages → « Mes données » : un bouton télécharge le ZIP ; l'écran est traduit (pas de texte en dur)."""
    from tests.test_frontend import _fonction
    source = source_js()
    assert "panneauDonnees()" in _fonction(source, "async function viewReglages(")
    corps = _fonction(source, "function panneauDonnees(")
    assert '"/export/cabinet"' in corps and "blob: true" in corps and "download(" in corps and "/zip`" in corps
    assert 'tr("donnees.exporter")' in corps


# ---------- Étape 19.7 : fabriqué en arrière-plan, chiffré, 24 h ----------

import pytest  # noqa: E402

from app import cabinet_export  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.models import ExportCabinet  # noqa: E402


@pytest.fixture
def dossier_exports(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "export_dir", str(tmp_path))
    return tmp_path


def test_the_export_reports_its_progress_and_waits_encrypted_on_the_disk(client, auth, patient, fake_llm, dossier_exports):
    consultation(client, auth, patient["id"])
    client.post("/api/patients", json={"nom": "Levi", "prenom": "Noa"}, headers=auth)
    r = client.post("/api/export/cabinet", headers=auth)
    assert r.status_code == 202, r.text
    e = r.json()
    assert e["statut"] == "pret" and e["fait"] == e["total"] == 2 and e["expire_le"]
    assert client.get(f"/api/export/cabinet/{e['id']}", headers=auth).json() == e
    assert client.get("/api/export/cabinet", headers=auth).json() == e  # le dernier, pour rouvrir les Réglages
    fichiers = list(dossier_exports.iterdir())
    assert len(fichiers) == 1
    brut = fichiers[0].read_bytes()
    assert not brut.startswith(b"PK") and b"Levi" not in brut and b"donnees.json" not in brut  # chiffré
    z = exporter(client, auth)
    assert {"donnees.json", "patients.csv"} <= set(z.namelist())


def test_progress_is_given_patient_by_patient(client, auth, fake_llm):
    for nom in ("Levi", "Cohen", "Mizrahi"):
        client.post("/api/patients", json={"nom": nom, "prenom": "Noa"}, headers=auth)
    import io as _io

    from app.models import Doctor
    etapes = []
    with SessionLocal() as db:
        doctor = db.query(Doctor).one()
        cabinet_export.ecrire_zip(db, doctor, _io.BytesIO(), lambda fait, total: etapes.append((fait, total)))
    assert etapes == [(0, 3), (1, 3), (2, 3), (3, 3)]


def test_nobody_else_can_follow_or_download_it(client, auth, patient, fake_llm, dossier_exports):
    e = client.post("/api/export/cabinet", headers=auth).json()
    autre = make_doctor(client, "autre@example.com")
    assert client.get(f"/api/export/cabinet/{e['id']}", headers=autre).status_code == 404
    assert client.get(f"/api/export/cabinet/{e['id']}/zip", headers=autre).status_code == 404
    assert client.get("/api/export/cabinet", headers=autre).json() is None
    assert client.get(f"/api/export/cabinet/{e['id']}/zip").status_code == 401


def test_after_24_hours_the_file_is_erased(client, auth, patient, fake_llm, dossier_exports):
    from datetime import UTC, datetime, timedelta

    from app.worker import purger_exports_celery
    e = client.post("/api/export/cabinet", headers=auth).json()
    assert purger_exports_celery() == 0  # encore valable
    with SessionLocal() as db:
        db.get(ExportCabinet, e["id"]).fini_le = datetime.now(UTC) - timedelta(hours=25)
        db.commit()
    r = client.get(f"/api/export/cabinet/{e['id']}/zip", headers=auth)
    assert r.status_code == 410 and r.json()["code"] == "serveur.export_expire"
    assert purger_exports_celery() == 1
    assert list(dossier_exports.iterdir()) == []
    assert client.get(f"/api/export/cabinet/{e['id']}", headers=auth).json()["statut"] == "expire"


def test_a_second_request_while_one_runs_follows_the_same_export(client, auth, dossier_exports):
    from app.models import Doctor
    with SessionLocal() as db:
        en_cours = ExportCabinet(doctor_id=db.query(Doctor).one().id, statut="en_cours", fait=3, total=10)
        db.add(en_cours)
        db.commit()
        eid = en_cours.id
    r = client.post("/api/export/cabinet", headers=auth)
    assert r.status_code == 202 and r.json()["id"] == eid and r.json()["statut"] == "en_cours"
    assert client.get(f"/api/export/cabinet/{eid}/zip", headers=auth).status_code == 409  # pas encore prêt


def test_a_failed_export_leaves_no_file_and_says_so(client, auth, patient, dossier_exports, monkeypatch):
    def panne(*_):
        raise RuntimeError("Pénicilline")  # un message d'erreur ne doit jamais finir dans le journal

    monkeypatch.setattr(cabinet_export, "ecrire_zip", panne)
    e = client.post("/api/export/cabinet", headers=auth).json()
    assert e["statut"] == "erreur" and list(dossier_exports.iterdir()) == []
    assert client.get(f"/api/export/cabinet/{e['id']}/zip", headers=auth).status_code == 409


def test_settings_follow_the_progress_then_offer_the_download():
    from tests.test_frontend import _fonction
    corps = _fonction(source_js(), "function panneauDonnees(")
    assert 'method: "POST"' in corps and 'tr("donnees.export_progression"' in corps and "setTimeout(" in corps
    assert 'tr("donnees.export_telecharger"' in corps and "isConnected" in corps


def test_migration_adds_the_table_and_back(tmp_path):
    from sqlalchemy import create_engine, inspect

    from tests.test_migration_israel import alembic, monter
    chemin = tmp_path / "migration.db"
    monter(chemin, "1a9b5c7d3e2f")
    moteur = create_engine(f"sqlite:///{chemin}")
    try:
        monter(chemin, "head")
        assert "exports_cabinet" in inspect(moteur).get_table_names()
        r = alembic(chemin, "check")
        assert r.returncode == 0, r.stdout + r.stderr
        assert alembic(chemin, "downgrade", "1a9b5c7d3e2f").returncode == 0
        assert "exports_cabinet" not in inspect(create_engine(f"sqlite:///{chemin}")).get_table_names()
    finally:
        moteur.dispose()


def test_an_export_lost_by_a_stopped_worker_does_not_block_the_doctor(client, auth, dossier_exports):
    """Worker arrêté en plein export : au-delà de 2 h « en cours », il passe en erreur et un nouveau peut partir."""
    from datetime import UTC, datetime, timedelta

    from app.models import Doctor
    with SessionLocal() as db:
        perdu = ExportCabinet(doctor_id=db.query(Doctor).one().id, statut="en_cours", fait=3, total=10,
                              created_at=datetime.now(UTC) - timedelta(hours=3))
        db.add(perdu)
        db.commit()
        eid = perdu.id
    assert client.get(f"/api/export/cabinet/{eid}", headers=auth).json()["statut"] == "erreur"
    r = client.post("/api/export/cabinet", headers=auth)
    assert r.json()["id"] != eid and r.json()["statut"] == "pret"
