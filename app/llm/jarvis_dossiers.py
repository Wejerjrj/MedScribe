"""Ce que font les outils de Jarvis sur les dossiers : patients, dossier, consultations, ordonnance, compléments, résumé,
patientèle, message de résultats."""

import copy
import re
from datetime import UTC, datetime, timedelta

from app import audit, doublons
from app.database import en_utc
from app.i18n import t as traduire
from app.langues import NOMS_POUR_JARVIS
from app.llm.contexte import _norm, de, dossier_medical, identite_patient
from app.llm.jarvis_outils import _extrait, _ResultatOutil
from app.routers.medicaments import (
    PROVENANCES,
    contient_molecules,
    est_medicament_valide,
    marque_etrangere,
    molecules_du_nom,
    nom_molecule,
)

HISTORIQUE_MAX = 50  # consultations relues au plus par question sur le passé : coût borné même après des années de suivi


def _resume_consultation(c) -> str:
    """Résumé compact d'une consultation validée pour l'historique (sans la transcription : moins de tokens)."""
    cr, od = c.compte_rendu or {}, c.ordonnance or {}
    date = (c.validated_at or c.created_at).strftime("%d/%m/%Y")
    traitements = "; ".join(f"{m.get('nom', '')} ({m.get('posologie', '')})" for m in od.get("medicaments", []))
    lignes = [
        f"Consultation du {date} (n°{c.id})",
        f"Motif : {cr.get('motif_consultation') or 'non renseigné'}",
        f"Symptômes : {', '.join(cr.get('symptomes', [])) or 'aucun'}",
        f"Examen clinique : {', '.join(cr.get('examen_clinique', [])) or 'aucun'}",
        *(f"{nom} : {v:g} {unite}" for cle, nom, unite in (("poids_kg", "Poids", "kg"), ("taille_cm", "Taille", "cm"))
          if isinstance(v := (cr.get("mesures") or {}).get(cle), int | float)),
        f"Diagnostic : {cr.get('diagnostic_presume') or 'non renseigné'}",
        f"Traitement : {traitements or 'aucun'}",
        f"Examens : {', '.join(od.get('examens_a_realiser', [])) or 'aucun'}",
        f"Recommandations : {od.get('recommandations_generales') or 'aucune'}",  # 17.8
    ]
    # Informations apprises après la consultation (résultats d'examens...) : souvent la réponse à la question posée.
    lignes += [f"Complément du {datetime.fromisoformat(x['date']).strftime('%d/%m/%Y')} : {x['texte']}"
               for x in c.complements or []]
    return "\n".join(lignes)


TRANSCRIPTION_JARVIS_MAX = 40_000  # caractères (~1 h de parole) : coût borné, la fin coupée est signalée (17.8)


def _lire_consultation(args: dict, db, doctor_id: int) -> "_ResultatOutil":
    """Étape 17.8 : une consultation en entier, transcription comprise (seule source du « mot pour mot »). Lecture
    seule ; même réponse pour un numéro inconnu, d'un autre médecin ou archivé (les archives sont à Zikaron)."""
    from app.models import Consultation, Patient

    c = (db.query(Consultation).join(Patient, Consultation.patient_id == Patient.id)
         .filter(Consultation.id == args.get("consultation_id"), Patient.doctor_id == doctor_id,
                 Patient.archived_at.is_(None), Consultation.archived_at.is_(None)).first())
    if c is None:
        return _ResultatOutil("Consultation introuvable dans les dossiers de ce médecin.", erreur=True)
    if c.status in ("processing", "error"):
        return _ResultatOutil("Cette consultation n'est pas encore rédigée (analyse en cours ou en échec).", erreur=True)
    lignes = [f"Patient : {identite_patient(c.patient)} (ID {c.patient.id})."]
    if c.status != "validated":
        lignes.append("BROUILLON NON VALIDÉ : rédigé par l'IA, pas encore relu par le médecin ; il peut contenir des "
                      "erreurs.")
    lignes.append(_resume_consultation(c))
    if c.modifiee_le:
        lignes.append(f"Corrigée après validation le {c.modifiee_le:%d/%m/%Y} (l'ancienne version est gardée).")
    if c.langue_source:
        lignes.append(f"Langue parlée : {c.langue_source}")
    texte = c.transcription or ""
    if len(texte) > TRANSCRIPTION_JARVIS_MAX:
        texte = (texte[:TRANSCRIPTION_JARVIS_MAX]
                 + f"\n[… transcription coupée : {len(c.transcription) - TRANSCRIPTION_JARVIS_MAX} caractères de plus]")
    titre = ("Notes du médecin (consultation sans enregistrement)" if c.source == "manuel"
             else "Transcription (mot pour mot)")
    lignes.append(f"{titre} :\n{texte or 'vide'}")
    audit.log(db, doctor_id, "jarvis_lecture_consultation", "consultation", c.id)
    db.commit()
    return _ResultatOutil("\n".join(lignes))


