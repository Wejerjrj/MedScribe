"""Notifications sur l'iPhone (site installé), Android et l'ordinateur du médecin (Web Push, étape 18.7g).

Chiffrement (RFC 8291) et signature VAPID (RFC 8292) écrits avec `cryptography` et PyJWT, vérifiés sur l'exemple
officiel de la RFC. Une notification ne contient JAMAIS de donnée médicale ni de nom : « Nouveau rendez-vous pris en
ligne », « Un compte-rendu est prêt à relire »... Le service de notification (Apple, Google...) ne voit rien d'autre.
"""

import base64
import json

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app import push
from app.config import get_settings
from app.database import SessionLocal
from app.models import AbonnementPush
from tests.conftest import make_doctor


def b64(texte: str) -> bytes:
    return base64.urlsafe_b64decode(texte + "=" * (-len(texte) % 4))


# RFC 8291, section 5 (exemple officiel).
RFC_CORPS = ("DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27ml"
             "mlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPT"
             "pK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN")
RFC_AUTH = "BTBZMqHH6r4Tts7J_aSIgg"
RFC_RECEPTEUR_PRIVEE = "q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94"
RFC_RECEPTEUR = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
RFC_EMETTEUR_PRIVEE = "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"
RFC_TEXTE = b"When I grow up, I want to be a watermelon"


def cle(prive: str) -> ec.EllipticCurvePrivateKey:
    return ec.derive_private_key(int.from_bytes(b64(prive), "big"), ec.SECP256R1())


def test_encryption_matches_the_official_example_of_rfc_8291():
    corps = push.chiffrer(RFC_TEXTE, b64(RFC_RECEPTEUR), b64(RFC_AUTH),
                          cle_ephemere=cle(RFC_EMETTEUR_PRIVEE), sel=b64(RFC_CORPS)[:16])
    assert corps == b64(RFC_CORPS)


def dechiffrer(corps: bytes, recepteur: ec.EllipticCurvePrivateKey, auth: bytes) -> bytes:
    """Ce que fait le navigateur du médecin (RFC 8291, à l'envers) : pour vérifier un message tiré au hasard."""
    sel, longueur = corps[:16], corps[20]
    emetteur = corps[21:21 + longueur]
    publique = recepteur.public_key().public_bytes(serialization.Encoding.X962,
                                                   serialization.PublicFormat.UncompressedPoint)
    secret = recepteur.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), emetteur))
    ikm = HKDF(SHA256(), 32, auth, b"WebPush: info\x00" + publique + emetteur).derive(secret)
    cek = HKDF(SHA256(), 16, sel, b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(SHA256(), 12, sel, b"Content-Encoding: nonce\x00").derive(ikm)
    return AESGCM(cek).decrypt(nonce, corps[21 + longueur:], None).rstrip(b"\x00").removesuffix(b"\x02")


def test_each_message_gets_a_new_key_and_salt_and_decrypts_on_the_device():
    recepteur = cle(RFC_RECEPTEUR_PRIVEE)
    a = push.chiffrer(b"bonjour", b64(RFC_RECEPTEUR), b64(RFC_AUTH))
    b = push.chiffrer(b"bonjour", b64(RFC_RECEPTEUR), b64(RFC_AUTH))
    assert a != b and a[:16] != b[:16]
    assert dechiffrer(a, recepteur, b64(RFC_AUTH)) == b"bonjour"
    with pytest.raises(ValueError):
        push.chiffrer(b"x", b"\x04" + b"\x01" * 64, b64(RFC_AUTH))  # point hors de la courbe P-256 (RFC 8291 §7)


def test_vapid_header_is_a_short_es256_token_for_the_push_service_origin():
    prive = ec.generate_private_key(ec.SECP256R1())
    entete = push.entete_vapid("https://web.push.apple.com/QGuQyavXutnMH", prive, "mailto:contact@medscribe.test",
                               maintenant=1_800_000_000)
    jeton, k = entete.removeprefix("vapid t=").split(", k=")
    publique = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), b64(k))
    contenu = jwt.decode(jeton, publique, algorithms=["ES256"], audience="https://web.push.apple.com",
                         options={"verify_exp": False})
    assert contenu["sub"] == "mailto:contact@medscribe.test"
    assert 0 < contenu["exp"] - 1_800_000_000 <= 24 * 3600  # 24 h au plus (RFC 8292)


