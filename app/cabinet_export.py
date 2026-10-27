"""Export du cabinet entier (étape 16.2a) et dossier complet d'un patient (demandes légales, étape 12.13).

ZIP : `donnees.json` (format MedScribe versionné), `patients.csv` (lisible dans Excel), `LISEZ-MOI.txt` et, pour chaque
patient, un dossier avec un PDF par consultation validée et les fichiers reçus.

Étape 19.7 : fabriqué par le worker (`lancer` puis `fabriquer` ; ~20 min pour 2 000 patients, trop long pour une
requête), écrit directement chiffré dans `EXPORT_DIR` (jamais en clair sur le disque), avec sa progression ; téléchargé
par le médecin (déchiffré par morceaux), puis effacé après `EXPORT_HEURES` heures (`purger`).
"""

import base64
import csv
import io
import json
import logging
import re
import secrets
import tempfile
import time
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.config import get_settings
from app.crypto import FichierChiffre
from app.database import SessionLocal, en_utc
from app.models import Doctor, ExportCabinet, Patient
from app.pdf import render_pdf
from app.schemas import ConsultationOut, DocumentOut, FichierOut, MessageOut, PatientOut

FORMAT = "medscribe-cabinet"
VERSION = 1
# Colonnes de patients.csv : le dossier permanent, dans l'ordre du formulaire ; les mêmes titres servent à l'import.
COLONNES_CSV = ["id", "nom", "prenom", "date_naissance", "sexe", "telephone", "adresse", "email", "numero_identite",
                "caisse_maladie", "allergies", "antecedents", "traitements_fond", "poids_kg", "taille_cm",
                "groupe_sanguin", "medecin_traitant", "archive"]
LISEZ_MOI = """Export du cabinet - MedScribe
Genere le {date}.

donnees.json : toutes les donnees du cabinet (patients, consultations, ordonnances, rendez-vous, taches, messages,
               fichiers recus) au format MedScribe (format "{format}", version {version}) : il peut etre reimporte.
patients.csv : la liste des patients et leur dossier permanent, a ouvrir dans Excel (UTF-8).
patients/    : un dossier par patient, avec un PDF par consultation validee (compte-rendu et ordonnance) et les
               fichiers recus.

Ces fichiers contiennent des donnees de sante : conservez-les chiffres et ne les envoyez jamais par e-mail non protege.
"""


def _iso(quand) -> str | None:
    return quand.isoformat() if quand is not None else None


def _courriel(c) -> dict:
    """E-mail rattaché à un patient (reçu ou réponse du médecin), pièces jointes comprises (étape 16.5d). Ceux qui ne
    sont rattachés à personne sont effacés au bout de 90 jours : ils ne sont pas exportés."""
    return {"sens": c.sens, "recu_le": c.recu_le.isoformat(), "expediteur": c.expediteur,
            "expediteur_nom": c.expediteur_nom, "destinataire": c.destinataire, "sujet": c.sujet, "texte": c.texte,
            "expediteur_verifie": c.expediteur_verifie, "envoi": c.envoi,
            "pieces": [{"nom": x.nom, "type_mime": x.type_mime, "contenu_base64": base64.b64encode(x.contenu).decode()}
                       for x in c.pieces]}


def dossier_complet(p: Patient) -> dict:
    """Tout le dossier d'un patient, actif ou archivé (JSON)."""
    from app.config import FUSEAU
    from app.routers.agenda import maintenant, rdv_out  # import local : agenda importe déjà ce module
    from app.routers.taches import tache_out

    return {
        "patient": PatientOut.model_validate(p).model_dump(mode="json"),
        # Les analyses « processing » / « error » n'ont pas encore de contenu valide : on ne les exporte pas.
        "consultations": [
            ConsultationOut.model_validate(c).model_dump(mode="json")
            for c in p.consultations if c.status in ("draft", "validated")
        ],
        "rendez_vous": [rdv_out(r).model_dump(mode="json") for r in sorted(p.rendez_vous, key=lambda r: r.debut)],
        "taches": [tache_out(t, maintenant(FUSEAU).date()).model_dump(mode="json")
                   for t in sorted(p.taches, key=lambda t: (t.echeance, t.id))],
        # PDF de consentement et documents reçus (étape 11.3), avec leur contenu : le dossier doit être complet.
        # SMS envoyés ou simulés (étape 11.11).
        "messages": [MessageOut.model_validate(m).model_dump(mode="json") for m in p.messages],
        # E-mails de la boîte MedScribe (étape 16.5d) : reçus et réponses.
        "courriels": [_courriel(c) for c in sorted(p.courriels, key=lambda c: (c.recu_le, c.id))],
        # Espace patient (17.9) : ses demandes au médecin et ce que Jarvis lui a expliqué (le dossier doit être complet).
        "demandes_patient": [{"genre": d.genre, "section": d.section, "texte": d.texte, "created_at": _iso(d.created_at),
                              "lu_le": _iso(d.lu_le), "traitee_le": _iso(d.traitee_le)}
                             for d in sorted(p.demandes_patient, key=lambda d: d.id)],
        "echanges_patient": [{"question": e.question, "reponse": e.reponse, "langue": e.langue,
                              "created_at": _iso(e.created_at)} for e in sorted(p.echanges_patient, key=lambda e: e.id)],
        # Document reçu : aussi ce qui en a été relu et validé (étape 11.10).
        "fichiers": [{**FichierOut.model_validate(f).model_dump(mode="json"), "type_mime": f.type_mime,
                      **(DocumentOut.model_validate(f).model_dump(
                          mode="json", include={"statut", "valide_le", "analyse", "alertes"})
                         if f.categorie == "document" else {}),
                      "contenu_base64": base64.b64encode(f.contenu).decode()} for f in p.fichiers],
        # Photo de la fiche (17.3e), JPEG déjà ré-encodé.
        **({"photo_base64": base64.b64encode(p.photo).decode()} if p.photo else {}),
    }


