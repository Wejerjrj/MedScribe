"""Page publique de prise de rendez-vous du médecin (étape 16.7, demande du propriétaire : « à tout prix »).

16.7a : réglages. Une page par médecin, ÉTEINTE par défaut, à une adresse tirée au hasard (`/rdv/<lien>`) : jamais le
nom du médecin (on ne devine pas les pages des autres), et un lien qui a fuité se remplace (`nouveau_lien`). Heures
d'ouverture par jour de la semaine, à l'heure du CABINET (`doctors.fuseau`) ; défaut : semaine israélienne, dimanche au
jeudi, 8 h–13 h et 16 h–19 h. Rien de médical ici.

16.7b : créneaux libres = heures d'ouverture découpées en créneaux de `duree_minutes`, à l'heure du cabinet (pas de
temps « horloge murale » : 8 h reste 8 h après le changement d'heure), moins les rendez-vous qui les chevauchent (TOUS
ceux du médecin, même d'un patient archivé), moins ce qui commence avant `maintenant + delai_heures`, jusqu'à
`horizon_jours` jours après aujourd'hui, moins les créneaux TENUS par une demande en cours.

16.7c : réserver. Le patient choisit un créneau libre et donne prénom, nom, portable israélien, e-mail facultatif (aucun
motif). Un code à 6 chiffres part par SMS ou par e-mail (boîte MedScribe du médecin) ; le créneau est tenu `CODE_MINUTES`
minutes ; `CODE_ESSAIS` essais. Le bon code crée le rendez-vous « pris en ligne » (nom libre : jamais rattaché seul à un
dossier, l'identité n'est pas prouvée) et envoie la confirmation avec un lien d'annulation, sans rien de médical.
Limites : par téléphone (`DEMANDES_PAR_TELEPHONE` par 24 h, `RDV_A_VENIR_PAR_TELEPHONE`), par médecin et par jour ; par
adresse IP dans le routeur. Jetons de la demande et de l'annulation : 192 bits, gardés seulement hachés."""

import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

import phonenumbers
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit, courriels, crypto, rappels, sms, telephones
from app.config import FUSEAU, get_settings
from app.i18n import ErreurApi, t
from app.models import DemandeRendezVous, Doctor, PageRendezVous, RendezVous, Tache

CODE_MINUTES = 10
CODE_ESSAIS = 5
DEMANDES_PAR_TELEPHONE = 3  # par 24 h et par médecin : un patient qui hésite, pas un robot
RDV_A_VENIR_PAR_TELEPHONE = 2
DEMANDES_PAR_MEDECIN = 100  # par 24 h : au-delà, quelqu'un inonde la page
MASQUE = "•••"

DUREE_MAX_RDV = timedelta(minutes=480)  # même borne que RdvIn.duree_minutes : un rendez-vous plus ancien ne déborde pas

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")  # index = datetime.weekday()
HEURE_RE = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
PLAGES_MAX = 4  # par jour (matin, après-midi, soir : 4 laisse de la marge)
DUREES = (10, 15, 20, 30, 45, 60)
SEMAINE_ISRAEL = [["08:00", "13:00"], ["16:00", "19:00"]]
HORAIRES_DEFAUT = {j: (SEMAINE_ISRAEL if j in ("dimanche", "lundi", "mardi", "mercredi", "jeudi") else [])
                   for j in JOURS}


def nouveau_lien() -> str:
    return secrets.token_urlsafe(12)  # 16 caractères, 96 bits : impossible à deviner


def minutes(heure: str) -> int:
    h, m = heure.split(":")
    return int(h) * 60 + int(m)


def plages_valides(plages: list) -> list[list[str]]:
    """Plages d'un jour, triées ; ValueError si l'une est mal écrite, vide, à l'envers, ou si deux se chevauchent."""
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
    for avant, apres in zip(propres, propres[1:], strict=False):
        if minutes(apres[0]) < minutes(avant[1]):
            raise ValueError("plages qui se chevauchent")
    return propres


def page_de(db: Session, doctor: Doctor) -> PageRendezVous:
    """La page du médecin, créée (éteinte, réglages par défaut) à la première lecture (le commit est fait par
    l'appelant)."""
    page = db.scalars(select(PageRendezVous).where(PageRendezVous.doctor_id == doctor.id)).first()
    if page is None:
        page = PageRendezVous(doctor_id=doctor.id, lien=nouveau_lien(), horaires=HORAIRES_DEFAUT)
        db.add(page)
        db.flush()
    return page


def fuseau_du_cabinet(doctor: Doctor) -> ZoneInfo:
    return ZoneInfo(doctor.fuseau) if doctor.fuseau else FUSEAU


def _utc(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=UTC)  # SQLite rend des dates sans fuseau (stockées en UTC)


