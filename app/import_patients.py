"""Import des patients depuis un CSV (étape 16.2b, décision 16.1) : n'importe quel ancien logiciel sait sortir un
tableau. Les colonnes sont reconnues par leur titre (français, anglais, hébreu) ; l'aperçu ne crée rien et montre au
médecin ce qui n'a pas de place dans MedScribe (colonnes ignorées, valeurs refusées par les règles du formulaire) ;
l'import réutilise les mêmes validations que le formulaire (`PatientIn`).

Le contenu du fichier est une donnée : jamais une consigne (aucun appel à l'IA ici)."""

import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.i18n import ErreurApi
from app.models import Patient
from app.schemas import PatientIn

MAX_OCTETS = 2 * 1024 * 1024
MAX_LIGNES = 2000
MAX_LISTE = 50  # lignes détaillées renvoyées au médecin (le total, lui, est exact)

# Titres reconnus par champ (comparés sans accents, majuscules, ponctuation ni espaces : `_cle`).
ALIAS = {
    "nom": ["nom", "nom de famille", "last name", "lastname", "surname", "family name", "שם משפחה", "משפחה"],
    "prenom": ["prenom", "first name", "firstname", "given name", "שם פרטי", "פרטי"],
    "date_naissance": ["date de naissance", "date naissance", "naissance", "birth date", "birthdate", "date of birth",
                       "dob", "birthday", "תאריך לידה", "תאריך הלידה", "לידה"],
    "sexe": ["sexe", "sex", "gender", "genre", "מין"],
    "telephone": ["telephone", "tel", "phone", "mobile", "portable", "cell", "cellphone", "טלפון", "נייד", "פלאפון"],
    "adresse": ["adresse", "address", "כתובת"],
    "email": ["email", "e mail", "mail", "courriel", "adresse email", "adresse e mail", "email address",
              "דוא ל", "דואר אלקטרוני", "אימייל", "מייל"],
    "numero_identite": ["numero identite", "numero d identite", "numero identite tz", "identite", "id number",
                        "identity number", "teudat zehut", "tz", "ת ז", "תז", "תעודת זהות", "מספר זהות", "זהות"],
    "caisse_maladie": ["caisse maladie", "caisse", "kupat holim", "health fund", "hmo", "קופת חולים", "קופה"],
    "allergies": ["allergies", "allergie", "allergy", "אלרגיות", "אלרגיה"],
    "antecedents": ["antecedents", "antecedent", "medical history", "history", "past history", "רקע רפואי",
                    "היסטוריה רפואית", "מחלות רקע"],
    "traitements_fond": ["traitements de fond", "traitement de fond", "traitements fond", "traitements", "medications",
                         "chronic medications", "תרופות קבועות"],
    "poids_kg": ["poids", "poids kg", "weight", "weight kg", "משקל"],
    "taille_cm": ["taille", "taille cm", "height", "height cm", "גובה"],
    "groupe_sanguin": ["groupe sanguin", "blood type", "blood group", "סוג דם", "קבוצת דם"],
    "medecin_traitant": ["medecin traitant", "family doctor", "gp", "primary care doctor", "רופא משפחה"],
}
TECHNIQUES = {"id"}  # colonnes d'un export MedScribe sans sens pour un nouveau cabinet : ignorées sans bruit
CHAMPS_NON_REPRENABLES = [c for c in ALIAS if c not in ("nom", "prenom")]


def _cle(titre: str) -> str:
    """Titre de colonne comparable : sans accents, en minuscules, sans ponctuation (ת״ז = ת.ז = תז), espaces simples."""
    t = unicodedata.normalize("NFKD", titre or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).casefold()
    t = re.sub(r"[\"'׳״.\-_/\\]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _cle_sans_espace(titre: str) -> str:
    return _cle(titre).replace(" ", "")


INDEX_ALIAS = {_cle_sans_espace(a): champ for champ, alias in ALIAS.items() for a in alias}
INDEX_ALIAS.update({_cle_sans_espace(c): c for c in ALIAS})  # le nom exact du champ (export MedScribe) aussi

SEXES = {"f": "F", "female": "F", "femme": "F", "feminin": "F", "woman": "F", "נקבה": "F", "נ": "F", "אישה": "F",
         "m": "M", "male": "M", "homme": "M", "masculin": "M", "man": "M", "זכר": "M", "ז": "M", "גבר": "M"}
CAISSES = {"clalit": "clalit", "כללית": "clalit", "maccabi": "maccabi", "macabi": "maccabi", "מכבי": "maccabi",
           "meuhedet": "meuhedet", "meuhedet health": "meuhedet", "מאוחדת": "meuhedet", "leumit": "leumit",
           "לאומית": "leumit"}


def decoder(brut: bytes) -> str:
    """UTF-8 (avec ou sans BOM), sinon Windows-1255 (Excel hébreu) ; autre chose = illisible."""
    if not brut.strip():
        raise ErreurApi(422, "serveur.import_vide")
    if b"\x00" in brut:
        raise ErreurApi(422, "serveur.import_illisible")
    for codage in ("utf-8-sig", "cp1255"):
        try:
            return brut.decode(codage)
        except UnicodeDecodeError:
            continue
    raise ErreurApi(422, "serveur.import_illisible")


def _separateur(texte: str) -> str:
    premiere = texte.lstrip("﻿").split("\n", 1)[0]
    comptes = {s: premiere.count(s) for s in (",", ";", "\t", "|")}
    meilleur = max(comptes, key=comptes.get)
    return meilleur if comptes[meilleur] else ","


def _propre(valeur: str | None) -> str | None:
    """Texte d'une cellule : sans caractères de contrôle, sans l'apostrophe anti-formule de l'export (16.2a)."""
    if valeur is None:
        return None
    v = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", valeur).strip()
    if len(v) > 1 and v[0] == "'" and (v[1] in "=@\t\r" or re.match(r"[+-][^\d\s.,()+-]", v[1:])):
        v = v[1:]
    return v or None


def _date(v: str) -> str | None:
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", v) or None
    if m:
        a, mo, j = (int(x) for x in m.groups())
    else:
        m = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})", v)
        if not m:
            return None
        j, mo, a = (int(x) for x in m.groups())
    try:
        return date(a, mo, j).isoformat()
    except ValueError:
        return None


