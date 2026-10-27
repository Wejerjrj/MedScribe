"""Boîte MedScribe du médecin : réception des e-mails (étape 16.5c ; étude : docs/etude_messagerie.md).

`recevoir` est le SEUL point d'entrée d'un e-mail, quel que soit le fournisseur : il reçoit un `CourrielEntrant` (format
commun, que l'adaptateur du fournisseur choisi remplit) et fait tous les contrôles :
- destinataire = une adresse ACTIVE `alias@MESSAGERIE_DOMAINE` ; une copie par médecin destinataire ;
- virus (FAIL) ou DMARC FAIL avec la politique « reject » de l'expéditeur : refusé ; pourriel ou DMARC « quarantine » :
  rangé dans les indésirables, jamais rattaché à un patient ;
- expéditeur vérifié = DMARC réussi, ou DKIM réussi sans politique DMARC (SPF seul ne suffit pas : il vérifie l'adresse
  d'enveloppe, pas celle du « De : ») ; sinon bandeau « expéditeur non vérifié » et jamais rattaché ;
- rattaché au patient seulement si l'expéditeur est vérifié ET son adresse est celle d'UN patient du médecin (une
  famille qui partage une adresse : le médecin choisit, 16.5d) ;
- HTML jamais gardé : converti en texte (liens http(s) / mailto écrits en clair, rien d'autre) ; caractères de contrôle
  et d'inversion du sens d'écriture retirés ; longueurs bornées ;
- pièces jointes : PDF entiers, images JPEG / PNG réenregistrées sans métadonnées ; type établi d'après le contenu, jamais
  d'après l'expéditeur ; le reste refusé et nommé au médecin ; aucune pièce gardée si l'antivirus n'a pas conclu ;
- limites : par expéditeur et par heure, par boîte et par jour ; la même notification n'est gardée qu'une fois ;
- réponse du médecin (16.5d, `repondre`) : à un expéditeur vérifié seulement, à son adresse « De : » seulement ;
- envoi (16.5e1, `envoyer`, SEUL point d'envoi) : depuis l'adresse active du médecin, sans « Répondre à », texte seul,
  limites sur 24 h par médecin et par destinataire, `COURRIEL_ENVOI` = simulation | smtp | ses ; échec gardé « echec » ;
- tout ce qui vient de l'expéditeur est chiffré ; le journal des accès ne garde que « reçu » / « refusé ».
Point d'entrée HTTP du fournisseur (`routers/messagerie.py`) : signé par HMAC-SHA256 + horodatage (`signature_valide`),
fermé tant que `COURRIEL_BACKEND=simulation`. Purge (`purger`, chaque nuit) des e-mails non rattachés et des pourriels.
"""

import base64
import binascii
import hashlib
import hmac
import logging
import re
import smtplib
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid
from html.parser import HTMLParser
from io import BytesIO
from typing import Literal
from urllib.parse import urlsplit

from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit, crypto, emails, photos, ses
from app.config import get_settings
from app.database import en_utc, pour_requete
from app.fichiers import FichierInvalide, taille_max, verifier_pdf
from app.i18n import ErreurApi
from app.langues import LANGUE_DEFAUT
from app.models import AdresseMessagerie, Courriel, Doctor, PieceJointeCourriel
from app.routers.patients import patients_par_email
from app.schemas import EMAIL_PATIENT_RE

log = logging.getLogger("medscribe.courriels")

TEXTE_MAX = 50_000  # caractères gardés du corps (un e-mail de patient en fait rarement 2 000)
SUJET_MAX = 300
NOM_MAX = 120  # nom de l'expéditeur, nom d'une pièce jointe
PIECES_MAX = 10
TOLERANCE_SIGNATURE = 300  # secondes : une notification plus ancienne (ou rejouée plus tard) est refusée
ALIAS_RE = re.compile(r"[a-z0-9][a-z0-9.-]{1,38}[a-z0-9]")  # 3 à 40 caractères
RESERVES = {"abuse", "admin", "administrateur", "aide", "billing", "contact", "dpo", "facturation", "help",
            "hostmaster", "info", "mailer-daemon", "medscribe", "ne-pas-repondre", "no-reply", "noreply", "postmaster",
            "privacy", "root", "rgpd", "securite", "security", "support", "test", "webmaster"}
