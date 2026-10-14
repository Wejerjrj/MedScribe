"""Numéros de téléphone avec le pays (étape 11.5), vérifiés par `phonenumbers` (portage de la bibliothèque de référence
de Google, données de numérotation de chaque pays).

Stockage au format international E.164 (+33612345678) : indispensable pour envoyer des messages aux patients
(11.11 à 11.13). Un numéro n'est accepté que s'il existe pour le pays choisi (règle stricte : un SMS au mauvais
numéro est une fuite de données de santé). Les anciens numéros sans indicatif ne sont jamais devinés : « 05 41 23 45
67 » peut être un fixe français ou un portable israélien (054-123-4567) ; ils restent tels quels, signalés à vérifier.
"""

import phonenumbers

PAYS_DEFAUT = "FR"  # marché principal : un numéro sans indicatif ni pays choisi est français


class TelephoneInvalide(ValueError):
    """Message destiné au médecin (renvoyé dans l'erreur de validation)."""


def normaliser(saisie: str | None, pays: str | None) -> str | None:
    """Numéro saisi + pays choisi → « +33612345678 ». Un indicatif écrit (« +972... », « 0033... ») l'emporte sur le
    pays. Vide → None. Lève TelephoneInvalide si le numéro n'existe pas pour ce pays."""
    if saisie is None or not saisie.strip():
        return None
    region = (pays or PAYS_DEFAUT).strip().upper()
    if region not in phonenumbers.SUPPORTED_REGIONS:
        raise TelephoneInvalide("Pays du numéro de téléphone inconnu.")
    try:
        numero = phonenumbers.parse(saisie, region)
    except phonenumbers.NumberParseException:
        raise TelephoneInvalide("Numéro de téléphone illisible.") from None
    if not phonenumbers.is_valid_number(numero):
        raise TelephoneInvalide("Numéro de téléphone invalide pour le pays choisi : vérifiez le pays et le numéro.")
    return phonenumbers.format_number(numero, phonenumbers.PhoneNumberFormat.E164)


def decrire(valeur: str | None) -> dict | None:
    """Numéro enregistré au format international → pays, indicatif, forme nationale (pour le modifier) et forme
    lisible. None pour un ancien numéro sans indicatif (à vérifier par le médecin) ou un numéro vide."""
    if not valeur or not valeur.startswith("+"):
        return None
    try:
        numero = phonenumbers.parse(valeur, None)
    except phonenumbers.NumberParseException:
        return None
    if not phonenumbers.is_valid_number(numero):
        return None
    return {
        "pays": phonenumbers.region_code_for_number(numero),
        "indicatif": f"+{numero.country_code}",
        "national": phonenumbers.format_number(numero, phonenumbers.PhoneNumberFormat.NATIONAL),
        "affiche": phonenumbers.format_number(numero, phonenumbers.PhoneNumberFormat.INTERNATIONAL),
    }


def affiche(valeur: str | None) -> str | None:
    """Forme lisible (« +33 6 12 34 56 78 ») ; un ancien numéro est affiché tel quel."""
    infos = decrire(valeur)
    return infos["affiche"] if infos else valeur
