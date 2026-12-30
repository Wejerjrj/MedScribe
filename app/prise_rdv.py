"""The doctor's public booking page (step 16.7, the owner's request: "at all costs").

16.7a: settings. One page per doctor, OFF by default, at a random address (`/rdv/<lien>`): never the doctor's name (other
pages cannot be guessed), and a link that leaked can be replaced (`nouveau_lien`). Opening hours per day of the week, at the
PRACTICE's time (`doctors.fuseau`); default: the Israeli week, Sunday to Thursday, 8 am–1 pm and 4 pm–7 pm. Nothing medical
here.

16.7b: free slots = opening hours split into slots of `duree_minutes`, at the practice's time ("wall clock" time: 8 am stays
8 am after the clock change), minus the appointments that overlap them (ALL of the doctor's, even of an archived patient),
minus what starts before `maintenant + delai_heures`, up to `horizon_jours` days after today, minus the slots HELD by a
pending request.

16.7c: booking. The patient chooses a free slot and gives first name, last name, Israeli mobile, optional e-mail (no reason).
A 6-digit code goes out by text message or by e-mail (the doctor's MedScribe mailbox); the slot is held `CODE_MINUTES`
minutes; `CODE_ESSAIS` attempts. The right code creates the appointment "booked online" (free name: never attached to a
record on its own, the identity is not proven) and sends the confirmation with a cancellation link, without anything medical.
Limits: per phone (`DEMANDES_PAR_TELEPHONE` per 24 h, `RDV_A_VENIR_PAR_TELEPHONE`), per doctor and per day; per IP address
in the router. Request and cancellation tokens: 192 bits, kept only hashed."""

import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, time, timedelta
from itertools import pairwise
from zoneinfo import ZoneInfo

import phonenumbers
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit, courriels, crypto, rappels, sms, telephones
from app.config import FUSEAU, get_settings
from app.database import en_utc, pour_requete
from app.i18n import ErreurApi, t
from app.models import DemandeRendezVous, Doctor, PageRendezVous, RendezVous, Tache

CODE_MINUTES = 10
CODE_ESSAIS = 5
DEMANDES_PAR_TELEPHONE = 3  # per 24 h and per doctor: a patient who hesitates, not a robot
RDV_A_VENIR_PAR_TELEPHONE = 2
DEMANDES_PAR_MEDECIN = 100  # per 24 h: beyond this, someone is flooding the page
MASQUE = "•••"

DUREE_MAX_RDV = timedelta(minutes=480)  # same bound as RdvIn.duree_minutes: an older appointment does not overflow

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")  # index = datetime.weekday()
HEURE_RE = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
PLAGES_MAX = 4  # per day (morning, afternoon, evening: 4 leaves some room)
DUREES = (10, 15, 20, 30, 45, 60)
SEMAINE_ISRAEL = [["08:00", "13:00"], ["16:00", "19:00"]]
HORAIRES_DEFAUT = {j: (SEMAINE_ISRAEL if j in ("dimanche", "lundi", "mardi", "mercredi", "jeudi") else [])
                   for j in JOURS}


def nouveau_lien() -> str:
    return secrets.token_urlsafe(12)  # 16 characters, 96 bits: impossible to guess


def minutes(heure: str) -> int:
    h, m = heure.split(":")
    return int(h) * 60 + int(m)


def plages_valides(plages: list) -> list[list[str]]:
    """Ranges of a day, sorted; ValueError if one is badly written, empty, reversed, or if two overlap."""
    if len(plages) > PLAGES_MAX:
        raise ValueError("trop de plages")
    propres = []
    for plage in plages:
        if not (isinstance(plage, list | tuple) and len(plage) == 2
                and all(isinstance(h, str) and HEURE_RE.fullmatch(h) for h in plage)):
            raise ValueError("plage mal écrite")
        if minutes(plage[0]) >= minutes(plage[1]):
            raise ValueError("plage vide ou à l'envers")
        propres.append([plage[0], plage[1]])
    propres.sort(key=lambda p: minutes(p[0]))
    for avant, apres in pairwise(propres):
        if minutes(apres[0]) < minutes(avant[1]):
            raise ValueError("plages qui se chevauchent")
    return propres


def page_de(db: Session, doctor: Doctor) -> PageRendezVous:
    """The doctor's page, created (off, default settings) at the first read (the caller commits)."""
    page = db.scalars(select(PageRendezVous).where(PageRendezVous.doctor_id == doctor.id)).first()
    if page is None:
        page = PageRendezVous(doctor_id=doctor.id, lien=nouveau_lien(), horaires=HORAIRES_DEFAUT)
        db.add(page)
        db.flush()
    return page