IMAGES = {"JPEG": ("image/jpeg", (".jpg", ".jpeg")), "PNG": ("image/png", (".png",))}
# Caractères qui changent le sens d'écriture : servent à déguiser un nom de fichier ou un lien (« fdp.exe » lu « exe.pdf »).
INVERSIONS = {chr(c) for c in (*range(0x202A, 0x202F), *range(0x2066, 0x206A))}

Verdict = Literal["PASS", "FAIL", "GRAY", "PROCESSING_FAILED"]


class Verdicts(BaseModel):
    """Contrôles faits par le fournisseur (noms et valeurs d'Amazon SES). Absent = non vérifié (« GRAY »)."""
    model_config = ConfigDict(extra="ignore")
    spf: Verdict = "GRAY"
    dkim: Verdict = "GRAY"
    dmarc: Verdict = "GRAY"
    spam: Verdict = "GRAY"
    virus: Verdict = "GRAY"


class PieceEntrante(BaseModel):
    model_config = ConfigDict(extra="ignore")
    nom: str = Field(default="", max_length=1000)
    type_mime: str = Field(default="", max_length=200)  # annoncé par l'expéditeur : jamais cru
    contenu_base64: str


class CourrielEntrant(BaseModel):
    """Format commun d'un e-mail reçu, rempli par l'adaptateur du fournisseur (✋ fournisseur à choisir, 16.5a)."""
    model_config = ConfigDict(extra="ignore")
    # Identifiant donné par le FOURNISSEUR (SES : mail.messageId), pas l'en-tête Message-ID choisi par l'expéditeur :
    # sinon un expéditeur qui le connaîtrait d'avance pourrait faire passer un vrai message pour un doublon.
    message_id: str = Field(min_length=1, max_length=1000)
    destinataires: list[str] = Field(min_length=1, max_length=50)  # enveloppe (RCPT TO)
    expediteur: str = Field(min_length=1, max_length=1000)  # adresse du « De : »
    expediteur_nom: str | None = Field(default=None, max_length=1000)
    repondre_a: str | None = Field(default=None, max_length=1000)
    sujet: str = Field(default="", max_length=10_000)
    texte: str | None = None
    html: str | None = None
    recu_le: datetime | None = None
    verdicts: Verdicts = Field(default_factory=Verdicts)
    dmarc_politique: Literal["none", "quarantine", "reject"] | None = None
    pieces_jointes: list[PieceEntrante] = Field(default_factory=list, max_length=100)


@dataclass
class Resultat:
    livres: int = 0  # copies gardées (une par médecin destinataire)
    doublons: int = 0
    refus: list[str] = field(default_factory=list)  # une raison par destinataire refusé
    a_prevenir: list[int] = field(default_factory=list)  # médecins à notifier (18.7g) : jamais pour un indésirable


# ---------- Adresse du médecin ----------

def alias_propre(alias: str) -> str:
    """« Dr.Cohen » → « dr.cohen » ; ValueError si l'alias n'est pas permis."""
    a = (alias or "").strip().lower()
    if not ALIAS_RE.fullmatch(a) or ".." in a or a in RESERVES:
        raise ValueError(a)
    return a


def adresse_de(db: Session, doctor: Doctor) -> dict:
    s = get_settings()
    active = db.scalars(select(AdresseMessagerie).where(AdresseMessagerie.doctor_id == doctor.id,
                                                        AdresseMessagerie.active.is_(True))).first()
    alias = active.alias if active else None
    return {"alias": alias, "adresse": f"{alias}@{s.messagerie_domaine}" if alias else None,
            "domaine": s.messagerie_domaine, "simulation": s.courriel_backend == "simulation",
            "envoi_simulation": s.courriel_envoi == "simulation"}


