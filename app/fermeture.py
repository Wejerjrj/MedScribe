"""Fermeture du compte d'un médecin (étape 18.7h : règle 5.1.1(v) d'Apple, droit de la personne).

Le médecin ferme son compte lui-même (`POST /api/auth/fermeture` : mot de passe, plus un code de double authentification s'il
l'a activée). Effets, TOUT DE SUITE : connexion refusée, sessions fermées, page de rendez-vous éteinte, liens de PDF et
espaces de ses patients fermés, plus de rappels. **Rien n'est effacé** : délai de grâce de `COMPTE_GRACE_JOURS` (30) pendant
lequel on peut rouvrir le compte (`python -m app.fermeture --rouvrir <e-mail>`).

L'EFFACEMENT lui-même n'existe pas : il attend l'avis de l'avocat sur la conservation du dossier médical (qui garde quoi,
combien de temps : `docs/lancement_fr.md` §2.2 question 12). Le jour venu il se fera ici, jamais ailleurs ; `a_effacer`
liste déjà les comptes dont le délai est passé. Aucune fonction de ce module ne supprime rien (un test le vérifie).

    python -m app.fermeture                   # comptes fermés, avec la date d'effacement possible
    python -m app.fermeture --rouvrir <mail>  # rouvre un compte encore dans son délai de grâce"""

import sys
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.config import get_settings
from app.database import en_utc
from app.models import AccesPatient, Doctor, LienDocument, PageRendezVous
from app.security import revoquer_sessions


def fin_du_delai(doctor: Doctor) -> datetime:
    return en_utc(doctor.fermeture_demandee_le) + timedelta(days=get_settings().compte_grace_jours)


def fermer(db: Session, doctor: Doctor) -> datetime:
    """Ferme le compte (commit par l'appelant) ; renvoie la date à partir de laquelle il pourrait être effacé."""
    maintenant = datetime.now(UTC)
    doctor.fermeture_demandee_le = maintenant
    revoquer_sessions(doctor)
    for page in db.scalars(select(PageRendezVous).where(PageRendezVous.doctor_id == doctor.id)):
        page.active = False
    for lien in db.scalars(select(LienDocument).where(LienDocument.doctor_id == doctor.id,
                                                      LienDocument.revoque_le.is_(None))):
        lien.revoque_le = maintenant
    for acces in db.scalars(select(AccesPatient).where(AccesPatient.doctor_id == doctor.id,
                                                       AccesPatient.revoque_le.is_(None))):
        acces.revoque_le = maintenant
        acces.session_version += 1
        acces.code_empreinte = None
    audit.log(db, doctor.id, "compte_ferme", "auth", doctor.id)
    return fin_du_delai(doctor)


def rouvrir(db: Session, email: str) -> bool:
    """Rouvre le compte de cet e-mail (commit par l'appelant). Les pages, liens et espaces fermés RESTENT fermés :
    le médecin les rouvre lui-même, un par un, en connaissance de cause."""
    doctor = db.scalars(select(Doctor).where(Doctor.email == email.strip().lower())).first()
    if doctor is None or doctor.fermeture_demandee_le is None:
        return False
    doctor.fermeture_demandee_le = None
    revoquer_sessions(doctor)
    audit.log(db, doctor.id, "compte_rouvert", "auth", doctor.id)
    return True


def a_effacer(db: Session) -> list[Doctor]:
    """Comptes fermés dont le délai de grâce est passé (à traiter à la main tant que l'avocat n'a pas répondu)."""
    maintenant = datetime.now(UTC)
    return [d for d in db.scalars(select(Doctor).where(Doctor.fermeture_demandee_le.is_not(None)))
            if fin_du_delai(d) <= maintenant]


def main(args: list[str]) -> int:
    from app.database import SessionLocal

    with SessionLocal() as db:
        if args[:1] == ["--rouvrir"] and len(args) == 2:
            if not rouvrir(db, args[1]):
                print("Aucun compte fermé pour cet e-mail.")
                return 1
            db.commit()
            print("Compte rouvert (ses pages, liens et espaces patients restent fermés : il les rouvre lui-même).")
            return 0
        fermes = list(db.scalars(select(Doctor).where(Doctor.fermeture_demandee_le.is_not(None))))
        for d in fermes:
            echu = "DÉLAI PASSÉ" if fin_du_delai(d) <= datetime.now(UTC) else "dans le délai"
            print(f"{d.email} : fermé le {en_utc(d.fermeture_demandee_le):%d/%m/%Y}, effaçable dès le "
                  f"{fin_du_delai(d):%d/%m/%Y} ({echu})")
        print(f"{len(fermes)} compte(s) fermé(s). Rien n'est effacé automatiquement (avis de l'avocat attendu).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
