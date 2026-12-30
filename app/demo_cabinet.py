"""Full demo of a general practice active for 18 months (step 12.1, the owner's request: "as if it were a doctor who has been
using the application for a long time"). 100% fictitious data.

A single practice, Israeli, in Hebrew (steps 12.15c and 13.3: product designed for Israel only, the earlier French practice
was removed): its data is in `app/demo_cabinet_il.py`, the filling is here.

Used by `python -m tools.demo` (separate `demo.db` database, simulated AI) and `tools.presentation` (screenshots for the
presentation PDFs), never by the real database. Everything is dated relative to the moment of filling: the calendar is always
that of the current week. `remplir` does nothing if the demo account already exists (reset: `python -m tools.demo --reset`).

The small demo of `app/demo.py` stays the one of the public demo (`DEMO_MODE`).
"""

import unicodedata
from datetime import UTC, datetime, time, timedelta
from io import BytesIO

from reportlab.pdfgen import canvas
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import consentement, fichiers, rappels, resultats, sms
from app import demo_cabinet_il as israel
from app.config import FUSEAU, get_settings
from app.demo import DEMO_EMAIL
from app.llm import PROMPT_VERSION
from app.models import (
    AccesPatient,
    Consultation,
    DemandePatient,
    Doctor,
    EchangePatient,
    Patient,
    RendezVous,
    Tache,
)
from app.pdf import _affichage, _fonts
from app.routers import agenda
from app.security import hash_password


def _pdf(lignes: list[str]) -> bytes:
    """PDF of a received document: a right-to-left line (Hebrew) is written on the right, in display order, with the font
    that has Hebrew; the others (results in Latin letters) in Helvetica, on the left."""
    tampon = BytesIO()
    page = canvas.Canvas(tampon)
    for i, ligne in enumerate(lignes):
        if any(unicodedata.bidirectional(c) in ("R", "AL") for c in ligne):
            page.setFont(_fonts()[0], 12)
            page.drawRightString(535, 770 - 18 * i, _affichage(ligne, "R"))
        else:
            page.setFont("Helvetica", 12)
            page.drawString(60, 770 - 18 * i, ligne)
    page.save()
    return tampon.getvalue()


