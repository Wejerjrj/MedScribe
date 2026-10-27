"""Étape 19.3 (amélioration n° 9 de l'essai complet 18.3) : l'envoi d'un document au patient s'explique AVANT le clic.

Avant, le bouton « Envoyer au patient » était toujours actif et la raison d'un refus n'apparaissait qu'après le clic.
Maintenant l'écran demande d'abord si l'envoi est possible : sinon le bouton est grisé et la raison est écrite
(pas d'adresse, pas d'accord du patient, pas de ת״ז, pas de boîte MedScribe). Une seule règle, partagée avec l'envoi."""

from app.i18n import t
from tests.interface import source_js
from tests.test_lien_document import boite, consultation, creer_patient, envoyer  # noqa: F401 (fixture)


def possible(client, auth, cid) -> dict:
    r = client.get(f"/api/consultations/{cid}/envoi-possible", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


def test_everything_in_order_the_button_is_active(client, auth, boite, fake_llm):  # noqa: F811
    cid = consultation(client, auth, creer_patient(client, auth)["id"])
    assert possible(client, auth, cid) == {"possible": True, "code": None, "raison": None}


def _refus(code: str) -> dict:
    return {"possible": False, "code": code, "raison": t(code, "fr")}


def test_each_reason_is_given_before_the_click_and_matches_the_real_refusal(client, auth, boite, fake_llm):  # noqa: F811
    cas = [({"email": None, "email_accepte": False}, "serveur.courriel_sans_adresse"),
           ({"email_accepte": False}, "serveur.courriel_sans_accord"),
           ({"numero_identite": None}, "serveur.lien_sans_identite")]
    for i, (champs, code) in enumerate(cas):
        p = creer_patient(client, auth, nom="Dupont", prenom="Jean", **champs)
        cid = consultation(client, auth, p["id"])
        assert possible(client, auth, cid) == _refus(code), code
        r = envoyer(client, auth, cid)
        assert r.status_code == 409 and r.json()["code"] == code, i  # la même règle que l'envoi


def test_a_doctor_without_a_medscribe_address_is_told(client, auth, fake_llm):
    cid = consultation(client, auth, creer_patient(client, auth)["id"])
    assert possible(client, auth, cid) == _refus("serveur.pas_d_adresse")


def test_a_draft_cannot_be_sent(client, auth, boite, fake_llm):  # noqa: F811
    cid = consultation(client, auth, creer_patient(client, auth)["id"], valider=False)
    assert possible(client, auth, cid) == _refus("serveur.pdf_non_valide")


def test_the_button_is_greyed_with_its_reason():
    from tests.test_frontend import _fonction
    corps = _fonction(source_js(), "function envoiAuPatient(")
    assert "/envoi-possible" in corps and "bouton.disabled = !" in corps and ".raison" in corps