def _nombre(v: str) -> float | None:
    m = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*(?:kg|cm|ק\"ג|ס\"מ)?\s*", v, re.IGNORECASE)
    return float(m.group(1).replace(",", ".")) if m else None


def _valeur(champ: str, v: str):
    """Valeur du CSV → valeur du formulaire ; None quand elle n'a pas de forme reconnue (le contrôle final est celui de
    `PatientIn`)."""
    if champ == "date_naissance":
        return _date(v)
    if champ == "sexe":
        return SEXES.get(_cle(v))
    if champ == "caisse_maladie":
        return CAISSES.get(_cle(v))
    if champ in ("poids_kg", "taille_cm"):
        return _nombre(v)
    if champ == "groupe_sanguin":
        return re.sub(r"\s+", "", v).upper()
    return v


def _norm(texte: str) -> str:
    t = unicodedata.normalize("NFKD", texte)
    return re.sub(r"\s+", " ", "".join(c for c in t if not unicodedata.combining(c)).casefold()).strip()


@dataclass
class Analyse:
    total: int = 0
    colonnes_reconnues: list = field(default_factory=list)
    colonnes_ignorees: list = field(default_factory=list)
    importables: list = field(default_factory=list)  # [(ligne, PatientIn)]
    doublons: list = field(default_factory=list)  # [{ligne, nom, motif}]
    invalides: list = field(default_factory=list)  # [{ligne, raison}]
    non_reprises: list = field(default_factory=list)  # [{ligne, champ, valeur}]


def _existants(db: Session, doctor_id: int) -> dict:
    """Patients du médecin (actifs ET archivés) : (nom, prénom) normalisés → naissances connues."""
    vus: dict = {}
    for nom, prenom, naissance in db.execute(
            select(Patient.nom, Patient.prenom, Patient.date_naissance).where(Patient.doctor_id == doctor_id)):
        vus.setdefault((_norm(nom), _norm(prenom)), []).append(naissance)
    return vus


def _est_doublon(vus: dict, nom: str, prenom: str, naissance) -> bool:
    """Même nom et prénom, et naissance égale OU inconnue d'un côté : un homonyme né un autre jour reste importé."""
    return any(n is None or naissance is None or n == naissance for n in vus.get((_norm(nom), _norm(prenom)), []))


