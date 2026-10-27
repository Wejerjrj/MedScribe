"""Étape 16.5h : recevoir les e-mails par Amazon SES (app/ses_reception.py, point d'entrée /api/courriels/entrant).

SES range chaque e-mail dans un seau S3 et prévient MedScribe par une notification SNS SIGNÉE par AWS. Tout est vérifié :
adresse du certificat (seulement `sns.<région>.amazonaws.com`), signature, rubrique (TopicArn) ET seau à nous, âge de la
notification. Puis l'e-mail est relu dans S3 (jamais cru d'après la notification), transformé en `CourrielEntrant`, passé
aux contrôles de `courriels.recevoir`, et ENFIN effacé chez AWS. Faux AWS ici : un vrai RSA signe, un faux serveur répond."""

import base64
import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from functools import cache

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID
from pydantic import ValidationError

from app import ses, ses_reception
from app.config import Settings, get_settings
from tests.test_courriels import DOMAINE, choisir, creer_patient, mon_id, tous, une_image
from tests.test_fichiers import un_pdf

REGION = "il-central-1"
RUBRIQUE = "arn:aws:sns:il-central-1:123456789012:medscribe-courriels"
SEAU = "medscribe-courriels-recus"
URL_CERT = f"https://sns.{REGION}.amazonaws.com/SimpleNotificationService-0123456789abcdef.pem"
URL = "/api/courriels/entrant"


@cache
def cle_aws():
    return rsa.generate_private_key(65537, 2048)


@cache
def cle_pirate():
    return rsa.generate_private_key(65537, 2048)