def fuseau_du_cabinet(doctor: Doctor) -> ZoneInfo:
    return ZoneInfo(doctor.fuseau) if doctor.fuseau else FUSEAU


def occupes(db: Session, doctor: Doctor, debut: datetime, fin: datetime) -> list[tuple[datetime, datetime]]:
    """(start, end) in UTC of the doctor's appointments that may touch [debut, fin[ — all of them, even of an archived
    patient (`agenda._visibles` hides them on screen, but the time is taken)."""
    lignes = db.scalars(select(RendezVous).where(RendezVous.doctor_id == doctor.id,
                                                 RendezVous.debut >= pour_requete(db, debut - DUREE_MAX_RDV),
                                                 RendezVous.debut < pour_requete(db, fin)))
    return [(en_utc(r.debut), en_utc(r.debut) + timedelta(minutes=r.duree_minutes)) for r in lignes]


def tenus(db: Session, doctor: Doctor, maintenant: datetime, sauf: int | None = None) -> list[tuple[datetime, datetime]]:
    """Slots held by a pending request (neither confirmed, nor expired, nor blocked), `sauf` the given request."""
    lignes = db.scalars(select(DemandeRendezVous).where(
        DemandeRendezVous.doctor_id == doctor.id, DemandeRendezVous.confirmee_le.is_(None),
        DemandeRendezVous.essais < CODE_ESSAIS, DemandeRendezVous.expire_le > pour_requete(db, maintenant)))
    return [(en_utc(d.debut), en_utc(d.debut) + timedelta(minutes=d.duree_minutes)) for d in lignes if d.id != sauf]


def creneaux_libres(db: Session, page: PageRendezVous, doctor: Doctor, maintenant: datetime,
                    sauf_demande: int | None = None) -> list[datetime]:
    """Starts of the free slots, at the practice's time, in order."""
    fuseau = fuseau_du_cabinet(doctor)
    maintenant = maintenant.astimezone(fuseau)
    premier = maintenant + timedelta(hours=page.delai_heures)
    duree = timedelta(minutes=page.duree_minutes)
    aujourd_hui = maintenant.date()
    dernier_jour = aujourd_hui + timedelta(days=page.horizon_jours)
    pris = occupes(db, doctor, datetime.combine(aujourd_hui, time(), fuseau).astimezone(UTC),
                   datetime.combine(dernier_jour + timedelta(days=1), time(), fuseau).astimezone(UTC))
    pris += tenus(db, doctor, maintenant, sauf_demande)
    libres = []
    jour = aujourd_hui
    while jour <= dernier_jour:
        for ouverture, fermeture in page.horaires.get(JOURS[jour.weekday()], []):
            t = datetime.combine(jour, time.fromisoformat(ouverture), fuseau)
            fin_plage = datetime.combine(jour, time.fromisoformat(fermeture), fuseau)
            while t + duree <= fin_plage:  # zoneinfo's "wall clock" arithmetic: 8:00, 8:20, 8:40...
                debut_utc, fin_utc = t.astimezone(UTC), (t + duree).astimezone(UTC)
                if t >= premier and not any(d < fin_utc and f > debut_utc for d, f in pris):
                    libres.append(t)
                t += duree
        jour += timedelta(days=1)
    return libres


# ---------- Booking (16.7c) ----------

def _maintenant() -> datetime:
    from app.routers import agenda

    return agenda.maintenant(UTC)  # same clock as the calendar (frozen in the tests)


def _empreinte(jeton: str, code: str = "") -> str:
    return hashlib.sha256(f"{jeton}|{code}".encode()).hexdigest()


def canaux(db: Session, doctor: Doctor) -> list[str]:
    """Ways the code can go out: text message always; e-mail if the doctor has a MedScribe address."""
    return ["sms", "email"] if courriels.adresse_de(db, doctor)["adresse"] else ["sms"]


def portable_israelien(saisie: str) -> str:
    """"054-412-3456" → "+972544123456"; ErreurApi 422 otherwise (landline, foreign, unreadable: the code would not
    arrive)."""
    try:
        numero = telephones.normaliser(saisie, "IL")
    except telephones.TelephoneInvalide:
        numero = None
    if numero is not None:
        lu = phonenumbers.parse(numero, None)
        genre = phonenumbers.number_type(lu)
        if phonenumbers.region_code_for_number(lu) == "IL" and genre in (
                phonenumbers.PhoneNumberType.MOBILE, phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE):
            return numero
    raise ErreurApi(422, "serveur.prise_rdv_telephone")


def _compter(db: Session, *conditions) -> int:
    return db.scalar(select(func.count(DemandeRendezVous.id)).where(*conditions)) or 0