@pytest.mark.parametrize("adresse, ok", [
    ("https://web.push.apple.com/QGuQyavXutnMH", True),
    ("https://fcm.googleapis.com/fcm/send/abc", True),
    ("https://updates.push.services.mozilla.com/wpush/v2/abc", True),
    ("https://wns2-par02p.notify.windows.com/w/?token=abc", True),
    ("http://web.push.apple.com/abc", False),  # en clair
    ("https://web.push.apple.com.pirate.example/abc", False),
    ("https://notify.windows.com.pirate.example/abc", False),
    ("https://localhost/abc", False),  # le serveur n'appelle jamais une adresse choisie par un tiers
    ("https://169.254.169.254/latest/meta-data", False),
    ("https://user@web.push.apple.com/abc", False),
    ("https://web.push.apple.com:8443/abc", False),
])
def test_only_known_push_services_are_ever_called(adresse, ok):
    assert push.adresse_permise(adresse) is ok


@pytest.fixture
def cles(monkeypatch):
    prive = ec.generate_private_key(ec.SECP256R1())
    brut = prive.private_numbers().private_value.to_bytes(32, "big")
    monkeypatch.setattr(get_settings(), "vapid_cle_privee",
                        base64.urlsafe_b64encode(brut).decode().rstrip("="))
    return prive


def abonnement(adresse="https://web.push.apple.com/QGuQyavXutnMH") -> dict:
    return {"endpoint": adresse, "keys": {"p256dh": RFC_RECEPTEUR, "auth": RFC_AUTH}}


def test_public_key_is_given_only_when_notifications_are_configured(client, auth, cles):
    r = client.get("/api/push/cle", headers=auth)
    assert r.status_code == 200
    assert b64(r.json()["cle"]) == cles.public_key().public_bytes(serialization.Encoding.X962,
                                                                   serialization.PublicFormat.UncompressedPoint)


def test_without_keys_notifications_are_simply_off(client, auth, monkeypatch):
    monkeypatch.setattr(get_settings(), "vapid_cle_privee", None)
    assert client.get("/api/push/cle", headers=auth).json() == {"cle": None}
    assert client.post("/api/push/abonnements", json=abonnement(), headers=auth).status_code == 404


def test_device_subscribes_once_and_unsubscribes(client, auth, cles):
    assert client.post("/api/push/abonnements", json=abonnement(), headers=auth).status_code == 204
    assert client.post("/api/push/abonnements", json=abonnement(), headers=auth).status_code == 204  # le même
    with SessionLocal() as db:
        a = db.query(AbonnementPush).one()
        assert a.endpoint == abonnement()["endpoint"]
    r = client.request("DELETE", "/api/push/abonnements", json={"endpoint": abonnement()["endpoint"]}, headers=auth)
    assert r.status_code == 204
    with SessionLocal() as db:
        assert db.query(AbonnementPush).count() == 0


@pytest.mark.parametrize("modif", [
    {"endpoint": "https://pirate.example/push"},
    {"keys": {"p256dh": RFC_RECEPTEUR, "auth": "court"}},
    {"keys": {"p256dh": "BAAA", "auth": RFC_AUTH}},
])
def test_bad_subscriptions_are_refused(client, auth, cles, modif):
    r = client.post("/api/push/abonnements", json=abonnement() | modif, headers=auth)
    assert r.status_code == 422
    with SessionLocal() as db:
        assert db.query(AbonnementPush).count() == 0


def test_subscribing_needs_a_login(client, cles):
    assert client.post("/api/push/abonnements", json=abonnement()).status_code == 401


@pytest.fixture
def envois(monkeypatch):
    faits = []

    def poster(adresse, corps, entetes):
        faits.append((adresse, corps, entetes))
        return 201

    monkeypatch.setattr(push, "_poster", poster)
    return faits


