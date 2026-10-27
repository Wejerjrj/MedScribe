"""Étape 16.7c : un patient réserve lui-même un créneau sur la page publique du médecin.

1. Il choisit un créneau libre et donne prénom, nom, portable israélien, e-mail facultatif (aucun motif : pas de donnée
   médicale sur une page publique) ; un champ caché piège les robots.
2. Un code à 6 chiffres part par SMS ou par e-mail (depuis la boîte MedScribe du médecin) ; le créneau est TENU 10 min
   (personne d'autre ne peut le prendre) ; 5 essais.
3. Le bon code crée le rendez-vous « pris en ligne » (nom libre, jamais rattaché seul à un dossier) et envoie une
   confirmation avec un lien d'annulation (jamais d'information médicale).
Limites : par adresse IP, par téléphone (3 demandes par 24 h, 2 rendez-vous à venir), par médecin et par jour. Les
jetons (demande, annulation) ne sont gardés que hachés et n'entrent dans aucun journal."""

import logging
import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text

from app import courriels, sms
from app.config import get_settings
from app.database import SessionLocal, engine
from app.models import AuditLog, Courriel, DemandeRendezVous, RendezVous, Tache
from tests.test_courriels import choisir

MAINTENANT = datetime(2026, 10, 15, 8, 0, tzinfo=UTC)  # jeudi 15 octobre 2026, 11 h en Israël
CRENEAU = "2026-10-22T08:00:00+03:00"
SMS_ENVOYES: list[tuple[str, str]] = []
COURRIELS_PARTIS: list[str] = []


@pytest.fixture(autouse=True)
def horloge_et_facteurs(monkeypatch):
    from app.routers import agenda

    etat = {"maintenant": MAINTENANT}
    monkeypatch.setattr(agenda, "maintenant", lambda fuseau: etat["maintenant"].astimezone(fuseau))
    SMS_ENVOYES.clear()
    COURRIELS_PARTIS.clear()
    monkeypatch.setattr(sms, "_transmettre", lambda numero, texte: SMS_ENVOYES.append((numero, texte)) or ("simule", None))
    original = courriels._transmettre

    def transmettre(msg, expediteur, destinataire):
        COURRIELS_PARTIS.append(msg.get_content())
        return original(msg, expediteur, destinataire)

    monkeypatch.setattr(courriels, "_transmettre", transmettre)
    return etat


