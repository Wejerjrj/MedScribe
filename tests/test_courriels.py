"""Étape 16.5c : recevoir un e-mail dans la boîte MedScribe du médecin (docs/etude_messagerie.md).

Adresse du médecin (`alias@MESSAGERIE_DOMAINE`, une adresse quittée n'est jamais redonnée à un autre) ; un seul point de
réception (`courriels.recevoir`) qui fait tous les contrôles : faux expéditeur (SPF / DKIM / DMARC du fournisseur),
virus, pourriel, HTML jamais gardé, pièces jointes PDF / JPEG / PNG seulement, limites, doublons ; rattachement au
patient par l'empreinte de son adresse ; tout chiffré, journal sans contenu. Point d'entrée HTTP signé (HMAC +
horodatage), fermé en simulation. Purge des e-mails non rattachés."""

import base64
import hashlib
import hmac
import io
import json
import time
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from PIL import Image
from sqlalchemy import select, text

from app import courriels
from app.config import get_settings
from app.database import SessionLocal, engine
from app.models import AuditLog, Courriel, PieceJointeCourriel
from tests.conftest import make_doctor
from tests.interface import source_js
from tests.test_fichiers import un_pdf

DOMAINE = "messagerie.medscribe.local"
SECRET = "s" * 40
URL = "/api/courriels/entrant"


def mon_id(client, auth) -> int:
    return client.get("/api/auth/me", headers=auth).json()["id"]


def choisir(client, auth, alias: str):
    return client.put("/api/messagerie/adresse", json={"alias": alias}, headers=auth)


