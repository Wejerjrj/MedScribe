"""Étape 12.13 : un vrai espace « Archives » (remarque R4 du propriétaire, 15/10 : « une vraie structure d'archives qui
permet de tout faire dans ces archives : le médecin rentre dans la rubrique Archives et a accès à ce qu'il veut »).

Tout s'y lit sans désarchiver (dossier, consultations, PDF), en lecture seule ; désarchiver se fait au choix (un patient
OU une consultation) ; l'export complet (demandes légales) y est rangé. Entrée par les Réglages, ambiance marron clair,
Jarvis absent (il n'a pas accès aux archives)."""

import json
from pathlib import Path

import pytest

from app import couleurs
from app.database import SessionLocal
from app.models import Consultation
from tests.conftest import TEXTE, make_doctor
from tests.interface import source_js
from tests.test_fichiers import ajouter, un_pdf
from tests.test_jarvis import journal
from tests.test_reglages import corps_de

STATIC = Path(__file__).parent.parent / "app" / "static"
JS = source_js()
CSS = (STATIC / "style.css").read_text(encoding="utf-8")
FR = json.loads((STATIC / "langues" / "fr.json").read_text(encoding="utf-8"))


def consultation(client, auth, patient_id, valider=True, consentement=TEXTE["consentement"]) -> int:
    cid = client.post(f"/api/patients/{patient_id}/consultations/text", json={**TEXTE, "consentement": consentement},
                      headers=auth).json()["id"]
    if valider:
        client.post(f"/api/consultations/{cid}/validate", headers=auth)
    return cid


def archiver_patient(client, auth, patient_id) -> None:
    assert client.delete(f"/api/patients/{patient_id}", headers=auth).json() == {"resultat": "archive"}


def archiver_consultation(client, auth, cid) -> None:
    assert client.delete(f"/api/consultations/{cid}", headers=auth).json() == {"resultat": "archive"}


def lectures(client, auth) -> list[tuple]:
    return [(a["action"], a["entity"], a["entity_id"]) for a in journal(client, auth)]


# ---------- Serveur : la liste des archives ----------

def test_archives_list_has_its_own_route(client, auth, patient, fake_llm):
    client.put(f"/api/patients/{patient['id']}", json={"nom": "Dupont", "prenom": "Jean",
                                                       "date_naissance": "1950-03-04"}, headers=auth)
    consultation(client, auth, patient["id"])
    consultation(client, auth, patient["id"])
    archiver_patient(client, auth, patient["id"])
    autre = client.post("/api/patients", json={"nom": "Martin", "prenom": "Lise"}, headers=auth).json()
    cid = consultation(client, auth, autre["id"], consentement="Lise Martin")
    archiver_consultation(client, auth, cid)

    a = client.get("/api/archives", headers=auth).json()
    [p] = a["patients"]
    assert p["id"] == patient["id"] and p["nom"] == "Dupont" and p["prenom"] == "Jean"
    assert p["date_naissance"] == "1950-03-04" and p["consultations"] == 2 and p["archived_at"]
    [c] = a["consultations"]
    assert c["id"] == cid and c["patient_id"] == autre["id"] and c["patient"] == "Lise Martin" and c["archived_at"]
    assert ("view", "archives", None) in lectures(client, auth)


# ---------- Serveur : tout se lit sans désarchiver ----------