def occupes(db: Session, doctor: Doctor, debut: datetime, fin: datetime) -> list[tuple[datetime, datetime]]:
    """(début, fin) en UTC des rendez-vous du médecin qui peuvent toucher [debut, fin[ — tous, même d'un patient
    archivé (`agenda._visibles` les masque à l'écran, mais l'heure est prise)."""
    lignes = db.scalars(select(RendezVous).where(RendezVous.doctor_id == doctor.id,
                                                 RendezVous.debut >= _sqlite(db, debut - DUREE_MAX_RDV),
                                                 RendezVous.debut < _sqlite(db, fin)))
    return [(_utc(r.debut), _utc(r.debut) + timedelta(minutes=r.duree_minutes)) for r in lignes]


def _sqlite(db: Session, d: datetime) -> datetime:
    """SQLite compare des dates sans fuseau, gardées en UTC : on convertit en UTC AVANT d'ôter le fuseau (une heure
    d'Israël comparée telle quelle serait décalée de 2 ou 3 heures)."""
    return d.astimezone(UTC).replace(tzinfo=None) if db.bind.dialect.name == "sqlite" else d


def tenus(db: Session, doctor: Doctor, maintenant: datetime, sauf: int | None = None) -> list[tuple[datetime, datetime]]:
    """Créneaux tenus par une demande en cours (ni confirmée, ni expirée, ni bloquée), `sauf` la demande donnée."""
    lignes = db.scalars(select(DemandeRendezVous).where(
        DemandeRendezVous.doctor_id == doctor.id, DemandeRendezVous.confirmee_le.is_(None),
        DemandeRendezVous.essais < CODE_ESSAIS, DemandeRendezVous.expire_le > _sqlite(db, maintenant)))
    return [(_utc(d.debut), _utc(d.debut) + timedelta(minutes=d.duree_minutes)) for d in lignes if d.id != sauf]


def creneaux_libres(db: Session, page: PageRendezVous, doctor: Doctor, maintenant: datetime,
                    sauf_demande: int | None = None) -> list[datetime]:
    """Débuts des créneaux libres, à l'heure du cabinet, dans l'ordre."""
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
            while t + duree <= fin_plage:  # arithmétique « horloge murale » de zoneinfo : 8 h, 8 h 20, 8 h 40...
                debut_utc, fin_utc = t.astimezone(UTC), (t + duree).astimezone(UTC)
                if t >= premier and not any(d < fin_utc and f > debut_utc for d, f in pris):
                    libres.append(t)
                t += duree
        jour += timedelta(days=1)
    return libres


# ---------- Réserver (16.7c) ----------

def _maintenant() -> datetime:
    from app.routers import agenda

    return agenda.maintenant(UTC)  # même horloge que l'agenda (fixée dans les tests)


def _empreinte(jeton: str, code: str = "") -> str:
    return hashlib.sha256(f"{jeton}|{code}".encode()).hexdigest()


def canaux(db: Session, doctor: Doctor) -> list[str]:
    """Par où le code peut partir : SMS toujours ; e-mail si le médecin a une adresse MedScribe."""
    return ["sms", "email"] if courriels.adresse_de(db, doctor)["adresse"] else ["sms"]


def portable_israelien(saisie: str) -> str:
    """« 054-412-3456 » → « +972544123456 » ; ErreurApi 422 sinon (fixe, étranger, illisible : le code n'arriverait pas)."""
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
    """Code ou confirmation, par le canal choisi. Un SMS à une personne sans dossier n'a pas d'historique (le journal
    seulement) ; un e-mail reste dans « Envoyés » avec le secret masqué (`texte_garde`)."""
    if canal == "email":
        courriels.envoyer(db, doctor, destinataire=email, genre="rdv_en_ligne", sujet=sujet, texte=texte,
                          texte_garde=texte_garde, langue=langue, automatique=True)
    else:
        statut, _ = sms._transmettre(telephone, texte)
        audit.log(db, doctor.id, f"sms_{statut}", "demande_rdv", None)


