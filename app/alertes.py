"""Détection d'incidents de sécurité (étape 14.6). Lancée toutes les 15 minutes par le worker (`detecter_incidents`).

Sept signaux, tirés du journal des accès (jamais de contenu médical) :
- `acces_massif` : un médecin ouvre ≥ `SEUIL_ACCES` dossiers différents en 15 min (compte volé, extraction) ;
- `connexions_echouees` : ≥ `SEUIL_ECHECS` connexions échouées en 15 min, tous comptes confondus (devinette) ;
- `journal_altere` : la chaîne du journal (14.4a) ne se relit plus ;
- messagerie (16.5g) : `rafale_courriels` (≥ `SEUIL_COURRIELS_RECUS` e-mails reçus ou refusés par la boîte d'un médecin),
  `envois_massifs` (≥ `SEUIL_ENVOIS` e-mails envoyés par un médecin : compte volé qui écrit en masse), `essais_liens`
  (≥ `SEUIL_ESSAIS_LIENS` ת״ז faux sur les liens vers des PDF, tous liens confondus : quelqu'un essaie d'ouvrir des
  documents), chacun en 15 min ;
- page de rendez-vous (16.7d) : `rafale_demandes_rdv` (≥ `SEUIL_DEMANDES_RDV` demandes de code sur la page publique d'un
  médecin en 15 min : quelqu'un inonde la page ou bloque ses créneaux).
Une alerte = une ligne d'erreur dans les journaux (« ALERTE SÉCURITÉ »), une ligne `alerte_securite` du journal des
accès et, si `ALERT_WEBHOOK_URL` est réglé, un message JSON (type, numéro de médecin, nombre, heure : rien d'autre).
La même alerte n'est pas répétée avant 1 h. La procédure humaine (qui prévenir, dans quel délai) est dans
`docs/securite/incident_fr.md`. `python -m app.alertes exercice` s'entraîne sans rien laisser."""

import json
import logging
import sys
import urllib.request
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.config import get_settings
from app.models import AuditLog

log = logging.getLogger("medscribe.alertes")

FENETRE = timedelta(minutes=15)
SEUIL_ACCES = 30  # dossiers différents ouverts par un médecin dans la fenêtre (un médecin très chargé en ouvre ~10)
SEUIL_ECHECS = 20
# Étape 16.5g (seuils choisis la nuit du 26/10, à confirmer) : un cabinet reçoit quelques dizaines d'e-mails par jour.
SEUIL_COURRIELS_RECUS = 100
SEUIL_ENVOIS = 50
SEUIL_ESSAIS_LIENS = 15
SEUIL_DEMANDES_RDV = 30  # 16.7d : un cabinet reçoit quelques réservations par heure
ACTIONS_RECEPTION = ("courriel_recu", "courriel_refuse")
ACTIONS_ENVOI = ("courriel_envoye", "courriel_simule", "courriel_echec")
SILENCE = timedelta(hours=1)
ACTIONS_LECTURE = ("view", "view_archive", "export", "resume_pdf")


def _date(db: Session, quand: datetime) -> datetime:
    return quand.replace(tzinfo=None) if db.bind.dialect.name == "sqlite" else quand


def _deja_signalee(db: Session, type_: str, medecin: int | None) -> bool:
    q = select(func.count()).select_from(AuditLog).where(
        AuditLog.action == "alerte_securite", AuditLog.entity == type_,
        AuditLog.created_at > _date(db, datetime.now(UTC) - SILENCE))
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
    except Exception:  # noqa: BLE001 — un canal d'alerte en panne ne doit jamais casser la détection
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
    """Cherche les sept signaux et renvoie les alertes NOUVELLES (déjà journalisées et envoyées)."""
    depuis = _date(db, datetime.now(UTC) - FENETRE)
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
    if r["alterees"] or r["manquantes"]:
        if a := _lever(db, "journal_altere", None, len(r["alterees"]) + len(r["manquantes"])):
            nouvelles.append(a)
    return nouvelles


def exercice(db: Session) -> bool:
    """Simule un accès en masse par un médecin fictif (numéro -1), vérifie que l'alerte part (et que le webhook, s'il
    est réglé, reçoit le message), puis retire toutes ses lignes. True si l'alerte a bien été levée."""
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