def sur(texte: str, defaut: str = "x", longueur: int = 40) -> str:
    """Nom sûr pour un dossier ou un fichier du ZIP : lettres (hébreu et accents compris), chiffres, « _ » et « - »."""
    propre = re.sub(r"[^\w-]+", "_", texte, flags=re.UNICODE).strip("_-")[:longueur]
    return propre or defaut


def cellule(valeur) -> str:
    """Valeur d'une cellule du CSV, sans formule possible à l'ouverture dans Excel (« =... », « @... », « +cmd »)."""
    if valeur is None:
        return ""
    texte = str(valeur)
    if texte[:1] in ("=", "@", "\t", "\r") or re.match(r"[+-][^\d\s.,()+-]", texte):
        return "'" + texte
    return texte


def _ligne_csv(p: Patient) -> dict:
    sortie = PatientOut.model_validate(p).model_dump(mode="json")
    ligne = {c: cellule(sortie.get(c)) for c in COLONNES_CSV if c != "archive"}
    ligne["archive"] = "oui" if p.archived_at is not None else "non"
    return ligne


def _extension(type_mime: str) -> str:
    return ".pdf" if type_mime == "application/pdf" else ""


def ecrire_zip(db: Session, doctor: Doctor, sortie: BinaryIO,
               progression: Callable[[int, int], None] | None = None) -> None:
    """Écrit le ZIP du cabinet de `doctor` dans `sortie` (qui peut ne pas savoir revenir en arrière : un fichier
    chiffré). `progression(fait, total)` est appelée au départ puis après chaque patient."""
    patients = list(db.scalars(select(Patient).where(Patient.doctor_id == doctor.id).order_by(Patient.id)))
    progression = progression or (lambda fait, total: None)
    progression(0, len(patients))
    maintenant = datetime.now(UTC)
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as z:
        donnees = {"format": FORMAT, "version": VERSION, "exporte_le": maintenant.isoformat(timespec="seconds"),
                   "patients": []}
        table = io.StringIO(newline="")
        ecrivain = csv.DictWriter(table, fieldnames=COLONNES_CSV, lineterminator="\r\n")
        ecrivain.writeheader()
        for p in patients:
            donnees["patients"].append({**dossier_complet(p), "archive": p.archived_at is not None})
            ecrivain.writerow(_ligne_csv(p))
            dossier = f"patients/{p.id:05d}_{sur(p.nom.upper(), 'patient')}_{sur(p.prenom, 'x')}"
            for c in p.consultations:
                if c.status != "validated":
                    continue
                for kind, nom in (("cr", "compte_rendu"), ("ordonnance", "ordonnance")):
                    z.writestr(f"{dossier}/consultation_{c.id}_{nom}.pdf", render_pdf(kind, doctor, p, c))
            if p.photo:
                z.writestr(f"{dossier}/photo.jpg", p.photo)
            for f in p.fichiers:
                z.writestr(f"{dossier}/fichier_{f.id}_{sur(f.nom.rsplit('.', 1)[0], 'fichier')}"
                           f"{_extension(f.type_mime)}", f.contenu)
            progression(len(donnees["patients"]), len(patients))
        z.writestr("donnees.json", json.dumps(donnees, ensure_ascii=False))
        z.writestr("patients.csv", "﻿" + table.getvalue())
        z.writestr("LISEZ-MOI.txt", LISEZ_MOI.format(date=maintenant.date().isoformat(), format=FORMAT,
                                                    version=VERSION))


