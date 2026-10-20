"""Pays du cabinet (étape 12.8) : Israël (marché principal, proposé par défaut à l'inscription) ou France.

Choisi à l'inscription, modifiable dans « Mon compte ». Il fixe le fuseau du cabinet (heure des rappels SMS), la
langue d'un compte créé sans langue, le pays proposé pour les téléphones, le format du code postal, et les SMS ne
partent que vers les numéros de ce pays (`sms.verifier_destinataire`). Les comptes d'avant 12.8 sont en France.
"""

import re

PAYS = {
    "IL": {"nom": "Israël", "fuseau": "Asia/Jerusalem", "langue": "he", "code_postal": r"\d{7}"},  # מיקוד : 7 chiffres
    "FR": {"nom": "France", "fuseau": "Europe/Paris", "langue": "fr", "code_postal": r"\d{5}"},
}
CODES = tuple(PAYS)
PAYS_DEFAUT = "IL"  # inscription
PAYS_ANCIENS_COMPTES = "FR"  # colonne `doctors.pays` : comptes d'avant 12.8 (passés en Israël en 13.5d)


def code_postal_valide(code_postal: str | None, pays: str) -> bool:
    return bool(code_postal) and re.fullmatch(PAYS[pays]["code_postal"], code_postal) is not None


def appliquer(doctor, pays: str) -> None:
    """Pays du cabinet et ce qui en découle (le fuseau des rappels)."""
    doctor.pays = pays
    doctor.fuseau = PAYS[pays]["fuseau"]