def _creer_patient(args: dict, db, doctor_id: int) -> _ResultatOutil:
    """Nouveau dossier demandé à Jarvis : mêmes contrôles que le formulaire (PatientIn), et un homonyme du cabinet bloque
    la création tant que le médecin n'a pas confirmé qu'il s'agit d'une autre personne (pas de dossier en double)."""
    from pydantic import ValidationError

    from app.models import Doctor, Patient
    from app.routers.patients import creer_patient
    from app.schemas import PatientIn

    champs = {k: (args.get(k) or "").strip() or None
              for k in ("nom", "prenom", "date_naissance", "sexe", "allergies", "antecedents", "traitements_fond")}
    try:
        donnees = PatientIn(**champs)
    except ValidationError as e:
        details = "; ".join(f"{'.'.join(map(str, err['loc']))} : {err['msg']}" for err in e.errors())
        return _ResultatOutil(f"Dossier non créé, données invalides : {details}.", erreur=True)
    if not args.get("confirmer_homonyme"):
        memes = [p for p in db.query(Patient).filter(Patient.doctor_id == doctor_id, Patient.archived_at.is_(None),
                                                     Patient.nom.ilike(donnees.nom))
                 if p.nom.casefold() == donnees.nom.casefold() and p.prenom.casefold() == donnees.prenom.casefold()]
        if memes:
            liste = ", ".join(f"{identite_patient(p)} (ID {p.id})" for p in memes)
            return _ResultatOutil(f"Aucun dossier créé : un patient du même nom existe déjà ({liste}). Demande au "
                                  "médecin s'il s'agit de la même personne ; s'il confirme que c'est une autre "
                                  "personne, rappelle creer_patient avec confirmer_homonyme=true.")
    p = creer_patient(db, db.get(Doctor, doctor_id), donnees, action="jarvis_creer_patient")
    db.commit()
    return _ResultatOutil(f"Dossier créé : {identite_patient(p)} (ID {p.id}). {dossier_medical(p)}".strip(),
                          action={"action": "creer_patient",
                                  "payload": {"patient_id": p.id, "nom": p.nom, "prenom": p.prenom}})


TEXTES_MEDICAUX = {"allergies": "Allergies", "antecedents": "Antécédents", "traitements_fond": "Traitements de fond"}


LIBELLES_DOSSIER = {**TEXTES_MEDICAUX, "poids_kg": "Poids (kg)", "taille_cm": "Taille (cm)",
                    "groupe_sanguin": "Groupe sanguin", "medecin_traitant": "Médecin traitant", "telephone": "Téléphone",
                    "adresse": "Adresse"}


# Les mêmes champs, pour l'affichage au médecin dans sa langue (clés des dictionnaires de l'interface, étape 11.8g-4).
LIBELLES_AFFICHES = {"allergies": "dossier.allergies", "antecedents": "dossier.antecedents",
                     "traitements_fond": "dossier.traitements", "poids_kg": "dossier.poids", "taille_cm": "dossier.taille",
                     "groupe_sanguin": "dossier.groupe", "medecin_traitant": "dossier.medecin_traitant",
                     "telephone": "dossier.telephone", "adresse": "dossier.adresse"}