def _medecin(db: Session, destinataire: str) -> int | None:
    """Médecin d'une adresse de l'enveloppe (« Dr.Cohen+rdv@domaine » → dr.cohen) ; None si elle n'est à personne."""
    adresse = destinataire.strip().strip("<>").strip().lower()
    local, _, domaine = adresse.rpartition("@")
    if not local or domaine != get_settings().messagerie_domaine.lower():
        return None
    a = db.scalars(select(AdresseMessagerie).where(AdresseMessagerie.alias == local.split("+", 1)[0],
                                                   AdresseMessagerie.active.is_(True))).first()
    return a.doctor_id if a else None


# ---------- Texte ----------

def _ligne(texte: str | None, longueur: int) -> str:
    """Sujet, nom : une ligne, sans aucun caractère de contrôle ni d'inversion (en-tête forgé, nom déguisé)."""
    texte = re.sub(r"[\r\n\t]+", " ", texte or "")
    texte = "".join(c for c in texte if unicodedata.category(c)[0] != "C")
    return re.sub(r" {2,}", " ", texte).strip()[:longueur]


def _corps(texte: str) -> str:
    """Corps : retours à la ligne gardés ; caractères de contrôle et d'inversion retirés (les marques de sens
    ordinaires de l'hébreu et de l'arabe, elles, restent)."""
    texte = texte.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
    return "".join(c for c in texte if c in "\n\t" or (unicodedata.category(c) != "Cc" and c not in INVERSIONS))


def _lien_sur(href: str) -> str | None:
    href = "".join(c for c in (href or "") if not unicodedata.category(c).startswith("C")).strip()
    try:
        schema = urlsplit(href).scheme.lower()
    except ValueError:
        return None
    return href[:500] if schema in ("http", "https", "mailto") else None


class _Texte(HTMLParser):
    """HTML → texte. Rien n'est exécuté ni chargé : scripts, styles et en-tête ignorés, images oubliées ; un lien
    devient « texte (adresse) » s'il mène vers une page web ou une adresse e-mail, son seul texte sinon."""
    IGNORES = frozenset({"script", "style", "head", "title", "template", "noscript", "svg", "math", "object", "iframe"})
    BLOCS = frozenset({"address", "article", "blockquote", "br", "div", "footer", "h1", "h2", "h3", "h4", "h5", "h6",
                       "header", "hr", "li", "ol", "p", "pre", "section", "table", "td", "th", "tr", "ul"})

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.morceaux: list[str] = []
        self.ignore = 0
        self.liens: list[tuple[str, int]] = []

    def handle_starttag(self, tag, attrs):
        if tag == "body":
            self.ignore = 0  # un <head> jamais fermé ne cache pas tout le message
        elif tag in self.IGNORES:
            self.ignore += 1
        elif tag in self.BLOCS:
            self.morceaux.append("\n")
        elif tag == "a":
            self.liens.append((dict(attrs).get("href") or "", len(self.morceaux)))

    def handle_startendtag(self, tag, attrs):
        if tag in self.BLOCS:
            self.morceaux.append("\n")

    def handle_endtag(self, tag):
        if tag in self.IGNORES:
            self.ignore = max(0, self.ignore - 1)
        elif tag == "a" and self.liens:
            href, debut = self.liens.pop()
            visible = "".join(self.morceaux[debut:]).strip()
            lien = _lien_sur(href)
            if lien and lien != visible:
                self.morceaux.append(f" ({lien})")
        elif tag in self.BLOCS:
            self.morceaux.append("\n")

    def handle_data(self, data):
        if not self.ignore:
            self.morceaux.append(data)