def remplir(db: Session) -> None:
    """Creates the demo practice (only once)."""
    if db.scalar(select(Doctor).where(Doctor.email == DEMO_EMAIL)):
        return
    fuseau = FUSEAU
    maintenant = agenda.maintenant(fuseau)

    def instant(jours: int, heure: int, minute: int = 0, ouvre: bool = False) -> datetime:
        """Practice time, `jours` days ago (negative: in the future), in UTC (as in the database). `ouvre`: a closed day
        becomes the open day before (past) or after (future); today never moves."""
        jour = maintenant.date() - timedelta(days=jours)
        while ouvre and jours != 0 and jour.weekday() in israel.JOURS_FERMES:
            jour += timedelta(days=-1 if jours > 0 else 1)
        return datetime.combine(jour, time(heure, minute), fuseau).astimezone(UTC)

    doc = Doctor(email=DEMO_EMAIL, password_hash=hash_password(get_settings().demo_password), **israel.MEDECIN,
                 created_at=instant(560, 8))
    db.add(doc)
    db.flush()

    patients: dict[str, Patient] = {}
    for rang, d in enumerate([*israel.PATIENTS, israel.ARCHIVEE]):
        premiere = max(c[0] for c in d["consultations"])
        p = Patient(doctor_id=doc.id, nom=d["nom"], prenom=d["prenom"], sexe=d["sexe"], date_naissance=d["naissance"],
                    telephone=d["tel"], adresse=d.get("adresse") or None, allergies=d.get("allergies"),
                    antecedents=d.get("antecedents"), traitements_fond=d.get("traitements"), poids_kg=d.get("poids"),
                    taille_cm=d.get("taille"), groupe_sanguin=d.get("groupe"), medecin_traitant=d.get("medecin_traitant"),
                    numero_identite=d.get("tz"), caisse_maladie=d.get("caisse"),
                    sms_accepte=d["sms"], sms_accepte_le=instant(premiere, 9) if d["sms"] else None,
                    email=d.get("email"), email_accepte=bool(d.get("email")),
                    email_accepte_le=instant(premiere, 9) if d.get("email") else None,
                    langue_messages=d.get("langue"), created_at=instant(premiere + 1, 8))
        db.add(p)
        db.flush()
        patients[d["nom"]] = p
        for numero, (jours, motif, symptomes, diagnostic, medicaments, examens, reco, plainte, complement) in \
                enumerate(d["consultations"]):
            debut = instant(jours, 9 + (rang + numero * 3) % 8, 20 * ((rang + numero) % 3), ouvre=True)
            _consultation(db, doc, p, debut, motif, symptomes, diagnostic, medicaments, examens, reco, plainte,
                          complement, langue=_langue_parlee(plainte, d.get("parle", israel.LANGUE_LATINE)))
        if d is israel.ARCHIVEE:
            p.archived_at = instant(100, 18)

    # Consultation without recording (steps 12.4 and 17.4): the patient preferred not to be recorded.
    nom, jours, heure, notes, motif, symptomes, diagnostic = israel.MANUELLE
    _manuelle(db, patients[nom], instant(jours, heure, ouvre=True), notes, motif, symptomes, diagnostic)

    # Consultation corrected after validation (step 12.5): the AI had misheard a dose.
    nom, debut_motif, corrige, raison = israel.CORRECTION
    fautive = next(c for c in db.query(Consultation).filter(Consultation.patient_id == patients[nom].id)
                   if c.compte_rendu["motif_consultation"].startswith(debut_motif))
    quand = fautive.validated_at + timedelta(days=2)
    fautive.versions = [{"remplacee_le": quand.isoformat(), "raison": raison, "compte_rendu": fautive.compte_rendu,
                         "ordonnance": fautive.ordonnance, "transcription": fautive.transcription}]
    fautive.ordonnance, fautive.modifiee_le = {**fautive.ordonnance, "medicaments": [corrige]}, quand

    # Consultation archived separately (step 12.13): the oldest one of this same patient, removed from their page a month
    # ago; it can be read in the archives and restored on its own.
    ancienne = min(db.query(Consultation).filter(Consultation.patient_id == patients[nom].id,
                                                 Consultation.id != fautive.id), key=lambda c: c.created_at)
    ancienne.archived_at = instant(30, 17)

    for nom, jours, motif, plainte in israel.BROUILLONS:
        _consultation(db, doc, patients[nom], instant(jours, 9, 35 if jours == 0 else 10), motif, [],
                      israel.NON_SPECIFIE, [], [], "", plainte, None, statut="draft",
                      langue=_langue_parlee(plainte, israel.LANGUE_LATINE))

    occupes: list[tuple[datetime, datetime]] = []
    for jours, heure, minute, qui, duree, motif in israel.AGENDA:
        p = patients.get(qui)
        debut = instant(-jours, heure, minute, ouvre=True)
        fin = debut + timedelta(minutes=duree)
        if any(debut < f and d < fin for d, f in occupes):
            continue  # closed day moved onto a slot already taken: never two appointments at the same time
        occupes.append((debut, fin))
        db.add(RendezVous(doctor_id=doc.id, patient_id=p.id if p else None, nom_libre=None if p else qui,
                          debut=debut, duree_minutes=duree, motif=motif, created_at=instant(max(-jours, 0) + 7, 18)))
    for nom, texte, echeance, faite in israel.TACHES:  # never a closed day either (step 12.15d2)
        db.add(Tache(doctor_id=doc.id, patient_id=patients[nom].id if nom else None, texte=texte,
                     echeance=instant(-echeance, 12, ouvre=True).astimezone(fuseau).date(),
                     faite_le=instant(faite, 17, ouvre=True) if faite is not None else None,
                     created_at=instant(max(-echeance, 1), 8, ouvre=True)))
    db.flush()

    destinataire, examen, conseil = israel.RESULTATS
    for d in israel.documents(maintenant):
        p = patients[d["patient"]]
        f = fichiers.enregistrer(db, doc.id, p, _pdf(d["pdf"]), d["nom"], "document")
        f.statut, f.analyse, f.alertes = d["statut"], d["analyse"], d.get("alertes", [])
        f.created_at, f.model, f.prompt_version = instant(d["il_y_a"] - 1, 12), "demo", "d1.1"
        if d["statut"] == "valide":
            f.valide_le = instant(d["il_y_a"] - 1, 13)
        if d["patient"] == destinataire:  # results announced to the patient (step 11.13), message linked to the document
            texte = resultats.rediger(p, doc, examen, "a_revoir", conseil)
            m = sms.envoyer_sms(db, doc, p, texte, "resultats", document_id=f.id)
            m.created_at = instant(d["il_y_a"] - 1, 14)

    # Reminders already sent the day before past appointments, then those of the next 24 hours (step 11.12).
    db.flush()
    for rdv in db.scalars(select(RendezVous).where(RendezVous.patient_id.is_not(None),
                                                   RendezVous.debut < maintenant.astimezone(UTC))):
        veille = rdv.debut - timedelta(hours=23)
        try:
            m = sms.envoyer_sms(db, doc, rdv.patient, rappels.texte_rappel(rdv, doc, rdv.patient, veille), "rappel_rdv")
        except sms.EnvoiRefuse:
            continue
        m.created_at, rdv.rappel_pour = veille, rdv.debut
    # Patient space (17.9e): open for one patient, with a message to the practice and a question to Jarvis.
    p = patients[israel.ESPACE["nom"]]
    genre, section, texte = israel.ESPACE["demande"]
    question, reponse = israel.ESPACE["echange"]
    db.add(AccesPatient(doctor_id=doc.id, patient_id=p.id, lien=israel.ESPACE["lien"], created_at=instant(3, 10),
                        invite_le=instant(3, 10), invite_canal="sms", connexions=2, derniere_connexion=instant(1, 20)))
    db.add(DemandePatient(doctor_id=doc.id, patient_id=p.id, genre=genre, section=section, texte=texte,
                          created_at=instant(1, 20, 5)))
    db.add(EchangePatient(doctor_id=doc.id, patient_id=p.id, question=question, reponse=reponse, langue="he",
                          model="demo", created_at=instant(1, 20, 2)))
    db.commit()
    rappels.envoyer_rappels(db, maintenant)