def _modifier_dossier(args: dict, db, doctor_id: int, patient) -> _ResultatOutil:
    """Dossier permanent : « ajouter » complète un texte médical sans rien effacer ; le remplacer (donc retirer ou
    effacer une allergie, un antécédent, un traitement) est seulement PROPOSÉ au médecin, qui confirme dans
    l'interface (PATCH /api/patients/{id}/dossier). Les autres champs sont mis à jour directement."""
    from pydantic import ValidationError

    from app.routers.patients import valeur_validee
    from app.schemas import CHAMPS_DOSSIER

    champ, operation, valeur = args.get("champ"), args.get("operation"), (args.get("valeur") or "").strip()
    if champ not in CHAMPS_DOSSIER:
        return _ResultatOutil(f"Champ non modifiable par Jarvis : {champ}.", erreur=True)
    libelle, nom_complet = LIBELLES_DOSSIER[champ], f"{patient.prenom} {patient.nom}"
    actuel = getattr(patient, champ)

    if champ in TEXTES_MEDICAUX and operation == "remplacer":
        apres = valeur or None
        if apres == actuel:
            return _ResultatOutil(f"Aucun changement : « {libelle} » contient déjà cette valeur.")
        audit.log(db, doctor_id, "jarvis_propose_modif_dossier", "patient", patient.id)
        db.commit()
        libelle_affiche = traduire(LIBELLES_AFFICHES[champ])  # dans la langue du médecin (11.8g-4)
        return _ResultatOutil("Confirmation demandée au médecin.", fin={
            "status": "confirmation", "action": "modifier_dossier",
            "reply": traduire("serveur.jarvis_confirmer_modif", libelle=libelle_affiche, patient=nom_complet),
            "payload": {"patient_id": patient.id, "patient": nom_complet, "champ": champ, "libelle": libelle_affiche,
                        "avant": actuel, "apres": apres}})

    if champ in TEXTES_MEDICAUX:  # ajouter
        if not valeur:
            return _ResultatOutil("Rien à ajouter.", erreur=True)
        if valeur.casefold() in (actuel or "").casefold():
            return _ResultatOutil(f"Déjà noté dans « {libelle} » : {actuel}. Rien n'a été modifié.")
        nouveau = f"{actuel} ; {valeur}" if actuel else valeur
    elif operation != "remplacer":
        return _ResultatOutil(f"Pour « {libelle} », utilise l'opération « remplacer ».", erreur=True)
    elif champ in ("poids_kg", "taille_cm") and valeur:
        nombre = re.search(r"\d+(?:[.,]\d+)?", valeur)
        if not nombre:
            return _ResultatOutil(f"Valeur invalide pour « {libelle} » : {valeur}.", erreur=True)
        nouveau = float(nombre.group().replace(",", "."))
    elif champ == "telephone" and valeur and not valeur.startswith(("+", "00")):
        # Étape 11.5 : sans indicatif, le pays serait deviné (« 054-412-3456 » est aussi un numéro français valide).
        return _ResultatOutil("Numéro sans indicatif du pays : rien n'a été modifié. Écris-le avec l'indicatif "
                              "(+972 pour Israël, +33 pour la France...) ; si le médecin ne l'a pas précisé, "
                              "demande-lui le pays, ne le devine jamais.", erreur=True)
    else:
        nouveau = valeur
    try:
        setattr(patient, champ, valeur_validee(patient, champ, nouveau))
    except ValidationError as e:
        return _ResultatOutil(f"Valeur invalide pour « {libelle} » : " + "; ".join(err["msg"] for err in e.errors()),
                              erreur=True)
    audit.log(db, doctor_id, "jarvis_modifier_dossier", "patient", patient.id)
    db.commit()
    return _ResultatOutil(f"Dossier {de(nom_complet)} mis à jour. {libelle} : {getattr(patient, champ)}.",
                          action={"action": "modifier_dossier", "payload": {"patient_id": patient.id, "champ": champ}})


def _ouvrir_page(args: dict, db, doctor_id: int) -> _ResultatOutil:
    """Étape 10.5 : l'adresse de la page est construite ICI, à partir d'identifiants vérifiés (patient de ce médecin,
    non archivé ; consultation de ce patient) : Jarvis ne fournit jamais d'adresse lui-même."""
    from datetime import date as Date

    from app.models import Consultation, Patient

    cible = args.get("cible")
    if cible in ("accueil", "compte"):
        adresse, texte = ("#/", "Accueil affiché.") if cible == "accueil" else ("#/securite", "« Mon compte » affiché.")
    elif cible == "agenda":
        jour = (args.get("date") or "").strip()
        if not jour:
            adresse, texte = "#/agenda", "Agenda du mois affiché."
        else:
            try:
                d = Date.fromisoformat(jour) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", jour) else None
            except ValueError:
                d = None
            if d is None:
                return _ResultatOutil(f"Date invalide : « {jour} » (format attendu AAAA-MM-JJ).", erreur=True)
            adresse, texte = f"#/agenda/{d:%Y-%m}/{d:%Y-%m-%d}", f"Agenda affiché au {d:%d/%m/%Y}."
    elif cible in ("dossier", "consultation"):
        patient = db.query(Patient).filter(Patient.id == args.get("patient_id"), Patient.doctor_id == doctor_id,
                                           Patient.archived_at.is_(None)).first()
        if patient is None:
            return _ResultatOutil("Patient introuvable dans les dossiers de ce médecin.", erreur=True)
        qui = f"{patient.prenom} {patient.nom}"
        if cible == "dossier":
            adresse, texte = f"#/p/{patient.id}", f"Dossier {de(qui)} affiché."
        else:
            visibles = db.query(Consultation).filter(Consultation.patient_id == patient.id,
                                                     Consultation.archived_at.is_(None))
            cid = args.get("consultation_id") or 0
            c = (visibles.filter(Consultation.id == cid).first() if cid
                 else visibles.order_by(Consultation.created_at.desc(), Consultation.id.desc()).first())
            if c is None:
                return _ResultatOutil(f"Aucune consultation {'n°' + str(cid) + ' ' if cid else ''}dans le dossier "
                                      f"{de(qui)}.", erreur=True)
            adresse, texte = f"#/c/{c.id}", f"Consultation du {c.created_at:%d/%m/%Y} {de(qui)} affichée."
    else:
        return _ResultatOutil(f"Page inconnue : {cible}.", erreur=True)
    return _ResultatOutil(texte, action={"action": "ouvrir_page", "payload": {"hash": adresse}})


