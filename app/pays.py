"""Pays du cabinet (étape 12.8) : Israël, ou France pour les comptes d'avant 12.8.

Depuis 13.5b (produit vendu en Israël seulement), l'inscription et « Mon compte » ne demandent plus de pays : tout
nouveau compte est israélien. Depuis 13.5c, plus rien ne lit le pays d'un compte (consentement en hébreu et SMS vers
Israël pour tous) ; seules les démos se servent encore d'ici. Ce module part avec la colonne `doctors.pays` en 13.5d.
"""

PAYS = {
    "IL": {"nom": "Israël", "fuseau": "Asia/Jerusalem"},
    "FR": {"nom": "France", "fuseau": "Europe/Paris"},
}
PAYS_ANCIENS_COMPTES = "FR"  # colonne `doctors.pays` : comptes d'avant 12.8 (passés en Israël en 13.5d)


def appliquer(doctor, pays: str) -> None:
    """Pays du cabinet et ce qui en découle (le fuseau des rappels)."""
    doctor.pays = pays
    doctor.fuseau = PAYS[pays]["fuseau"]
