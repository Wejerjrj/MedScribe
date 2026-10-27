"""Étape 19.1 (amélioration n° 1 de l'essai complet 18.3) : « Renouveler l'ordonnance » en un clic.

En médecine de famille, beaucoup de visites renouvellent un traitement chronique. Depuis une consultation validée, une
nouvelle consultation « sans enregistrement » (brouillon) reprend les mêmes médicaments et posologies, avec le motif
« Renouvellement d'ordonnance » ; le médecin relit, corrige et valide comme d'habitude. Rien n'est envoyé à l'IA, la
consultation d'origine ne change pas, et un médicament sorti du registre depuis est signalé, jamais retiré en silence."""

from app.database import SessionLocal
from app.i18n import t
from app.models import AuditLog, Consultation
from tests.conftest import PROFIL, TEXTE, make_doctor
from tests.interface import source_js


def consultation(client, auth, patient, valider=True) -> dict:
    r = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth)
    assert r.status_code == 201, r.text
    if valider:
        assert client.post(f"/api/consultations/{r.json()['id']}/validate", headers=auth).status_code == 200
    return r.json()


def renouveler(client, auth, cid):
    return client.post(f"/api/consultations/{cid}/renouveler", headers=auth)


def test_renewal_is_a_new_draft_with_the_same_drugs(client, auth, patient, fake_llm, claude):
    origine = consultation(client, auth, patient)
    r = renouveler(client, auth, origine["id"])
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["id"] != origine["id"] and c["patient_id"] == patient["id"]
    assert c["status"] == "draft" and c["source"] == "manuel" and c["transcription"] == ""
    assert c["ordonnance"]["medicaments"] == [{"nom": "Paracétamol 1 g", "posologie": "3 fois par jour"}]
    assert c["ordonnance"]["examens_a_realiser"] == [] and c["ordonnance"]["recommandations_generales"] == ""
    assert c["compte_rendu"]["motif_consultation"] == t("serveur.renouvellement_motif", "fr")
    assert c["compte_rendu"]["diagnostic_presume"] == "" and c["compte_rendu"]["symptomes"] == []
    assert c["warnings"] == [] and claude.requests == []  # rien n'est envoyé à l'IA
    # Le médecin valide tel quel (le motif est déjà écrit) ; la consultation d'origine n'a pas bougé.
    assert client.post(f"/api/consultations/{c['id']}/validate", headers=auth).status_code == 200
    assert client.get(f"/api/consultations/{origine['id']}", headers=auth).json()["ordonnance"] == origine["ordonnance"]
    with SessionLocal() as db:
        assert db.query(AuditLog).filter_by(action="renouveler_ordonnance", entity="consultation",
                                            entity_id=c["id"]).count() == 1


def test_the_reason_is_written_in_the_doctor_language(client, patient, fake_llm):
    hebreu = make_doctor(client, "he@example.com", {**PROFIL, "langue": "he"})
    p = client.post("/api/patients", json={"nom": "Dupont", "prenom": "Jean"}, headers=hebreu).json()
    origine = consultation(client, hebreu, p)
    c = renouveler(client, hebreu, origine["id"]).json()
    assert c["compte_rendu"]["motif_consultation"] == t("serveur.renouvellement_motif", "he") != t(
        "serveur.renouvellement_motif", "fr")


def test_a_drug_no_longer_in_the_registry_is_kept_and_flagged(client, auth, patient, fake_llm):
    fake_llm["extra_med"] = "Prozac 20 mg"  # retiré du registre israélien (13.8b)
    origine = consultation(client, auth, patient)
    c = renouveler(client, auth, origine["id"]).json()
    assert [m["nom"] for m in c["ordonnance"]["medicaments"]] == ["Paracétamol 1 g", "Prozac 20 mg"]
    assert c["warnings"] == [t("serveur.renouvellement_hors_registre", "fr", nom="Prozac 20 mg")]


def test_only_a_validated_consultation_with_drugs_can_be_renewed(client, auth, patient, fake_llm):
    brouillon = consultation(client, auth, patient, valider=False)
    assert renouveler(client, auth, brouillon["id"]).status_code == 409
    vide = client.post(f"/api/patients/{patient['id']}/consultations/manuelle", headers=auth).json()
    assert client.patch(f"/api/consultations/{vide['id']}", headers=auth, json={
        "compte_rendu": {**vide["compte_rendu"], "motif_consultation": "Certificat"},
        "ordonnance": vide["ordonnance"]}).status_code == 200
    assert client.post(f"/api/consultations/{vide['id']}/validate", headers=auth).status_code == 200
    r = renouveler(client, auth, vide["id"])
    assert r.status_code == 422 and r.json()["detail"] == t("serveur.renouvellement_sans_medicament", "fr")
    with SessionLocal() as db:
        assert db.query(Consultation).filter_by(patient_id=patient["id"]).count() == 2  # rien de créé


def test_another_doctor_cannot_renew(client, auth, patient, fake_llm):
    origine = consultation(client, auth, patient)
    autre = make_doctor(client, "autre@example.com")
    assert renouveler(client, autre, origine["id"]).status_code == 404


def test_the_button_is_on_a_validated_consultation_with_drugs():
    from tests.test_frontend import _fonction
    corps = _fonction(source_js(), "function boutonRenouveler(")
    assert "/renouveler" in corps and "location.hash" in corps and "medicaments.length" in corps
    assert "boutonRenouveler(" in _fonction(source_js(), "async function viewConsultation(")