def _ajouter_complement(args: dict, db, doctor_id: int, patient) -> _ResultatOutil:
    """Étape 10.4 : complément daté sur une consultation validée du patient (mêmes règles que le bouton du médecin)."""
    from app.models import Consultation
    from app.routers.consultations import ajouter_complement

    texte = (args.get("texte") or "").strip()
    if not texte or len(texte) > 4000:
        return _ResultatOutil("Le complément doit contenir entre 1 et 4 000 caractères.", erreur=True)
    visibles = db.query(Consultation).filter(Consultation.patient_id == patient.id, Consultation.archived_at.is_(None))
    cid = args.get("consultation_id") or 0
    if cid:
        c = visibles.filter(Consultation.id == cid).first()
        if c is None:
            return _ResultatOutil(f"Consultation n°{cid} introuvable dans le dossier de ce patient.", erreur=True)
    else:
        c = visibles.filter(Consultation.status == "validated").order_by(Consultation.validated_at.desc(),
                                                                        Consultation.id.desc()).first()
        if c is None:
            return _ResultatOutil("Ce patient n'a aucune consultation validée : un brouillon se modifie directement.",
                                  erreur=True)
    erreur = ajouter_complement(c, texte)
    if erreur:
        return _ResultatOutil(erreur, erreur=True)
    audit.log(db, doctor_id, "jarvis_complement", "consultation", c.id)
    db.commit()
    quand, qui = (c.validated_at or c.created_at).strftime("%d/%m/%Y"), f"{patient.prenom} {patient.nom}"
    return _ResultatOutil(f"Complément ajouté à la consultation du {quand} (n°{c.id}) {de(qui)}.",
                          action={"action": "ajouter_complement",
                                  "payload": {"patient_id": patient.id, "consultation_id": c.id, "texte": texte}})


def _renouveler_ordonnance(args: dict, db, doctor_id: int, patient) -> _ResultatOutil:
    """Étape 19.1b : même règle que le bouton « Renouveler l'ordonnance » (19.1) ; le brouillon est affiché au médecin,
    qui le relit et le valide lui-même."""
    from app.i18n import ErreurApi
    from app.models import Consultation, Doctor
    from app.routers.consultations import renouvellement

    validees = (db.query(Consultation)
                .filter(Consultation.patient_id == patient.id, Consultation.archived_at.is_(None),
                        Consultation.status == "validated")
                .order_by(Consultation.validated_at.desc(), Consultation.id.desc()))
    cid = args.get("consultation_id") or 0
    if cid:
        origine = validees.filter(Consultation.id == cid).first()
        if origine is None:
            return _ResultatOutil(f"Consultation validée n°{cid} introuvable dans le dossier de ce patient.", erreur=True)
    else:
        origine = next((c for c in validees.limit(HISTORIQUE_MAX) if (c.ordonnance or {}).get("medicaments")), None)
        if origine is None:
            return _ResultatOutil("Ce patient n'a aucune consultation validée avec des médicaments à renouveler.",
                                  erreur=True)
    try:
        c = renouvellement(db, db.get(Doctor, doctor_id), origine)
    except ErreurApi as e:
        return _ResultatOutil(e.detail, erreur=True)
    db.commit()
    quand = (origine.validated_at or origine.created_at).strftime("%d/%m/%Y")
    liste = " ; ".join(f"{m['nom']} ({m['posologie'] or 'posologie à préciser'})" for m in c.ordonnance["medicaments"])
    alertes = "".join(f" Attention : {a}" for a in c.warnings or [])
    return _ResultatOutil(f"Brouillon de renouvellement créé {de(patient.prenom + ' ' + patient.nom)} à partir de la "
                          f"consultation du {quand} (n°{origine.id}), affiché au médecin : {liste}. Le médecin doit le "
                          f"relire et le valider lui-même.{alertes}",
                          action={"action": "ouvrir_page", "payload": {"hash": f"#/c/{c.id}"}})


OUTILS_ORDONNANCE = ("retirer_medicament", "modifier_medicament", "modifier_examens", "ecrire_recommandations")


EXAMENS_MAX, RECOMMANDATIONS_MAX = 30, 4000  # mêmes bornes que le schéma Ordonnance


def _trouver(liste: list[str], cible: str) -> tuple[int | None, str | None]:
    """Position de l'unique élément qui contient `cible` (sans accents ni majuscules) ; sinon (None, message)."""
    trouves = [i for i, texte in enumerate(liste) if _norm(cible) and _norm(cible) in _norm(texte)]
    if len(trouves) == 1:
        return trouves[0], None
    actuels = ", ".join(f"« {t} »" for t in liste) or "aucun"
    if not trouves:
        return None, f"« {cible} » ne figure pas sur l'ordonnance (actuellement : {actuels})."
    return None, (f"Plusieurs éléments correspondent à « {cible} » : {', '.join(f'« {liste[i]} »' for i in trouves)}. "
                  "Demande au médecin lequel.")


