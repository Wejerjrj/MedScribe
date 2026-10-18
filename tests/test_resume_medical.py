"""Étape 12.6 (remarque R10, choix 7A du propriétaire) : « Résumé médical (PDF) » à remettre au patient, à la place du
bouton « Exporter » (un fichier JSON illisible pour un humain). Identité, allergies, antécédents, traitements, groupe
sanguin, poids / taille, les 5 dernières consultations validées et les derniers résultats validés ; titres dans la
langue du patient (celle de ses messages, sinon celle du médecin). L'export complet (JSON) reste pour les Archives."""

from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

from app import pdf
from app.database import SessionLocal
from app.i18n import t
from app.models import AuditLog, Consultation, Fichier
from tests.conftest import make_doctor
from tests.test_reglages import corps_de

SOURCE = (Path(__file__).parent.parent / "app" / "static" / "app.js").read_text(encoding="utf-8")
DOSSIER = {"nom": "Martin", "prenom": "Lucie", "date_naissance": "1980-05-12", "sexe": "F",
           "allergies": "Pénicilline", "antecedents": "Asthme depuis l'enfance", "traitements_fond": "Ventoline si besoin",
           "groupe_sanguin": "O+", "poids_kg": 62.5, "taille_cm": 168, "medecin_traitant": "Dr Bernard"}