def texte_depuis_html(html: str) -> str:
    lecteur = _Texte()
    lecteur.feed(html)
    lecteur.close()
    lignes = (re.sub(r"[ \t]+", " ", ligne).strip() for ligne in _corps("".join(lecteur.morceaux)).split("\n"))
    return "\n".join(ligne for ligne in lignes if ligne)


# ---------- Pièces jointes ----------

def _nom_piece(nom: str) -> str:
    return _ligne(re.split(r"[\\/]", nom or "")[-1], NOM_MAX).strip(" .") or "piece"


def _controler(contenu: bytes) -> tuple[str, bytes, tuple[str, ...]] | None:
    """(type, contenu à garder, extensions) d'une pièce acceptée ; None sinon."""
    if not contenu or len(contenu) > taille_max():
        return None
    if b"%PDF-" in contenu[:1024]:
        try:
            verifier_pdf(contenu)
        except FichierInvalide:
            return None
        return "application/pdf", contenu, (".pdf",)
    try:
        with Image.open(BytesIO(contenu), formats=sorted(IMAGES)) as img:
            fmt = img.format
        image = photos.ouvrir(contenu)  # mêmes protections que les photos (bombe de décompression, formats)
    except (UnidentifiedImageError, OSError, photos.PhotoInvalide):
        return None
    if fmt not in IMAGES:
        return None
    sortie = BytesIO()  # réenregistrée : métadonnées (lieu de la photo...) et octets cachés oubliés
    if fmt == "JPEG":
        image.convert("RGB").save(sortie, "JPEG", quality=90)
    else:
        image.save(sortie, "PNG")
    type_mime, extensions = IMAGES[fmt]
    return type_mime, sortie.getvalue(), extensions


def _pieces(entrant: CourrielEntrant, alertes: list) -> list[tuple[str, str, bytes]]:
    """(nom, type, contenu) des pièces gardées ; les refus sont ajoutés aux alertes."""
    if not entrant.pieces_jointes:
        return []
    if entrant.verdicts.virus != "PASS":
        alertes.append({"code": "pieces_non_analysees"})
        return []
    gardees = []
    for pj in entrant.pieces_jointes:
        if len(gardees) >= PIECES_MAX:
            alertes.append({"code": "trop_de_pieces"})
            break
        nom = _nom_piece(pj.nom)
        try:
            controle = _controler(base64.b64decode(pj.contenu_base64, validate=True))
        except (binascii.Error, ValueError):
            controle = None
        if controle is None:
            alertes.append({"code": "piece_refusee", "nom": nom})
            continue
        type_mime, contenu, extensions = controle
        if not nom.lower().endswith(extensions):
            nom = nom[:NOM_MAX - len(extensions[0])] + extensions[0]
        gardees.append((nom, type_mime, contenu))
    return gardees


# ---------- Réception ----------

def _compter(db: Session, *conditions) -> int:
    return db.scalar(select(func.count(Courriel.id)).where(*conditions)) or 0