def test_archived_patient_record_is_fully_readable(client, auth, patient, fake_llm):
    pid = patient["id"]
    client.put(f"/api/patients/{pid}", json={"nom": "Dupont", "prenom": "Jean", "allergies": "Pénicilline",
                                             "antecedents": "HTA"}, headers=auth)
    a_part = consultation(client, auth, pid)
    archiver_consultation(client, auth, a_part)  # archivée seule, avant le départ du patient
    cid = consultation(client, auth, pid)
    fid = ajouter(pid, nom="bilan.pdf")
    archiver_patient(client, auth, pid)

    r = client.get(f"/api/archives/patients/{pid}", headers=auth)
    assert r.status_code == 200
    d = r.json()
    assert d["nom"] == "Dupont" and d["allergies"] == "Pénicilline" and d["antecedents"] == "HTA" and d["archived_at"]
    consultations = {c["id"]: c for c in d["consultations"]}
    assert set(consultations) == {cid, a_part}  # toutes, même celle archivée à part
    assert consultations[a_part]["archivee"] is True and consultations[cid]["archivee"] is False
    assert consultations[cid]["status"] == "validated" and "motif" in consultations[cid]
    fichiers = {f["id"]: f for f in d["fichiers"]}
    assert fid in fichiers and fichiers[fid]["nom"] == "bilan.pdf"
    assert {f["categorie"] for f in d["fichiers"]} == {"consentement", "document"}  # PDF de consentement aussi
    assert all("contenu" not in f and "contenu_base64" not in f for f in d["fichiers"])
    assert ("view_archive", "patient", pid) in lectures(client, auth)
    # Toujours invisible ailleurs : lire n'est pas désarchiver.
    assert client.get(f"/api/patients/{pid}", headers=auth).status_code == 404
    assert client.get(f"/api/consultations/{cid}", headers=auth).status_code == 404


def test_active_patient_is_not_in_the_archives(client, auth, patient):
    r = client.get(f"/api/archives/patients/{patient['id']}", headers=auth)
    assert r.status_code == 404
    assert r.json() == client.get("/api/archives/patients/999", headers=auth).json()


def test_archived_consultation_is_readable_with_its_pdfs(client, auth, patient, fake_llm):
    cid = consultation(client, auth, patient["id"])
    actif = consultation(client, auth, patient["id"])
    archiver_consultation(client, auth, cid)

    d = client.get(f"/api/archives/consultations/{cid}", headers=auth).json()
    assert d["id"] == cid and d["status"] == "validated" and d["compte_rendu"]["motif_consultation"]
    assert d["archived_at"] and d["patient_archive"] is False and d["patient"] == "Jean Dupont"
    assert d["consentement_id"]
    for kind in ("cr", "ordonnance"):
        r = client.get(f"/api/archives/consultations/{cid}/pdf", params={"kind": kind}, headers=auth)
        assert r.status_code == 200 and r.content.startswith(b"%PDF")
    actions = lectures(client, auth)
    assert ("view_archive", "consultation", cid) in actions and ("pdf_cr", "consultation", cid) in actions
    # Une consultation active se lit sur sa page habituelle, pas dans les archives.
    assert client.get(f"/api/archives/consultations/{actif}", headers=auth).status_code == 404
    assert client.get(f"/api/archives/consultations/{actif}/pdf", headers=auth).status_code == 404


def test_consultations_of_an_archived_patient_are_readable(client, auth, patient, fake_llm):
    cid = consultation(client, auth, patient["id"])
    brouillon = consultation(client, auth, patient["id"], valider=False)
    archiver_patient(client, auth, patient["id"])
    d = client.get(f"/api/archives/consultations/{cid}", headers=auth).json()
    assert d["patient_archive"] is True and d["archived_at"] is None  # archivée avec son patient, pas à part
    b = client.get(f"/api/archives/consultations/{brouillon}", headers=auth)
    assert b.status_code == 200 and b.json()["status"] == "draft"
    # Un brouillon n'a pas de PDF (comme d'habitude) et rien ne s'y écrit depuis les archives.
    assert client.get(f"/api/archives/consultations/{brouillon}/pdf", headers=auth).status_code == 409