def _alerte_doublon(medicaments: list[dict], nom: str, propose: bool = False) -> str:
    """Étape 12.10c : le médicament que Jarvis vient d'écrire contient une molécule déjà sur l'ordonnance. L'écriture
    est faite (le médecin l'a demandée) ; le résultat de l'outil le dit, pour que Jarvis prévienne le médecin.
    `propose` (étape 12.10d) : le médicament n'est qu'une proposition, le doublon se dit dans la question."""
    debut = " ATTENTION, si le médecin accepte : " if propose else " ATTENTION : "
    phrases = []
    for d in doublons.doublons(medicaments):
        if nom not in d.noms:
            continue
        if d.total_mg is None:
            fin = ("Dis-le-lui dans ta question." if propose else
                   "Préviens clairement le médecin, demande-lui de vérifier la dose totale et propose de retirer l'un "
                   "des deux.")
            phrases.append(f"{debut}{d.molecule} en double sur l'ordonnance ({doublons.noms_lies(d)}) ; dose totale "
                           f"par jour impossible à calculer. {fin}")
        else:
            fin = ("Dis-le-lui dans ta question." if propose else
                   "Préviens clairement le médecin et propose de retirer l'un des deux.")
            phrases.append(f"{debut}{d.molecule} en double sur l'ordonnance ({doublons.noms_lies(d)}), jusqu'à "
                           f"{doublons.ecrire_dose(d.total_mg, 'fr')} par jour au total. {fin}")
    return "".join(phrases)


def _refus_medicament(nom: str, posologie: str, autres: list[dict]) -> _ResultatOutil:
    """Médicament absent du registre israélien : rien n'est écrit. Étape 12.10d : une marque d'un autre pays
    (« Doliprane ») n'est jamais remplacée sans l'accord du médecin ; le résultat donne à Jarvis la molécule à lui
    proposer à la même dose et le doublon qu'elle créerait avec le reste de l'ordonnance (`autres`)."""
    marque = marque_etrangere(nom)
    if marque is None:
        return _ResultatOutil(f"Le médicament « {nom} » n'existe pas dans le registre israélien des médicaments : "
                              "demande au médecin de vérifier le nom.", erreur=True)
    texte = (f"Rien n'a été écrit : « {nom} » n'est pas dans le registre israélien des médicaments (base officielle "
             f"du ministère de la Santé) ; c'est {PROVENANCES[marque.pays]}")
    if not marque.molecules:
        origine = ", ".join(marque.origine) or "inconnue"
        return _ResultatOutil(f"{texte}, dont la molécule ({origine}) n'a aucun équivalent dans ce registre. Dis-le "
                              "au médecin et demande-lui ce qu'il veut prescrire à la place.", erreur=True)
    if len(marque.molecules) > 1:
        return _ResultatOutil(f"{texte} (molécules : {', '.join(marque.molecules)}). Ne mets rien à sa place sans "
                              "l'accord du médecin : propose-lui ces molécules et demande-lui sous quel nom et à quelle "
                              "dose les prescrire.", erreur=True)
    dose = re.search(r"\d.*", nom)
    proposition = f"{marque.molecules[0]} {dose.group()}" if dose else marque.molecules[0]
    return _ResultatOutil(
        f"{texte} (molécule : {marque.molecules[0]}). Ne mets rien à sa place sans l'accord du médecin : propose-lui "
        f"« {proposition} » (même molécule, même dose) et attends sa réponse."
        + _alerte_doublon([*autres, {"nom": proposition, "posologie": posologie}], proposition, propose=True),
        erreur=True)


