"""Step 19.3 (improvement no. 9 of the full trial 18.3): sending a document to the patient explains itself BEFORE the click.

Before, the "Send to the patient" button was always active and the reason for a refusal only appeared after the click. Now
the screen first asks whether sending is possible: otherwise the button is greyed out and the reason is written (no
address, no patient consent, no ת״ז, no MedScribe mailbox). A single rule, shared with the sending."""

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
        assert r.status_code == 409 and r.json()["code"] == code, i  # the same rule as the sending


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