def certificat_pem(cle, valide_jusqu=None) -> bytes:
    nom = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "sns.amazonaws.com")])
    maintenant = datetime.now(UTC)
    cert = (x509.CertificateBuilder().subject_name(nom).issuer_name(nom).public_key(cle.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(maintenant - timedelta(days=30))
            .not_valid_after(valide_jusqu or maintenant + timedelta(days=300)).sign(cle, hashes.SHA256()))
    return cert.public_bytes(serialization.Encoding.PEM)


@pytest.fixture
def boite(client, auth):
    """Le médecin a choisi son adresse « dr.cohen » ; renvoie son id."""
    assert choisir(client, auth, "dr.cohen").status_code == 200
    return mon_id(client, auth)


# ---------- Fabrication d'un e-mail et de sa notification ----------

def un_mime(sujet="Rendez-vous", texte="Bonjour docteur, puis-je avancer mon rendez-vous ?", html=None,
            de="Dana Cohen <dana.cohen@example.com>", pieces=(), **en_tetes) -> bytes:
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = de, f"dr.cohen@{DOMAINE}", sujet
    for nom, valeur in en_tetes.items():
        m[nom.replace("_", "-")] = valeur
    if texte is not None:
        m.set_content(texte)
        if html:
            m.add_alternative(html, subtype="html")
    elif html:
        m.set_content(html, subtype="html")
    for nom, contenu, type_mime in pieces:
        principal, _, secondaire = type_mime.partition("/")
        m.add_attachment(contenu, maintype=principal, subtype=secondaire, filename=nom)
    return m.as_bytes()


def notification(cle_s3="abc123", destinataires=None, seau=SEAU, rubrique=RUBRIQUE, source="dana.cohen@example.com",
                 message_id=None, **verdicts) -> dict:
    v = {"spf": "PASS", "dkim": "PASS", "dmarc": "PASS", "spam": "PASS", "virus": "PASS"} | verdicts
    politique = v.pop("politique", None)
    recu = {"timestamp": "2026-10-28T10:00:00.000Z", "recipients": destinataires or [f"dr.cohen@{DOMAINE}"],
            "spamVerdict": {"status": v["spam"]}, "virusVerdict": {"status": v["virus"]},
            "spfVerdict": {"status": v["spf"]}, "dkimVerdict": {"status": v["dkim"]},
            "dmarcVerdict": {"status": v["dmarc"]},
            "action": {"type": "S3", "topicArn": rubrique, "bucketName": seau, "objectKey": cle_s3}}
    if politique:
        recu["dmarcPolicy"] = politique
    return {"notificationType": "Received", "receipt": recu,
            "mail": {"timestamp": "2026-10-28T09:59:59.000Z", "source": source,
                     "messageId": message_id or uuid.uuid4().hex, "destination": recu["recipients"]}}


CHAMPS = {"Notification": ("Message", "MessageId", "Subject", "Timestamp", "TopicArn", "Type"),
          "SubscriptionConfirmation": ("Message", "MessageId", "SubscribeURL", "Timestamp", "Token", "TopicArn", "Type")}


def signer_sns(m: dict, cle=None, version="2") -> dict:
    cle = cle or cle_aws()
    a_signer = "".join(f"{c}\n{m[c]}\n" for c in CHAMPS[m["Type"]] if c in m)
    algo = hashes.SHA256() if version == "2" else hashes.SHA1()
    m["SignatureVersion"] = version
    m["Signature"] = base64.b64encode(cle.sign(a_signer.encode(), padding.PKCS1v15(), algo)).decode()
    return m


def message_sns(contenu: dict | str | None = None, type_="Notification", quand=None, rubrique=RUBRIQUE, url_cert=URL_CERT,
                cle=None, version="2", **en_plus) -> dict:
    quand = quand or datetime.now(UTC)
    m = {"Type": type_, "MessageId": str(uuid.uuid4()), "TopicArn": rubrique,
         "Message": contenu if isinstance(contenu, str) else json.dumps(contenu if contenu is not None else notification()),
         "Timestamp": quand.strftime("%Y-%m-%dT%H:%M:%S.000Z"), "SigningCertURL": url_cert} | en_plus
    return signer_sns(m, cle, version)


# ---------- Faux AWS ----------

class FauxAws:
    def __init__(self):
        self.objets: dict[str, bytes] = {}
        self.requetes: list[httpx.Request] = []
        self.panne_s3 = False
        self.panne_effacement = False
        self.efface: list[str] = []
        self.cert = certificat_pem(cle_aws())
        self.taille_annoncee: int | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requetes.append(request)
        hote, chemin = request.url.host, request.url.path
        if hote == f"sns.{REGION}.amazonaws.com":
            return httpx.Response(200, content=self.cert if chemin.endswith(".pem") else b"<ok/>")
        if hote == f"{SEAU}.s3.{REGION}.amazonaws.com":
            cle = chemin.lstrip("/")
            if request.method == "DELETE":
                if self.panne_effacement:
                    return httpx.Response(500)
                self.objets.pop(cle, None)
                self.efface.append(cle)
                return httpx.Response(204)
            if self.panne_s3:
                return httpx.Response(500)
            if cle not in self.objets:
                return httpx.Response(404, content=b"<Error><Code>NoSuchKey</Code></Error>")
            entetes = {"content-length": str(self.taille_annoncee)} if self.taille_annoncee else {}
            return httpx.Response(200, content=self.objets[cle], headers=entetes)
        return httpx.Response(500)

    def appels(self, methode: str, hote_contient: str) -> list[httpx.Request]:
        return [r for r in self.requetes if r.method == methode and hote_contient in r.url.host]


@pytest.fixture
def reglages(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "courriel_backend", "ses")
    monkeypatch.setattr(s, "ses_region", REGION)
    monkeypatch.setattr(s, "ses_access_key_id", "AKIDEXEMPLE")
    monkeypatch.setattr(s, "ses_secret_access_key", "secret-exemple")
    monkeypatch.setattr(s, "ses_sns_rubrique", RUBRIQUE)
    monkeypatch.setattr(s, "ses_seau", SEAU)
    monkeypatch.setattr(s, "ses_prefixe", "")


@pytest.fixture
def aws(reglages, monkeypatch):
    faux = FauxAws()
    monkeypatch.setattr(ses_reception, "_client", lambda: httpx.Client(transport=httpx.MockTransport(faux), timeout=10))
    ses_reception._certificats.clear()
    return faux


def poster(client, m: dict | None = None, corps: bytes | None = None):
    corps = corps if corps is not None else json.dumps(m).encode()
    return client.post(URL, content=corps, headers={"content-type": "text/plain; charset=UTF-8",
                                                    "x-amz-sns-message-type": (m or {}).get("Type", "Notification")})


def livrer(client, aws, raw=None, cle_s3="abc123", **options):
    """Dépose l'e-mail dans le faux seau puis envoie la notification signée ; renvoie la réponse."""
    aws.objets[cle_s3] = raw if raw is not None else un_mime()
    return poster(client, message_sns(notification(cle_s3, **options)))


# ---------- Mode et réglages ----------

def test_entry_point_is_closed_in_simulation(client, auth, boite):
    assert poster(client, message_sns()).status_code == 404 and tous() == []


def test_ses_mode_needs_every_setting():
    base = {"secret_key": "x" * 48, "encryption_key": get_settings().encryption_key, "courriel_backend": "ses",
            "ses_access_key_id": "AKID", "ses_secret_access_key": "secret", "ses_sns_rubrique": RUBRIQUE,
            "ses_seau": SEAU}
    Settings(**base)
    for manquant, mot in (("ses_access_key_id", "SES_ACCESS_KEY_ID"), ("ses_secret_access_key", "SES_ACCESS_KEY_ID"),
                          ("ses_sns_rubrique", "SES_SNS_RUBRIQUE"), ("ses_seau", "SES_SEAU")):
        with pytest.raises(ValidationError, match=mot):
            Settings(**{**base, manquant: None})
    with pytest.raises(ValidationError, match="ses_seau"):
        Settings(**{**base, "ses_seau": "mon.seau.avec.des.points"})
    with pytest.raises(ValidationError, match="ses_sns_rubrique"):
        Settings(**{**base, "ses_sns_rubrique": "n'importe quoi"})


# ---------- Réception complète ----------

def test_valid_notification_delivers_the_email_then_erases_it_at_aws(client, auth, boite, aws):
    r = livrer(client, aws)
    assert r.status_code == 200 and r.json() == {"livres": 1, "doublons": 0, "refus": []}
    [c] = tous()
    assert c.sujet == "Rendez-vous" and "avancer mon rendez-vous" in c.texte
    assert aws.efface == ["abc123"] and "abc123" not in aws.objets


def test_the_email_is_read_from_our_bucket_with_a_signed_request(client, auth, boite, aws):
    livrer(client, aws)
    [lecture] = aws.appels("GET", "s3")
    assert lecture.url.host == f"{SEAU}.s3.{REGION}.amazonaws.com" and lecture.url.path == "/abc123"
    assert lecture.headers["authorization"].startswith("AWS4-HMAC-SHA256 Credential=AKIDEXEMPLE/")
    assert f"/{REGION}/s3/aws4_request" in lecture.headers["authorization"]
    assert lecture.headers["x-amz-content-sha256"] == hashlib.sha256(b"").hexdigest()
    assert "x-amz-content-sha256" in lecture.headers["authorization"]  # fait partie des en-têtes signés (exigé par S3)
    assert "secret-exemple" not in str(lecture.headers)


def test_the_bucket_prefix_is_used(client, auth, boite, aws, monkeypatch):
    monkeypatch.setattr(get_settings(), "ses_prefixe", "recus/")
    aws.objets["recus/abc123"] = un_mime()
    r = poster(client, message_sns(notification("recus/abc123")))
    assert r.status_code == 200 and r.json()["livres"] == 1 and aws.efface == ["recus/abc123"]


def test_a_key_outside_the_prefix_or_malformed_is_refused_without_any_fetch(client, auth, boite, aws, monkeypatch):
    monkeypatch.setattr(get_settings(), "ses_prefixe", "recus/")
    for cle in ("abc123", "recus/../autre", "recus/a b", "recus/" + "a" * 2000):
        assert poster(client, message_sns(notification(cle))).status_code == 400
    assert aws.appels("GET", "s3") == [] and tous() == []


def test_a_notification_naming_another_bucket_is_refused_without_any_fetch(client, auth, boite, aws):
    assert poster(client, message_sns(notification(seau="seau-de-quelquun-d-autre"))).status_code == 400
    assert aws.requetes and all("seau-de-quelquun" not in r.url.host for r in aws.requetes)
    assert tous() == []


def test_the_envelope_recipient_is_used_not_the_to_header(client, auth, boite, aws):
    r = livrer(client, aws, un_mime(), destinataires=[f"dr.cohen@{DOMAINE}"])
    assert r.json()["livres"] == 1
    r = livrer(client, aws, un_mime(), cle_s3="def456", destinataires=[f"quelquun@{DOMAINE}"])
    assert r.json() == {"livres": 0, "doublons": 0, "refus": ["adresse_inconnue"]}


def test_a_refused_email_still_answers_200_and_is_erased(client, auth, boite, aws):
    r = livrer(client, aws, virus="FAIL")
    assert r.status_code == 200 and r.json()["livres"] == 0 and r.json()["refus"] == ["virus"]
    assert aws.efface == ["abc123"] and tous() == []


def test_provider_verdicts_reach_the_checks(client, auth, boite, aws):
    livrer(client, aws, spam="FAIL")
    livrer(client, aws, cle_s3="k2", dmarc="FAIL", politique="quarantine")
    livrer(client, aws, cle_s3="k3", dmarc="PASS")
    spam, quarantaine, bon = tous()
    assert spam.indesirable and quarantaine.indesirable and not bon.indesirable


def test_an_unverified_sender_is_not_attached_to_the_patient(client, auth, boite, aws):
    creer_patient(client, auth)
    livrer(client, aws, dmarc="FAIL", dkim="FAIL", spf="FAIL", politique="none")
    assert tous()[0].patient_id is None
    livrer(client, aws, cle_s3="k2")
    assert tous()[1].patient_id is not None


def test_a_replayed_notification_does_nothing_once_the_object_is_gone(client, auth, boite, aws):
    m = message_sns(notification())
    aws.objets["abc123"] = un_mime()
    assert poster(client, m).json()["livres"] == 1
    r = poster(client, m)
    assert r.status_code == 200 and r.json()["livres"] == 0 and len(tous()) == 1


def test_a_failed_erase_is_retried_by_the_next_delivery_without_a_double(client, auth, boite, aws):
    mid = uuid.uuid4().hex
    aws.objets["abc123"] = un_mime()
    aws.panne_effacement = True
    assert poster(client, message_sns(notification(message_id=mid))).status_code == 200  # gardé, effacement raté
    assert "abc123" in aws.objets and len(tous()) == 1
    aws.panne_effacement = False
    r = poster(client, message_sns(notification(message_id=mid)))
    assert r.json() == {"livres": 0, "doublons": 1, "refus": []} and "abc123" not in aws.objets


def test_s3_down_answers_502_so_that_aws_retries_and_keeps_the_object(client, auth, boite, aws):
    aws.objets["abc123"] = un_mime()
    aws.panne_s3 = True
    assert poster(client, message_sns(notification())).status_code == 502
    assert tous() == [] and aws.efface == [] and "abc123" in aws.objets


def test_an_oversize_object_is_refused_and_erased(client, auth, boite, aws, monkeypatch):
    monkeypatch.setattr(get_settings(), "courriel_max_mb", 1)
    aws.taille_annoncee = 5_000_000
    r = livrer(client, aws, un_mime())
    assert r.status_code == 200 and r.json()["refus"] == ["trop_gros"] and tous() == [] and aws.efface == ["abc123"]


def test_an_oversize_object_without_announced_size_is_cut_while_reading(client, auth, boite, aws, monkeypatch):
    monkeypatch.setattr(get_settings(), "courriel_max_mb", 1)
    r = livrer(client, aws, b"x" * 2_000_000)
    assert r.json()["refus"] == ["trop_gros"] and tous() == []


def test_an_email_without_any_sender_is_refused_as_unreadable_and_erased(client, auth, boite, aws):
    r = livrer(client, aws, b"Subject: sans expediteur\r\n\r\ncorps", source="")
    assert r.status_code == 200 and r.json()["refus"] == ["illisible"] and tous() == [] and aws.efface == ["abc123"]


def test_other_notification_kinds_are_ignored(client, auth, boite, aws):
    autre = {"notificationType": "AmazonSnsSubscriptionSucceeded", "message": "ok"}
    r = poster(client, message_sns(autre))
    assert r.status_code == 200 and tous() == [] and aws.appels("GET", "s3") == []
    r = poster(client, message_sns("ceci n'est pas du json"))
    assert r.status_code == 200 and tous() == []


# ---------- Signature SNS ----------

@pytest.mark.parametrize("version", ["1", "2"])
def test_both_signature_versions_are_accepted(client, auth, boite, aws, version):
    aws.objets["abc123"] = un_mime()
    r = poster(client, message_sns(notification(), version=version))
    assert r.status_code == 200 and r.json()["livres"] == 1


def test_subject_is_part_of_the_signed_text(client, auth, boite, aws):
    aws.objets["abc123"] = un_mime()
    assert poster(client, message_sns(notification(), Subject="Amazon SES Email Receipt Notification")).status_code == 200
    faux = message_sns(notification(), Subject="Amazon SES Email Receipt Notification")
    faux["Subject"] = "autre"
    assert poster(client, faux).status_code == 401


def forger(**changements):
    m = message_sns(notification())
    m.update(changements)
    return m


@pytest.mark.parametrize("cas", ["message_change", "signature_changee", "autre_cle", "autre_rubrique", "sans_signature",
                                 "version_inconnue", "type_inconnu", "ancienne", "signature_pas_base64"])
def test_forged_notifications_are_refused_and_nothing_is_fetched(client, auth, boite, aws, cas):
    aws.objets["abc123"] = un_mime()
    if cas == "message_change":
        m = forger(Message=json.dumps(notification("autre-objet")))
    elif cas == "signature_changee":
        m = forger(Signature=base64.b64encode(b"x" * 256).decode())
    elif cas == "autre_cle":
        m = message_sns(notification(), cle=cle_pirate())
    elif cas == "autre_rubrique":  # signée par AWS (valable !) mais pour la rubrique de quelqu'un d'autre
        m = message_sns(notification(), rubrique="arn:aws:sns:il-central-1:999999999999:pirate")
    elif cas == "sans_signature":
        m = forger()
        del m["Signature"]
    elif cas == "version_inconnue":
        m = forger(SignatureVersion="3")
    elif cas == "type_inconnu":
        m = forger(Type="Autre")
    elif cas == "ancienne":
        m = message_sns(notification(), quand=datetime.now(UTC) - timedelta(days=3))
    else:
        m = forger(Signature="%%%pas du base64%%%")
    assert poster(client, m).status_code == 401
    assert tous() == [] and aws.appels("GET", "s3") == [] and aws.efface == []


@pytest.mark.parametrize("url", [
    "http://sns.il-central-1.amazonaws.com/cert.pem",                    # pas https
    "https://evil.example.com/SimpleNotificationService-1.pem",           # autre site
    "https://sns.il-central-1.amazonaws.com.evil.com/cert.pem",           # sous-domaine piège
    "https://evil.com/sns.il-central-1.amazonaws.com/cert.pem",
    "https://sns.us-east-1.amazonaws.com/cert.pem",                       # autre région
    "https://sns.il-central-1.amazonaws.com@evil.com/cert.pem",           # identifiant avant l'@
    "https://sns.il-central-1.amazonaws.com:8443/cert.pem",               # autre port
    "https://sns.il-central-1.amazonaws.com/cert.txt",                    # pas un .pem
    "https://sns.il-central-1.amazonaws.com/../../etc/passwd.pem",
    "",
])
def test_the_certificate_is_only_fetched_from_the_aws_sns_host(client, auth, boite, aws, url):
    aws.objets["abc123"] = un_mime()
    assert poster(client, message_sns(notification(), url_cert=url)).status_code == 401
    assert aws.requetes == [] and tous() == []


def test_an_expired_certificate_is_refused(client, auth, boite, aws):
    aws.cert = certificat_pem(cle_aws(), valide_jusqu=datetime.now(UTC) - timedelta(days=1))
    aws.objets["abc123"] = un_mime()
    assert poster(client, message_sns(notification())).status_code == 401 and tous() == []


def test_an_unreachable_or_garbage_certificate_is_refused(client, auth, boite, aws):
    aws.cert = b"pas un certificat"
    assert poster(client, message_sns(notification())).status_code == 401
    ses_reception._certificats.clear()
    aws.cert = certificat_pem(cle_aws())
    assert poster(client, message_sns(notification())).status_code == 200


def test_the_certificate_is_fetched_once(client, auth, boite, aws):
    livrer(client, aws)
    livrer(client, aws, cle_s3="k2")
    assert len(aws.appels("GET", "sns")) == 1


def test_a_certificate_that_is_not_rsa_is_refused(client, auth, boite, aws):
    from cryptography.hazmat.primitives.asymmetric import ec
    ec_cle = ec.generate_private_key(ec.SECP256R1())
    nom = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "x")])
    maintenant = datetime.now(UTC)
    aws.cert = (x509.CertificateBuilder().subject_name(nom).issuer_name(nom).public_key(ec_cle.public_key())
                .serial_number(1).not_valid_before(maintenant - timedelta(days=1))
                .not_valid_after(maintenant + timedelta(days=1)).sign(ec_cle, hashes.SHA256())
                .public_bytes(serialization.Encoding.PEM))
    assert poster(client, message_sns(notification())).status_code == 401