def _modifier_ordonnance(nom: str, args: dict, c, patient) -> _ResultatOutil:
    """Ordonnance du brouillon (étape 10.3). Copie profonde : sinon SQLAlchemy ne voit pas le changement."""
    od = copy.deepcopy(c.ordonnance or {})
    meds = od.setdefault("medicaments", [])
    examens = od.setdefault("examens_a_realiser", [])
    qui = f"{patient.prenom} {patient.nom}"
    payload = {"patient_id": patient.id}

    if nom in ("retirer_medicament", "modifier_medicament"):
        i, probleme = _trouver([m.get("nom", "") for m in meds], args.get("nom" if nom == "retirer_medicament"
                                                                           else "nom_actuel", "").strip())
        if probleme:
            return _ResultatOutil(probleme, erreur=True)
        if nom == "retirer_medicament":
            retire = meds.pop(i)
            texte, payload = f"{retire['nom']} retiré de l'ordonnance {de(qui)}.", {**payload, "nom": retire["nom"]}
        else:
            nouveau_nom = args.get("nouveau_nom", "").strip()
            posologie = args.get("nouvelle_posologie", "").strip()
            if not nouveau_nom and not posologie:
                return _ResultatOutil("Rien à modifier : indique un nouveau médicament ou une nouvelle posologie.",
                                      erreur=True)
            if nouveau_nom and not est_medicament_valide(nouveau_nom):
                return _refus_medicament(nouveau_nom, posologie or meds[i].get("posologie", ""),
                                         meds[:i] + meds[i + 1:])
            ancien = meds[i]["nom"]
            meds[i] = {"nom": nouveau_nom or ancien, "posologie": posologie or meds[i].get("posologie", "")}
            texte = (f"Ordonnance {de(qui)} : {ancien} → {meds[i]['nom']} ({meds[i]['posologie']})."
                     + _alerte_doublon(meds, meds[i]["nom"]))
            payload = {**payload, "ancien": ancien, "nom": meds[i]["nom"], "posologie": meds[i]["posologie"]}

    elif nom == "modifier_examens":
        retires = []
        for cible in (x.strip() for x in args.get("retirer", []) if x.strip()):
            i, probleme = _trouver(examens, cible)
            if probleme:  # tout ou rien : aucun ajout si un retrait est impossible
                return _ResultatOutil(f"Rien n'a été modifié : {probleme}", erreur=True)
            retires.append(examens.pop(i))
        ajoutes = []
        for examen in (x.strip() for x in args.get("ajouter", []) if x.strip()):
            if not any(_norm(examen) == _norm(e) for e in examens):
                examens.append(examen)
                ajoutes.append(examen)
        if len(examens) > EXAMENS_MAX:
            return _ResultatOutil(f"Rien n'a été modifié : {EXAMENS_MAX} examens au plus par ordonnance.", erreur=True)
        texte = f"Examens {de(qui)} : {', '.join(examens) or 'aucun'}."
        payload = {**payload, "ajoutes": ajoutes, "retires": retires}

    else:  # ecrire_recommandations
        nouveau = args.get("texte", "").strip()
        actuel = od.get("recommandations_generales") or ""
        final = f"{actuel}\n{nouveau}" if args.get("operation") == "ajouter" and actuel and nouveau else (
            nouveau if args.get("operation") == "remplacer" or not actuel else actuel)
        if len(final) > RECOMMANDATIONS_MAX:
            return _ResultatOutil(f"Recommandations trop longues ({RECOMMANDATIONS_MAX} caractères au plus).", erreur=True)
        od["recommandations_generales"] = final
        texte, payload = f"Recommandations {de(qui)} mises à jour.", {**payload, "texte": final}

    c.ordonnance = od
    return _ResultatOutil(texte, action={"action": nom, "payload": payload})


def _resume_patient(db, doctor_id: int, patient, fuseau) -> _ResultatOutil:
    """Étape 10.7 : tout ce qu'il faut savoir avant de voir le patient, en un texte compact (Jarvis le résume)."""
    from app.models import Consultation
    from app.routers.agenda import JOURS, MOIS, rdv_a_venir, rdv_out

    aujourd_hui = datetime.now(fuseau).date()
    identite = identite_patient(patient)
    if patient.date_naissance:
        dn = patient.date_naissance
        identite += f", {aujourd_hui.year - dn.year - ((aujourd_hui.month, aujourd_hui.day) < (dn.month, dn.day))} ans"
    lignes = [f"Patient : {identite}, {({'F': 'Femme', 'M': 'Homme'}).get(patient.sexe or '', 'sexe non renseigné')}."]
    mesures = [f"{v:g} {u}" for v, u in ((patient.poids_kg, "kg"), (patient.taille_cm, "cm")) if v]
    lignes.append("Dossier : " + (dossier_medical(patient) or "allergies, antécédents et traitements de fond non "
                                                               "renseignés.")
                  + (f" Poids / taille : {', '.join(mesures)}." if mesures else ""))

    visibles = db.query(Consultation).filter(Consultation.patient_id == patient.id, Consultation.archived_at.is_(None))
    validees = (visibles.filter(Consultation.status == "validated")
                .order_by(Consultation.validated_at.desc(), Consultation.id.desc()).limit(3).all())
    if validees:
        lignes.append(f"{len(validees)} dernière(s) consultation(s) validée(s), la plus récente d'abord :")
        lignes += ["- " + _resume_consultation(c).replace("\n", "\n  ") for c in validees]
    else:
        lignes.append("Aucune consultation validée.")
    from app import documents

    lignes.append(documents.bloc_jarvis(documents.valides(patient), 3))  # étape 11.10b

    suspens = [f"- Brouillon non validé du {c.created_at:%d/%m/%Y} (n°{c.id}) : "
               f"{(c.compte_rendu or {}).get('motif_consultation') or 'sans motif'}"
               for c in visibles.filter(Consultation.status.in_(("draft", "processing")))
               .order_by(Consultation.created_at.desc()).all()]
    if validees and (validees[0].ordonnance or {}).get("examens_a_realiser"):
        derniere = validees[0]
        quand = derniere.validated_at or derniere.created_at
        suspens.append(f"- Examens demandés lors de la consultation du {quand:%d/%m/%Y} : "
                       + ", ".join(derniere.ordonnance["examens_a_realiser"]))
    a_relire = documents.nombre_a_relire(patient)
    if a_relire:  # leur contenu n'est pas donné : pas encore vérifié par le médecin
        s = "s" if a_relire > 1 else ""
        suspens.append(f"- {a_relire} document{s} reçu{s} à relire (pas encore validé{s} par le médecin)")
    from app.models import Tache
    from app.routers.taches import visibles as taches_visibles

    suspens += [f"- Tâche à faire (échéance {t.echeance:%d/%m/%Y}) : {t.texte}" for t in db.scalars(
        taches_visibles(doctor_id).where(Tache.patient_id == patient.id, Tache.faite_le.is_(None))
        .order_by(Tache.echeance).limit(5))]
    prochains = rdv_a_venir(db, doctor_id, patient.id, fuseau, limite=1)
    if prochains:
        r = rdv_out(prochains[0], fuseau)
        d = r.debut
        suspens.append(f"- Prochain rendez-vous : {JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]} {d.year} à "
                       f"{d:%H:%M} ({r.motif or 'sans motif'})")
    else:
        suspens.append("- Aucun rendez-vous à venir.")
    # SMS envoyés par le médecin (17.8) ; jamais les rappels automatiques, qu'il ne voit pas non plus (12.2).
    from app.models import Message

    sms = (db.query(Message).filter(Message.patient_id == patient.id, Message.doctor_id == doctor_id,
                                    Message.type != "rappel_rdv")
           .order_by(Message.created_at.desc(), Message.id.desc()).limit(3).all())
    if sms:
        lignes.append("Derniers SMS envoyés au patient :")
        lignes += [f"- {m.created_at:%d/%m/%Y} ({m.statut}) : {m.texte}" for m in sms]
    lignes += ["En suspens :", *suspens]
    audit.log(db, doctor_id, "jarvis_resume_patient", "patient", patient.id)
    db.commit()
    return _ResultatOutil("\n".join(lignes))


