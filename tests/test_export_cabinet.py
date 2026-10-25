"""Étape 16.2a : export du cabinet entier en ZIP (décision 16.1) : `donnees.json` (format MedScribe versionné),
`patients.csv` (lisible dans Excel), un dossier par patient avec un PDF par consultation validée et les fichiers reçus."""

import csv
import io
import json
import zipfile

from app.database import SessionLocal
from app.models import AuditLog
from tests.conftest import make_doctor
from tests.test_archives import archiver_patient, consultation
from tests.test_fichiers import ajouter


def exporter(client, auth) -> zipfile.ZipFile:
    r = client.get("/api/export/cabinet", headers=auth)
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
    brut = client.get("/api/export/cabinet", headers=auth).content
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
    assert client.get("/api/export/cabinet").status_code == 401


def test_export_is_audited_without_health_data(client, auth, patient, fake_llm):
    exporter(client, auth)
    with SessionLocal() as db:
        lignes = db.query(AuditLog).filter(AuditLog.action == "export_cabinet").all()
    assert len(lignes) == 1 and lignes[0].entity == "cabinet"



def test_settings_offer_the_cabinet_export_button():
    """Réglages → « Mes données » : un bouton télécharge le ZIP ; l'écran est traduit (pas de texte en dur)."""
    from tests.test_frontend import STATIC, _fonction
    source = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "panneauDonnees()" in _fonction(source, "async function viewReglages(")
    corps = _fonction(source, "function panneauDonnees(")
    assert '"/export/cabinet"' in corps and "blob: true" in corps and "download(" in corps
    assert 'tr("donnees.exporter")' in corps