def creer_patient(client, auth, email="dana.cohen@example.com", **champs) -> dict:
    r = client.post("/api/patients", json={"nom": "Cohen", "prenom": "Dana", "email": email, **champs}, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


def verdicts(**kw) -> dict:
    return {"spf": "PASS", "dkim": "PASS", "dmarc": "PASS", "spam": "PASS", "virus": "PASS", **kw}


def entrant(a="dr.cohen", expediteur="Dana.Cohen@example.com", **kw) -> dict:
    # uuid, pas time.time_ns() : sous Windows l'horloge n'avance que toutes les ~15 ms, deux e-mails reçus coup sur coup
    # avaient le même identifiant et le second était écarté comme doublon (tests instables, vu le 26/10).
    d = {"message_id": f"<{uuid.uuid4()}@example.com>", "destinataires": [f"{a}@{DOMAINE}"],
         "expediteur": expediteur, "expediteur_nom": "Dana Cohen", "sujet": "Rendez-vous",
         "texte": "Bonjour docteur, puis-je avancer mon rendez-vous ?", "verdicts": verdicts(), "pieces_jointes": []}
    d.update(kw)
    return d


def recevoir(d: dict) -> courriels.Resultat:
    with SessionLocal() as db:
        r = courriels.recevoir(db, courriels.CourrielEntrant.model_validate(d))
        db.commit()
        return r


def tous() -> list[Courriel]:
    with SessionLocal() as db:
        return list(db.scalars(select(Courriel).order_by(Courriel.id)))


def piece(nom: str, contenu: bytes, type_mime="application/octet-stream") -> dict:
    return {"nom": nom, "type_mime": type_mime, "contenu_base64": base64.b64encode(contenu).decode()}


def une_image(fmt="PNG") -> bytes:
    tampon = io.BytesIO()
    Image.new("RGB", (20, 20), (200, 30, 30)).save(tampon, fmt)
    return tampon.getvalue()


@pytest.fixture
def boite(client, auth):
    """Le médecin a choisi son adresse « dr.cohen » ; renvoie son id."""
    assert choisir(client, auth, "dr.cohen").status_code == 200
    return mon_id(client, auth)


# ---------- Adresse du médecin ----------

def test_no_address_until_the_doctor_chooses_one(client, auth):
    r = client.get("/api/messagerie/adresse", headers=auth).json()
    assert r["alias"] is None and r["adresse"] is None and r["domaine"] == DOMAINE and r["simulation"] is True


def test_address_is_chosen_cleaned_and_shown(client, auth):
    r = choisir(client, auth, "  Dr.Cohen ")
    assert r.status_code == 200 and r.json()["adresse"] == f"dr.cohen@{DOMAINE}"
    assert client.get("/api/messagerie/adresse", headers=auth).json()["alias"] == "dr.cohen"


@pytest.mark.parametrize("alias", ["ab", "a" * 41, "dr cohen", "dr..cohen", ".cohen", "cohen.", "dr+cohen",
                                   "dr@cohen", "כהן", "admin", "postmaster", "no-reply", "Support"])
def test_invalid_or_reserved_address_is_refused(client, auth, alias):
    assert choisir(client, auth, alias).status_code == 422


def test_an_address_is_never_given_to_another_doctor_even_after_being_left(client, auth, boite):
    autre = make_doctor(client, "autre@example.com")
    assert choisir(client, autre, "dr.cohen").status_code == 409
    assert choisir(client, auth, "cabinet.cohen").status_code == 200  # le 1er médecin change d'adresse
    assert choisir(client, autre, "dr.cohen").status_code == 409  # l'ancienne reste à lui pour toujours
    assert choisir(client, auth, "dr.cohen").status_code == 200  # il peut la reprendre


def test_the_old_address_no_longer_receives(client, auth, boite):
    choisir(client, auth, "cabinet.cohen")
    assert recevoir(entrant("dr.cohen")).livres == 0
    assert recevoir(entrant("cabinet.cohen")).livres == 1


# ---------- Réception ----------

def test_received_email_is_stored_encrypted_and_attached_to_the_patient(client, auth, boite):
    p = creer_patient(client, auth)
    r = recevoir(entrant(texte="Bonjour, j'ai de la fièvre depuis hier."))
    assert r.livres == 1 and r.refus == []
    (c,) = tous()
    assert c.doctor_id == boite and c.patient_id == p["id"] and c.expediteur_verifie and not c.indesirable
    assert c.expediteur == "dana.cohen@example.com" and c.texte.startswith("Bonjour, j'ai de la fièvre")
    with engine.connect() as conn:
        brut = conn.execute(text("SELECT expediteur, sujet, texte, expediteur_nom FROM courriels")).one()
    assert all(v and "fièvre" not in v and "dana" not in v.lower() and "Rendez" not in v for v in brut)
    with SessionLocal() as db:
        actions = [a.action for a in db.scalars(select(AuditLog).where(AuditLog.entity == "courriel"))]
    assert actions == ["courriel_recu"]


def test_address_with_a_tag_and_capitals_reaches_the_doctor(client, auth, boite):
    assert recevoir(entrant(destinataires=[f"DR.Cohen+rdv@{DOMAINE.upper()}"])).livres == 1


def test_unknown_address_or_other_domain_is_refused(client, auth, boite):
    r = recevoir(entrant(destinataires=[f"inconnu@{DOMAINE}", "dr.cohen@autre-domaine.com"]))
    assert r.livres == 0 and r.refus == ["adresse_inconnue", "adresse_inconnue"] and tous() == []


def test_one_email_to_two_doctors_gives_each_his_own_copy(client, auth, boite):
    autre = make_doctor(client, "autre@example.com")
    choisir(client, autre, "dr.levi")
    r = recevoir(entrant(destinataires=[f"dr.cohen@{DOMAINE}", f"dr.levi@{DOMAINE}"]))
    assert r.livres == 2 and {c.doctor_id for c in tous()} == {boite, mon_id(client, autre)}


def test_sender_of_another_doctors_patient_is_unknown_here(client, auth, boite):
    autre = make_doctor(client, "autre@example.com")
    creer_patient(client, autre)  # la patiente est chez l'autre médecin seulement
    recevoir(entrant())
    assert tous()[0].patient_id is None


def test_family_address_is_not_attached_to_one_of_them(client, auth, boite):
    creer_patient(client, auth, email="famille@example.com")
    creer_patient(client, auth, prenom="Noa", email="famille@example.com")
    recevoir(entrant(expediteur="famille@example.com"))
    assert tous()[0].patient_id is None  # le médecin choisira (16.5d)


def test_same_message_twice_is_stored_once(client, auth, boite):
    d = entrant()
    assert recevoir(d).livres == 1
    r = recevoir(d)  # le fournisseur renvoie la même notification
    assert r.livres == 0 and r.doublons == 1 and len(tous()) == 1


# ---------- Faux expéditeur, virus, pourriel ----------

@pytest.mark.parametrize("v", [verdicts(dmarc="FAIL", spf="FAIL", dkim="FAIL"),
                               verdicts(dmarc="GRAY", dkim="GRAY", spf="PASS"),  # SPF seul : enveloppe ≠ « De : »
                               verdicts(dmarc="PROCESSING_FAILED")])
def test_unverified_sender_is_flagged_and_never_attached(client, auth, boite, v):
    creer_patient(client, auth)
    recevoir(entrant(verdicts=v))
    (c,) = tous()
    assert not c.expediteur_verifie and c.patient_id is None
    assert {"code": "expediteur_non_verifie"} in c.alertes


def test_dkim_without_dmarc_policy_counts_as_verified(client, auth, boite):
    creer_patient(client, auth)
    recevoir(entrant(verdicts=verdicts(dmarc="GRAY", dkim="PASS", spf="GRAY")))
    assert tous()[0].expediteur_verifie and tous()[0].patient_id is not None


def test_dmarc_reject_and_virus_are_refused(client, auth, boite):
    r1 = recevoir(entrant(verdicts=verdicts(dmarc="FAIL"), dmarc_politique="reject"))
    r2 = recevoir(entrant(verdicts=verdicts(virus="FAIL")))
    assert r1.refus == ["dmarc"] and r2.refus == ["virus"] and tous() == []
    with SessionLocal() as db:
        refus = [a.action for a in db.scalars(select(AuditLog).where(AuditLog.action == "courriel_refuse"))]
    assert len(refus) == 2


def test_spam_and_dmarc_quarantine_go_to_junk_never_to_a_patient(client, auth, boite):
    creer_patient(client, auth)
    recevoir(entrant(verdicts=verdicts(spam="FAIL")))
    recevoir(entrant(verdicts=verdicts(dmarc="FAIL"), dmarc_politique="quarantine"))
    assert [(c.indesirable, c.patient_id) for c in tous()] == [(True, None), (True, None)]


def test_missing_verdicts_mean_not_verified(client, auth, boite):
    d = entrant()
    del d["verdicts"]
    recevoir(d)
    assert not tous()[0].expediteur_verifie


# ---------- Contenu : HTML, longueur, pièces jointes ----------

def test_html_is_never_kept_only_its_text_with_visible_links(client, auth, boite):
    html = ("<html><head><style>p{color:red}</style><script>alert(1)</script></head><body>"
            "<p>Bonjour&nbsp;docteur</p><p>Voir <a href='https://exemple.com/resultats'>mes résultats</a></p>"
            "<img src='https://espion.example/pixel.gif'><ul><li>un</li><li>deux</li></ul></body></html>")
    recevoir(entrant(texte=None, html=html))
    t = tous()[0].texte
    assert "Bonjour docteur" in t and "mes résultats (https://exemple.com/resultats)" in t
    assert "<" not in t and "alert" not in t and "color" not in t and "espion" not in t
    assert t.splitlines()[-2:] == ["un", "deux"]


def test_dangerous_links_are_not_shown_as_links(client, auth, boite):
    recevoir(entrant(texte=None, html="<a href='javascript:alert(1)'>cliquez</a>"))
    assert tous()[0].texte == "cliquez"


def test_very_long_text_is_cut_and_flagged(client, auth, boite):
    recevoir(entrant(texte="a" * (courriels.TEXTE_MAX + 10)))
    c = tous()[0]
    assert len(c.texte) == courriels.TEXTE_MAX and {"code": "texte_coupe"} in c.alertes


def test_control_characters_are_removed_from_subject_and_name(client, auth, boite):
    recevoir(entrant(sujet="Rendez\r\nBcc: x@y.com\x00", expediteur_nom="Dana\u202eCohen"))
    c = tous()[0]
    assert c.sujet == "Rendez Bcc: x@y.com" and c.expediteur_nom == "DanaCohen"


def test_pdf_and_images_are_kept_images_without_metadata(client, auth, boite):
    jpeg = une_image("JPEG")
    recevoir(entrant(pieces_jointes=[piece("bilan.pdf", un_pdf()), piece("photo.jpg", jpeg, "image/jpeg"),
                                     piece("radio.png", une_image("PNG"))]))
    with SessionLocal() as db:
        pieces = list(db.scalars(select(PieceJointeCourriel).order_by(PieceJointeCourriel.id)))
        assert [(p.nom, p.type_mime) for p in pieces] == [("bilan.pdf", "application/pdf"),
                                                          ("photo.jpg", "image/jpeg"), ("radio.png", "image/png")]
        assert pieces[0].contenu.startswith(b"%PDF-") and Image.open(io.BytesIO(pieces[1].contenu)).format == "JPEG"
        assert all(p.taille == len(p.contenu) for p in pieces)
    with engine.connect() as conn:
        assert b"%PDF" not in bytes(conn.execute(text("SELECT contenu FROM pieces_jointes_courriel")).first()[0])


@pytest.mark.parametrize("nom,contenu", [("virus.exe", b"MZ\x90\x00" + b"x" * 100), ("faux.pdf", b"<html>pas un pdf"),
                                         ("page.html", b"<script>alert(1)</script>"), ("vide.pdf", b""),
                                         ("image.gif", b"GIF89a" + b"x" * 50)])
def test_other_attachments_are_refused_and_named_to_the_doctor(client, auth, boite, nom, contenu):
    recevoir(entrant(pieces_jointes=[piece(nom, contenu), piece("bilan.pdf", un_pdf())]))
    c = tous()[0]
    assert {"code": "piece_refusee", "nom": nom} in c.alertes
    with SessionLocal() as db:
        assert [p.nom for p in db.scalars(select(PieceJointeCourriel))] == ["bilan.pdf"]


def test_attachments_not_scanned_for_viruses_are_not_kept(client, auth, boite):
    recevoir(entrant(verdicts=verdicts(virus="PROCESSING_FAILED"), pieces_jointes=[piece("bilan.pdf", un_pdf())]))
    c = tous()[0]
    assert {"code": "pieces_non_analysees"} in c.alertes and c.texte
    with SessionLocal() as db:
        assert db.scalars(select(PieceJointeCourriel)).first() is None


def test_too_many_attachments_keeps_only_the_first_ones(client, auth, boite):
    recevoir(entrant(pieces_jointes=[piece(f"b{i}.pdf", un_pdf()) for i in range(courriels.PIECES_MAX + 2)]))
    assert {"code": "trop_de_pieces"} in tous()[0].alertes
    with SessionLocal() as db:
        assert len(list(db.scalars(select(PieceJointeCourriel)))) == courriels.PIECES_MAX


# ---------- Limites ----------

def test_one_sender_cannot_flood_the_mailbox(client, auth, boite, monkeypatch):
    monkeypatch.setattr(get_settings(), "courriels_par_expediteur_heure", 3)
    resultats = [recevoir(entrant()) for _ in range(4)]
    assert [r.livres for r in resultats] == [1, 1, 1, 0] and resultats[-1].refus == ["trop_de_courriels"]
    assert recevoir(entrant(expediteur="autre@example.com")).livres == 1


def test_a_full_mailbox_refuses_new_emails_for_the_day(client, auth, boite, monkeypatch):
    monkeypatch.setattr(get_settings(), "courriels_par_jour", 2)
    resultats = [recevoir(entrant(expediteur=f"p{i}@example.com")) for i in range(3)]
    assert [r.livres for r in resultats] == [1, 1, 0] and resultats[-1].refus == ["boite_pleine"]


# ---------- Point d'entrée HTTP du fournisseur ----------

@pytest.fixture
def webhook(monkeypatch):
    monkeypatch.setattr(get_settings(), "courriel_backend", "webhook")
    monkeypatch.setattr(get_settings(), "courriel_secret", SECRET)


def signer(corps: bytes, secret=SECRET, quand: int | None = None) -> str:
    quand = int(time.time()) if quand is None else quand
    sig = hmac.new(secret.encode(), f"{quand}.".encode() + corps, hashlib.sha256).hexdigest()
    return f"t={quand},v1={sig}"


def poster(client, d, signature=None, corps=None):
    corps = corps if corps is not None else json.dumps(d).encode()
    entetes = {"content-type": "application/json"}
    if signature is not False:
        entetes["x-medscribe-signature"] = signature or signer(corps)
    return client.post(URL, content=corps, headers=entetes)


def test_entry_point_is_closed_in_simulation(client, auth, boite):
    assert poster(client, entrant()).status_code == 404 and tous() == []


def test_signed_notification_is_received(client, auth, boite, webhook):
    r = poster(client, entrant())
    assert r.status_code == 200 and r.json() == {"livres": 1, "doublons": 0, "refus": []}


@pytest.mark.parametrize("signature", [False, "t=1,v1=abc", "n'importe quoi", "v1=" + "0" * 64])
def test_unsigned_or_badly_signed_notification_is_refused(client, auth, boite, webhook, signature):
    assert poster(client, entrant(), signature=signature).status_code == 401 and tous() == []


def test_signature_with_another_secret_or_too_old_is_refused(client, auth, boite, webhook):
    corps = json.dumps(entrant()).encode()
    assert poster(client, None, signer(corps, secret="x" * 40), corps).status_code == 401
    assert poster(client, None, signer(corps, quand=int(time.time()) - 600), corps).status_code == 401
    assert tous() == []


def test_body_changed_after_signing_is_refused(client, auth, boite, webhook):
    corps = json.dumps(entrant()).encode()
    falsifie = corps.replace(b"Rendez-vous", b"Urgent!!!!!")
    assert poster(client, None, signer(corps), falsifie).status_code == 401


def test_malformed_or_too_big_notification_is_refused(client, auth, boite, webhook, monkeypatch):
    assert poster(client, None, corps=b"{pas du json").status_code == 400
    assert poster(client, {"message_id": "x"}).status_code == 400
    monkeypatch.setattr(get_settings(), "courriel_max_mb", 1)
    gros = entrant(pieces_jointes=[piece("gros.pdf", b"%PDF-" + b"0" * 2_000_000)])
    assert poster(client, gros).status_code == 413 and tous() == []


def test_webhook_mode_needs_a_long_secret():
    from pydantic import ValidationError

    from app.config import Settings
    with pytest.raises(ValidationError, match="COURRIEL_SECRET"):
        Settings(secret_key="x" * 48, encryption_key=get_settings().encryption_key, courriel_backend="webhook",
                 courriel_secret="court")


# ---------- Effacement ----------

def test_patient_erasure_erases_his_emails(client, auth, boite):
    p = creer_patient(client, auth)
    recevoir(entrant(pieces_jointes=[piece("bilan.pdf", un_pdf())]))
    assert client.delete(f"/api/patients/{p['id']}", headers=auth).status_code == 200
    with SessionLocal() as db:
        assert db.scalars(select(Courriel)).first() is None and db.scalars(select(PieceJointeCourriel)).first() is None


def test_unattached_and_junk_emails_are_purged_after_their_delay(client, auth, boite):
    creer_patient(client, auth)
    recevoir(entrant())  # rattaché : gardé avec le dossier
    recevoir(entrant(expediteur="inconnu@example.com"))
    recevoir(entrant(expediteur="pub@example.com", verdicts=verdicts(spam="FAIL")))
    s = get_settings()
    with SessionLocal() as db:
        maintenant = datetime.now(UTC)
        assert courriels.purger(db, maintenant + timedelta(days=s.courriels_indesirables_jours + 1)) == 1
        assert courriels.purger(db, maintenant + timedelta(days=s.courriels_inconnus_jours + 1)) == 1
        db.commit()
    assert [c.patient_id is not None for c in tous()] == [True]


def test_purge_runs_every_night():
    from app.worker import celery_app
    assert any(t["task"] == "purger_courriels" for t in celery_app.conf.beat_schedule.values())


# ---------- Rotation de la clé ----------

def test_sender_fingerprint_follows_a_key_rotation(client, auth, boite, monkeypatch):
    from cryptography.fernet import Fernet

    from app import rotation_cles
    recevoir(entrant())
    reglages = get_settings()
    monkeypatch.setattr(reglages, "encryption_old_keys", reglages.encryption_key)
    monkeypatch.setattr(reglages, "encryption_key", Fernet.generate_key().decode())
    assert rotation_cles.rechiffrer().ok and rotation_cles.rechiffrer(verifier=True).ok
    monkeypatch.setattr(get_settings(), "courriels_par_expediteur_heure", 1)
    assert recevoir(entrant()).refus == ["trop_de_courriels"]  # l'expéditeur est toujours reconnu


# ---------- Écran (Réglages) ----------

def test_settings_let_the_doctor_choose_his_address():
    from pathlib import Path
    racine = Path(__file__).parent.parent / "app" / "static"
    source = source_js()
    assert '"/messagerie/adresse"' in source and 'id: "alias-messagerie"' in source and "panneauMessagerie()" in source
    for fichier in (racine / "langues").glob("*.json"):
        textes = json.loads(fichier.read_text(encoding="utf-8"))
        for cle in ("messagerie.titre", "messagerie.alias", "messagerie.enregistrer",  # 20.1 : sans phrase d'aide
                    "messagerie.enregistree", "serveur.alias_invalide", "serveur.alias_pris"):
            assert textes.get(cle), f"{cle} manque dans {fichier.name}"


def test_a_received_email_notifies_the_doctor_devices_but_never_junk(client, auth, boite):
    """18.7g : « Nouveau message » sur ses appareils pour un e-mail rangé dans sa boîte ; rien pour un indésirable."""
    r = recevoir(entrant())
    assert r.a_prevenir == [mon_id(client, auth)]
    assert recevoir(entrant(verdicts=verdicts(spam="FAIL"))).a_prevenir == []
