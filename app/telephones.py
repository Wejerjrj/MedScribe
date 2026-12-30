"""Phone numbers with the country (step 11.5), checked by `phonenumbers` (port of Google's reference library, numbering data
of every country).

Stored in international E.164 format (+33612345678): essential to send messages to patients (11.11 to 11.13). A number is
accepted only if it exists for the chosen country (strict rule: a text message to the wrong number is a health data leak).
Old numbers without a country code are never guessed: "05 41 23 45 67" can be a French landline or an Israeli mobile
(054-123-4567); they stay as they are, flagged to check.
"""

import phonenumbers

from app.i18n import t

PAYS_DEFAUT = "IL"  # product sold in Israel (13.5c): a number without a country code or chosen country is Israeli


class TelephoneInvalide(ValueError):
    """Message meant for the doctor (returned in the validation error)."""


def normaliser(saisie: str | None, pays: str | None) -> str | None:
    """Number typed + country chosen → "+33612345678". A written country code ("+972...", "0033...") wins over the
    country. Empty → None. Raises TelephoneInvalide if the number does not exist for this country."""
    if saisie is None or not saisie.strip():
        return None
    region = (pays or PAYS_DEFAUT).strip().upper()
    if region not in phonenumbers.SUPPORTED_REGIONS:
        raise TelephoneInvalide(t("serveur.tel_pays_inconnu"))
    try:
        numero = phonenumbers.parse(saisie, region)
    except phonenumbers.NumberParseException:
        raise TelephoneInvalide(t("serveur.tel_illisible")) from None
    if not phonenumbers.is_valid_number(numero):
        raise TelephoneInvalide(t("serveur.tel_invalide"))
    return phonenumbers.format_number(numero, phonenumbers.PhoneNumberFormat.E164)


def decrire(valeur: str | None) -> dict | None:
    """Number saved in international format → country, country code, national form (to edit it) and readable form. None
    for an old number without a country code (to be checked by the doctor) or an empty number."""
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
    """Readable form ("+33 6 12 34 56 78"); an old number is shown as it is."""
    infos = decrire(valeur)
    return infos["affiche"] if infos else valeur