def recevoir(db: Session, entrant: CourrielEntrant) -> Resultat:
    """Contrôle puis range l'e-mail dans la boîte de chaque médecin destinataire (le commit est fait par l'appelant)."""
    s = get_settings()
    maintenant = datetime.now(UTC)
    v = entrant.verdicts
    resultat = Resultat()
    refus_message = ("virus" if v.virus == "FAIL"
                     else "dmarc" if v.dmarc == "FAIL" and entrant.dmarc_politique == "reject" else None)
    medecins: list[int] = []
    for destinataire in entrant.destinataires:
        doctor_id = _medecin(db, destinataire)
        if doctor_id is None:
            resultat.refus.append("adresse_inconnue")
        elif doctor_id not in medecins:
            medecins.append(doctor_id)
    if not medecins:
        return resultat

    expediteur = (crypto.normaliser_email(entrant.expediteur.strip().strip("<>")) or "")[:254]
    adresse_valable = bool(EMAIL_PATIENT_RE.fullmatch(expediteur))
    verifie = adresse_valable and (v.dmarc == "PASS" or (v.dmarc == "GRAY" and v.dkim == "PASS"))
    indesirable = v.spam == "FAIL" or (v.dmarc == "FAIL" and entrant.dmarc_politique == "quarantine")
    alertes: list[dict] = [] if verifie else [{"code": "expediteur_non_verifie"}]
    texte = entrant.texte if (entrant.texte or "").strip() else texte_depuis_html(entrant.html or "")
    texte = _corps(texte).strip()
    if len(texte) > TEXTE_MAX:
        texte = texte[:TEXTE_MAX]
        alertes.append({"code": "texte_coupe"})
    pieces = _pieces(entrant, alertes) if refus_message is None else []
    empreinte_message = hashlib.sha256(entrant.message_id.strip().encode()).hexdigest()
    recu_le = entrant.recu_le or maintenant
    recu_le = en_utc(recu_le).astimezone(UTC)

    for doctor_id in medecins:
        raison = refus_message
        if raison is None and _compter(db, Courriel.doctor_id == doctor_id, Courriel.sens == "recu",
                                       Courriel.empreinte_message == empreinte_message):
            resultat.doublons += 1
            continue
        if raison is None and _compter(
                db, Courriel.doctor_id == doctor_id, Courriel.sens == "recu",
                Courriel.expediteur_empreinte.in_(crypto.empreintes_email(doctor_id, expediteur)),
                Courriel.created_at > pour_requete(db, maintenant - timedelta(hours=1))) >= s.courriels_par_expediteur_heure:
            raison = "trop_de_courriels"
        if raison is None and _compter(db, Courriel.doctor_id == doctor_id, Courriel.sens == "recu",
                                       Courriel.created_at > pour_requete(
                db, maintenant - timedelta(days=1))) >= s.courriels_par_jour:
            raison = "boite_pleine"
        if raison is not None:
            resultat.refus.append(raison)
            audit.log(db, doctor_id, "courriel_refuse", "courriel", None)
            continue
        # Un patient archivé est masqué : son e-mail irait dans une boîte qu'on ne voit pas. Il arrive chez les inconnus.
        candidats = ([p for p in patients_par_email(db, doctor_id, expediteur) if p.archived_at is None]
                     if verifie and not indesirable else [])
        c = Courriel(doctor_id=doctor_id, patient_id=candidats[0].id if len(candidats) == 1 else None,
                     empreinte_message=empreinte_message, expediteur=expediteur,
                     expediteur_nom=_ligne(entrant.expediteur_nom, NOM_MAX) or None,
                     repondre_a=crypto.normaliser_email(_ligne(entrant.repondre_a, 254).strip("<>")),
                     expediteur_verifie=verifie, indesirable=indesirable, sujet=_ligne(entrant.sujet, SUJET_MAX),
                     texte=texte, alertes=list(alertes), recu_le=recu_le, created_at=maintenant,
                     pieces=[PieceJointeCourriel(nom=nom, type_mime=type_mime, taille=len(contenu), contenu=contenu)
                             for nom, type_mime, contenu in pieces])
        db.add(c)
        db.flush()
        audit.log(db, doctor_id, "courriel_recu", "courriel", c.id)
        resultat.livres += 1
        if not indesirable:
            resultat.a_prevenir.append(doctor_id)
    return resultat


# ---------- Envoi (16.5e1) ----------

REPONSE_MAX = 10_000
GENRES = ("reponse", "confirmation_rdv", "rappel_rdv", "document", "rdv_en_ligne", "portail", "code_portail")  # 16.7c, 17.9a


class EnvoiRefuse(ErreurApi):
    """Envoi refusé AVANT de rien enregistrer (adresse, destinataire, limite) ; `code` = la raison."""