def test_malformed_or_too_big_bodies_are_refused(client, auth, boite, aws):
    assert poster(client, corps=b"{pas du json").status_code == 400
    assert poster(client, corps=b"[1, 2]").status_code == 400
    assert poster(client, corps=json.dumps({"Type": "Notification"}).encode()).status_code == 401
    gros = json.dumps({"Message": "a" * 400_000}).encode()
    assert poster(client, corps=gros).status_code == 413 and aws.requetes == []


# ---------- Abonnement à la rubrique ----------

def test_the_subscription_is_confirmed_only_for_our_topic_at_the_aws_host(client, auth, boite, aws):
    confirmer = f"https://sns.{REGION}.amazonaws.com/?Action=ConfirmSubscription&TopicArn={RUBRIQUE}&Token=abc"
    m = message_sns("Vous avez choisi de vous abonner", type_="SubscriptionConfirmation", SubscribeURL=confirmer,
                    Token="abc")
    assert poster(client, m).status_code == 200
    [appel] = aws.appels("GET", "sns")[-1:]
    assert appel.url.params["Action"] == "ConfirmSubscription" and appel.url.params["Token"] == "abc"


def test_a_subscription_of_another_topic_or_to_another_host_is_not_confirmed(client, auth, boite, aws):
    for rubrique, adresse in ((RUBRIQUE, "https://evil.example.com/?Token=abc"),
                              ("arn:aws:sns:il-central-1:999999999999:pirate",
                               f"https://sns.{REGION}.amazonaws.com/?Token=abc")):
        m = message_sns("Abonnez-vous", type_="SubscriptionConfirmation", SubscribeURL=adresse, Token="abc",
                        rubrique=rubrique)
        assert poster(client, m).status_code == 401
    assert all(r.url.path.endswith(".pem") for r in aws.requetes)  # seul le certificat a été téléchargé