def _langue_parlee(texte: str, latine: str) -> str:
    """Language of what the patient says, from its script; in Latin letters: `latine`."""
    for c in texte:
        if 0x590 <= ord(c) <= 0x5FF:
            return "he"
        if 0x600 <= ord(c) <= 0x6FF:
            return "ar"
        if 0x400 <= ord(c) <= 0x4FF:
            return "ru"
    return latine


def _manuelle(db, p, debut, notes, motif, symptomes, diagnostic) -> Consultation:
    """Consultation without recording (steps 12.4 and 17.4): notes and report written by the doctor."""
    c = Consultation(patient_id=p.id, source="manuel", status="validated", created_at=debut,
                     validated_at=debut + timedelta(minutes=25), transcription=notes,
                     compte_rendu={"motif_consultation": motif, "symptomes": symptomes, "diagnostic_presume": diagnostic},
                     ordonnance={"medicaments": [], "examens_a_realiser": [], "recommandations_generales": ""},
                     warnings=[], model="", prompt_version="")
    db.add(c)
    db.flush()
    return c


def _consultation(db, doc, p, debut, motif, symptomes, diagnostic, medicaments, examens, reco, plainte,
                  complement, statut="validated", langue="he") -> Consultation:
    phrases = israel.DIALOGUE
    examen, poids = israel.EXAMENS_CLINIQUES.get(motif, ([], None))
    prescription = ", ".join(n for n, _ in medicaments)
    fin = (phrases["diagnostic"].format(diagnostic=diagnostic) if statut == "validated" else phrases["examen"]) + \
        (phrases["prescription"].format(prescription=prescription) if prescription else "")
    accueil = phrases["accueil"].format(civilite="Madame" if p.sexe == "F" else "Monsieur", nom=p.nom, prenom=p.prenom)
    c = Consultation(
        patient_id=p.id, source="audio", status=statut, created_at=debut,
        validated_at=debut + timedelta(minutes=20) if statut == "validated" else None,
        transcription=f"{accueil}\n— {plainte}\n— {fin}",
        compte_rendu={"motif_consultation": motif, "symptomes": symptomes, "examen_clinique": list(examen),
                      "diagnostic_presume": diagnostic, "mesures": {"poids_kg": poids, "taille_cm": None}},
        ordonnance={"medicaments": [{"nom": n, "posologie": po} for n, po in medicaments],
                    "examens_a_realiser": list(examens), "recommandations_generales": reco},
        warnings=[], model="demo", prompt_version=PROMPT_VERSION, langue_source=langue,
        complements=[{"date": (debut + timedelta(days=complement[0])).isoformat(), "texte": complement[1]}]
        if complement else None)
    db.add(c)
    db.flush()
    f = consentement.recueillir(db, doc, p, f"{p.prenom} {p.nom}", debut.astimezone(FUSEAU))
    f.created_at = debut
    consentement.lier(f, c)
    return c
