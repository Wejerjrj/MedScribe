"""Étape 17.9b : le dossier du patient, EN LECTURE SEULE, et ses demandes au médecin.

Le patient voit ce que le médecin a validé : son identité, son dossier permanent, ses consultations validées (compte-rendu,
ordonnance, compléments, PDF), les documents du dossier validés par le médecin et ses prochains rendez-vous. Jamais la
transcription, les brouillons, les alertes de l'IA, les notes en direct, les tâches ni les e-mails. Il ne modifie rien :
« demander une modification » envoie un message au médecin, qui le lit et le traite."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text

from app import push
from app.config import get_settings
from app.database import SessionLocal, engine
from app.main import app
from app.models import AuditLog, DemandePatient, Fichier
from tests.conftest import TEXTE, TRANSCRIPTION, make_doctor
from tests.espace import connecter, creer_patient, entete
from tests.test_fichiers import ajouter, un_pdf

pytestmark = pytest.mark.usefixtures("facteurs")

DOSSIER = {"allergies": "Pénicilline", "antecedents": "Asthme dans l'enfance", "traitements_fond": "Ventoline à la demande",
           "poids_kg": 72.5, "taille_cm": 178, "groupe_sanguin": "O+", "medecin_traitant": "Dr Lévy",
           "adresse": "5 rue Herzl, Tel Aviv", "caisse_maladie": "clalit", "date_naissance": "1980-04-12", "sexe": "M"}
CLES_INTERDITES = {"transcription", "warnings", "extraits", "model", "prompt_version", "versions", "notes", "flux",
                   "direct", "alertes", "citation", "numero_identite_complet", "totp_secret", "password_hash"}


def valider_consultation(client, auth, pid, nom="Jean Dupont") -> int:
    corps = {**TEXTE, "consentement": nom}  # le patient écrit son nom complet (consentement, 7.9)
    r = client.post(f"/api/patients/{pid}/consultations/text", json=corps, headers=auth)
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    assert client.post(f"/api/consultations/{cid}/validate", headers=auth).status_code == 200
    return cid


def toutes_les_cles(valeur) -> set[str]:
    if isinstance(valeur, dict):
        return set(valeur) | {c for v in valeur.values() for c in toutes_les_cles(v)}
    if isinstance(valeur, list):
        return {c for v in valeur for c in toutes_les_cles(v)}
    return set()


@pytest.fixture
def monde(client, auth, fake_llm):
    """Un patient au dossier rempli, une consultation validée, un brouillon, un document validé et un en attente, un
    rendez-vous à venir (avec un motif que le patient ne doit pas voir) ; le patient est connecté."""
    p = creer_patient(client, auth, **DOSSIER)
    pid = p["id"]
    valide = valider_consultation(client, auth, pid)
    brouillon = client.post(f"/api/patients/{pid}/consultations/text", json=TEXTE, headers=auth).json()["id"]
    bon, attente = ajouter(pid, nom="bilan validé.pdf"), ajouter(pid, nom="en attente.pdf")
    with SessionLocal() as db:
        db.get(Fichier, bon).statut = "valide"
        db.get(Fichier, attente).statut = "a_relire"
        db.commit()
    quand = (datetime.now(UTC) + timedelta(days=3)).replace(microsecond=0)
    r = client.post("/api/rdv", json={"debut": quand.isoformat(), "patient_id": pid, "motif": "Sujet délicat"}, headers=auth)
    assert r.status_code == 201, r.text
    return {"pid": pid, "valide": valide, "brouillon": brouillon, "bon": bon, "attente": attente, "rdv": r.json()["id"],
            "token": connecter(client, auth, pid)}


def dossier(client, token):
    return client.get("/api/patient/dossier", headers=entete(token))


# ---------- Ce que le patient voit ----------

def test_the_patient_sees_his_record_and_nothing_internal(client, monde):
    r = dossier(client, monde["token"])
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["patient"]["prenom"] == "Jean" and d["patient"]["allergies"] == "Pénicilline"
    assert d["patient"]["antecedents"] == "Asthme dans l'enfance" and d["patient"]["groupe_sanguin"] == "O+"
    assert d["patient"]["poids_kg"] == 72.5 and d["patient"]["date_naissance"] == "1980-04-12"
    assert d["medecin"]["nom"] == "Dr Test Docteur"
    assert not toutes_les_cles(d) & CLES_INTERDITES
    assert TRANSCRIPTION not in r.text and "Je pense à une bronchite virale" not in r.text


def test_the_identity_number_is_masked(client, monde):
    r = dossier(client, monde["token"])
    assert r.json()["patient"]["numero_identite"] == "•••••• 423" and "039337423" not in r.text


def test_only_validated_consultations_appear_with_report_and_prescription(client, monde):
    d = dossier(client, monde["token"]).json()
    assert [c["id"] for c in d["consultations"]] == [monde["valide"]]
    c = d["consultations"][0]
    assert c["motif"] == "Toux et fièvre" and c["symptomes"] == ["Toux", "Fièvre"] and c["diagnostic"] == "Bronchite virale"
    assert c["ordonnance"]["medicaments"] == [{"nom": "Paracétamol 1 g", "posologie": "3 fois par jour"}]
    assert c["date"] and c["complements"] == []


def test_complements_are_shown_with_their_date(client, auth, monde):
    r = client.post(f"/api/consultations/{monde['valide']}/complements",
                    json={"texte": "Résultats bons, à revoir dans un mois."}, headers=auth)
    assert r.status_code in (200, 201), r.text
    c = dossier(client, monde["token"]).json()["consultations"][0]
    assert c["complements"][0]["texte"] == "Résultats bons, à revoir dans un mois." and c["complements"][0]["date"]


def test_an_archived_consultation_disappears(client, auth, monde):
    assert client.delete(f"/api/consultations/{monde['valide']}", headers=auth).json() == {"resultat": "archive"}
    assert dossier(client, monde["token"]).json()["consultations"] == []


def test_a_corrected_consultation_shows_the_current_version_not_the_old_ones(client, auth, monde):
    actuelle = client.get(f"/api/consultations/{monde['valide']}", headers=auth).json()
    corrige = {**actuelle["compte_rendu"], "motif_consultation": "Toux sèche"}
    r = client.post(f"/api/consultations/{monde['valide']}/modification", headers=auth,
                    json={"raison": "faute de frappe", "compte_rendu": corrige, "ordonnance": actuelle["ordonnance"]})
    assert r.status_code == 200, r.text
    d = dossier(client, monde["token"])
    c = d.json()["consultations"][0]
    assert c["motif"] == "Toux sèche" and c["modifiee_le"] and "Toux et fièvre" not in d.text


def test_documents_are_the_validated_ones_and_the_consent_forms(client, auth, monde):
    ajouter(monde["pid"], nom="consentement.pdf", categorie="consentement")
    noms = {x["nom"] for x in dossier(client, monde["token"]).json()["documents"]}
    # + le consentement signé à la consultation (créé tout seul) ; jamais le document encore à relire
    assert {"bilan validé.pdf", "consentement.pdf"} <= noms and "en attente.pdf" not in noms
    assert all(n in ("bilan validé.pdf", "consentement.pdf") or n.startswith("consentement_") for n in noms)


def test_only_future_appointments_without_their_reason(client, auth, monde):
    d = dossier(client, monde["token"])
    assert [x["id"] for x in d.json()["rendez_vous"]] == [monde["rdv"]] and "Sujet délicat" not in d.text
    passe = (datetime.now(UTC) - timedelta(days=2)).replace(microsecond=0).isoformat()
    client.post("/api/rdv", json={"debut": passe, "patient_id": monde["pid"]}, headers=auth)
    assert len(dossier(client, monde["token"]).json()["rendez_vous"]) == 1


def test_the_patient_never_sees_another_patient_of_the_same_doctor(client, auth, monde):
    autre = creer_patient(client, auth, nom="Cohen", prenom="Ruth", numero_identite="123456782", telephone="054-412-3456",
                          allergies="Arachides")
    valider_consultation(client, auth, autre["id"], "Ruth Cohen")
    ajouter(autre["id"], nom="secret.pdf")
    d = dossier(client, monde["token"])
    assert "Ruth" not in d.text and "Arachides" not in d.text and "secret.pdf" not in d.text
    assert len(d.json()["consultations"]) == 1


def test_every_patient_route_needs_a_session_and_is_never_cached(client, monde):
    for chemin in ("/api/patient/dossier", "/api/patient/demandes", f"/api/patient/consultations/{monde['valide']}/pdf",
                   f"/api/patient/fichiers/{monde['bon']}"):
        assert client.get(chemin).status_code == 401
    assert dossier(client, monde["token"]).headers["cache-control"] == "no-store"


def test_the_patient_routes_are_read_only_apart_from_requests_and_session():
    permis = {("POST", "/api/patient/demandes"), ("POST", "/api/patient/session"), ("POST", "/api/patient/deconnexion"),
              ("POST", "/api/patient/jarvis")}
    for chemin, operations in app.openapi()["paths"].items():
        if chemin.startswith("/api/patient/"):
            for methode in operations:
                assert methode.upper() == "GET" or (methode.upper(), chemin) in permis, (methode, chemin)


def test_changing_anything_is_refused(client, monde):
    h = entete(monde["token"])
    for methode in ("put", "patch", "delete"):
        for chemin in ("/api/patient/dossier", "/api/patient/moi", f"/api/patient/consultations/{monde['valide']}"):
            assert getattr(client, methode)(chemin, headers=h).status_code in (404, 405)
    assert client.put(f"/api/patients/{monde['pid']}", json={"allergies": "rien"}, headers=h).status_code == 401


# ---------- PDF et fichiers ----------

def test_the_patient_downloads_his_report_and_prescription(client, monde):
    h = entete(monde["token"])
    for kind in ("cr", "ordonnance"):
        r = client.get(f"/api/patient/consultations/{monde['valide']}/pdf?kind={kind}", headers=h)
        assert r.status_code == 200 and r.content.startswith(b"%PDF") and r.headers["cache-control"] == "no-store"
        assert "attachment" in r.headers["content-disposition"]
    with SessionLocal() as db:
        assert db.query(AuditLog).filter(AuditLog.action == "espace_pdf").count() == 2


def test_a_draft_or_another_patients_consultation_is_a_404(client, auth, monde):
    h = entete(monde["token"])
    assert client.get(f"/api/patient/consultations/{monde['brouillon']}/pdf", headers=h).status_code == 404
    autre = creer_patient(client, auth, nom="Cohen", prenom="Ruth", numero_identite="123456782")
    cid = valider_consultation(client, auth, autre["id"], "Ruth Cohen")
    r = client.get(f"/api/patient/consultations/{cid}/pdf", headers=h)
    inconnu = client.get("/api/patient/consultations/99999/pdf", headers=h)
    assert r.status_code == 404 and r.json() == inconnu.json()
    assert client.get(f"/api/patient/consultations/{monde['valide']}/pdf?kind=autre", headers=h).status_code == 422


def test_the_patient_downloads_a_validated_document_only(client, auth, monde):
    h = entete(monde["token"])
    r = client.get(f"/api/patient/fichiers/{monde['bon']}", headers=h)
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and "attachment" in r.headers["content-disposition"]
    assert r.headers["cache-control"] == "no-store" and r.headers["x-content-type-options"] == "nosniff"
    assert client.get(f"/api/patient/fichiers/{monde['attente']}", headers=h).status_code == 404
    autre = creer_patient(client, auth, nom="Cohen", prenom="Ruth", numero_identite="123456782")
    fid = ajouter(autre["id"], nom="autre.pdf", categorie="consentement")
    assert client.get(f"/api/patient/fichiers/{fid}", headers=h).status_code == 404


def test_the_audit_log_records_what_the_patient_opened_without_content(client, monde):
    dossier(client, monde["token"])
    client.get(f"/api/patient/fichiers/{monde['bon']}", headers=entete(monde["token"]))
    with SessionLocal() as db:
        actions = [a.action for a in db.scalars(select(AuditLog).where(AuditLog.entity == "acces_patient"))]
        assert "espace_dossier" in actions
        assert "espace_fichier" in [a.action for a in db.scalars(select(AuditLog).where(AuditLog.entity == "fichier"))]


def test_a_closed_access_shows_nothing(client, auth, monde):
    assert client.post(f"/api/patients/{monde['pid']}/espace/revoquer", headers=auth).status_code == 200
    assert dossier(client, monde["token"]).status_code == 401


def test_a_new_document_never_appears_before_the_doctor_validates_it(client, monde):
    nouveau = ajouter(monde["pid"], contenu=un_pdf("Autre"), nom="nouveau.pdf")
    assert "nouveau.pdf" not in dossier(client, monde["token"]).text
    with SessionLocal() as db:
        db.get(Fichier, nouveau).statut = "valide"
        db.commit()
    assert "nouveau.pdf" in dossier(client, monde["token"]).text


# ---------- Demandes au médecin ----------

def demander(client, token, **corps):
    return client.post("/api/patient/demandes", headers=entete(token),
                       json={"genre": "modification", "section": "identite", "texte": "Mon adresse a changé.", **corps})


def test_a_request_reaches_the_doctor_and_the_patient_sees_it_sent(client, auth, monde):
    r = demander(client, monde["token"])
    assert r.status_code == 201, r.text
    assert r.json()["statut"] == "envoyee" and r.json()["texte"] == "Mon adresse a changé."
    vue = client.get(f"/api/patients/{monde['pid']}/espace/demandes", headers=auth).json()
    assert [(x["genre"], x["section"], x["texte"]) for x in vue] == [("modification", "identite", "Mon adresse a changé.")]
    assert client.get("/api/patient/demandes", headers=entete(monde["token"])).json()[0]["statut"] == "envoyee"
    assert dossier(client, monde["token"]).json()["demandes"][0]["texte"] == "Mon adresse a changé."


def test_the_doctor_marks_it_read_then_done_and_the_patient_sees_the_progress(client, auth, monde):
    did = demander(client, monde["token"]).json()["id"]
    assert client.get("/api/espace/resume", headers=auth).json() == {"actif": True, "demandes_non_lues": 1,
                                                                    "demandes_a_traiter": 1}
    assert client.post(f"/api/demandes-patient/{did}/lue", headers=auth).status_code == 200
    assert client.get("/api/patient/demandes", headers=entete(monde["token"])).json()[0]["statut"] == "lue"
    assert client.get("/api/espace/resume", headers=auth).json()["demandes_non_lues"] == 0
    assert client.post(f"/api/demandes-patient/{did}/traitee", headers=auth).status_code == 200
    assert client.get("/api/patient/demandes", headers=entete(monde["token"])).json()[0]["statut"] == "traitee"
    assert client.get("/api/espace/resume", headers=auth).json()["demandes_a_traiter"] == 0


def test_a_request_is_checked(client, monde):
    for corps in ({"texte": ""}, {"texte": "   "}, {"texte": "a" * 2001}, {"genre": "supprimer"}, {"section": "../etc"}):
        assert demander(client, monde["token"], **corps).status_code == 422
    assert demander(client, monde["token"], section=None).status_code == 201


def test_requests_are_limited_per_day(client, monde, monkeypatch):
    monkeypatch.setattr(get_settings(), "patient_demandes_par_jour", 3)
    for _ in range(3):
        assert demander(client, monde["token"]).status_code == 201
    r = demander(client, monde["token"])
    assert r.status_code == 429 and r.json()["code"] == "serveur.espace_demande_limite"


def test_open_requests_are_limited_in_total(client, monde, monkeypatch):
    monkeypatch.setattr(get_settings(), "patient_demandes_par_jour", 100)
    monkeypatch.setattr(get_settings(), "patient_demandes_ouvertes_max", 2)
    assert demander(client, monde["token"]).status_code == 201
    assert demander(client, monde["token"]).status_code == 201
    assert demander(client, monde["token"]).status_code == 429


def test_the_doctor_is_notified_without_content(client, monde, monkeypatch):
    prevenus = []
    monkeypatch.setattr(push, "prevenir", lambda doctor_id, sujet: prevenus.append((doctor_id, sujet)))
    demander(client, monde["token"], texte="J'ai une douleur secrète.")
    assert prevenus == [(1, "demande_patient")] and "demande_patient" in push.SUJETS


def test_another_doctor_cannot_read_or_close_a_request(client, monde):
    did = demander(client, monde["token"]).json()["id"]
    autre = make_doctor(client, "autre@example.com")
    assert client.post(f"/api/demandes-patient/{did}/traitee", headers=autre).status_code == 404
    assert client.post(f"/api/demandes-patient/{did}/lue", headers=autre).status_code == 404
    assert client.get(f"/api/patients/{monde['pid']}/espace/demandes", headers=autre).status_code == 404
    assert client.get("/api/espace/resume", headers=autre).json()["demandes_a_traiter"] == 0


def test_the_request_text_is_encrypted_and_not_in_the_audit_log(client, monde):
    demander(client, monde["token"], texte="Phrase très reconnaissable")
    with engine.connect() as cx:
        brut = cx.execute(text("select texte from demandes_patient")).scalar()
        journal = " ".join(cx.execute(text("select action || entity from audit_logs")).scalars())
    assert "reconnaissable" not in brut and "reconnaissable" not in journal


def test_requests_leave_with_the_patient(client, auth, facteurs):
    p = creer_patient(client, auth, nom="Zed", prenom="Dan")  # sans consultation : effacé, pas archivé
    token = connecter(client, auth, p["id"])
    demander(client, token)
    assert client.delete(f"/api/patients/{p['id']}", headers=auth).json() == {"resultat": "supprime"}
    with SessionLocal() as db:
        assert db.query(DemandePatient).count() == 0


# ---------- Écrans du médecin (17.9e) ----------

def test_the_home_list_shows_open_requests_with_the_patient_name_and_without_the_text(client, auth, monde):
    demander(client, monde["token"], texte="Phrase très reconnaissable")
    lignes = client.get("/api/espace/demandes", headers=auth)
    assert lignes.status_code == 200 and "reconnaissable" not in lignes.text
    [d] = lignes.json()
    assert d["patient"] == "Jean Dupont" and d["patient_id"] == monde["pid"] and d["genre"] == "modification"
    assert d["lue"] is False and d["section"] == "identite"
    client.post(f"/api/demandes-patient/{d['id']}/lue", headers=auth)
    assert client.get("/api/espace/demandes", headers=auth).json()[0]["lue"] is True
    client.post(f"/api/demandes-patient/{d['id']}/traitee", headers=auth)
    assert client.get("/api/espace/demandes", headers=auth).json() == []


def test_the_home_list_is_private_to_the_doctor_and_hides_archived_patients(client, auth, monde):
    demander(client, monde["token"])
    autre = make_doctor(client, "autre@example.com")
    assert client.get("/api/espace/demandes", headers=autre).json() == []
    assert client.delete(f"/api/patients/{monde['pid']}", headers=auth).json() == {"resultat": "archive"}
    assert client.get("/api/espace/demandes", headers=auth).json() == []


def test_the_patient_file_counts_the_open_requests(client, auth, monde):
    assert client.get(f"/api/patients/{monde['pid']}/espace", headers=auth).json()["demandes_a_traiter"] == 0
    demander(client, monde["token"])
    demander(client, monde["token"])
    assert client.get(f"/api/patients/{monde['pid']}/espace", headers=auth).json()["demandes_a_traiter"] == 2


def test_the_config_tells_the_screen_whether_the_space_is_on(client, monkeypatch):
    assert client.get("/api/config").json()["espace_patient"] is True  # allumé par la fixture « facteurs »
    monkeypatch.setattr(get_settings(), "espace_patient", False)
    assert client.get("/api/config").json()["espace_patient"] is False
    assert client.get("/api/espace/demandes", headers=make_doctor(client, "x@example.com")).json() == []