def test_analysis_in_progress_or_failed_is_not_shown(client, auth, patient, fake_llm):
    cid = consultation(client, auth, patient["id"])
    with SessionLocal() as db:
        db.get(Consultation, cid).status = "error"
        db.commit()
    consultation(client, auth, patient["id"])
    archiver_patient(client, auth, patient["id"])
    assert client.get(f"/api/archives/consultations/{cid}", headers=auth).status_code == 404
    ids = [c["id"] for c in client.get(f"/api/archives/patients/{patient['id']}", headers=auth).json()["consultations"]]
    assert cid not in ids


def test_archived_files_open_from_the_archives(client, auth, patient, fake_llm):
    pdf = un_pdf()
    fid = ajouter(patient["id"], pdf)
    cid = consultation(client, auth, patient["id"])
    archiver_patient(client, auth, patient["id"])
    assert client.get(f"/api/fichiers/{fid}", headers=auth).status_code == 404  # toujours masqué ailleurs
    r = client.get(f"/api/archives/fichiers/{fid}", headers=auth)
    assert r.status_code == 200 and r.content == pdf and r.headers["content-type"] == "application/pdf"
    consentement = client.get(f"/api/archives/consultations/{cid}", headers=auth).json()["consentement_id"]
    assert client.get(f"/api/archives/fichiers/{consentement}", headers=auth).status_code == 200
    assert ("fichier_lecture", "fichier", fid) in lectures(client, auth)


def test_consent_of_an_archived_consultation_opens_from_the_archives(client, auth, patient, fake_llm):
    cid = consultation(client, auth, patient["id"])
    archiver_consultation(client, auth, cid)
    consentement = client.get(f"/api/archives/consultations/{cid}", headers=auth).json()["consentement_id"]
    assert client.get(f"/api/archives/fichiers/{consentement}", headers=auth).status_code == 200


def test_active_files_are_not_served_by_the_archives(client, auth, patient):
    fid = ajouter(patient["id"])
    assert client.get(f"/api/archives/fichiers/{fid}", headers=auth).status_code == 404
    assert client.get(f"/api/fichiers/{fid}", headers=auth).status_code == 200


def test_archives_are_private_to_each_doctor(client, auth, patient, fake_llm):
    cid = consultation(client, auth, patient["id"])
    fid = ajouter(patient["id"])
    archiver_patient(client, auth, patient["id"])
    autre = make_doctor(client, "autre@example.com")
    assert client.get("/api/archives", headers=autre).json() == {"patients": [], "consultations": []}
    for url, inexistant in ((f"/api/archives/patients/{patient['id']}", "/api/archives/patients/999"),
                            (f"/api/archives/consultations/{cid}", "/api/archives/consultations/999"),
                            (f"/api/archives/consultations/{cid}/pdf", "/api/archives/consultations/999/pdf"),
                            (f"/api/archives/fichiers/{fid}", "/api/archives/fichiers/999")):
        r = client.get(url, headers=autre)
        assert r.status_code == 404 and r.json() == client.get(inexistant, headers=autre).json(), url
        assert client.get(url).status_code == 401
    assert client.get(f"/api/patients/{patient['id']}/export", headers=autre).status_code == 404


# ---------- Serveur : export complet et désarchivage au choix ----------

def test_full_export_works_for_an_archived_patient(client, auth, patient, fake_llm):
    """Demande légale (droit d'accès, portabilité) d'un patient parti : le dossier entier, sans le désarchiver."""
    cid = consultation(client, auth, patient["id"])
    archiver_patient(client, auth, patient["id"])
    r = client.get(f"/api/patients/{patient['id']}/export", headers=auth)
    assert r.status_code == 200 and [c["id"] for c in r.json()["consultations"]] == [cid]
    assert client.get(f"/api/patients/{patient['id']}", headers=auth).status_code == 404  # toujours archivé


