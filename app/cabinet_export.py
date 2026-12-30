"""Export of the whole practice (step 16.2a) and full record of one patient (legal requests, step 12.13).

ZIP: `donnees.json` (versioned MedScribe format), `patients.csv` (readable in Excel), `LISEZ-MOI.txt` and, for each patient,
a folder with one PDF per validated consultation and the received files.

Step 19.7: built by the worker (`lancer` then `fabriquer`; ~20 min for 2,000 patients, too long for a request), written
directly encrypted into `EXPORT_DIR` (never in clear text on disk), with its progress; downloaded by the doctor (decrypted
chunk by chunk), then erased after `EXPORT_HEURES` hours (`purger`).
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
# Columns of patients.csv: the permanent record, in the order of the form; the same headings are used for import.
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
    """E-mail attached to a patient (received, or the doctor's reply), attachments included (step 16.5d). Those attached
    to nobody are erased after 90 days: they are not exported."""
    return {"sens": c.sens, "recu_le": c.recu_le.isoformat(), "expediteur": c.expediteur,
            "expediteur_nom": c.expediteur_nom, "destinataire": c.destinataire, "sujet": c.sujet, "texte": c.texte,
            "expediteur_verifie": c.expediteur_verifie, "envoi": c.envoi,
            "pieces": [{"nom": x.nom, "type_mime": x.type_mime, "contenu_base64": base64.b64encode(x.contenu).decode()}
                       for x in c.pieces]}


def dossier_complet(p: Patient) -> dict:
    """The whole record of one patient, active or archived (JSON)."""
    from app.config import FUSEAU
    from app.routers.agenda import maintenant, rdv_out  # local import: agenda already imports this module
    from app.routers.taches import tache_out

    return {
        "patient": PatientOut.model_validate(p).model_dump(mode="json"),
        # "processing" / "error" analyses have no valid content yet: they are not exported.
        "consultations": [
            ConsultationOut.model_validate(c).model_dump(mode="json")
            for c in p.consultations if c.status in ("draft", "validated")
        ],
        "rendez_vous": [rdv_out(r).model_dump(mode="json") for r in sorted(p.rendez_vous, key=lambda r: r.debut)],
        "taches": [tache_out(t, maintenant(FUSEAU).date()).model_dump(mode="json")
                   for t in sorted(p.taches, key=lambda t: (t.echeance, t.id))],
        # Consent PDFs and received documents (step 11.3), with their content: the record must be complete.
        # Text messages sent or simulated (step 11.11).
        "messages": [MessageOut.model_validate(m).model_dump(mode="json") for m in p.messages],
        # E-mails of the MedScribe mailbox (step 16.5d): received ones and replies.
        "courriels": [_courriel(c) for c in sorted(p.courriels, key=lambda c: (c.recu_le, c.id))],
        # Patient space (17.9): their requests to the doctor and what Jarvis explained to them (the record must be complete).
        "demandes_patient": [{"genre": d.genre, "section": d.section, "texte": d.texte, "created_at": _iso(d.created_at),
                              "lu_le": _iso(d.lu_le), "traitee_le": _iso(d.traitee_le)}
                             for d in sorted(p.demandes_patient, key=lambda d: d.id)],
        "echanges_patient": [{"question": e.question, "reponse": e.reponse, "langue": e.langue,
                              "created_at": _iso(e.created_at)} for e in sorted(p.echanges_patient, key=lambda e: e.id)],
        # Received document: also what was reviewed and validated in it (step 11.10).
        "fichiers": [{**FichierOut.model_validate(f).model_dump(mode="json"), "type_mime": f.type_mime,
                      **(DocumentOut.model_validate(f).model_dump(
                          mode="json", include={"statut", "valide_le", "analyse", "alertes"})
                         if f.categorie == "document" else {}),
                      "contenu_base64": base64.b64encode(f.contenu).decode()} for f in p.fichiers],
        # Photo of the patient page (17.3e), JPEG already re-encoded.
        **({"photo_base64": base64.b64encode(p.photo).decode()} if p.photo else {}),
    }


def sur(texte: str, defaut: str = "x", longueur: int = 40) -> str:
    """Safe name for a folder or a file in the ZIP: letters (Hebrew and accents included), digits, "_" and "-"."""
    propre = re.sub(r"[^\w-]+", "_", texte, flags=re.UNICODE).strip("_-")[:longueur]
    return propre or defaut


def cellule(valeur) -> str:
    """Value of a CSV cell, with no formula possible when opened in Excel ("=...", "@...", "+cmd")."""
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
    """Writes the ZIP of `doctor`'s practice into `sortie` (which may not be able to seek back: an encrypted file).
    `progression(fait, total)` is called at the start and then after each patient."""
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


# ---------- Step 19.7: in the background, encrypted on disk, 24 h ----------

log = logging.getLogger("medscribe.export")
PROGRESSION_SECONDES = 1.0  # progress is written to the database at most once a second (not one commit per patient)
EXPORT_BLOQUE = timedelta(hours=2)  # beyond this, an export "in progress" is lost (worker stopped): it is marked as failed


def dossier_exports() -> Path:
    d = Path(get_settings().export_dir or Path(tempfile.gettempdir()) / "medscribe-exports")
    d.mkdir(parents=True, exist_ok=True)
    return d


def expire_le(e: ExportCabinet) -> datetime | None:
    return en_utc(e.fini_le) + timedelta(hours=get_settings().export_heures) if e.fini_le else None


def expirer_si_bloque(e: ExportCabinet) -> bool:
    """An export "in progress" for more than `EXPORT_BLOQUE` was lost (worker stopped or restarted): marked as failed, so
    that the doctor can start another one (otherwise they would wait forever). True if the export changed."""
    if e.statut == "en_cours" and datetime.now(UTC) - en_utc(e.created_at) > EXPORT_BLOQUE:
        e.statut, e.fini_le = "erreur", datetime.now(UTC)
        return True
    return False


def lancer(db: Session, doctor: Doctor) -> tuple[ExportCabinet, bool]:
    """The doctor's export in progress if there is one (never two at a time), otherwise a new one. (export, new?)"""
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
    """Body of the worker task. Never raises: a failure marks the export as "erreur" without leaving a file, and is logged
    without its message (it could contain data)."""
    with SessionLocal() as db:
        e = db.get(ExportCabinet, export_id)
        if e is None or e.statut != "en_cours":
            return
        doctor = db.get(Doctor, e.doctor_id)
        nom = f"export_{e.id}_{secrets.token_hex(16)}.zip.chiffre"  # random: nothing can be guessed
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
    """File to download, or None if it no longer exists (expired, erased)."""
    if e.statut != "pret" or not e.fichier or datetime.now(UTC) >= expire_le(e):
        return None
    chemin = dossier_exports() / e.fichier
    return chemin if chemin.exists() else None


def purger(db: Session) -> int:
    """Erases the exports ready for more than `EXPORT_HEURES` hours, file included. Returns how many."""
    n = 0
    for e in db.scalars(select(ExportCabinet).where(ExportCabinet.statut == "pret")):
        if datetime.now(UTC) >= expire_le(e):
            if e.fichier:
                (dossier_exports() / e.fichier).unlink(missing_ok=True)
            e.statut, e.fichier = "expire", None
            n += 1
    db.commit()
    return n