def test_message_reaches_every_device_of_that_doctor_only_and_says_nothing_medical(client, auth, cles, envois):
    client.post("/api/push/abonnements", json=abonnement(), headers=auth)
    client.post("/api/push/abonnements", json=abonnement("https://fcm.googleapis.com/fcm/send/x"), headers=auth)
    autre = make_doctor(client, email="autre@exemple.test")
    client.post("/api/push/abonnements", json=abonnement("https://web.push.apple.com/autre"), headers=autre)
    with SessionLocal() as db:
        moi = db.query(AbonnementPush).first().doctor_id
        assert db.query(AbonnementPush).count() == 3
        assert push.envoyer(db, moi, "rdv") == 2
    assert {a for a, _, _ in envois} == {abonnement()["endpoint"], "https://fcm.googleapis.com/fcm/send/x"}
    _, corps, entetes = envois[0]
    assert entetes["Content-Encoding"] == "aes128gcm" and entetes["Authorization"].startswith("vapid t=")
    assert int(entetes["TTL"]) <= 24 * 3600
    message = json.loads(dechiffrer(corps, cle(RFC_RECEPTEUR_PRIVEE), b64(RFC_AUTH)))
    assert set(message) == {"titre", "texte", "lien"} and message["lien"] == "/#/agenda"
    assert message["titre"] == "MedScribe" and message["texte"]


def test_a_device_that_was_removed_is_forgotten(client, auth, cles, monkeypatch):
    client.post("/api/push/abonnements", json=abonnement(), headers=auth)
    monkeypatch.setattr(push, "_poster", lambda adresse, corps, entetes: 410)  # Gone : désabonné sur l'appareil
    with SessionLocal() as db:
        moi = db.query(AbonnementPush).one().doctor_id
        assert push.envoyer(db, moi, "courriel") == 0
        assert db.query(AbonnementPush).count() == 0


def test_a_push_service_failure_never_breaks_the_action(client, auth, cles, monkeypatch):
    client.post("/api/push/abonnements", json=abonnement(), headers=auth)

    def panne(*_):
        raise OSError("réseau")

    monkeypatch.setattr(push, "_poster", panne)
    with SessionLocal() as db:
        moi = db.query(AbonnementPush).one().doctor_id
        assert push.envoyer(db, moi, "brouillon") == 0
        assert db.query(AbonnementPush).count() == 1  # gardé : le service reviendra


def test_every_subject_has_a_text_in_all_languages():
    from app.i18n import t
    from app.langues import LANGUES

    for cle_texte, _ in push.SUJETS.values():
        for langue in LANGUES:
            assert t(cle_texte, langue) != cle_texte, (cle_texte, langue)


def test_settings_offer_notifications_and_explain_the_iphone_home_screen():
    from tests.interface import STATIC, source_js

    source = source_js()
    debut = source.index("function panneauNotifications(")
    panneau = source[debut:source.index("\n}\n", debut)]
    assert "panneauNotifications()" in source[source.index("async function viewReglages("):debut]
    assert 'api("/push/cle")' in panneau and "if (!cle) return;" in panneau  # serveur sans clé : panneau caché
    assert 'iphone ? tr("notifs.iphone") : tr("notifs.impossible")' in panneau
    assert "pushManager.subscribe(" in panneau and "userVisibleOnly: true" in panneau
    sw = (STATIC / "sw.js").read_text(encoding="utf-8")
    assert 'addEventListener("push"' in sw and "showNotification(" in sw
    assert "voulu.origin === self.location.origin" in sw  # une notification n'ouvre jamais un autre site
    # Déconnexion voulue : l'appareil est désabonné (poste partagé) ; pas la déconnexion pour inactivité.
    voulue = source[source.index("async function deconnexionVoulue("):]
    assert voulue.index("await oublierNotifications();") < voulue.index("logout();")
    assert "oublierNotifications" not in source[source.index("function logout("):source.index("async function deconnexionVoulue(")]


def test_an_action_queues_its_notification_with_numbers_only(monkeypatch, cles):
    from app import worker

    vus = []
    monkeypatch.setattr(worker.envoyer_notification_celery, "delay", lambda *args: vus.append(args))
    push.prevenir(7, "courriel")
    assert vus == [(7, list(push.SUJETS).index("courriel"))]
    monkeypatch.setattr(get_settings(), "vapid_cle_privee", None)
    push.prevenir(7, "rdv")  # notifications coupées : rien en file d'attente
    assert len(vus) == 1
