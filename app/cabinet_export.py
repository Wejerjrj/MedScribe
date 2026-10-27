"""Export du cabinet entier (étape 16.2a) et dossier complet d'un patient (demandes légales, étape 12.13).

ZIP : `donnees.json` (format MedScribe versionné), `patients.csv` (lisible dans Excel), `LISEZ-MOI.txt` et, pour chaque
patient, un dossier avec un PDF par consultation validée et les fichiers reçus. Fabriqué dans un fichier temporaire
(jamais tout en mémoire), effacé dès l'envoi.
"""

import base64
import csv
import io
import json
import re
import tempfile
import zipfile
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Doctor, Patient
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


def fabriquer_zip(db: Session, doctor: Doctor):
    """ZIP du cabinet de `doctor`, dans un fichier temporaire rembobiné (à fermer après l'envoi)."""
    patients = list(db.scalars(select(Patient).where(Patient.doctor_id == doctor.id).order_by(Patient.id)))
    tampon = tempfile.SpooledTemporaryFile(max_size=32 * 1024 * 1024)  # noqa: SIM115 (rendu ouvert, fermé après l'envoi)
    maintenant = datetime.now(UTC)
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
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
        z.writestr("donnees.json", json.dumps(donnees, ensure_ascii=False))
        z.writestr("patients.csv", "﻿" + table.getvalue())
        z.writestr("LISEZ-MOI.txt", LISEZ_MOI.format(date=maintenant.date().isoformat(), format=FORMAT,
                                                    version=VERSION))
    tampon.seek(0)
    return tampon
