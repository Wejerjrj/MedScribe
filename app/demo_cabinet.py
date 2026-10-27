"""Démo complète d'un cabinet de médecine générale en activité depuis 18 mois (étape 12.1, demande du propriétaire :
« comme si c'est un docteur qui utilise l'application depuis longtemps »). Données 100 % fictives.

Un seul cabinet, israélien, en hébreu (étapes 12.15c et 13.3 : produit vendu en Israël seulement, le cabinet parisien
d'avant est supprimé) : ses données sont dans `app/demo_cabinet_il.py`, le remplissage est ici.

Utilisée par `python -m tools.demo` (base séparée `demo.db`, IA simulée) et `tools.presentation` (captures des PDF
de vente), jamais par la vraie base. Tout est daté par rapport au moment du remplissage : l'agenda est toujours celui
de la semaine en cours. `remplir` ne fait rien si le compte de démo existe déjà (remise à zéro :
`python -m tools.demo --reset`).

La petite démo de `app/demo.py` reste celle de la démo publique (`DEMO_MODE`).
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
    """PDF d'un document reçu : une ligne de droite à gauche (hébreu) est écrite à droite, dans l'ordre d'affichage,
    avec la police qui a l'hébreu ; les autres (résultats en lettres latines) en Helvetica, à gauche."""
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
    """Crée le cabinet de démo (une seule fois)."""
    if db.scalar(select(Doctor).where(Doctor.email == DEMO_EMAIL)):
        return
    fuseau = FUSEAU
    maintenant = agenda.maintenant(fuseau)

    def instant(jours: int, heure: int, minute: int = 0, ouvre: bool = False) -> datetime:
        """Heure du cabinet, il y a `jours` jours (négatif : dans le futur), en UTC (comme en base). `ouvre` : un jour
        fermé devient le jour ouvert d'avant (passé) ou d'après (futur) ; aujourd'hui ne bouge jamais."""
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

    # Consultation sans enregistrement (étapes 12.4 et 17.4) : la patiente a préféré ne pas être enregistrée.
    nom, jours, heure, notes, motif, symptomes, diagnostic = israel.MANUELLE
    _manuelle(db, patients[nom], instant(jours, heure, ouvre=True), notes, motif, symptomes, diagnostic)

    # Consultation corrigée après validation (étape 12.5) : l'IA avait mal entendu une dose.
    nom, debut_motif, corrige, raison = israel.CORRECTION
    fautive = next(c for c in db.query(Consultation).filter(Consultation.patient_id == patients[nom].id)
                   if c.compte_rendu["motif_consultation"].startswith(debut_motif))
    quand = fautive.validated_at + timedelta(days=2)
    fautive.versions = [{"remplacee_le": quand.isoformat(), "raison": raison, "compte_rendu": fautive.compte_rendu,
                         "ordonnance": fautive.ordonnance, "transcription": fautive.transcription}]
    fautive.ordonnance, fautive.modifiee_le = {**fautive.ordonnance, "medicaments": [corrige]}, quand

    # Consultation archivée à part (étape 12.13) : la plus ancienne de ce même patient, retirée de sa fiche il y a un
    # mois ; elle se lit dans les archives et se restaure seule.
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
            continue  # jour fermé reporté sur un créneau déjà pris : jamais deux rendez-vous en même temps
        occupes.append((debut, fin))
        db.add(RendezVous(doctor_id=doc.id, patient_id=p.id if p else None, nom_libre=None if p else qui,
                          debut=debut, duree_minutes=duree, motif=motif, created_at=instant(max(-jours, 0) + 7, 18)))
    for nom, texte, echeance, faite in israel.TACHES:  # jamais un jour fermé non plus (étape 12.15d2)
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
        if d["patient"] == destinataire:  # résultats annoncés au patient (étape 11.13), message lié au document
            texte = resultats.rediger(p, doc, examen, "a_revoir", conseil)
            m = sms.envoyer_sms(db, doc, p, texte, "resultats", document_id=f.id)
            m.created_at = instant(d["il_y_a"] - 1, 14)

    # Rappels déjà partis la veille des rendez-vous passés, puis ceux des prochaines 24 heures (étape 11.12).
    db.flush()
    for rdv in db.scalars(select(RendezVous).where(RendezVous.patient_id.is_not(None),
                                                   RendezVous.debut < maintenant.astimezone(UTC))):
        veille = rdv.debut - timedelta(hours=23)
        try:
            m = sms.envoyer_sms(db, doc, rdv.patient, rappels.texte_rappel(rdv, doc, rdv.patient, veille), "rappel_rdv")
        except sms.EnvoiRefuse:
            continue
        m.created_at, rdv.rappel_pour = veille, rdv.debut
    # Espace patient (17.9e) : ouvert pour une patiente, avec un message au cabinet et une question à Jarvis.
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
    """Langue de ce que dit le patient, d'après son écriture ; en lettres latines : `latine`."""
    for c in texte:
        if 0x590 <= ord(c) <= 0x5FF:
            return "he"
        if 0x600 <= ord(c) <= 0x6FF:
            return "ar"
        if 0x400 <= ord(c) <= 0x4FF:
            return "ru"
    return latine


def _manuelle(db, p, debut, notes, motif, symptomes, diagnostic) -> Consultation:
    """Consultation sans enregistrement (étapes 12.4 et 17.4) : notes et compte-rendu écrits par le médecin."""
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
