"""Étape 12.5 (remarque R6, choix 4A du propriétaire) : « Modifier » une consultation, même validée (au cas où l'IA a
mal entendu), sans jamais perdre ce qui était écrit : chaque ancienne version est gardée (date, raison facultative),
consultable, chiffrée ; le PDF dit « Modifié le ». Un brouillon, lui, se modifie comme avant (sans historique)."""

from io import BytesIO
from pathlib import Path

from pypdf import PdfReader
from sqlalchemy import text

from app.database import SessionLocal
from app.models import AuditLog
from tests.conftest import TEXTE, make_doctor

SOURCE = (Path(__file__).parent.parent / "app" / "static" / "app.js").read_text(encoding="utf-8")


def validee(client, auth, patient) -> dict:
    c = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth).json()
    return client.post(f"/api/consultations/{c['id']}/validate", headers=auth).json()


def modifier(client, auth, c, raison="L'IA a mal entendu le médicament", **changements):
    corps = {"compte_rendu": {**c["compte_rendu"], **changements.pop("compte_rendu", {})},
             "ordonnance": {**c["ordonnance"], **changements.pop("ordonnance", {})}, "raison": raison, **changements}
    return client.post(f"/api/consultations/{c['id']}/modification", json=corps, headers=auth)


def test_validated_consultation_can_be_corrected_and_the_old_version_is_kept(client, auth, patient, fake_llm):
    c = validee(client, auth, patient)
    medicaments = [{"nom": "Ibuprofène 400 mg", "posologie": "3 fois par jour"}]
    r = modifier(client, auth, c, ordonnance={"medicaments": medicaments})
    assert r.status_code == 200, r.text
    nouvelle = r.json()
    assert nouvelle["status"] == "validated" and nouvelle["ordonnance"]["medicaments"] == medicaments
    assert nouvelle["modifiee_le"]
    [ancienne] = nouvelle["versions"]
    assert ancienne["ordonnance"]["medicaments"] == c["ordonnance"]["medicaments"]  # rien n'est perdu
    assert ancienne["raison"] == "L'IA a mal entendu le médicament" and ancienne["remplacee_le"]
    assert client.get(f"/api/consultations/{c['id']}", headers=auth).json()["versions"] == nouvelle["versions"]


def test_each_correction_adds_a_version_in_order(client, auth, patient, fake_llm):
    c = validee(client, auth, patient)
    c1 = modifier(client, auth, c, compte_rendu={"diagnostic_presume": "Bronchite"}).json()
    c2 = modifier(client, auth, c1, raison="", compte_rendu={"diagnostic_presume": "Bronchite aiguë"}).json()
    assert [v["compte_rendu"]["diagnostic_presume"] for v in c2["versions"]] == ["Bronchite virale", "Bronchite"]
    assert c2["versions"][1]["raison"] is None and c2["compte_rendu"]["diagnostic_presume"] == "Bronchite aiguë"


def test_transcription_can_be_corrected_with_history(client, auth, patient, fake_llm):
    """« Au cas où l'IA a mal entendu » : la transcription aussi, mais l'ancienne reste dans l'historique."""
    c = validee(client, auth, patient)
    r = modifier(client, auth, c, transcription="Je vous prescris de l'ibuprofène.")
    assert r.json()["transcription"] == "Je vous prescris de l'ibuprofène."
    assert r.json()["versions"][0]["transcription"] == c["transcription"]


def test_nothing_changed_adds_no_version(client, auth, patient, fake_llm):
    c = validee(client, auth, patient)
    r = modifier(client, auth, c)
    assert r.status_code == 200 and r.json()["versions"] == [] and r.json()["modifiee_le"] is None


def test_draft_is_edited_as_before_not_through_this_route(client, auth, patient, fake_llm):
    c = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth).json()
    r = modifier(client, auth, c)
    assert r.status_code == 409 and r.json()["code"] == "serveur.modification_brouillon"


def test_a_correction_cannot_empty_the_reason_for_visit(client, auth, patient, fake_llm):
    c = validee(client, auth, patient)
    r = modifier(client, auth, c, compte_rendu={"motif_consultation": "  "})
    assert r.status_code == 422 and r.json()["code"] == "serveur.motif_requis"


def test_other_doctor_gets_404_and_nothing_changes(client, auth, patient, fake_llm):
    c = validee(client, auth, patient)
    autre = make_doctor(client, "autre@example.com")
    assert modifier(client, autre, c, compte_rendu={"diagnostic_presume": "Autre"}).status_code == 404
    assert client.get(f"/api/consultations/{c['id']}", headers=auth).json()["versions"] == []


def test_correction_is_traced_and_versions_are_encrypted(client, auth, patient, fake_llm):
    c = validee(client, auth, patient)
    modifier(client, auth, c, compte_rendu={"diagnostic_presume": "Pneumopathie"})
    with SessionLocal() as db:
        assert [(a.entity, a.entity_id) for a in db.query(AuditLog).filter(AuditLog.action == "modification")] == \
            [("consultation", c["id"])]
        brut = db.execute(text("SELECT versions FROM consultations WHERE id = :i"), {"i": c["id"]}).scalar()
    assert "Bronchite" not in brut and "mal entendu" not in brut


def test_pdf_says_it_was_modified(client, auth, patient, fake_llm):
    c = validee(client, auth, patient)
    modifier(client, auth, c, compte_rendu={"diagnostic_presume": "Pneumopathie"})
    r = client.get(f"/api/consultations/{c['id']}/pdf?kind=cr", headers=auth)
    texte = " ".join(" ".join((p.extract_text() or "").split()) for p in PdfReader(BytesIO(r.content)).pages)
    assert "Pneumopathie" in texte and "Modifié le" in texte


def test_export_keeps_every_version(client, auth, patient, fake_llm):
    c = validee(client, auth, patient)
    modifier(client, auth, c, compte_rendu={"diagnostic_presume": "Pneumopathie"})
    [exportee] = client.get(f"/api/patients/{patient['id']}/export", headers=auth).json()["consultations"]
    assert exportee["versions"][0]["compte_rendu"]["diagnostic_presume"] == "Bronchite virale"


# ---------- Interface ----------

def corps(signature: str) -> str:
    debut = SOURCE.index(signature)
    return SOURCE[debut:SOURCE.index("\n}\n", debut)]


def test_page_has_modify_button_history_and_reason():
    vue = corps("async function viewConsultation(")
    assert 'tr("consult.modifier")' in vue and "/modification`" in vue
    assert "historiqueVersions(c)" in vue and 'tr("consult.raison_modification")' in vue
    assert 'tr("consult.historique"' in corps("function historiqueVersions(")
    assert 'tr("consult.modifiee_le"' in vue
    assert '"modifier"' in corps("async function route(")