def _envoyer(db: Session, doctor: Doctor, canal: str, telephone: str, email: str | None, langue: str, sujet: str,
             texte: str, texte_garde: str) -> None:
    """Code or confirmation, through the chosen channel. A text message to a person without a record has no history (the
    log only); an e-mail stays in "Sent" with the secret masked (`texte_garde`)."""
    if canal == "email":
        courriels.envoyer(db, doctor, destinataire=email, genre="rdv_en_ligne", sujet=sujet, texte=texte,
                          texte_garde=texte_garde, langue=langue, automatique=True)
    else:
        statut, _ = sms._transmettre(telephone, texte)
        audit.log(db, doctor.id, f"sms_{statut}", "demande_rdv", None)


def demander(db: Session, page: PageRendezVous, doctor: Doctor, *, debut: datetime, prenom: str, nom: str,
             telephone: str, email: str | None, canal: str, langue: str) -> tuple[DemandeRendezVous, str, str]:
    """(request, token, code). The caller commits."""
    maintenant = _maintenant()
    debut = (debut if debut.tzinfo else debut.replace(tzinfo=fuseau_du_cabinet(doctor))).astimezone(UTC)
    if debut not in {c.astimezone(UTC) for c in creneaux_libres(db, page, doctor, maintenant)}:
        raise ErreurApi(409, "serveur.prise_rdv_creneau_pris")
    numero = portable_israelien(telephone)
    if canal == "email" and "email" not in canaux(db, doctor):
        raise ErreurApi(409, "serveur.prise_rdv_canal_indisponible")
    empreintes = crypto.empreintes_email(doctor.id, numero)
    hier = pour_requete(db, maintenant - timedelta(hours=24))
    par_telephone = _compter(db, DemandeRendezVous.doctor_id == doctor.id,
                             DemandeRendezVous.telephone_empreinte.in_(empreintes), DemandeRendezVous.created_at > hier)
    par_medecin = _compter(db, DemandeRendezVous.doctor_id == doctor.id, DemandeRendezVous.created_at > hier)
    if par_telephone >= DEMANDES_PAR_TELEPHONE or par_medecin >= DEMANDES_PAR_MEDECIN:
        raise ErreurApi(429, "serveur.prise_rdv_trop_de_demandes")
    a_venir = db.scalar(
        select(func.count(RendezVous.id)).join(DemandeRendezVous, DemandeRendezVous.rdv_id == RendezVous.id)
        .where(DemandeRendezVous.doctor_id == doctor.id, DemandeRendezVous.telephone_empreinte.in_(empreintes),
               RendezVous.debut > pour_requete(db, maintenant))) or 0
    if a_venir >= RDV_A_VENIR_PAR_TELEPHONE:
        raise ErreurApi(429, "serveur.prise_rdv_trop_de_rdv")
    jeton, code = secrets.token_urlsafe(24), f"{secrets.randbelow(10**6):06d}"
    demande = DemandeRendezVous(
        doctor_id=doctor.id, jeton_empreinte=_empreinte(jeton), code_empreinte=_empreinte(jeton, code), debut=debut,
        duree_minutes=page.duree_minutes, prenom=prenom, nom=nom, telephone=numero, email=email,
        telephone_empreinte=empreintes[0], canal=canal, langue=langue, created_at=maintenant,
        expire_le=maintenant + timedelta(minutes=CODE_MINUTES))
    db.add(demande)
    db.flush()
    champs = {"medecin": t("medecin.titre", langue, nom=doctor.full_name), "minutes": CODE_MINUTES}
    _envoyer(db, doctor, canal, numero, email, langue, sujet=t("courriel.code_rdv_sujet", langue, **champs),
             texte=t("sms.code_rdv" if canal == "sms" else "courriel.code_rdv", langue, code=code, **champs),
             texte_garde=t("courriel.code_rdv", langue, code=MASQUE, **champs))
    audit.log(db, doctor.id, "prise_rdv_demande", "demande_rdv", demande.id)
    return demande, jeton, code


class Refus(ErreurApi):
    """Refusal shown to the patient, with the number of attempts left when there are any."""

    def __init__(self, status: int, cle: str, essais_restants: int | None = None):
        super().__init__(status, cle)
        self.essais_restants = essais_restants