def _transmettre(msg: EmailMessage, expediteur: str, destinataire: str) -> tuple[str, str | None]:
    """(« simule » | « envoye » | « echec », identifiant chez le fournisseur). Ne lève jamais : un échec est gardé et
    montré au médecin. Le journal ne nomme que la sorte d'erreur (jamais l'adresse ni le texte)."""
    mode = get_settings().courriel_envoi
    if mode == "simulation":
        return "simule", None
    try:
        if mode == "smtp":
            emails.remettre_smtp(msg, expediteur, destinataire)
            return "envoye", msg["Message-ID"]
        return "envoye", ses.envoyer(msg.as_bytes(), expediteur, destinataire)
    except (OSError, smtplib.SMTPException, ses.SesErreur) as e:
        log.warning("Envoi d'un e-mail impossible (%s, mode %s).", type(e).__name__, mode)
        return "echec", None


def envoyer(db: Session, doctor: Doctor, *, destinataire: str, sujet: str, texte: str, genre: str,
            patient_id: int | None = None, reponse_a_id: int | None = None, langue: str | None = None,
            automatique: bool = False, texte_garde: str | None = None) -> Courriel:
    """SEUL point d'envoi d'un e-mail depuis la boîte du médecin (le commit est fait par l'appelant). L'appelant a
    vérifié que le patient est à lui et qu'il a le droit d'écrire à cette adresse (réponse : expéditeur vérifié ;
    patient : son accord). Lève EnvoiRefuse sans rien enregistrer ; sinon l'e-mail est gardé (chiffré), envoyé, simulé
    ou en échec, et journalisé sans contenu. `automatique` (rappel, confirmation) : « Auto-Submitted » pour que les
    répondeurs automatiques ne répondent pas. `texte_garde` : le texte gardé dans l'historique, quand celui qui part
    contient un secret (lien vers un document, 16.5e3)."""
    if genre not in GENRES:
        raise ValueError(f"Genre d'e-mail inconnu : {genre}")
    s = get_settings()
    mon_adresse = adresse_de(db, doctor)["adresse"]
    if mon_adresse is None:
        raise EnvoiRefuse(409, "serveur.pas_d_adresse")
    a = crypto.normaliser_email(destinataire) or ""
    if len(a) > 254 or not EMAIL_PATIENT_RE.fullmatch(a):
        raise EnvoiRefuse(422, "serveur.courriel_destinataire_invalide")
    maintenant = datetime.now(UTC)
    depuis = pour_requete(db, maintenant - timedelta(hours=24))
    envoyes = (Courriel.doctor_id == doctor.id, Courriel.sens == "envoye", Courriel.created_at > depuis)
    if _compter(db, *envoyes) >= s.courriels_envoyes_par_jour:
        raise EnvoiRefuse(429, "serveur.courriel_limite", max=s.courriels_envoyes_par_jour)
    au_destinataire = Courriel.destinataire_empreinte.in_(crypto.empreintes_email(doctor.id, a))
    if _compter(db, *envoyes, au_destinataire) >= s.courriels_envoyes_par_destinataire:
        raise EnvoiRefuse(429, "serveur.courriel_limite_destinataire", max=s.courriels_envoyes_par_destinataire)

    sujet, texte = _ligne(sujet, SUJET_MAX), _corps(texte).strip()[:REPONSE_MAX]
    langue = langue or doctor.langue or LANGUE_DEFAUT
    msg = EmailMessage()
    msg["From"] = Address(display_name=_ligne(doctor.full_name, NOM_MAX), addr_spec=mon_adresse)
    msg["To"] = a
    msg["Subject"] = sujet
    msg["Date"] = format_datetime(maintenant)
    msg["Message-ID"] = make_msgid(domain=s.messagerie_domaine)
    if automatique:
        msg["Auto-Submitted"] = "auto-generated"
    msg.set_content(texte)
    msg["Content-Language"] = langue  # après set_content, qui efface les en-têtes « Content-* »
    c = Courriel(
        doctor_id=doctor.id, patient_id=patient_id, sens="envoye", genre=genre, reponse_a_id=reponse_a_id,
        empreinte_message=hashlib.sha256(msg["Message-ID"].encode()).hexdigest(), expediteur=mon_adresse,
        destinataire=a, expediteur_verifie=True, sujet=sujet, alertes=[], recu_le=maintenant,
        texte=texte if texte_garde is None else _corps(texte_garde).strip()[:REPONSE_MAX],
        lu_le=maintenant, created_at=maintenant, envoi="en_cours")
    db.add(c)
    db.flush()
    c.envoi, c.reference = _transmettre(msg, mon_adresse, a)
    db.flush()
    audit.log(db, doctor.id, f"courriel_{c.envoi}", "courriel", c.id)
    return c


