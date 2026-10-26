"""Étape 16.5b : adresse e-mail du patient (base de la messagerie, 16.5). Adresse chiffrée en base, plus une empreinte
HMAC propre à chaque médecin pour retrouver le patient qui écrit sans rien déchiffrer (16.5c) ; accord daté du patient
pour les e-mails, coché par le médecin, comme pour les SMS ; reprise par l'import CSV et l'export / import du cabinet."""

import io
import json
import re
import zipfile
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select, text

from app import llm, rotation_cles
from app.config import get_settings
from app.database import SessionLocal, engine
from app.models import AuditLog, Patient
from app.routers.patients import patients_par_email
from tests.conftest import make_doctor
from tests.test_import_cabinet import IMPORT, envoyer, export_zip

SOURCE = (Path(__file__).parent.parent / "app" / "static" / "app.js").read_text(encoding="utf-8")
LANGUES = Path(__file__).parent.parent / "app" / "static" / "langues"


def creer(client, auth, **champs) -> dict:
    r = client.post("/api/patients", json={"nom": "Cohen", "prenom": "Dana", **champs}, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


def _brut(colonne: str, ident: int):
    with engine.connect() as conn:
        return conn.execute(text(f"SELECT {colonne} FROM patients WHERE id = :id"), {"id": ident}).scalar()


def trouver(doctor_id: int, email: str) -> list[int]:
    with SessionLocal() as db:
        return sorted(p.id for p in patients_par_email(db, doctor_id, email))


def doctor_id(patient_id: int) -> int:
    with SessionLocal() as db:
        return db.get(Patient, patient_id).doctor_id


# ---------- Adresse ----------

def test_no_email_and_no_agreement_by_default(client, auth):
    p = creer(client, auth)
    assert p["email"] is None and p["email_accepte"] is False and p["email_accepte_le"] is None


def test_email_is_cleaned_and_lowercased(client, auth):
    p = creer(client, auth, email="  Dana.Cohen@Example.COM ")
    assert p["email"] == "dana.cohen@example.com"
    assert creer(client, auth, nom="Levi", email="")["email"] is None  # champ vide du formulaire


@pytest.mark.parametrize("email", ["dana", "dana@", "@example.com", "dana cohen@example.com", "a@b",
                                   "dana@example.com\nBcc: x@y.com", "x" * 250 + "@example.com"])
def test_invalid_email_is_refused(client, auth, email):
    r = client.post("/api/patients", json={"nom": "Cohen", "prenom": "Dana", "email": email}, headers=auth)
    assert r.status_code == 422


def test_email_is_encrypted_and_the_fingerprint_reveals_nothing(client, auth):
    p = creer(client, auth, email="dana.cohen@example.com")
    brut, empreinte = _brut("email", p["id"]), _brut("email_empreinte", p["id"])
    assert brut and "dana" not in brut and "example" not in brut
    assert re.fullmatch(r"[0-9a-f]{64}", empreinte)


def test_patient_is_found_by_email_only_in_his_doctors_files(client, auth):
    p = creer(client, auth, email="dana.cohen@example.com")
    autre = make_doctor(client, "autre@example.com")
    q = creer(client, autre, email="dana.cohen@example.com")
    assert trouver(doctor_id(p["id"]), "DANA.COHEN@example.com ") == [p["id"]]
    assert trouver(doctor_id(q["id"]), "dana.cohen@example.com") == [q["id"]]
    # Même adresse chez deux médecins : deux empreintes différentes (une copie de la base ne relie pas leurs patients).
    assert _brut("email_empreinte", p["id"]) != _brut("email_empreinte", q["id"])
    assert trouver(doctor_id(p["id"]), "inconnu@example.com") == []
    assert trouver(doctor_id(p["id"]), "") == [] and trouver(doctor_id(p["id"]), "pas une adresse") == []


def test_a_family_can_share_one_address(client, auth):
    mere = creer(client, auth, email="famille@example.com")
    enfant = creer(client, auth, prenom="Noa", email="famille@example.com")
    assert trouver(doctor_id(mere["id"]), "famille@example.com") == sorted([mere["id"], enfant["id"]])


def test_fingerprint_follows_a_changed_or_removed_address(client, auth):
    p = creer(client, auth, email="ancienne@example.com")
    d = doctor_id(p["id"])
    p = client.put(f"/api/patients/{p['id']}", json={**p, "email": "nouvelle@example.com"}, headers=auth).json()
    assert trouver(d, "ancienne@example.com") == [] and trouver(d, "nouvelle@example.com") == [p["id"]]
    client.put(f"/api/patients/{p['id']}", json={**p, "email": None}, headers=auth)
    assert _brut("email_empreinte", p["id"]) is None and trouver(d, "nouvelle@example.com") == []


def test_email_is_never_sent_to_the_ai(client, auth):
    p = creer(client, auth, email="dana.cohen@example.com", allergies="Pénicilline")
    with SessionLocal() as db:
        dossier = llm.dossier_medical(db.get(Patient, p["id"]))
    assert "Pénicilline" in dossier and "dana.cohen" not in dossier


# ---------- Rotation de la clé de chiffrement ----------

@pytest.fixture
def cles(monkeypatch):
    reglages = get_settings()

    def poser(actuelle: str, *anciennes: str) -> None:
        monkeypatch.setattr(reglages, "encryption_key", actuelle)
        monkeypatch.setattr(reglages, "encryption_old_keys", ",".join(anciennes))
    return poser


def test_patient_is_still_found_during_and_after_a_key_rotation(client, auth, cles):
    ancienne, nouvelle = get_settings().encryption_key, Fernet.generate_key().decode()
    p = creer(client, auth, email="dana.cohen@example.com")
    d, avant = doctor_id(p["id"]), _brut("email_empreinte", p["id"])
    cles(nouvelle, ancienne)  # redémarrage avec la nouvelle clé, l'ancienne encore lue
    assert trouver(d, "dana.cohen@example.com") == [p["id"]]
    assert rotation_cles.rechiffrer(verifier=True).ancienne_cle >= 2  # adresse chiffrée + empreinte
    assert rotation_cles.rechiffrer().ok
    assert _brut("email_empreinte", p["id"]) != avant and rotation_cles.rechiffrer(verifier=True).ok
    cles(nouvelle)  # ancienne clé retirée
    assert trouver(d, "dana.cohen@example.com") == [p["id"]]


# ---------- Accord du patient ----------

def test_email_agreement_is_dated_withdrawn_and_audited(client, auth):
    p = creer(client, auth, email="dana.cohen@example.com", email_accepte=True)
    assert p["email_accepte"] is True and p["email_accepte_le"]
    meme = client.put(f"/api/patients/{p['id']}", json={**p, "adresse": "1 rue Herzl"}, headers=auth).json()
    assert meme["email_accepte_le"][:19] == p["email_accepte_le"][:19]  # date de l'accord gardée
    retire = client.put(f"/api/patients/{p['id']}", json={**meme, "email_accepte": False}, headers=auth).json()
    assert retire["email_accepte"] is False and retire["email_accepte_le"] is None
    with SessionLocal() as db:
        actions = [a.action for a in db.scalars(select(AuditLog).where(AuditLog.entity_id == p["id"]))]
    assert "email_accord" in actions and "email_accord_retire" in actions


# ---------- Import CSV ----------

def test_csv_import_takes_the_email_column_but_never_the_agreement(client, auth):
    csv_ = ("nom,prenom,דוא\"ל\nCohen,Dana,Dana.Cohen@example.com\nLevi,Avi,pas-une-adresse\n").encode()
    apercu = client.post("/api/import/patients/apercu", files={"fichier": ("p.csv", csv_, "text/csv")},
                         headers=auth).json()
    assert "דוא\"ל" not in apercu["colonnes_ignorees"]
    assert any(v["champ"] == "email" for v in apercu["valeurs_non_reprises"])
    assert client.post("/api/import/patients", files={"fichier": ("p.csv", csv_, "text/csv")},
                       headers=auth).status_code == 200
    with SessionLocal() as db:
        cohen = db.scalars(select(Patient).where(Patient.nom == "Cohen")).one()
        levi = db.scalars(select(Patient).where(Patient.nom == "Levi")).one()
        assert cohen.email == "dana.cohen@example.com" and cohen.email_accepte is False
        assert levi.email is None
        assert [x.id for x in patients_par_email(db, cohen.doctor_id, "dana.cohen@example.com")] == [cohen.id]


# ---------- Export et import du cabinet ----------

def test_cabinet_export_and_import_keep_email_and_dated_agreements(client, auth):
    p = creer(client, auth, email="dana.cohen@example.com", email_accepte=True, telephone="054-412-3456",
              telephone_pays="IL", sms_accepte=True)
    brut = export_zip(client, auth)
    z = zipfile.ZipFile(io.BytesIO(brut))
    exporte = json.loads(z.read("donnees.json"))["patients"][0]["patient"]
    assert exporte["email"] == "dana.cohen@example.com"
    assert exporte["email_accepte_le"][:19] == p["email_accepte_le"][:19]
    assert "email" in z.read("patients.csv").decode("utf-8-sig").splitlines()[0].split(",")
    autre = make_doctor(client, "autre@example.com")
    assert envoyer(client, autre, brut).status_code == 200, "import refusé"
    with SessionLocal() as db:
        q = db.scalars(select(Patient).where(Patient.id != p["id"], Patient.nom == "Cohen")).one()
        assert q.email == "dana.cohen@example.com" and q.email_accepte is True
        # Défaut trouvé en 16.5b : l'accord SMS revenait sans sa date ; les deux dates sont celles du fichier.
        assert q.email_accepte_le and q.email_accepte_le.isoformat()[:19] == p["email_accepte_le"][:19]
        assert q.sms_accepte is True and q.sms_accepte_le is not None
        assert [x.id for x in patients_par_email(db, q.doctor_id, "dana.cohen@example.com")] == [q.id]


def test_imported_agreement_without_a_date_is_not_kept(client, auth):
    creer(client, auth, email="dana.cohen@example.com", email_accepte=True)
    d = json.loads(zipfile.ZipFile(io.BytesIO(export_zip(client, auth))).read("donnees.json"))
    d["patients"][0]["patient"]["email_accepte_le"] = None  # fichier modifié à la main : accord non daté
    autre = make_doctor(client, "autre@example.com")
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        z.writestr("donnees.json", json.dumps(d))
    assert client.post(IMPORT, files={"fichier": ("e.zip", tampon.getvalue(), "application/zip")},
                       headers=autre).status_code == 200
    with SessionLocal() as db:
        q = db.scalars(select(Patient).order_by(Patient.id.desc())).first()
        assert q.email == "dana.cohen@example.com" and q.email_accepte is False and q.email_accepte_le is None


# ---------- Écran ----------

def test_patient_form_has_the_email_and_its_agreement():
    assert '"p-email")' in SOURCE and 'id: "p-email-accord"' in SOURCE
    assert "email_accepte: emailAccord.checked" in SOURCE
    for fichier in LANGUES.glob("*.json"):
        textes = json.loads(fichier.read_text(encoding="utf-8"))
        # « dossier.email_non » retiré en 17.3 : un accord absent n'est plus écrit sur la fiche.
        for cle in ("dossier.email", "dossier.email_accepte", "dossier.email_oui"):
            assert textes.get(cle), f"{cle} manque dans {fichier.name}"