def demander(db: Session, page: PageRendezVous, doctor: Doctor, *, debut: datetime, prenom: str, nom: str,
             telephone: str, email: str | None, canal: str, langue: str) -> tuple[DemandeRendezVous, str, str]:
    """(demande, jeton, code). Le commit est fait par l'appelant."""
    maintenant = _maintenant()
    debut = (debut if debut.tzinfo else debut.replace(tzinfo=fuseau_du_cabinet(doctor))).astimezone(UTC)
    if debut not in {c.astimezone(UTC) for c in creneaux_libres(db, page, doctor, maintenant)}:
        raise ErreurApi(409, "serveur.prise_rdv_creneau_pris")
    numero = portable_israelien(telephone)
    if canal == "email" and "email" not in canaux(db, doctor):
        raise ErreurApi(409, "serveur.prise_rdv_canal_indisponible")
    empreintes = crypto.empreintes_email(doctor.id, numero)
    hier = _sqlite(db, maintenant - timedelta(hours=24))
    par_telephone = _compter(db, DemandeRendezVous.doctor_id == doctor.id,
                             DemandeRendezVous.telephone_empreinte.in_(empreintes), DemandeRendezVous.created_at > hier)
    par_medecin = _compter(db, DemandeRendezVous.doctor_id == doctor.id, DemandeRendezVous.created_at > hier)
    if par_telephone >= DEMANDES_PAR_TELEPHONE or par_medecin >= DEMANDES_PAR_MEDECIN:
        raise ErreurApi(429, "serveur.prise_rdv_trop_de_demandes")
    a_venir = db.scalar(
        select(func.count(RendezVous.id)).join(DemandeRendezVous, DemandeRendezVous.rdv_id == RendezVous.id)
        .where(DemandeRendezVous.doctor_id == doctor.id, DemandeRendezVous.telephone_empreinte.in_(empreintes),
               RendezVous.debut > _sqlite(db, maintenant))) or 0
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
    """Refus montré au patient, avec le nombre d'essais restants quand il y en a."""

    def __init__(self, status: int, cle: str, essais_restants: int | None = None):
        super().__init__(status, cle)
        self.essais_restants = essais_restants


def confirmer(db: Session, page: PageRendezVous, doctor: Doctor, jeton: str, code: str) -> RendezVous:
    """Le bon code crée le rendez-vous. Le commit est fait par l'appelant, MÊME après un refus : un essai faux compte."""
    db.scalars(select(PageRendezVous).where(PageRendezVous.id == page.id).with_for_update()).first()  # une à la fois
    demande = db.scalars(select(DemandeRendezVous).where(DemandeRendezVous.jeton_empreinte == _empreinte(jeton),
                                                         DemandeRendezVous.doctor_id == doctor.id)).first()
    if demande is None:
        raise Refus(404, "serveur.prise_rdv_demande_introuvable")
    if demande.confirmee_le is not None:
        raise Refus(410, "serveur.prise_rdv_demande_utilisee")
    if demande.essais >= CODE_ESSAIS:
        raise Refus(410, "serveur.prise_rdv_demande_bloquee")
    maintenant = _maintenant()
    if _utc(demande.expire_le) <= maintenant:
        raise Refus(410, "serveur.prise_rdv_demande_expiree")
    if not hmac.compare_digest(_empreinte(jeton, (code or "").strip()), demande.code_empreinte):
        demande.essais += 1
        audit.log(db, doctor.id, "prise_rdv_code_faux", "demande_rdv", demande.id)
        if demande.essais >= CODE_ESSAIS:
            raise Refus(410, "serveur.prise_rdv_demande_bloquee")
        raise Refus(403, "serveur.prise_rdv_code_faux", CODE_ESSAIS - demande.essais)
    debut = _utc(demande.debut)
    libres = {c.astimezone(UTC) for c in creneaux_libres(db, page, doctor, maintenant, sauf_demande=demande.id)}
    if debut not in libres:  # le médecin a pris ce créneau entre-temps, ou changé ses heures d'ouverture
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
    """(rendez-vous, médecin, encore annulable en ligne ?) ; ErreurApi 404 si le lien ne mène à rien."""
    rdv = None
    if 20 <= len(jeton or "") <= 64:
        rdv = db.scalars(select(RendezVous).where(RendezVous.annulation_empreinte == _empreinte(jeton))).first()
    if rdv is None:
        raise ErreurApi(404, "serveur.prise_rdv_rdv_introuvable")
    doctor = db.get(Doctor, rdv.doctor_id)
    page = db.scalars(select(PageRendezVous).where(PageRendezVous.doctor_id == doctor.id)).first()
    delai = timedelta(hours=page.delai_heures if page else 2)
    return rdv, doctor, _utc(rdv.debut) - delai > _maintenant()


def annuler(db: Session, jeton: str) -> None:
    """Le patient annule par son lien : rendez-vous effacé, une tâche prévient le médecin. Commit par l'appelant."""
    rdv, doctor, annulable = rdv_a_annuler(db, jeton)
    if not annulable:
        raise ErreurApi(409, "serveur.prise_rdv_trop_tard")
    fuseau = fuseau_du_cabinet(doctor)
    quand = _utc(rdv.debut).astimezone(fuseau)
    langue = doctor.langue or "he"
    db.add(Tache(doctor_id=doctor.id, echeance=_maintenant().astimezone(fuseau).date(),
                 texte=t("tache.rdv_annule_en_ligne", langue, nom=rdv.nom_libre or "",
                         date=rappels.date_lisible(quand, langue), heure=f"{quand:%H:%M}")))
    audit.log(db, doctor.id, "rdv_annule_en_ligne", "rendez_vous", rdv.id)
    db.delete(rdv)
    db.flush()