# ---------- De l'e-mail brut au format commun ----------

def lire(raw: bytes, **options):
    return ses_reception.courriel_depuis_mime(ses_reception.lire_notification(json.dumps(notification(**options))), raw)


def test_headers_text_and_html_are_read(reglages):
    brut = un_mime(sujet="Question sur mon ordonnance", texte="Bonjour", html="<p>Bonjour <b>docteur</b></p>",
                   de="Dana Cohen <Dana.Cohen@Example.com>", Reply_To="famille@example.com")
    e = lire(brut)
    assert e.sujet == "Question sur mon ordonnance" and e.texte.strip() == "Bonjour" and "<b>docteur</b>" in e.html
    assert e.expediteur == "Dana.Cohen@Example.com" and e.expediteur_nom == "Dana Cohen"
    assert e.repondre_a == "famille@example.com" and e.destinataires == [f"dr.cohen@{DOMAINE}"]
    assert e.recu_le == datetime(2026, 10, 28, 10, 0, tzinfo=UTC)


def test_html_only_email(reglages):
    e = lire(un_mime(texte=None, html="<p>Bonjour</p>"))
    assert not (e.texte or "").strip() and "<p>Bonjour</p>" in e.html


def test_hebrew_and_arabic_headers_and_bodies_are_decoded(reglages):
    e = lire(un_mime(sujet="שלום דוקטור — תור", texte="مرحبا يا دكتور، أريد موعدًا", de="דנה כהן <dana@example.com>"))
    assert e.sujet == "שלום דוקטור — תור" and "مرحبا" in e.texte and e.expediteur_nom == "דנה כהן"