PATIENTELE_MAX = 30  # patients renvoyés à Claude au plus (coût borné)


_SOURCES = {"allergies": ("allergies",), "antecedents": ("antecedents",),
            "traitements": ("traitements_fond", "medicaments"), "diagnostics": ("diagnostic",),
            "documents": ("documents",),
            "tout": ("allergies", "antecedents", "traitements_fond", "medicaments", "diagnostic", "documents")}


def _rechercher_patientele(args: dict, db, doctor_id: int, fuseau) -> _ResultatOutil:
    """Étape 10.8 : les données médicales sont chiffrées en base, donc le serveur déchiffre les dossiers DU médecin et
    cherche dedans. Seuls comptent les dossiers permanents et les consultations VALIDÉES (jamais un brouillon), hors
    archives. Claude reçoit une liste compacte (où le terme figure), pas les dossiers."""

    from sqlalchemy import func

    from app.models import Consultation, Patient

    terme = (args.get("terme") or "").strip()
    sources = _SOURCES.get(args.get("champ") or "tout", _SOURCES["tout"])
    jours = args.get("sans_visite_depuis_jours") or 0
    if not isinstance(jours, int) or jours < 0:
        return _ResultatOutil("sans_visite_depuis_jours doit être un nombre de jours positif (0 = pas de filtre).",
                              erreur=True)
    if not _norm(terme) and not jours:
        return _ResultatOutil("Donne un terme à chercher, une durée sans visite, ou les deux.", erreur=True)

    patients = db.query(Patient).filter(Patient.doctor_id == doctor_id, Patient.archived_at.is_(None)).all()
    ids = [p.id for p in patients]
    validees = (Consultation.patient_id.in_(ids), Consultation.status == "validated", Consultation.archived_at.is_(None))
    derniere = dict(db.query(Consultation.patient_id, func.max(Consultation.created_at))
                    .filter(*validees).group_by(Consultation.patient_id).all()) if ids else {}

    def date_locale(d) -> str:
        return en_utc(d).astimezone(fuseau).strftime("%d/%m/%Y")

    if jours:
        limite = datetime.now(UTC) - timedelta(days=jours)
        # Jamais vu en consultation validée : pas « perdu de vue » (nouveau dossier, ou suivi ailleurs).
        patients = [p for p in patients if p.id in derniere
                    and en_utc(derniere[p.id]) < limite]

    trouves: dict[int, list[str]] = {}
    # Étape 13.6a2b : un médicament se cherche aussi par ses molécules (« metformine » → Metformin, Glucophage).
    molecules = molecules_du_nom(terme)
    if _norm(terme):
        cherche = f" {_norm(terme)} "

        def contient(texte) -> bool:
            return bool(texte) and (cherche.strip() in f" {_norm(texte)} " or contient_molecules(texte, molecules))

        for p in patients:
            for champ, libelle in (("allergies", "allergies"), ("antecedents", "antécédents"),
                                   ("traitements_fond", "traitements de fond")):
                valeur = getattr(p, champ)
                if champ in sources and contient(valeur):
                    trouves.setdefault(p.id, []).append(f"{libelle} : {_extrait(valeur)}")
        if {"medicaments", "diagnostic"} & set(sources) and patients:
            dans = [p.id for p in patients]
            for c in (db.query(Consultation).filter(*validees, Consultation.patient_id.in_(dans))
                      .order_by(Consultation.created_at.desc())):
                quand = date_locale(c.created_at)
                if "medicaments" in sources:
                    for m in (c.ordonnance or {}).get("medicaments") or []:
                        if contient(m.get("nom")):
                            trouves.setdefault(c.patient_id, []).append(
                                f"ordonnance du {quand} : {_extrait(m['nom'] + ' ' + (m.get('posologie') or ''))}")
                diagnostic = (c.compte_rendu or {}).get("diagnostic_presume")
                if "diagnostic" in sources and contient(diagnostic):
                    trouves.setdefault(c.patient_id, []).append(f"diagnostic du {quand} : {_extrait(diagnostic)}")
        if "documents" in sources:  # étape 11.10b : documents reçus VALIDÉS seulement
            from app import documents

            for p in patients:
                for f in documents.valides(p):
                    a = f.analyse or {}
                    if any(contient(x) for x in (a.get("titre"), a.get("conclusion"), a.get("resume"),
                                                 *(r.get("nom") for r in a.get("resultats") or []))):
                        trouves.setdefault(p.id, []).append(
                            f"document du {documents.date_du_document(f):%d/%m/%Y} : {_extrait(a.get('titre') or f.nom)}")
        patients = [p for p in patients if p.id in trouves]

    if jours and not _norm(terme):  # « qui n'est pas venu » : les plus anciens d'abord
        patients.sort(key=lambda p: derniere[p.id])
    else:
        patients.sort(key=lambda p: (_norm(p.nom), _norm(p.prenom)))
    audit.log(db, doctor_id, "jarvis_recherche_patientele", "patient")
    db.commit()

    meme = ", même molécule : " + " + ".join(sorted(nom_molecule(m) for m in molecules)) if molecules else ""
    criteres = " et ".join(filter(None, [f"« {terme} » ({args.get('champ') or 'tout'}{meme})" if _norm(terme) else "",
                                         f"pas de consultation validée depuis {jours} jours" if jours else ""]))
    if not patients:
        return _ResultatOutil(f"Aucun patient trouvé pour : {criteres}.")
    retenus = patients[:PATIENTELE_MAX]
    lignes = [f"{len(patients)} patient{'s' if len(patients) > 1 else ''} trouvé{'s' if len(patients) > 1 else ''} "
              f"pour : {criteres}" + (f" ; voici les {len(retenus)} premiers (liste tronquée, dis-le au médecin)."
                                      if len(retenus) < len(patients) else ".")]
    for p in retenus:
        vu = f"dernière consultation le {date_locale(derniere[p.id])}" if p.id in derniere else "aucune consultation validée"
        details = trouves.get(p.id, [])[:3]
        lignes.append(f"- {p.prenom} {p.nom.upper()} (ID {p.id}), {vu}" + (" : " + " ; ".join(details) if details else ""))
    return _ResultatOutil("\n".join(lignes), action={"action": "resultats_patients", "payload": {
        "total": len(patients), "patients": [{"id": p.id, "nom": f"{p.prenom} {p.nom.upper()}"} for p in retenus]}})


