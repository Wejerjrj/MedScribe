"""Detection of security incidents (step 14.6). Run every 15 minutes by the worker (`detecter_incidents`).

Seven signals, taken from the access log (never any medical content):
- `acces_massif`: a doctor opens ≥ `SEUIL_ACCES` different records in 15 min (stolen account, data extraction);
- `connexions_echouees`: ≥ `SEUIL_ECHECS` failed logins in 15 min, all accounts together (guessing);
- `journal_altere`: the log's chain (14.4a) no longer reads back;
- mailbox (16.5g): `rafale_courriels` (≥ `SEUIL_COURRIELS_RECUS` e-mails received or refused by a doctor's mailbox),
  `envois_massifs` (≥ `SEUIL_ENVOIS` e-mails sent by a doctor: a stolen account writing in bulk), `essais_liens` (≥
  `SEUIL_ESSAIS_LIENS` wrong Israeli IDs on the links to PDFs, all links together: someone is trying to open documents), each
  in 15 min;
- booking page (16.7d): `rafale_demandes_rdv` (≥ `SEUIL_DEMANDES_RDV` code requests on a doctor's public page in 15 min:
  someone floods the page or blocks its slots).
An alert = an error line in the logs ("ALERTE SÉCURITÉ"), an `alerte_securite` line in the access log and, if
`ALERT_WEBHOOK_URL` is set, a JSON message (type, doctor number, count, time: nothing else). The same alert is not
repeated within 1 h. The human procedure (who to warn, how fast) is in `docs/security/incident_en.md`. `python -m
app.alertes exercice` runs a drill that leaves nothing behind."""

import json
import logging
import sys
import urllib.request
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.config import get_settings
from app.database import pour_requete
from app.models import AuditLog

log = logging.getLogger("medscribe.alertes")

FENETRE = timedelta(minutes=15)
SEUIL_ACCES = 30  # different records opened by one doctor in the window (a very busy doctor opens ~10)
SEUIL_ECHECS = 20
# Step 16.5g (thresholds chosen on the night of 26/10, to be confirmed): a practice receives a few dozen e-mails a day.
SEUIL_COURRIELS_RECUS = 100
SEUIL_ENVOIS = 50
SEUIL_ESSAIS_LIENS = 15
SEUIL_DEMANDES_RDV = 30  # 16.7d: a practice receives a few bookings an hour
ACTIONS_RECEPTION = ("courriel_recu", "courriel_refuse")
ACTIONS_ENVOI = ("courriel_envoye", "courriel_simule", "courriel_echec")
SILENCE = timedelta(hours=1)
ACTIONS_LECTURE = ("view", "view_archive", "export", "resume_pdf")


def _deja_signalee(db: Session, type_: str, medecin: int | None) -> bool:
    q = select(func.count()).select_from(AuditLog).where(
        AuditLog.action == "alerte_securite", AuditLog.entity == type_,
        AuditLog.created_at > pour_requete(db, datetime.now(UTC) - SILENCE))
    q = q.where(AuditLog.entity_id == medecin) if medecin is not None else q.where(AuditLog.entity_id.is_(None))
    return bool(db.scalar(q))


def _envoyer(alerte: dict) -> None:
    url = get_settings().alert_webhook_url
    if not url:
        return
    corps = {**alerte, "text": f"MedScribe — alerte de sécurité : {alerte['type']} ({alerte['nombre']})"}
    req = urllib.request.Request(url, data=json.dumps(corps).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5):
            pass
    except Exception:
        log.error("Alerte de sécurité non envoyée au webhook (canal injoignable)")


def _lever(db: Session, type_: str, medecin: int | None, nombre: int) -> dict | None:
    if _deja_signalee(db, type_, medecin):
        return None
    alerte = {"type": type_, "medecin": medecin, "nombre": nombre, "quand": datetime.now(UTC).isoformat(timespec="seconds")}
    log.error("ALERTE SÉCURITÉ %s : médecin %s, %s éléments", type_, medecin, nombre)
    audit.log(db, None, "alerte_securite", type_, medecin)
    db.commit()
    _envoyer(alerte)
    return alerte


def detecter(db: Session) -> list[dict]:
    """Looks for the seven signals and returns the NEW alerts (already logged and sent)."""
    depuis = pour_requete(db, datetime.now(UTC) - FENETRE)
    nouvelles = []
    lus: dict[int, set] = {}
    for medecin, entite, ident in db.execute(
            select(AuditLog.doctor_id, AuditLog.entity, AuditLog.entity_id)
            .where(AuditLog.action.in_(ACTIONS_LECTURE), AuditLog.created_at > depuis, AuditLog.doctor_id.is_not(None))):
        lus.setdefault(medecin, set()).add((entite, ident))
    for medecin, vus in lus.items():
        if len(vus) >= SEUIL_ACCES and (a := _lever(db, "acces_massif", medecin, len(vus))):
            nouvelles.append(a)
    echecs = db.scalar(select(func.count()).select_from(AuditLog)
                       .where(AuditLog.action == "login_failed", AuditLog.created_at > depuis))
    if echecs >= SEUIL_ECHECS and (a := _lever(db, "connexions_echouees", None, echecs)):
        nouvelles.append(a)
    for type_, actions, seuil in (("rafale_courriels", ACTIONS_RECEPTION, SEUIL_COURRIELS_RECUS),
                                  ("envois_massifs", ACTIONS_ENVOI, SEUIL_ENVOIS),
                                  ("rafale_demandes_rdv", ("prise_rdv_demande",), SEUIL_DEMANDES_RDV)):
        for medecin, nombre in db.execute(
                select(AuditLog.doctor_id, func.count()).where(AuditLog.action.in_(actions), AuditLog.created_at > depuis,
                                                               AuditLog.doctor_id.is_not(None))
                .group_by(AuditLog.doctor_id)):
            if nombre >= seuil and (a := _lever(db, type_, medecin, nombre)):
                nouvelles.append(a)
    essais = db.scalar(select(func.count()).select_from(AuditLog)
                       .where(AuditLog.action == "lien_echec", AuditLog.created_at > depuis))
    if essais >= SEUIL_ESSAIS_LIENS and (a := _lever(db, "essais_liens", None, essais)):
        nouvelles.append(a)
    r = audit.verifier(db)
    if (r["alterees"] or r["manquantes"]) and (
            a := _lever(db, "journal_altere", None, len(r["alterees"]) + len(r["manquantes"]))):
        nouvelles.append(a)
    return nouvelles


def exercice(db: Session) -> bool:
    """Simulates bulk access by a fictitious doctor (number -1), checks that the alert goes out (and that the webhook, if
    set, receives the message), then removes all of its lines. True if the alert was raised."""
    for i in range(SEUIL_ACCES + 5):
        audit.log(db, -1, "view", "patient", i)
    db.commit()
    try:
        return any(a["type"] == "acces_massif" and a["medecin"] == -1 for a in detecter(db))
    finally:
        db.query(AuditLog).filter((AuditLog.doctor_id == -1) | ((AuditLog.action == "alerte_securite")
                                                                 & (AuditLog.entity_id == -1))).delete()
        db.commit()


def main(argv: list[str]) -> int:
    if argv != ["exercice"]:
        print("Usage : python -m app.alertes exercice")
        return 2
    from app.database import SessionLocal

    with SessionLocal() as db:
        ok = exercice(db)
    print("Exercice réussi : l'alerte est partie." if ok else "EXERCICE RATÉ : aucune alerte levée.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