def test_a_badly_declared_charset_does_not_break_the_reading(reglages):
    brut = (b"From: dana@example.com\r\nSubject: =?utf-8?q?caf=C3=A9?=\r\nContent-Type: text/plain; charset=inconnu-9\r\n"
            b"Content-Transfer-Encoding: 8bit\r\n\r\ncaf\xc3\xa9 au lait\r\n")
    e = lire(brut)
    assert e.sujet == "café" and "caf" in e.texte


def test_attachments_are_passed_with_their_names(reglages):
    pdf, image = un_pdf(), une_image()
    e = lire(un_mime(pieces=[("bilan.pdf", pdf, "application/pdf"), ("photo.png", image, "image/png")]))
    assert [(p.nom, base64.b64decode(p.contenu_base64)) for p in e.pieces_jointes] == [("bilan.pdf", pdf),
                                                                                       ("photo.png", image)]


def test_a_single_part_pdf_email_is_an_attachment(reglages):
    brut = b"From: lab@example.com\r\nSubject: resultat\r\nContent-Type: application/pdf\r\nContent-Transfer-Encoding: base64\r\n\r\n"
    pdf = un_pdf()
    e = lire(brut + base64.encodebytes(pdf))
    assert len(e.pieces_jointes) == 1 and base64.b64decode(e.pieces_jointes[0].contenu_base64) == pdf


