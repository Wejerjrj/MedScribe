"""Closing a doctor's account (step 18.7h: Apple's rule 5.1.1(v), the person's right).

The doctor closes their account themselves (`POST /api/auth/fermeture`: password, plus a two-factor code if they turned it
on). Effects, AT ONCE: login refused, sessions closed, booking page turned off, PDF links and their patients' spaces closed,
no more reminders. **Nothing is erased**: a grace period of `COMPTE_GRACE_JOURS` (30) during which the account can be
reopened (`python -m app.fermeture --rouvrir <e-mail>`).

ERASING itself does not exist: it waits for the lawyer's advice on medical record retention (who keeps what, for how long:
`docs/launch.md` §2.2 question 12). When the day comes it will be done here, never elsewhere; `a_effacer` already lists the
accounts whose period is over. No function of this module removes any data (a test checks it).

    python -m app.fermeture                   # closed accounts, with the date they could be erased
    python -m app.fermeture --rouvrir <mail>  # reopens an account still within its grace period"""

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
    """Closes the account (the caller commits); returns the date from which it could be erased."""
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
    """Reopens the account of this e-mail (the caller commits). The closed pages, links and spaces STAY closed: the doctor
    reopens them themselves, one by one, knowingly."""
    doctor = db.scalars(select(Doctor).where(Doctor.email == email.strip().lower())).first()
    if doctor is None or doctor.fermeture_demandee_le is None:
        return False
    doctor.fermeture_demandee_le = None
    revoquer_sessions(doctor)
    audit.log(db, doctor.id, "compte_rouvert", "auth", doctor.id)
    return True


def a_effacer(db: Session) -> list[Doctor]:
    """Closed accounts whose grace period is over (to be handled by hand until the lawyer has answered)."""
    maintenant = datetime.now(UTC)
    return [d for d in db.scalars(select(Doctor).where(Doctor.fermeture_demandee_le.is_not(None)))
            if fin_du_delai(d) <= maintenant]


def main(args: list[str]) -> int:
    from app.database import SessionLocal

    with SessionLocal() as db:
        if args[:1] == ["--rouvrir"] and len(args) == 2:
            if not rouvrir(db, args[1]):
                print("No closed account for this e-mail.")
                return 1
            db.commit()
            print("Account reopened (its pages, links and patient spaces stay closed: the doctor reopens them).")
            return 0
        fermes = list(db.scalars(select(Doctor).where(Doctor.fermeture_demandee_le.is_not(None))))
        for d in fermes:
            echu = "PERIOD OVER" if fin_du_delai(d) <= datetime.now(UTC) else "within the period"
            print(f"{d.email}: closed on {en_utc(d.fermeture_demandee_le):%d/%m/%Y}, can be erased from "
                  f"{fin_du_delai(d):%d/%m/%Y} ({echu})")
        print(f"{len(fermes)} account(s) closed. Nothing is erased automatically (waiting for the lawyer's opinion).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