def _preparer_message_resultats(args: dict, db, doctor_id: int, patient) -> _ResultatOutil:
    """Étape 11.13 : aperçu du message de résultats, montré au médecin qui l'envoie lui-même (jamais Jarvis)."""
    from app import resultats, sms
    from app.models import Doctor

    doctor = db.get(Doctor, doctor_id)
    attendue = resultats.langue_du_patient(patient, doctor)
    if args.get("langue") != attendue:
        return _ResultatOutil(f"La langue des messages de ce patient est {NOMS_POUR_JARVIS.get(attendue, attendue)} "
                              f"(« {attendue} ») : réécris examen et conseil dans cette langue et rappelle l'outil.",
                              erreur=True)
    try:
        sms.verifier_destinataire(patient, doctor)
    except sms.EnvoiRefuse as e:
        return _ResultatOutil(f"Message impossible : {e} Dis-le au médecin (il peut appeler le patient).", erreur=True)
    if not args.get("examen", "").strip():
        return _ResultatOutil("Indique l'examen dont les résultats sont arrivés.", erreur=True)
    if args.get("appreciation") == "a_revoir" and not args.get("conseil", "").strip():
        return _ResultatOutil("Résultats à revoir : il faut le conseil du médecin (ce qu'il aimerait) ; "
                              "demande-le-lui.", erreur=True)
    texte = resultats.rediger(patient, doctor, args["examen"], args["appreciation"], args.get("conseil", ""))
    audit.log(db, doctor_id, "jarvis_message_resultats", "patient", patient.id)
    db.commit()
    nom = f"{patient.prenom} {patient.nom.upper()}"
    return _ResultatOutil("Aperçu montré au médecin : il le relit et l'envoie lui-même.", fin={
        "status": "message_resultats", "action": "preparer_message_resultats",
        "reply": traduire("serveur.jarvis_message_pret", patient=nom),
        "payload": {"patient_id": patient.id, "patient": nom, "texte": texte, "langue": attendue,
                    "segments": sms.segments(texte)}})