def test_the_sender_falls_back_to_the_envelope_source_then_to_nothing(reglages):
    assert lire(b"Subject: x\r\n\r\ncorps", source="lab@example.com").expediteur == "lab@example.com"
    assert lire(b"Subject: x\r\n\r\ncorps", source="") is None


def test_unknown_verdict_values_become_gray(reglages):
    e = lire(un_mime(), spam="QUELQUE_CHOSE", virus="PROCESSING_FAILED")
    assert e.verdicts.spam == "GRAY" and e.verdicts.virus == "PROCESSING_FAILED"


def test_a_header_injection_attempt_stays_in_one_header(reglages):
    brut = b"From: dana@example.com\r\nSubject: Rendez-vous\r\nBcc: pirate@example.com\r\n\r\ncorps"
    e = lire(brut)
    assert e.sujet == "Rendez-vous"  # « Bcc » est un en-tête de l'expéditeur, jamais une adresse que nous utilisons


def test_hundreds_of_parts_do_not_blow_up_the_format(reglages):
    pieces = [(f"p{i}.pdf", un_pdf(), "application/pdf") for i in range(30)]
    e = lire(un_mime(pieces=pieces))
    assert len(e.pieces_jointes) == 30  # trié ensuite par courriels._pieces (10 au plus + alerte)


def test_s3_signature_matches_the_official_aws_example():
    """Exemple « GET Object » de la documentation de signature v4 de S3 (clés d'exemple publiques d'AWS)."""
    entetes = ses.signer("GET", "https://examplebucket.s3.amazonaws.com/test.txt",
                         {"range": "bytes=0-9", "x-amz-content-sha256": ses.VIDE}, b"", "AKIAIOSFODNN7EXAMPLE",
                         "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY", "us-east-1", "s3",
                         datetime(2013, 5, 24, tzinfo=UTC))
    assert entetes["authorization"] == (
        "AWS4-HMAC-SHA256 Credential=AKIAIOSFODNN7EXAMPLE/20130524/us-east-1/s3/aws4_request, "
        "SignedHeaders=host;range;x-amz-content-sha256;x-amz-date, "
        "Signature=f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41")