def analyser(db: Session, doctor_id: int, brut: bytes) -> Analyse:
    if len(brut) > MAX_OCTETS:
        raise ErreurApi(413, "serveur.import_trop_gros", max=MAX_OCTETS // (1024 * 1024))
    texte = decoder(brut)
    lecteur = csv.reader(io.StringIO(texte, newline=""), delimiter=_separateur(texte))
    try:
        entetes = next(lecteur)
        lignes = [r for r in lecteur if any(c.strip() for c in r)]
    except (csv.Error, StopIteration):
        raise ErreurApi(422, "serveur.import_illisible") from None
    if len(lignes) > MAX_LIGNES:
        raise ErreurApi(413, "serveur.import_trop_de_lignes", max=MAX_LIGNES)

    a = Analyse(total=len(lignes))
    colonnes: dict[int, str] = {}
    deja: set[str] = set()
    col_archive = None
    for i, titre in enumerate(entetes):
        titre = titre.lstrip("﻿").strip()
        champ = INDEX_ALIAS.get(_cle_sans_espace(titre))
        if champ and champ not in deja:
            colonnes[i] = champ
            deja.add(champ)
            a.colonnes_reconnues.append({"colonne": titre, "champ": champ})
        elif _cle(titre) == "archive":
            col_archive = i  # export MedScribe : montrée seulement si elle marque un patient archivé
        elif titre and _cle(titre) not in TECHNIQUES:
            a.colonnes_ignorees.append(titre)
    if "nom" not in deja or "prenom" not in deja:
        raise ErreurApi(422, "serveur.import_colonnes")

    if col_archive is not None and any(len(r) > col_archive and _cle(r[col_archive]) in ("oui", "yes", "true")
                                       for r in lignes):
        a.colonnes_ignorees.append(entetes[col_archive].strip())  # ces patients arrivent comme patients actifs
    existants = _existants(db, doctor_id)
    dans_le_fichier: dict = {}
    for n, ligne in enumerate(lignes, start=2):
        brutes = {c: _propre(ligne[i]) if i < len(ligne) else None for i, c in colonnes.items()}
        if not brutes["nom"]:
            a.invalides.append({"ligne": n, "raison": "nom_manquant"})
            continue
        if not brutes["prenom"]:
            a.invalides.append({"ligne": n, "raison": "prenom_manquant"})
            continue
        donnees = {"nom": brutes["nom"], "prenom": brutes["prenom"]}
        for champ in CHAMPS_NON_REPRENABLES:
            v = brutes.get(champ)
            if v is None:
                continue
            converti = _valeur(champ, v)
            if converti is None:
                a.non_reprises.append({"ligne": n, "champ": champ, "valeur": v[:60]})
            else:
                donnees[champ] = converti
        patient = _valider(a, n, donnees, brutes)
        if patient is None:
            continue
        nom = f"{patient.nom} {patient.prenom}"
        motif = ("existant" if _est_doublon(existants, patient.nom, patient.prenom, patient.date_naissance)
                 else "fichier" if _est_doublon(dans_le_fichier, patient.nom, patient.prenom, patient.date_naissance)
                 else None)
        if motif:
            a.doublons.append({"ligne": n, "nom": nom, "motif": motif})
            continue
        dans_le_fichier.setdefault((_norm(patient.nom), _norm(patient.prenom)), []).append(patient.date_naissance)
        a.importables.append((n, patient))
    return a


def _valider(a: Analyse, n: int, donnees: dict, brutes: dict) -> PatientIn | None:
    """Règles du formulaire : un champ refusé est retiré (et montré au médecin), la ligne reste importable."""
    for _ in range(len(donnees)):
        try:
            return PatientIn(**donnees, telephone_pays="IL")
        except ValidationError as e:
            fautifs = {err["loc"][0] for err in e.errors() if err["loc"]}
            if fautifs & {"nom", "prenom"}:
                a.invalides.append({"ligne": n, "raison": "nom_invalide"})
                return None
            retires = [c for c in fautifs if c in donnees]
            if not retires:
                a.invalides.append({"ligne": n, "raison": "ligne_invalide"})
                return None
            for champ in retires:
                a.non_reprises.append({"ligne": n, "champ": champ, "valeur": str(brutes.get(champ) or "")[:60]})
                del donnees[champ]
    return None


def apercu(a: Analyse) -> dict:
    return {
        "total": a.total, "importables": len(a.importables), "doublons": len(a.doublons), "invalides": len(a.invalides),
        "colonnes_reconnues": a.colonnes_reconnues,
        "colonnes_ignorees": a.colonnes_ignorees,
        "valeurs_non_reprises": a.non_reprises[:MAX_LISTE * 2], "nb_valeurs_non_reprises": len(a.non_reprises),
        "doublons_liste": a.doublons[:MAX_LISTE], "lignes_invalides": a.invalides[:MAX_LISTE],
        "exemples": [{"nom": p.nom, "prenom": p.prenom,
                      "date_naissance": p.date_naissance.isoformat() if p.date_naissance else None}
                     for _, p in a.importables[:5]],
    }


EXEMPLE_ENTETES = ["nom", "prenom", "date_naissance", "sexe", "telephone", "adresse", "email", "numero_identite",
                   "caisse_maladie", "allergies", "antecedents", "traitements_fond", "poids_kg", "taille_cm",
                   "groupe_sanguin", "medecin_traitant"]
EXEMPLE_LIGNES = [
    ["Exemple", "Dana", "1985-03-12", "F", "050-765-4321", "12 rue Herzl, Tel-Aviv", "dana@example.com", "100000009",
     "clalit", "Pénicilline (urticaire)", "Diabète de type 2", "Metformine 1000 mg matin et soir", "62", "165",
     "O+", "Dr Barak"],
    ["לוי", "אבי", "12.07.1990", "M", "", "", "", "", "maccabi", "", "", "", "81,5", "180", "", ""],
    ["Modèle", "Noa", "03/11/2001", "F", "", "", "", "", "", "", "", "", "", "", "", ""],
]


def exemple_csv() -> bytes:
    sortie = io.StringIO(newline="")
    ecrivain = csv.writer(sortie, lineterminator="\r\n")
    ecrivain.writerow(EXEMPLE_ENTETES)
    ecrivain.writerows(EXEMPLE_LIGNES)
    return ("﻿" + sortie.getvalue()).encode("utf-8")
