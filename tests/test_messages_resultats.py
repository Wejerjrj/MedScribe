"""Étape 11.13 : message au patient après des résultats (demande D4 du propriétaire).

Le MÉDECIN dit si les résultats sont « bons » ou « à revoir » (jamais Jarvis) et donne son conseil. Le texte vient de
modèles fixes du serveur, avec les mots du propriétaire : « vos résultats de X sont bons » + le conseil ; « nous avons
bien reçu vos résultats de X, le docteur aimerait … » (sans inquiéter). Aucune valeur, aucun diagnostic. Aperçu
modifiable, envoi seulement au clic du médecin (par `sms.envoyer_sms` : accord, portable, limite, historique)."""

from pathlib import Path

import pytest

from app import llm
from app.database import SessionLocal
from app.models import AuditLog, Message
from tests.conftest import make_doctor
from tests.test_jarvis import appel_outil, chat, tour_outils, tour_texte
from tests.test_jarvis_patients import resultat_outil

SOURCE = (Path(__file__).parent.parent / "app" / "static" / "app.js").read_text(encoding="utf-8")


def creer(client, auth, **champs) -> dict:
    corps = {"nom": "Dupont", "prenom": "Jean", "telephone": "054-412-3456", "telephone_pays": "IL", "sms_accepte": True,
             **champs}
    r = client.post("/api/patients", json=corps, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


def apercu(client, auth, pid, **corps):
    return client.post(f"/api/patients/{pid}/messages/resultats/apercu", headers=auth,
                       json={"examen": "prise de sang", "appreciation": "bons", "conseil": "", **corps})


def nb_messages() -> int:
    with SessionLocal() as db:
        return db.query(Message).count()


# ---------- Les deux modèles ----------

def test_good_results_message(client, auth):
    p = creer(client, auth)
    r = apercu(client, auth, p["id"], conseil="On se revoit dans six mois.")
    assert r.status_code == 200, r.text
    assert r.json()["texte"] == ("Bonjour Jean, vos résultats de prise de sang sont bons. On se revoit dans six mois. "
                                 "Bien cordialement, Dr Test Docteur.")
    assert r.json()["envoi_possible"] is True and r.json()["segments"] == 1
    assert nb_messages() == 0  # un aperçu n'envoie rien


def test_results_to_review_message_does_not_alarm(client, auth):
    p = creer(client, auth)
    r = apercu(client, auth, p["id"], appreciation="a_revoir", examen="bilan thyroïdien",
               conseil="vous revoir cette semaine pour en parler.")
    texte = r.json()["texte"]
    assert texte == ("Bonjour Jean, nous avons bien reçu vos résultats de bilan thyroïdien. Le Dr Test Docteur "
                     "aimerait vous revoir cette semaine pour en parler. Vous pouvez joindre le cabinet au "
                     "+972 3-609-1234. Bien cordialement.")
    assert not any(m in texte.lower() for m in ("pas bon", "anormal", "inquiét", "mauvais"))


def test_review_needs_the_doctors_advice(client, auth):
    p = creer(client, auth)
    assert apercu(client, auth, p["id"], appreciation="a_revoir", conseil=" ").status_code == 422
    assert apercu(client, auth, p["id"], appreciation="normal").status_code == 422  # deux choix seulement


def test_good_results_without_advice(client, auth):
    p = creer(client, auth)
    assert apercu(client, auth, p["id"]).json()["texte"] == \
        "Bonjour Jean, vos résultats de prise de sang sont bons. Bien cordialement, Dr Test Docteur."


@pytest.mark.parametrize("langue, debut", [("he", "שלום Jean"), ("ar", "مرحبًا Jean"), ("ru", "Здравствуйте, Jean"),
                                           ("en", "Hello Jean"), ("es", "Hola Jean")])
def test_message_is_in_the_patient_language(client, auth, langue, debut):
    p = creer(client, auth, langue_messages=langue)
    for appreciation in ("bons", "a_revoir"):
        r = apercu(client, auth, p["id"], appreciation=appreciation, conseil="x")
        assert r.json()["texte"].startswith(debut) and r.json()["langue"] == langue and "{" not in r.json()["texte"]


def test_phone_number_is_kept_readable_in_hebrew(client, auth):
    p = creer(client, auth, langue_messages="he")
    texte = apercu(client, auth, p["id"], appreciation="a_revoir", conseil="לראות אותך").json()["texte"]
    assert f"{chr(0x200E)}+972 3-609-1234{chr(0x200E)}" in texte


def test_preview_says_when_sending_is_impossible(client, auth):
    p = creer(client, auth, sms_accepte=False)
    r = apercu(client, auth, p["id"]).json()
    assert r["envoi_possible"] is False and "accepté" in r["raison"]


# ---------- Envoi (au clic du médecin) ----------

def envoyer(client, auth, pid, texte="Bonjour Jean, vos résultats sont bons.", **autres):
    return client.post(f"/api/patients/{pid}/messages/resultats", headers=auth, json={"texte": texte, **autres})


def test_doctor_sends_the_text_he_reviewed(client, auth):
    p = creer(client, auth)
    texte = "Bonjour Jean, vos résultats de prise de sang sont bons. À dans six mois ! Dr Test Docteur."
    r = envoyer(client, auth, p["id"], texte)
    assert r.status_code == 201, r.text
    m = r.json()
    assert m["texte"] == texte and m["type"] == "resultats" and m["statut"] == "simule"
    with SessionLocal() as db:
        assert db.query(AuditLog).filter(AuditLog.action == "sms_simule").count() == 1


def test_sending_is_refused_without_agreement(client, auth):
    p = creer(client, auth, sms_accepte=False)
    r = envoyer(client, auth, p["id"])
    assert r.status_code == 400 and "accepté" in r.json()["detail"]
    assert nb_messages() == 0


def test_message_is_linked_to_its_document(client, auth):
    from tests.test_jarvis_documents import BILAN, document

    p = creer(client, auth)
    doc = document(p["id"], BILAN)
    assert envoyer(client, auth, p["id"], document_id=doc).json()["document_id"] == doc
    autre = creer(client, auth, nom="Martin")
    assert envoyer(client, auth, autre["id"], document_id=doc).status_code == 404  # document d'un autre patient


def test_other_doctor_gets_404(client, auth):
    p = creer(client, auth)
    autre = make_doctor(client, "autre@example.com")
    assert apercu(client, autre, p["id"]).status_code == 404
    assert envoyer(client, autre, p["id"]).status_code == 404


# ---------- Jarvis ----------

ARGS = {"examen": "prise de sang", "appreciation": "bons", "conseil": "On se revoit dans six mois.", "langue": "fr"}


def outil(client, auth, claude, **arguments):
    claude.replies += [tour_outils(appel_outil("preparer_message_resultats", **arguments)), tour_texte("ok")]
    return chat(client, auth, "Préviens-le")


def test_jarvis_prepares_but_never_sends(client, auth, claude):
    p = creer(client, auth)
    claude.replies += [tour_outils(appel_outil("preparer_message_resultats", patient_id=p["id"], **ARGS))]
    res = chat(client, auth, "Préviens M. Dupont que sa prise de sang est bonne, on se revoit dans six mois.")
    assert res["status"] == "message_resultats"
    payload = res["payload"]
    assert payload["patient_id"] == p["id"] and payload["patient"] == "Jean DUPONT"
    assert payload["texte"].startswith("Bonjour Jean, vos résultats de prise de sang sont bons. On se revoit")
    assert nb_messages() == 0  # le médecin relit, puis clique sur « Envoyer »


def test_jarvis_must_write_in_the_patient_language(client, auth, claude):
    p = creer(client, auth, langue_messages="he")
    res = outil(client, auth, claude, patient_id=p["id"], **ARGS)
    retour = resultat_outil(claude)
    assert retour["is_error"] and "hébreu" in retour["content"] and "he" in retour["content"]
    assert res["status"] != "message_resultats"


def test_jarvis_is_told_when_the_patient_cannot_receive_sms(client, auth, claude):
    p = creer(client, auth, sms_accepte=False)
    outil(client, auth, claude, patient_id=p["id"], **ARGS)
    retour = resultat_outil(claude)
    assert retour["is_error"] and "accepté" in retour["content"]


def test_jarvis_cannot_message_another_doctors_patient(client, auth, claude):
    autre = make_doctor(client, "autre@example.com")
    p = creer(client, autre)
    outil(client, auth, claude, patient_id=p["id"], **ARGS)
    assert resultat_outil(claude)["is_error"]


def test_tool_and_rules_say_the_doctor_decides(client, auth, claude):
    claude.replies.append(tour_texte("Bonjour"))
    chat(client, auth, "Bonjour")
    o = next(x for x in claude.last["body"]["tools"] if x["name"] == "preparer_message_resultats")
    assert o["input_schema"]["properties"]["appreciation"]["enum"] == ["bons", "a_revoir"]
    assert "médecin" in o["description"] and "jamais" in o["description"]
    regles = llm.JARVIS_REGLES
    assert "preparer_message_resultats" in regles and "demande-lui" in regles and "aucune valeur" in regles


# ---------- Interface ----------

def test_interface_parts():
    assert "function fenetreMessageResultats(" in SOURCE and "function messageResultatsJarvis(" in SOURCE
    assert 'res.status === "message_resultats"' in SOURCE
    debut = SOURCE.index("function messagesPatient(")
    assert "fenetreMessageResultats(" in SOURCE[debut:SOURCE.index("\n}\n", debut)]
    debut = SOURCE.index("function fenetreDocument(")
    assert "fenetreMessageResultats(" in SOURCE[debut:SOURCE.index("\n}\n", debut)]
