"""Étape 16.5d : l'écran « Messagerie » (boîte, lecture, réponse, rattachement, pièces jointes).

Le serveur ne livre au médecin que SES e-mails (même 404 qu'un e-mail inexistant pour un autre médecin), marque lu à
l'ouverture, laisse choisir le patient d'un e-mail (jamais un indésirable), enregistre une réponse en texte (envoi réel :
16.5e, ici « simulé ») seulement à un expéditeur vérifié et seulement à SON adresse, sert les pièces jointes sans les
exécuter et les verse dans les « documents reçus » (relecture du médecin) pour un PDF d'un e-mail déjà rattaché."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from app import documents
from app.database import SessionLocal
from app.models import AuditLog, Courriel, Fichier, Patient
from app.schemas import AnalyseDocument
from tests.conftest import make_doctor
from tests.interface import source_js
from tests.test_courriels import (
    DOMAINE,
    choisir,
    creer_patient,
    entrant,
    mon_id,
    piece,
    recevoir,
    tous,
    une_image,
    verdicts,
)
from tests.test_fichiers import un_pdf

STATIC = Path(__file__).resolve().parent.parent / "app" / "static"


@pytest.fixture
def boite(client, auth):
    assert choisir(client, auth, "dr.cohen").status_code == 200
    return mon_id(client, auth)


def lister(client, auth, **params):
    r = client.get("/api/messagerie", params=params, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


def ids(client, auth, **params) -> list[int]:
    return [c["id"] for c in lister(client, auth, **params)["courriels"]]


def un_courriel(client, auth, **kw) -> int:
    """Reçoit un e-mail et renvoie son identifiant."""
    avant = {c.id for c in tous()}
    assert recevoir(entrant(**kw)).livres == 1
    (nouveau,) = [c.id for c in tous() if c.id not in avant]
    return nouveau


@pytest.fixture
def analyse_simple(monkeypatch):
    """Pas d'IA : la lecture d'un document rend une analyse vide."""
    monkeypatch.setattr(documents, "analyser", lambda contenu, patient, langue: documents.Lecture(AnalyseDocument(), []))


# ---------- Liste ----------

def test_the_box_needs_a_login(client):
    assert client.get("/api/messagerie").status_code == 401
    assert client.get("/api/messagerie/1").status_code == 401


def test_empty_box(client, auth, boite):
    r = lister(client, auth)
    assert r["courriels"] == [] and r["total"] == 0
    assert r["compteurs"] == {"non_lus": 0, "inconnus": 0, "indesirables": 0}


def test_box_lists_newest_first_with_an_excerpt_and_the_patient(client, auth, boite):
    p = creer_patient(client, auth)
    ancien = un_courriel(client, auth, sujet="Ancien", recu_le="2026-10-01T08:00:00Z")
    recent = un_courriel(client, auth, sujet="Récent", texte="Bonjour " + "x" * 500, recu_le="2026-10-02T08:00:00Z")
    r = lister(client, auth)
    assert [c["id"] for c in r["courriels"]] == [recent, ancien] and r["total"] == 2
    premier = r["courriels"][0]
    assert premier["sujet"] == "Récent" and premier["lu"] is False and premier["sens"] == "recu"
    assert premier["expediteur"] == "dana.cohen@example.com" and premier["expediteur_verifie"] is True
    assert premier["patient"] == {"id": p["id"], "nom": "Cohen", "prenom": "Dana"}
    assert 20 < len(premier["extrait"]) <= 200 and "texte" not in premier


def test_folders_unread_patients_unknown_junk_and_sent(client, auth, boite):
    creer_patient(client, auth)
    connu = un_courriel(client, auth, sujet="Connu")
    inconnu = un_courriel(client, auth, sujet="Inconnu", expediteur="quelquun@example.org")
    pourriel = un_courriel(client, auth, sujet="Pourriel", expediteur="spam@example.net",
                           verdicts=verdicts(spam="FAIL"))
    # Par défaut : la boîte de réception, sans les indésirables.
    assert set(ids(client, auth)) == {connu, inconnu}
    assert ids(client, auth, dossier="patients") == [connu]
    assert ids(client, auth, dossier="inconnus") == [inconnu]
    assert ids(client, auth, dossier="indesirables") == [pourriel]
    assert set(ids(client, auth, dossier="non_lus")) == {connu, inconnu}
    client.get(f"/api/messagerie/{connu}", headers=auth)  # ouvert : n'est plus « non lu »
    assert ids(client, auth, dossier="non_lus") == [inconnu]
    r = client.post(f"/api/messagerie/{connu}/reponse", json={"texte": "Bien reçu."}, headers=auth)
    assert r.status_code == 201
    assert ids(client, auth, dossier="envoyes") == [r.json()["id"]]
    assert r.json()["id"] not in ids(client, auth)  # une réponse envoyée n'est pas dans la réception
    assert lister(client, auth)["compteurs"] == {"non_lus": 1, "inconnus": 1, "indesirables": 1}


def test_unknown_folder_is_refused(client, auth, boite):
    assert client.get("/api/messagerie", params={"dossier": "autre"}, headers=auth).status_code == 422


def test_filter_by_patient_and_paging(client, auth, boite):
    a = creer_patient(client, auth)
    b = creer_patient(client, auth, email="paul@example.com", prenom="Paul")
    for i in range(3):
        un_courriel(client, auth, sujet=f"Dana {i}")
    un_courriel(client, auth, sujet="Paul", expediteur="paul@example.com")
    assert len(ids(client, auth, dossier="patients", patient_id=a["id"])) == 3
    assert len(ids(client, auth, dossier="patients", patient_id=b["id"])) == 1
    page = lister(client, auth, limite=2, decalage=2)
    assert page["total"] == 4 and len(page["courriels"]) == 2
    assert client.get("/api/messagerie", params={"limite": 1000}, headers=auth).status_code == 422


def test_emails_of_an_archived_patient_are_hidden_with_the_patient(client, auth, boite):
    p = creer_patient(client, auth)
    c = un_courriel(client, auth)
    with SessionLocal() as db:
        db.get(Patient, p["id"]).archived_at = datetime.now(UTC)
        db.commit()
    assert ids(client, auth) == []
    assert client.get(f"/api/messagerie/{c}", headers=auth).status_code == 404


# ---------- Lecture ----------

def test_opening_shows_everything_marks_read_and_is_logged_without_content(client, auth, boite):
    c = un_courriel(client, auth, sujet="Fièvre", texte="Bonjour, j'ai 39 de fièvre.",
                    pieces_jointes=[piece("ordonnance.pdf", un_pdf())])
    r = client.get(f"/api/messagerie/{c}", headers=auth).json()
    assert r["texte"] == "Bonjour, j'ai 39 de fièvre." and r["lu"] is True
    assert r["pieces"][0]["nom"] == "ordonnance.pdf" and r["pieces"][0]["type_mime"] == "application/pdf"
    assert r["pieces"][0]["fichier_id"] is None
    assert lister(client, auth)["compteurs"]["non_lus"] == 0
    with SessionLocal() as db:
        lignes = db.scalars(select(AuditLog).where(AuditLog.action == "courriel_lecture")).all()
    assert len(lignes) == 1 and lignes[0].entity_id == c


def test_mark_as_unread(client, auth, boite):
    c = un_courriel(client, auth)
    client.get(f"/api/messagerie/{c}", headers=auth)
    assert client.post(f"/api/messagerie/{c}/non-lu", headers=auth).status_code == 204
    assert lister(client, auth)["compteurs"]["non_lus"] == 1


def test_alerts_and_unverified_sender_are_shown(client, auth, boite):
    c = un_courriel(client, auth, verdicts=verdicts(dmarc="FAIL", dkim="FAIL"))
    r = client.get(f"/api/messagerie/{c}", headers=auth).json()
    assert r["expediteur_verifie"] is False and {"code": "expediteur_non_verifie"} in r["alertes"]


def test_a_family_sharing_an_address_lets_the_doctor_choose(client, auth, boite):
    a = creer_patient(client, auth, email="famille@example.com", prenom="Dana")
    b = creer_patient(client, auth, email="famille@example.com", prenom="Noa")
    c = un_courriel(client, auth, expediteur="famille@example.com")
    r = client.get(f"/api/messagerie/{c}", headers=auth).json()
    assert r["patient"] is None
    assert {p["id"] for p in r["patients_possibles"]} == {a["id"], b["id"]}


def test_no_candidates_for_an_unverified_sender(client, auth, boite):
    creer_patient(client, auth)
    c = un_courriel(client, auth, verdicts=verdicts(dmarc="FAIL", dkim="FAIL"))
    assert client.get(f"/api/messagerie/{c}", headers=auth).json()["patients_possibles"] == []


# ---------- Isolation ----------

def test_another_doctor_sees_nothing_and_gets_the_same_404(client, auth, boite):
    creer_patient(client, auth)
    c = un_courriel(client, auth, pieces_jointes=[piece("a.pdf", un_pdf())])
    autre = make_doctor(client, "autre@example.com")
    assert lister(client, autre)["courriels"] == []
    pid = client.get(f"/api/messagerie/{c}", headers=auth).json()["pieces"][0]["id"]
    mien = client.post("/api/patients", json={"nom": "X", "prenom": "Y"}, headers=autre).json()["id"]
    for methode, url, corps in [
        ("get", f"/api/messagerie/{c}", None), ("get", f"/api/messagerie/{c + 100}", None),
        ("post", f"/api/messagerie/{c}/non-lu", None),
        ("put", f"/api/messagerie/{c}/patient", {"patient_id": mien}),
        ("post", f"/api/messagerie/{c}/reponse", {"texte": "Bonjour"}),
        ("get", f"/api/messagerie/{c}/pieces/{pid}", None),
        ("post", f"/api/messagerie/{c}/pieces/{pid}/document", None),
    ]:
        r = getattr(client, methode)(url, headers=autre, **({"json": corps} if corps is not None else {}))
        assert r.status_code == 404, (url, r.status_code)


# ---------- Rattachement ----------

def test_attach_then_detach_a_patient(client, auth, boite):
    p = creer_patient(client, auth, email="autre@example.com")
    c = un_courriel(client, auth)  # expéditeur sans patient
    assert client.get(f"/api/messagerie/{c}", headers=auth).json()["patient"] is None
    r = client.put(f"/api/messagerie/{c}/patient", json={"patient_id": p["id"]}, headers=auth)
    assert r.status_code == 200 and r.json()["patient"]["id"] == p["id"]
    assert ids(client, auth, dossier="patients") == [c]
    r = client.put(f"/api/messagerie/{c}/patient", json={"patient_id": None}, headers=auth)
    assert r.status_code == 200 and r.json()["patient"] is None
    assert ids(client, auth, dossier="inconnus") == [c]
    with SessionLocal() as db:
        actions = {a.action for a in db.scalars(select(AuditLog))}
    assert "courriel_rattache" in actions


def test_cannot_attach_to_another_doctors_patient_or_a_missing_one(client, auth, boite):
    autre = make_doctor(client, "autre@example.com")
    leur = client.post("/api/patients", json={"nom": "Z", "prenom": "Z"}, headers=autre).json()["id"]
    c = un_courriel(client, auth)
    for pid in (leur, 99999):
        assert client.put(f"/api/messagerie/{c}/patient", json={"patient_id": pid}, headers=auth).status_code == 404
    assert client.get(f"/api/messagerie/{c}", headers=auth).json()["patient"] is None


def test_junk_is_never_attached(client, auth, boite):
    p = creer_patient(client, auth)
    c = un_courriel(client, auth, expediteur="spam@example.net", verdicts=verdicts(spam="FAIL"))
    r = client.put(f"/api/messagerie/{c}/patient", json={"patient_id": p["id"]}, headers=auth)
    assert r.status_code == 409 and r.json()["code"] == "serveur.courriel_indesirable"


def test_an_attached_email_is_kept_by_the_nightly_purge(client, auth, boite):
    from app import courriels
    p = creer_patient(client, auth, email="autre@example.com")
    gardé = un_courriel(client, auth)
    jete = un_courriel(client, auth, expediteur="x@example.org")
    client.put(f"/api/messagerie/{gardé}/patient", json={"patient_id": p["id"]}, headers=auth)
    with SessionLocal() as db:
        courriels.purger(db, datetime.now(UTC) + timedelta(days=200))
        db.commit()
    assert {c.id for c in tous()} == {gardé} and jete not in {c.id for c in tous()}


# ---------- Réponse ----------

def test_reply_is_recorded_as_simulated_to_the_verified_sender_only(client, auth, boite):
    creer_patient(client, auth)
    c = un_courriel(client, auth, sujet="Rendez-vous", repondre_a="pirate@example.org")
    r = client.post(f"/api/messagerie/{c}/reponse", json={"texte": "Bien sûr, jeudi à 10 h."}, headers=auth)
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["sens"] == "envoye" and out["envoi"] == "simule" and out["sujet"] == "Re: Rendez-vous"
    assert out["destinataire"] == "dana.cohen@example.com"  # jamais l'adresse « Répondre à » de l'expéditeur
    assert out["texte"] == "Bien sûr, jeudi à 10 h." and out["lu"] is True
    original = client.get(f"/api/messagerie/{c}", headers=auth).json()
    assert [x["id"] for x in original["reponses"]] == [out["id"]]
    with SessionLocal() as db:
        envoye = db.get(Courriel, out["id"])
        assert envoye.sens == "envoye" and envoye.reponse_a_id == c and envoye.patient_id is not None
        assert envoye.expediteur == f"dr.cohen@{DOMAINE}"


def test_reply_subject_is_not_prefixed_twice(client, auth, boite):
    c = un_courriel(client, auth, sujet="RE: Rendez-vous")
    r = client.post(f"/api/messagerie/{c}/reponse", json={"texte": "Ok"}, headers=auth)
    assert r.json()["sujet"] == "RE: Rendez-vous"


def test_reply_is_refused_to_an_unverified_sender_and_to_junk(client, auth, boite):
    faux = un_courriel(client, auth, verdicts=verdicts(dmarc="FAIL", dkim="FAIL"))
    r = client.post(f"/api/messagerie/{faux}/reponse", json={"texte": "Bonjour"}, headers=auth)
    assert r.status_code == 409 and r.json()["code"] == "serveur.courriel_non_verifie"
    spam = un_courriel(client, auth, verdicts=verdicts(spam="FAIL"))
    r = client.post(f"/api/messagerie/{spam}/reponse", json={"texte": "Bonjour"}, headers=auth)
    assert r.status_code == 409 and r.json()["code"] == "serveur.courriel_indesirable"
    assert [c for c in tous() if c.sens == "envoye"] == []


@pytest.mark.parametrize("texte", ["", "   ", "x" * 10_001])
def test_reply_text_must_be_between_1_and_10000_characters(client, auth, boite, texte):
    c = un_courriel(client, auth)
    assert client.post(f"/api/messagerie/{c}/reponse", json={"texte": texte}, headers=auth).status_code == 422


def test_cannot_reply_to_a_sent_message(client, auth, boite):
    c = un_courriel(client, auth)
    envoye = client.post(f"/api/messagerie/{c}/reponse", json={"texte": "Ok"}, headers=auth).json()["id"]
    assert client.post(f"/api/messagerie/{envoye}/reponse", json={"texte": "Ok"}, headers=auth).status_code == 409


def test_reply_is_encrypted_and_logged_without_content(client, auth, boite):
    from sqlalchemy import text

    from app.database import engine
    c = un_courriel(client, auth)
    r = client.post(f"/api/messagerie/{c}/reponse", json={"texte": "Votre bilan est normal."}, headers=auth).json()
    with engine.connect() as conn:
        brut = conn.execute(text("SELECT texte, destinataire FROM courriels WHERE id = :i"), {"i": r["id"]}).one()
    assert "bilan" not in brut[0] and "example.com" not in brut[1]
    with SessionLocal() as db:
        lignes = db.scalars(select(AuditLog).where(AuditLog.action == "courriel_simule")).all()
    assert len(lignes) == 1 and lignes[0].entity_id == r["id"]


def test_replies_do_not_count_against_the_limits_of_received_mail(client, auth, boite, monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "courriels_par_jour", 2)
    c = un_courriel(client, auth)
    for _ in range(3):
        assert client.post(f"/api/messagerie/{c}/reponse", json={"texte": "Ok"}, headers=auth).status_code == 201
    assert recevoir(entrant()).livres == 1  # la 2e réception du jour passe encore : 1 seul reçu avant


def test_a_reply_goes_with_the_patient_dossier_when_the_original_is_attached(client, auth, boite):
    p = creer_patient(client, auth)
    c = un_courriel(client, auth)
    r = client.post(f"/api/messagerie/{c}/reponse", json={"texte": "Ok"}, headers=auth).json()
    assert r["patient"]["id"] == p["id"]


# ---------- Pièces jointes ----------

def test_attachment_is_served_without_being_executed(client, auth, boite):
    pdf = un_pdf()
    c = un_courriel(client, auth, pieces_jointes=[piece("bilan ér.pdf", pdf)])
    pid = client.get(f"/api/messagerie/{c}", headers=auth).json()["pieces"][0]["id"]
    r = client.get(f"/api/messagerie/{c}/pieces/{pid}", headers=auth)
    assert r.status_code == 200 and r.content == pdf and r.headers["content-type"] == "application/pdf"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["content-disposition"].startswith("attachment;") and "filename*=UTF-8''" in r.headers["content-disposition"]
    with SessionLocal() as db:
        assert db.scalars(select(AuditLog).where(AuditLog.action == "courriel_piece_lecture")).one().entity_id == pid


def test_an_image_attachment_is_served_with_its_real_type(client, auth, boite):
    c = un_courriel(client, auth, pieces_jointes=[piece("photo.png", une_image("PNG"))])
    pid = client.get(f"/api/messagerie/{c}", headers=auth).json()["pieces"][0]["id"]
    assert client.get(f"/api/messagerie/{c}/pieces/{pid}", headers=auth).headers["content-type"] == "image/png"


def test_an_attachment_of_another_email_is_a_404(client, auth, boite):
    c1 = un_courriel(client, auth, pieces_jointes=[piece("a.pdf", un_pdf("A"))])
    c2 = un_courriel(client, auth)
    pid = client.get(f"/api/messagerie/{c1}", headers=auth).json()["pieces"][0]["id"]
    assert client.get(f"/api/messagerie/{c2}/pieces/{pid}", headers=auth).status_code == 404


def test_pdf_attachment_goes_to_the_received_documents_to_review(client, auth, boite, analyse_simple):
    p = creer_patient(client, auth)
    c = un_courriel(client, auth, pieces_jointes=[piece("bilan sanguin.pdf", un_pdf())])
    pid = client.get(f"/api/messagerie/{c}", headers=auth).json()["pieces"][0]["id"]
    r = client.post(f"/api/messagerie/{c}/pieces/{pid}/document", headers=auth)
    assert r.status_code == 201, r.text
    assert r.json()["statut"] == "a_relire" and r.json()["patient_id"] == p["id"] and r.json()["nom"] == "bilan sanguin.pdf"
    (doc,) = client.get(f"/api/patients/{p['id']}/documents", headers=auth).json()
    assert doc["id"] == r.json()["id"] and doc["statut"] == "a_relire"
    assert client.get(f"/api/messagerie/{c}", headers=auth).json()["pieces"][0]["fichier_id"] == doc["id"]
    again = client.post(f"/api/messagerie/{c}/pieces/{pid}/document", headers=auth)
    assert again.status_code == 409 and again.json()["code"] == "serveur.piece_deja_ajoutee"


def test_deleting_the_document_before_validation_frees_the_attachment_again(client, auth, boite, analyse_simple):
    creer_patient(client, auth)
    c = un_courriel(client, auth, pieces_jointes=[piece("a.pdf", un_pdf())])
    pid = client.get(f"/api/messagerie/{c}", headers=auth).json()["pieces"][0]["id"]
    doc = client.post(f"/api/messagerie/{c}/pieces/{pid}/document", headers=auth).json()["id"]
    assert client.delete(f"/api/documents/{doc}", headers=auth).status_code == 204
    assert client.get(f"/api/messagerie/{c}", headers=auth).json()["pieces"][0]["fichier_id"] is None
    assert client.post(f"/api/messagerie/{c}/pieces/{pid}/document", headers=auth).status_code == 201


def test_no_document_without_a_patient_and_never_for_an_image(client, auth, boite, analyse_simple):
    p = creer_patient(client, auth, email="autre@example.com")
    c = un_courriel(client, auth, pieces_jointes=[piece("a.pdf", un_pdf()), piece("p.png", une_image())])
    pieces = client.get(f"/api/messagerie/{c}", headers=auth).json()["pieces"]
    pdf, png = pieces[0]["id"], pieces[1]["id"]
    sans = client.post(f"/api/messagerie/{c}/pieces/{pdf}/document", headers=auth)
    assert sans.status_code == 409 and sans.json()["code"] == "serveur.courriel_sans_patient"
    client.put(f"/api/messagerie/{c}/patient", json={"patient_id": p["id"]}, headers=auth)
    image = client.post(f"/api/messagerie/{c}/pieces/{png}/document", headers=auth)
    assert image.status_code == 409 and image.json()["code"] == "serveur.piece_pas_pdf"
    with SessionLocal() as db:
        assert db.scalars(select(Fichier)).all() == []


def test_the_document_is_read_by_the_ai_with_the_patient_of_the_email(client, auth, boite, monkeypatch):
    vus = []

    def faux(contenu, patient, langue):
        vus.append((patient.id, langue))
        return documents.Lecture(AnalyseDocument(), ["alerte"], "m", "v")

    monkeypatch.setattr(documents, "analyser", faux)
    p = creer_patient(client, auth)
    c = un_courriel(client, auth, pieces_jointes=[piece("a.pdf", un_pdf())])
    pid = client.get(f"/api/messagerie/{c}", headers=auth).json()["pieces"][0]["id"]
    r = client.post(f"/api/messagerie/{c}/pieces/{pid}/document", headers=auth)
    assert vus == [(p["id"], "fr")] and r.json()["alertes"] == ["alerte"]


# ---------- Export et import du cabinet ----------

def test_the_cabinet_export_carries_the_emails_attached_to_a_patient(client, auth, boite):
    import io
    import json
    import zipfile
    creer_patient(client, auth)
    c = un_courriel(client, auth, sujet="Bilan", texte="Voici mon bilan.", pieces_jointes=[piece("b.pdf", un_pdf())])
    client.post(f"/api/messagerie/{c}/reponse", json={"texte": "Merci."}, headers=auth)
    un_courriel(client, auth, expediteur="inconnu@example.org")
    from tests.test_export_cabinet import telecharger
    r = telecharger(client, auth)
    assert r.status_code == 200, r.text
    donnees = json.loads(zipfile.ZipFile(io.BytesIO(r.content)).read("donnees.json"))
    courriels = donnees["patients"][0]["courriels"]
    assert sorted(x["sens"] for x in courriels) == ["envoye", "recu"]
    recu = next(x for x in courriels if x["sens"] == "recu")
    assert recu["sujet"] == "Bilan" and recu["texte"] == "Voici mon bilan." and recu["pieces"][0]["nom"] == "b.pdf"
    assert recu["pieces"][0]["contenu_base64"]
    assert len(donnees["patients"]) == 1  # l'e-mail sans patient n'est pas exporté (effacé après 90 jours)


def test_importing_an_export_reports_the_emails_it_cannot_restore(client, auth, boite):
    import io
    import json
    import zipfile
    creer_patient(client, auth)
    un_courriel(client, auth)
    from tests.test_export_cabinet import telecharger
    brut = telecharger(client, auth).content
    donnees = json.loads(zipfile.ZipFile(io.BytesIO(brut)).read("donnees.json"))
    donnees["patients"][0]["messages"] = [{"id": 1}]
    autre = make_doctor(client, "autre@example.com")
    r = client.post("/api/import/cabinet/apercu", files={"fichier": ("e.json", json.dumps(donnees).encode(),
                                                                       "application/json")}, headers=autre)
    assert r.status_code == 200, r.text
    assert r.json()["messages_ignores"] == 2  # 1 SMS + 1 e-mail


# ---------- Fiche du patient et écran ----------

def test_the_screen_is_wired_in_the_front(client):
    js = source_js()
    assert 'kind === "messagerie"' in js and "async function viewMessagerie(" in js
    assert 'id: "lien-messagerie"' in js and "lien-messagerie" in js.split("function markActive()")[1].split("async function route()")[0]
    assert "innerHTML" not in js.split("async function viewMessagerie(")[1].split("\nasync function ")[0]


def test_every_new_server_error_is_translated():
    import json
    codes = ["serveur.courriel_indesirable", "serveur.courriel_non_verifie", "serveur.courriel_sans_patient",
             "serveur.piece_deja_ajoutee", "serveur.piece_pas_pdf", "serveur.courriel_introuvable",
             "serveur.pas_d_adresse", "serveur.courriel_pas_recu", "serveur.piece_refusee"]
    for langue in ("fr", "he", "ar", "en", "es", "ru"):
        d = json.loads((STATIC / "langues" / f"{langue}.json").read_text(encoding="utf-8"))
        assert all(d.get(c) for c in codes), langue


def test_an_archived_patient_writing_lands_among_the_unknown_not_in_a_hidden_box(client, auth, boite):
    p = creer_patient(client, auth)
    with SessionLocal() as db:
        db.get(Patient, p["id"]).archived_at = datetime.now(UTC)
        db.commit()
    c = un_courriel(client, auth)
    assert ids(client, auth, dossier="inconnus") == [c]


def test_attaching_an_email_moves_its_replies_with_it(client, auth, boite):
    p = creer_patient(client, auth, email="autre@example.com")
    c = un_courriel(client, auth)
    r = client.post(f"/api/messagerie/{c}/reponse", json={"texte": "Ok"}, headers=auth).json()["id"]
    client.put(f"/api/messagerie/{c}/patient", json={"patient_id": p["id"]}, headers=auth)
    assert client.get(f"/api/messagerie/{r}", headers=auth).json()["patient"]["id"] == p["id"]