# ---------- Étape 19.7 : en arrière-plan, chiffré sur le disque, 24 h ----------

log = logging.getLogger("medscribe.export")
PROGRESSION_SECONDES = 1.0  # la progression s'écrit en base au plus une fois par seconde (pas un commit par patient)
EXPORT_BLOQUE = timedelta(hours=2)  # au-delà, un export « en cours » est perdu (worker arrêté) : il passe en erreur


def dossier_exports() -> Path:
    d = Path(get_settings().export_dir or Path(tempfile.gettempdir()) / "medscribe-exports")
    d.mkdir(parents=True, exist_ok=True)
    return d


def expire_le(e: ExportCabinet) -> datetime | None:
    return en_utc(e.fini_le) + timedelta(hours=get_settings().export_heures) if e.fini_le else None


def expirer_si_bloque(e: ExportCabinet) -> bool:
    """Un export « en cours » depuis plus de `EXPORT_BLOQUE` a été perdu (worker arrêté ou redémarré) : en erreur, pour
    que le médecin puisse en relancer un (sinon il attendrait pour toujours). True si l'export a changé."""
    if e.statut == "en_cours" and datetime.now(UTC) - en_utc(e.created_at) > EXPORT_BLOQUE:
        e.statut, e.fini_le = "erreur", datetime.now(UTC)
        return True
    return False


def lancer(db: Session, doctor: Doctor) -> tuple[ExportCabinet, bool]:
    """L'export en cours du médecin s'il y en a un (jamais deux à la fois), sinon un nouveau. (export, nouveau ?)"""
    en_cours = db.scalars(select(ExportCabinet).where(ExportCabinet.doctor_id == doctor.id,
                                                      ExportCabinet.statut == "en_cours")).first()
    if en_cours is not None and not expirer_si_bloque(en_cours):
        return en_cours, False
    e = ExportCabinet(doctor_id=doctor.id, statut="en_cours", fait=0, total=0)
    db.add(e)
    db.flush()
    audit.log(db, doctor.id, "export_cabinet", "cabinet", doctor.id)
    return e, True


def fabriquer(export_id: int) -> None:
    """Corps de la tâche du worker. Ne lève jamais : un échec passe l'export en « erreur » sans laisser de fichier, et
    se journalise sans son message (il pourrait contenir une donnée)."""
    with SessionLocal() as db:
        e = db.get(ExportCabinet, export_id)
        if e is None or e.statut != "en_cours":
            return
        doctor = db.get(Doctor, e.doctor_id)
        nom = f"export_{e.id}_{secrets.token_hex(16)}.zip.chiffre"  # tiré au hasard : rien ne se devine
        chemin = dossier_exports() / nom
        dernier = [0.0]

        def avancer(fait: int, total: int) -> None:
            e.fait, e.total = fait, total
            if fait == total or time.monotonic() - dernier[0] >= PROGRESSION_SECONDES:
                dernier[0] = time.monotonic()
                db.commit()

        try:
            chiffre = FichierChiffre(open(chemin, "wb"))  # noqa: SIM115 (fermé par chiffre.close())
            try:
                ecrire_zip(db, doctor, chiffre, avancer)
            finally:
                chiffre.close()
            e.statut, e.fichier, e.fini_le = "pret", nom, datetime.now(UTC)
            db.commit()
        except Exception:
            log.exception("Export du cabinet impossible.")
            db.rollback()
            chemin.unlink(missing_ok=True)
            e = db.get(ExportCabinet, export_id)
            e.statut, e.fichier, e.fini_le = "erreur", None, datetime.now(UTC)
            db.commit()


def chemin_pret(e: ExportCabinet) -> Path | None:
    """Fichier à télécharger, ou None s'il n'existe plus (expiré, effacé)."""
    if e.statut != "pret" or not e.fichier or datetime.now(UTC) >= expire_le(e):
        return None
    chemin = dossier_exports() / e.fichier
    return chemin if chemin.exists() else None


def purger(db: Session) -> int:
    """Efface les exports prêts depuis plus de `EXPORT_HEURES` heures, fichier compris. Renvoie leur nombre."""
    n = 0
    for e in db.scalars(select(ExportCabinet).where(ExportCabinet.statut == "pret")):
        if datetime.now(UTC) >= expire_le(e):
            if e.fichier:
                (dossier_exports() / e.fichier).unlink(missing_ok=True)
            e.statut, e.fichier = "expire", None
            n += 1
    db.commit()
    return n