def test_restoring_a_patient_does_not_restore_what_was_archived_apart(client, auth, patient, fake_llm):
    """« Je peux choisir quoi désarchiver ? On dirait que ça désarchive tout » : le patient revient avec son dossier,
    une consultation archivée à part reste aux archives jusqu'à ce que le médecin la restaure elle-même."""
    a_part = consultation(client, auth, patient["id"])
    archiver_consultation(client, auth, a_part)
    cid = consultation(client, auth, patient["id"])
    archiver_patient(client, auth, patient["id"])
    client.post(f"/api/patients/{patient['id']}/restore", headers=auth)
    assert [c["id"] for c in client.get(f"/api/patients/{patient['id']}", headers=auth).json()["consultations"]] == [cid]
    assert [c["id"] for c in client.get("/api/archives", headers=auth).json()["consultations"]] == [a_part]
    assert client.post(f"/api/consultations/{a_part}/restore", headers=auth).status_code == 200


# ---------- Couleur des archives ----------

def test_archives_have_a_light_brown_palette():
    assert 30 <= couleurs.ARCHIVES <= 70  # orangé : du marron quand la couleur est peu saturée
    p = couleurs.palette_archives()
    assert set(p) == {"clair", "sombre"} and set(p["clair"]) == set(couleurs.palette(couleurs.DEFAUT)["clair"])
    for theme in ("clair", "sombre"):
        t = p[theme]
        for texte in ("ink", "muted", "accent"):
            for fond in ("bg", "paper", "accent-doux", "chat-bg"):
                assert couleurs.contraste(t[texte], t[fond]) >= 4.5, (theme, texte, fond)
        assert couleurs.contraste(t["accent-ink"], t["accent"]) >= 4.5
        assert couleurs.contraste(t["nav-ink"], t["nav-bg"]) >= 4.5
    # Plus terne que la couleur la plus proche de la barre arc-en-ciel : du marron, pas de l'orange vif.
    assert p["clair"]["accent"] != couleurs.palette(couleurs.ARCHIVES)["clair"]["accent"]


def test_archive_palette_is_served_with_the_colour_table(client):
    assert client.get("/api/couleurs").json()["archives"] == couleurs.palette_archives()


# ---------- Interface ----------

def test_archives_are_entered_from_the_settings_not_from_my_account():
    assert "panneauArchives()" in corps_de(JS, "async function viewReglages(")
    assert "archives" not in corps_de(JS, "async function viewSecurity(").lower()
    assert "/patients/archives" not in JS and "async function archivesPanel(" not in JS
    assert 'kind === "archives"' in corps_de(JS, "async function route(")


def test_archive_screens_are_read_only_and_use_the_archive_routes():
    espace = corps_de(JS, "async function viewArchives(")
    assert '"/archives"' in espace and "/archives/patients/" in JS and "/archives/consultations/" in JS
    assert "/archives/fichiers/" in JS and "/export" in JS
    consultation = corps_de(JS, "async function viewConsultation(")
    assert "archive" in consultation  # même écran, en lecture seule
    assert "palette_archives" not in JS and "archives" in corps_de(JS, "async function viewArchives(")


def test_jarvis_is_hidden_in_the_archives():
    assert "body.en-archives #jarvis-widget" in CSS
    assert 'classList.toggle("en-archives"' in corps_de(JS, "async function route(")


def test_texts_no_longer_send_the_doctor_to_my_account_for_archives():
    for cle in ("patient.supprimer_confirmation", "consult.archiver_confirmation", "jarvis.dossier_archive",
                "serveur.jarvis_confirmer_retrait"):
        assert "Mon compte" not in FR[cle] and "Archives" in FR[cle], cle
    # « Mon compte » et « Réglages » ne renvoient plus l'un vers l'autre : ces lignes sont retirées en 17.7b.
    assert "compte.ailleurs" not in FR and "reglages.ailleurs" not in FR


@pytest.mark.parametrize("cle", ["archives.titre", "archives.entrer", "archives.lecture_seule", "archives.quitter",
                                 "archives.restaurer_patient", "archives.restaurer_consultation", "archives.export"])
def test_archive_texts_exist(cle):
    assert FR.get(cle)