def repondre(db: Session, doctor: Doctor, original: Courriel, texte: str) -> Courriel:
    """Envoie la réponse en texte du médecin (le commit est fait par l'appelant). Seulement à un e-mail REÇU,
    non indésirable, d'un expéditeur VÉRIFIÉ, et toujours à son adresse « De : » : jamais à « Répondre à », que
    l'expéditeur choisit (un faux « De : » ferait partir la réponse, et le dossier du patient, chez un inconnu)."""
    if original.sens != "recu":
        raise ErreurApi(409, "serveur.courriel_pas_recu")
    if original.indesirable:
        raise ErreurApi(409, "serveur.courriel_indesirable")
    if not original.expediteur_verifie:
        raise ErreurApi(409, "serveur.courriel_non_verifie")
    sujet = original.sujet
    return envoyer(db, doctor, destinataire=original.expediteur, genre="reponse", patient_id=original.patient_id,
                   reponse_a_id=original.id, texte=texte,
                   sujet=sujet if sujet.lower().startswith("re:") else f"Re: {sujet}".strip())


# ---------- Point d'entrée du fournisseur ----------

def signature_valide(corps: bytes, entete: str | None, secret: str, maintenant: float | None = None) -> bool:
    """En-tête `t=<secondes>,v1=<hex>` : HMAC-SHA256(secret, « t. » + corps), reçu dans les 5 minutes."""
    try:
        parties = dict(p.strip().split("=", 1) for p in (entete or "").split(","))
    except ValueError:
        return False
    quand, signature = parties.get("t", ""), parties.get("v1", "")
    if not quand.isdigit() or not signature:
        return False
    if abs((time.time() if maintenant is None else maintenant) - int(quand)) > TOLERANCE_SIGNATURE:
        return False
    attendu = hmac.new(secret.encode(), quand.encode() + b"." + corps, hashlib.sha256).hexdigest()
    return hmac.compare_digest(attendu, signature)


# ---------- Effacement ----------

def purger(db: Session, maintenant: datetime | None = None) -> int:
    """Efface les e-mails jamais rattachés à un patient et les pourriels, passé leur durée (le commit est fait par
    l'appelant). Un e-mail rattaché reste avec le dossier du patient."""
    s = get_settings()
    maintenant = maintenant or datetime.now(UTC)
    vieux = select(Courriel).where(
        (Courriel.patient_id.is_(None)
         & (Courriel.created_at < pour_requete(db, maintenant - timedelta(days=s.courriels_inconnus_jours))))
        | (Courriel.indesirable.is_(True)
           & (Courriel.created_at < pour_requete(db, maintenant - timedelta(days=s.courriels_indesirables_jours)))))
    n = 0
    for c in db.scalars(vieux).all():
        db.delete(c)
        n += 1
    if n:
        db.flush()  # la session ne vide pas seule ses suppressions (autoflush éteint)
        log.info("%d e-mail(s) non rattaché(s) ou indésirable(s) effacé(s).", n)
    return n