def creer_patient(client, auth, **champs) -> dict:
    r = client.post("/api/patients", json={**DOSSIER, **champs}, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


def consultation(patient_id, motif, jours, status="validated", archivee=False, medicament="Paracétamol 1 g"):
    quand = datetime.now(UTC) - timedelta(days=jours)
    with SessionLocal() as db:
        db.add(Consultation(patient_id=patient_id, source="texte", status=status, created_at=quand,
                            validated_at=quand if status == "validated" else None,
                            archived_at=datetime.now(UTC) if archivee else None,
                            compte_rendu={"motif_consultation": motif, "symptomes": [],
                                          "diagnostic_presume": f"Diagnostic de {motif}"},
                            ordonnance={"medicaments": [{"nom": medicament, "posologie": "3 fois par jour"}],
                                        "examens_a_realiser": [], "recommandations_generales": ""}))
        db.commit()


def document(doctor_email, patient_id, titre, statut, resultats, jours=3):
    from app.models import Doctor

    with SessionLocal() as db:
        doctor = db.query(Doctor).filter(Doctor.email == doctor_email).one()
        db.add(Fichier(doctor_id=doctor.id, patient_id=patient_id, categorie="document", nom=f"{titre}.pdf",
                       type_mime="application/pdf", taille=4, contenu=b"%PDF", statut=statut,
                       valide_le=datetime.now(UTC) - timedelta(days=jours) if statut == "valide" else None,
                       analyse={"type_document": "biologie", "titre": titre, "emetteur": "Laboratoire Central",
                                "date_document": str((datetime.now(UTC) - timedelta(days=jours)).date()),
                                "resultats": resultats, "conclusion": f"Conclusion {titre}", "resume": ""}))
        db.commit()


def resume(client, auth, patient_id):
    return client.get(f"/api/patients/{patient_id}/resume-medical", headers=auth)


def texte_pdf(r) -> str:
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    return " ".join(" ".join((page.extract_text() or "").split()) for page in PdfReader(BytesIO(r.content)).pages)


def test_summary_holds_the_permanent_record(client, auth):
    p = creer_patient(client, auth)
    texte = texte_pdf(resume(client, auth, p["id"]))
    for attendu in ("Résumé médical", "MARTIN Lucie", "Pénicilline", "Asthme depuis l'enfance", "Ventoline si besoin",
                    "O+", "62,5 kg", "168 cm", "Dr Bernard", "Femme"):
        assert attendu in texte, attendu
    with SessionLocal() as db:
        assert db.query(AuditLog).filter(AuditLog.action == "resume_pdf", AuditLog.entity_id == p["id"]).count() == 1


def test_only_the_five_last_validated_consultations_are_listed(client, auth):
    p = creer_patient(client, auth)
    for n in range(1, 8):  # « Motif 1 » est la plus récente
        consultation(p["id"], f"Motif {n}", jours=n * 10, medicament=f"Remède {n}")
    consultation(p["id"], "Brouillon non relu", jours=1, status="draft")
    consultation(p["id"], "Consultation archivée", jours=2, archivee=True)
    texte = texte_pdf(resume(client, auth, p["id"]))
    for n in range(1, 6):
        assert f"Motif {n}" in texte and f"Diagnostic de Motif {n}" in texte and f"Remède {n}" in texte
    for absent in ("Motif 6", "Motif 7", "Brouillon non relu", "Consultation archivée"):
        assert absent not in texte, absent
    assert texte.index("Motif 1") < texte.index("Motif 5")  # de la plus récente à la plus ancienne


def test_latest_validated_results_are_listed_never_those_to_review(client):
    auth = make_doctor(client, "resultats@example.com")
    p = creer_patient(client, auth)
    hemoglobine = [{"nom": "Hémoglobine", "valeur": "13,5", "unite": "g/dL", "normes": "12,0 - 16,0", "ligne": ""}]
    document("resultats@example.com", p["id"], "Bilan sanguin", "valide", hemoglobine)
    document("resultats@example.com", p["id"], "Bilan à relire", "a_relire",
             [{"nom": "Glycémie", "valeur": "9,9", "unite": "mmol/L", "normes": "", "ligne": ""}])
    texte = texte_pdf(resume(client, auth, p["id"]))
    for attendu in ("Bilan sanguin", "Laboratoire Central", "Hémoglobine", "13,5 g/dL", "12,0 - 16,0",
                    "Conclusion Bilan sanguin"):
        assert attendu in texte, attendu
    assert "Bilan à relire" not in texte and "Glycémie" not in texte  # pas encore relu par le médecin


def test_empty_record_says_what_is_missing(client, auth):
    p = client.post("/api/patients", json={"nom": "Vide", "prenom": "Paul"}, headers=auth).json()
    texte = texte_pdf(resume(client, auth, p["id"]))
    assert t("pdf.non_renseigne", "fr") in texte and t("pdf.aucune_consultation", "fr") in texte
    assert t("pdf.aucun_resultat", "fr") in texte


def test_titles_follow_the_patient_language_then_the_doctor_one(client, auth, monkeypatch):
    titres = []
    original = pdf._p
    monkeypatch.setattr(pdf, "_p", lambda text, style: titres.append(text) or original(text, style))
    hebreu = creer_patient(client, auth, langue_messages="he")
    assert resume(client, auth, hebreu["id"]).status_code == 200
    assert t("pdf.resume_titre", "he") in titres and t("pdf.allergies", "he") in titres
    titres.clear()
    sans_langue = creer_patient(client, auth)
    assert resume(client, auth, sans_langue["id"]).status_code == 200
    assert t("pdf.resume_titre", "fr") in titres  # le médecin de test écrit en français


def test_another_doctor_or_an_archived_patient_gets_nothing(client, auth):
    p = creer_patient(client, auth)
    consultation(p["id"], "Motif", jours=1)
    autre = make_doctor(client, "autre@example.com")
    assert resume(client, autre, p["id"]).status_code == 404
    client.delete(f"/api/patients/{p['id']}", headers=auth)  # consultation validée : archivé
    assert resume(client, auth, p["id"]).status_code == 404


def test_patient_page_offers_the_summary_instead_of_the_json_export():
    assert "/resume-medical" in SOURCE and 'tr("patient.resume_medical")' in SOURCE
    fiche = corps_de(SOURCE, "async function viewPatient(")
    assert "/export`" not in fiche and "patient.exporter" not in SOURCE
    # L'export complet (JSON) a sa place dans l'espace « Archives » (choix 7A du propriétaire, étape 12.13).
    assert "/export`" in corps_de(SOURCE, "function boutonExport(")