def confirmer(db: Session, page: PageRendezVous, doctor: Doctor, jeton: str, code: str) -> RendezVous:
    """The right code creates the appointment. The caller commits, EVEN after a refusal: a wrong attempt counts."""
    db.scalars(select(PageRendezVous).where(PageRendezVous.id == page.id).with_for_update()).first()  # one at a time
    demande = db.scalars(select(DemandeRendezVous).where(DemandeRendezVous.jeton_empreinte == _empreinte(jeton),
                                                         DemandeRendezVous.doctor_id == doctor.id)).first()
    if demande is None:
        raise Refus(404, "serveur.prise_rdv_demande_introuvable")
    if demande.confirmee_le is not None:
        raise Refus(410, "serveur.prise_rdv_demande_utilisee")
    if demande.essais >= CODE_ESSAIS:
        raise Refus(410, "serveur.prise_rdv_demande_bloquee")
    maintenant = _maintenant()
    if en_utc(demande.expire_le) <= maintenant:
        raise Refus(410, "serveur.prise_rdv_demande_expiree")
    if not hmac.compare_digest(_empreinte(jeton, (code or "").strip()), demande.code_empreinte):
        demande.essais += 1
        audit.log(db, doctor.id, "prise_rdv_code_faux", "demande_rdv", demande.id)
        if demande.essais >= CODE_ESSAIS:
            raise Refus(410, "serveur.prise_rdv_demande_bloquee")
        raise Refus(403, "serveur.prise_rdv_code_faux", CODE_ESSAIS - demande.essais)
    debut = en_utc(demande.debut)
    libres = {c.astimezone(UTC) for c in creneaux_libres(db, page, doctor, maintenant, sauf_demande=demande.id)}
    if debut not in libres:  # the doctor took this slot in the meantime, or changed their opening hours
        raise Refus(409, "serveur.prise_rdv_creneau_pris")
    annulation = secrets.token_urlsafe(24)
    rdv = RendezVous(doctor_id=doctor.id, nom_libre=f"{demande.prenom} {demande.nom}", debut=debut,
                     duree_minutes=demande.duree_minutes, source="en_ligne", contact_telephone=demande.telephone,
                     contact_email=demande.email, annulation_empreinte=_empreinte(annulation))
    db.add(rdv)
    db.flush()
    demande.confirmee_le, demande.rdv_id = maintenant, rdv.id
    audit.log(db, doctor.id, "rdv_en_ligne", "rendez_vous", rdv.id)
    langue = demande.langue
    quand = debut.astimezone(fuseau_du_cabinet(doctor))
    adresse_lien = f"{get_settings().app_base_url.rstrip('/')}/rdv/annuler/"
    champs = {"prenom": demande.prenom, "medecin": t("medecin.titre", langue, nom=doctor.full_name),
              "date": rappels.date_lisible(quand, langue), "heure": f"{quand:%H:%M}",
              "lieu": rappels.lieu(doctor, langue)}
    _envoyer(db, doctor, demande.canal, demande.telephone, demande.email, langue,
             sujet=t("courriel.rdv_confirmation_sujet", langue, **champs),
             texte=t("sms.rdv_en_ligne" if demande.canal == "sms" else "courriel.rdv_en_ligne", langue,
                     lien=adresse_lien + annulation, **champs),
             texte_garde=t("courriel.rdv_en_ligne", langue, lien=adresse_lien + MASQUE, **champs))
    return rdv


def rdv_a_annuler(db: Session, jeton: str) -> tuple[RendezVous, Doctor, bool]:
    """(appointment, doctor, still cancellable online?); ErreurApi 404 if the link leads nowhere."""
    rdv = None
    if 20 <= len(jeton or "") <= 64:
        rdv = db.scalars(select(RendezVous).where(RendezVous.annulation_empreinte == _empreinte(jeton))).first()
    if rdv is None:
        raise ErreurApi(404, "serveur.prise_rdv_rdv_introuvable")
    doctor = db.get(Doctor, rdv.doctor_id)
    page = db.scalars(select(PageRendezVous).where(PageRendezVous.doctor_id == doctor.id)).first()
    delai = timedelta(hours=page.delai_heures if page else 2)
    return rdv, doctor, en_utc(rdv.debut) - delai > _maintenant()


def annuler(db: Session, jeton: str) -> None:
    """The patient cancels through their link: appointment erased, a task warns the doctor. The caller commits."""
    rdv, doctor, annulable = rdv_a_annuler(db, jeton)
    if not annulable:
        raise ErreurApi(409, "serveur.prise_rdv_trop_tard")
    fuseau = fuseau_du_cabinet(doctor)
    quand = en_utc(rdv.debut).astimezone(fuseau)
    langue = doctor.langue or "he"
    db.add(Tache(doctor_id=doctor.id, echeance=_maintenant().astimezone(fuseau).date(),
                 texte=t("tache.rdv_annule_en_ligne", langue, nom=rdv.nom_libre or "",
                         date=rappels.date_lisible(quand, langue), heure=f"{quand:%H:%M}")))
    audit.log(db, doctor.id, "rdv_annule_en_ligne", "rendez_vous", rdv.id)
    db.delete(rdv)
    db.flush()