@pytest.fixture
def lien(client, auth) -> str:
    corps = {"active": True, "duree_minutes": 30, "horizon_jours": 14, "delai_heures": 2, "message": "",
             "horaires": {"jeudi": [["08:00", "10:00"]]}}
    r = client.put("/api/prise-rdv", json=corps, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()["lien"]


def demander(client, lien, **kw):
    corps = {"debut": CRENEAU, "prenom": "Dana", "nom": "Cohen", "telephone": "054-412-3456", "email": "",
             "canal": "sms", "site_web": "", "langue": "fr", **kw}
    return client.post(f"/api/public/rdv/{lien}/demandes", json=corps)


def code_envoye() -> str:
    dernier = SMS_ENVOYES[-1][1] if SMS_ENVOYES else COURRIELS_PARTIS[-1]
    return re.search(r"\b(\d{6})\b", dernier).group(1)


def confirmer(client, lien, jeton, code):
    return client.post(f"/api/public/rdv/{lien}/demandes/{jeton}/confirmer", json={"code": code})


def heures_libres(client, lien) -> list[str]:
    return [c["debut"] for j in client.get(f"/api/public/rdv/{lien}").json()["jours"] for c in j["creneaux"]]


def rdvs() -> list[RendezVous]:
    with SessionLocal() as db:
        return list(db.scalars(select(RendezVous)))


def reserver(client, lien, **kw) -> dict:
    r = demander(client, lien, **kw)
    assert r.status_code == 201, r.text
    r = confirmer(client, lien, r.json()["jeton"], code_envoye())
    assert r.status_code == 201, r.text
    return r.json()


# ---------- Le parcours ----------

def test_booking_by_sms_code_creates_an_online_appointment(client, auth, lien):
    r = demander(client, lien)
    assert r.status_code == 201, r.text
    demande = r.json()
    assert demande["canal"] == "sms" and "code_demo" not in demande
    ((numero, texte_sms),) = SMS_ENVOYES
    assert numero == "+972544123456" and re.search(r"\b\d{6}\b", texte_sms) and "Dr Test Docteur" in texte_sms
    assert CRENEAU not in heures_libres(client, lien)  # tenu pendant la vérification
    r = confirmer(client, lien, demande["jeton"], code_envoye())
    assert r.status_code == 201, r.text
    assert r.json()["debut"] == CRENEAU
    (rdv,) = rdvs()
    assert rdv.source == "en_ligne" and rdv.patient_id is None and rdv.motif is None
    assert rdv.nom_libre == "Dana Cohen" and rdv.contact_telephone == "+972544123456" and rdv.duree_minutes == 30
    assert "/rdv/annuler/" in SMS_ENVOYES[-1][1]  # confirmation avec le lien d'annulation
    assert CRENEAU not in heures_libres(client, lien)
    with SessionLocal() as db:
        assert db.scalars(select(AuditLog).where(AuditLog.action == "rdv_en_ligne")).first() is not None


def test_the_appointment_appears_in_the_doctor_calendar_marked_online(client, auth, lien):
    reserver(client, lien)
    (r,) = client.get("/api/rdv", params={"debut": "2026-10-22", "fin": "2026-10-23"}, headers=auth).json()
    assert r["patient"] == "Dana Cohen" and r["en_ligne"] is True and r["contact_telephone"] == "+972 54-412-3456"
    assert r["contact_telephone_e164"] == "+972544123456" and r["contact_telephone_infos"]["pays"] == "IL"
    assert r["motif"] is None  # rien de médical n'a été demandé


def test_booking_by_email_comes_from_the_doctor_box_and_never_keeps_the_code(client, auth, lien):
    choisir(client, auth, "dr.cohen")
    r = demander(client, lien, canal="email", email="dana.cohen@example.com")
    assert r.status_code == 201, r.text
    assert SMS_ENVOYES == [] and re.search(r"\b\d{6}\b", COURRIELS_PARTIS[-1])
    reserver_jeton = r.json()["jeton"]
    assert confirmer(client, lien, reserver_jeton, code_envoye()).status_code == 201
    assert "/rdv/annuler/" in COURRIELS_PARTIS[-1]
    with SessionLocal() as db:
        gardes = [c.texte for c in db.scalars(select(Courriel).where(Courriel.sens == "envoye"))]
    assert len(gardes) == 2 and not any(re.search(r"\b\d{6}\b", g) or ("/rdv/annuler/" in g and "•••" not in g)
                                        for g in gardes)


def test_email_channel_needs_an_address_and_the_doctor_box(client, auth, lien):
    assert demander(client, lien, canal="email", email="").status_code == 422
    r = demander(client, lien, canal="email", email="dana.cohen@example.com")
    assert r.status_code == 409 and r.json()["code"] == "serveur.prise_rdv_canal_indisponible"
    assert client.get(f"/api/public/rdv/{lien}").json()["canaux"] == ["sms"]
    choisir(client, auth, "dr.cohen")
    assert client.get(f"/api/public/rdv/{lien}").json()["canaux"] == ["sms", "email"]


def test_demo_shows_the_code_on_screen(client, auth, lien, monkeypatch):
    monkeypatch.setattr(get_settings(), "demo_mode", True)
    r = demander(client, lien)
    assert r.json()["code_demo"] == code_envoye()


# ---------- Ce qui est refusé ----------

@pytest.mark.parametrize("debut", ["2026-10-22T08:10:00+03:00",  # pas un début de créneau
                                   "2026-10-22T11:00:00+03:00",  # fermé
                                   "2026-10-15T09:00:00+03:00",  # passé
                                   "2026-11-26T08:00:00+02:00"])  # au-delà de l'horizon
def test_only_a_free_slot_can_be_asked(client, auth, lien, debut):
    r = demander(client, lien, debut=debut)
    assert r.status_code == 409 and r.json()["code"] == "serveur.prise_rdv_creneau_pris"
    assert SMS_ENVOYES == []


def test_a_held_slot_cannot_be_taken_by_someone_else(client, auth, lien):
    assert demander(client, lien).status_code == 201
    r = demander(client, lien, telephone="052-765-4321", prenom="Avi", nom="Levi")
    assert r.status_code == 409


@pytest.mark.parametrize("telephone", ["03-609-1234", "+33 6 12 34 56 78", "123", ""])
def test_an_israeli_mobile_is_required(client, auth, lien, telephone):
    assert demander(client, lien, telephone=telephone).status_code == 422
    assert SMS_ENVOYES == []


def test_robots_filling_the_hidden_field_get_nothing(client, auth, lien):
    r = demander(client, lien, site_web="http://spam.example")
    assert r.status_code == 400 and SMS_ENVOYES == []
    with SessionLocal() as db:
        assert db.scalars(select(DemandeRendezVous)).all() == []


def test_names_are_checked(client, auth, lien):
    assert demander(client, lien, prenom="").status_code == 422
    assert demander(client, lien, nom="x" * 101).status_code == 422


def test_turned_off_page_takes_no_booking(client, auth, lien):
    corps = client.get("/api/prise-rdv", headers=auth).json()
    client.put("/api/prise-rdv", json={**{k: corps[k] for k in ("horaires", "duree_minutes", "horizon_jours",
                                                                 "delai_heures", "message")}, "active": False},
               headers=auth)
    assert demander(client, lien).status_code == 404


# ---------- Le code ----------

def test_five_wrong_codes_block_the_request_and_free_the_slot(client, auth, lien):
    jeton = demander(client, lien).json()["jeton"]
    for restants in (4, 3, 2, 1):
        r = confirmer(client, lien, jeton, "000000")
        assert r.status_code == 403 and r.json()["essais_restants"] == restants
    r = confirmer(client, lien, jeton, "000000")
    assert r.status_code == 410 and r.json()["code"] == "serveur.prise_rdv_demande_bloquee"
    assert confirmer(client, lien, jeton, code_envoye()).status_code == 410
    assert rdvs() == [] and CRENEAU in heures_libres(client, lien)


def test_a_late_code_is_refused_and_the_slot_freed(client, auth, lien, horloge_et_facteurs):
    jeton = demander(client, lien).json()["jeton"]
    horloge_et_facteurs["maintenant"] = MAINTENANT + timedelta(minutes=11)
    r = confirmer(client, lien, jeton, code_envoye())
    assert r.status_code == 410 and r.json()["code"] == "serveur.prise_rdv_demande_expiree"
    assert CRENEAU in heures_libres(client, lien)


def test_a_code_works_once(client, auth, lien):
    jeton = demander(client, lien).json()["jeton"]
    code = code_envoye()
    assert confirmer(client, lien, jeton, code).status_code == 201
    assert confirmer(client, lien, jeton, code).status_code == 410
    assert len(rdvs()) == 1


def test_unknown_request_or_other_page(client, auth, lien):
    jeton = demander(client, lien).json()["jeton"]
    assert confirmer(client, lien, "inconnu" * 6, "123456").status_code == 404
    autre = client.post("/api/prise-rdv/nouveau-lien", headers=auth).json()["lien"]
    assert confirmer(client, autre, jeton, code_envoye()).status_code == 201  # même médecin, nouveau lien : valable


# ---------- Limites ----------

def test_three_requests_per_phone_per_day(client, auth, lien):
    corps = client.get("/api/prise-rdv", headers=auth).json()
    corps["horaires"]["jeudi"] = [["08:00", "12:00"]]
    client.put("/api/prise-rdv", json={k: corps[k] for k in ("active", "horaires", "duree_minutes", "horizon_jours",
                                                             "delai_heures", "message")}, headers=auth)
    for h in ("08:00", "08:30", "09:00"):
        assert demander(client, lien, debut=f"2026-10-22T{h}:00+03:00").status_code == 201
    r = demander(client, lien, debut="2026-10-22T09:30:00+03:00")
    assert r.status_code == 429 and r.json()["code"] == "serveur.prise_rdv_trop_de_demandes"


def test_two_upcoming_online_appointments_per_phone(client, auth, lien):
    corps = client.get("/api/prise-rdv", headers=auth).json()
    corps["horaires"]["jeudi"] = [["08:00", "12:00"]]
    client.put("/api/prise-rdv", json={k: corps[k] for k in ("active", "horaires", "duree_minutes", "horizon_jours",
                                                             "delai_heures", "message")}, headers=auth)
    reserver(client, lien, debut="2026-10-22T08:00:00+03:00")
    reserver(client, lien, debut="2026-10-22T08:30:00+03:00")
    r = demander(client, lien, debut="2026-10-22T09:00:00+03:00")
    assert r.status_code == 429 and r.json()["code"] == "serveur.prise_rdv_trop_de_rdv"


# ---------- Annulation par le patient ----------

def jeton_annulation() -> str:
    dernier = SMS_ENVOYES[-1][1] if SMS_ENVOYES else COURRIELS_PARTIS[-1]
    return re.search(r"/rdv/annuler/([A-Za-z0-9_-]+)", dernier).group(1)


def test_the_patient_cancels_with_the_link(client, auth, lien):
    reserver(client, lien)
    jeton = jeton_annulation()
    r = client.get(f"/api/public/rdv-annulation/{jeton}")
    assert r.status_code == 200 and r.json()["debut"] == CRENEAU and r.json()["annulable"] is True
    assert "Dana" not in r.text  # rien que l'heure et le médecin
    assert r.json()["couleurs"] is None  # 20.4 : la couleur du cabinet, ici celle d'origine (aucune choisie)
    r = client.post(f"/api/public/rdv-annulation/{jeton}")
    assert r.status_code == 200
    assert rdvs() == [] and CRENEAU in heures_libres(client, lien)
    with SessionLocal() as db:
        (tache,) = db.scalars(select(Tache)).all()
    assert "Dana Cohen" in tache.texte and "en ligne" in tache.texte  # le médecin est prévenu
    assert client.post(f"/api/public/rdv-annulation/{jeton}").status_code == 404


def test_too_late_to_cancel_online(client, auth, lien, horloge_et_facteurs):
    reserver(client, lien)
    horloge_et_facteurs["maintenant"] = datetime(2026, 10, 22, 4, 30, tzinfo=UTC)  # 7 h 30 : 30 min avant
    jeton = jeton_annulation()
    assert client.get(f"/api/public/rdv-annulation/{jeton}").json()["annulable"] is False
    r = client.post(f"/api/public/rdv-annulation/{jeton}")
    assert r.status_code == 409 and r.json()["code"] == "serveur.prise_rdv_trop_tard"
    assert len(rdvs()) == 1


def test_a_cancelled_by_the_doctor_appointment_cannot_be_cancelled_again(client, auth, lien):
    reserver(client, lien)
    jeton = jeton_annulation()
    (rdv,) = rdvs()
    assert client.delete(f"/api/rdv/{rdv.id}", headers=auth).status_code == 204
    assert client.get(f"/api/public/rdv-annulation/{jeton}").status_code == 404


# ---------- Ce qui est gardé ----------

def test_patient_details_are_encrypted_and_tokens_only_hashed(client, auth, lien):
    r = demander(client, lien)
    jeton = r.json()["jeton"]
    confirmer(client, lien, jeton, code_envoye())
    annulation = jeton_annulation()
    with engine.connect() as conn:
        brut = repr(conn.execute(text("SELECT * FROM demandes_rdv")).all()) + repr(
            conn.execute(text("SELECT * FROM rendez_vous")).all())
    assert "Dana" not in brut and "Cohen" not in brut and "544123456" not in brut
    assert jeton not in brut and annulation not in brut


def test_tokens_never_reach_the_server_logs(client, auth, lien, caplog):
    with caplog.at_level(logging.INFO):
        reserver(client, lien)
        jeton = jeton_annulation()
        client.get(f"/rdv/annuler/{jeton}")
        client.get(f"/api/public/rdv-annulation/{jeton}")
    journal = " ".join(r.getMessage() for r in caplog.records if not r.name.startswith("httpx"))
    assert "/rdv-annulation/" in journal and jeton not in journal and "/confirmer" in journal
    assert not re.search(r"/demandes/[A-Za-z0-9_-]{20,}", journal)


def test_public_pages_are_served_without_cache(client, auth, lien):
    for chemin in (f"/rdv/{lien}", "/rdv/annuler/quelque-chose"):
        r = client.get(chemin)
        assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
        assert '<script src="/static/rdv.js"' in r.text and "<script>" not in r.text


def test_public_page_script_is_valid_and_safe():
    from pathlib import Path

    import esprima

    source = (Path(__file__).parent.parent / "app" / "static" / "rdv.js").read_text(encoding="utf-8")
    esprima.parseScript(re.sub(r"catch\s*\{", "catch (_e) {", source))
    for dangereux in (".innerHTML", ".outerHTML", "insertAdjacentHTML", "document.write", "localStorage", "eval("):
        assert dangereux not in source


def test_a_confirmed_online_booking_notifies_the_doctor_devices(client, auth, lien, monkeypatch):
    """18.7g : « Nouveau rendez-vous pris en ligne » sur ses appareils, après le commit ; pas pour une demande seule."""
    from app import push

    prevenus = []
    monkeypatch.setattr(push, "prevenir", lambda doctor_id, sujet: prevenus.append(sujet))
    r = demander(client, lien)
    assert prevenus == []
    assert confirmer(client, lien, r.json()["jeton"], code_envoye()).status_code == 201
    assert prevenus == ["rdv"]
