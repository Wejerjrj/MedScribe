"""Langues de l'application (étape 11.7) : la liste unique. Le compte du médecin (`doctors.langue`), l'interface
(`LANGUES` dans js/noyau.js) et les dictionnaires (`static/langues/<code>.json`) la suivent ; un test vérifie qu'ils
restent identiques. Hébreu et arabe s'écrivent de droite à gauche (mise en page miroir, et plus tard les PDF)."""

import re

LANGUES = ("fr", "en", "he", "ar", "ru", "es")
LANGUE_DEFAUT = "fr"
DROITE_A_GAUCHE = ("he", "ar")
VIRGULE_DECIMALE = {"fr", "es", "ru"}  # « 4,5 g » ; les autres langues écrivent « 4.5 g » (PDF, alertes)
# Nom de chaque langue tel que l'écrit la consigne de Jarvis (étape 11.8g-4) : en français, comme ses règles, avec le
# nom d'origine pour lever toute ambiguïté.
# Langue de rédaction du compte-rendu (étape 11.9), pour ses consignes écrites en anglais.
NOMS_EN_ANGLAIS = {"fr": "French", "en": "English", "he": "Hebrew", "ar": "Arabic", "ru": "Russian", "es": "Spanish"}
NOMS_POUR_JARVIS = {"fr": "français", "en": "anglais (English)", "he": "hébreu (עברית)", "ar": "arabe (العربية)",
                    "ru": "russe (Русский)", "es": "espagnol (Español)"}


# ---------- Langue d'un message du médecin (étape 13.7) ----------
# Jarvis et Zikaron répondent dans la langue du message, « sans rapport avec la langue du compte ». Mesure Haiku du
# 21/10 : la règle seule ne suffisait pas (message en russe → réponse en français, la langue de leurs règles) ; le
# serveur reconnaît donc la langue et la dit à l'IA. Hébreu, arabe, russe : à leurs lettres. Français, anglais,
# espagnol : à leurs petits mots, seulement quand c'est net ; jamais aux noms propres ni aux noms de médicaments.
ALPHABETS = {"he": ((0x0590, 0x05FF), (0xFB1D, 0xFB4F)),
             "ar": ((0x0600, 0x06FF), (0x0750, 0x077F), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF)),
             "ru": ((0x0400, 0x04FF),)}
MOTS_DE_LA_LANGUE = {
    "fr": {"le", "la", "les", "des", "un", "une", "du", "de", "et", "est", "pour", "avec", "au", "aux", "ce", "cet",
           "cette", "ces", "ses", "son", "sa", "il", "elle", "à", "en", "que", "qui", "quoi", "combien", "quel",
           "quelle", "quels", "quelles", "ajoute", "mets", "enlève", "retire", "ouvre", "montre", "fais", "écris",
           "rédige", "fois", "par", "pas", "ne", "dans", "sur", "mois", "jour", "jours", "dernier", "derniers",
           "dernière", "eu", "eues", "bonjour", "merci", "oui", "non", "je", "moi", "mon", "ma", "mes", "lundi",
           "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche", "hier", "demain", "aujourd"},
    "en": {"the", "and", "of", "to", "for", "with", "is", "are", "was", "were", "has", "have", "had", "on", "in",
           "at", "this", "that", "what", "how", "many", "much", "which", "who", "put", "add", "remove", "show",
           "open", "write", "give", "please", "times", "three", "twice", "day", "days", "month", "months", "last",
           "his", "her", "my", "me", "you", "yes", "no", "did", "does", "do", "there", "monday", "tuesday",
           "wednesday", "thursday", "friday", "saturday", "sunday", "today", "tomorrow", "yesterday"},
    "es": {"el", "los", "las", "del", "al", "de", "para", "con", "es", "está", "y", "que", "en", "un", "una", "no",
           "pon", "añade", "agrega", "quita", "muestra", "abre", "escribe", "veces", "día", "días", "por", "qué",
           "cuántos", "cuántas", "cuánto", "hubo", "paciente", "consulta", "consultas", "mes", "meses", "sí",
           "gracias", "hola", "su", "sus", "mi", "este", "esta", "lunes", "martes", "miércoles", "jueves",
           "viernes", "sábado", "domingo", "hoy", "mañana", "ayer"},
}


def _alphabet(c: str) -> str | None:
    return next((code for code, plages in ALPHABETS.items() if any(a <= ord(c) <= b for a, b in plages)), None)


def langue_du_texte(texte: str) -> str | None:
    """Code de la langue d'un message ; « latin » : lettres latines dont la langue n'est pas nette (l'IA juge) ; None :
    aucune langue visible (un nom, des chiffres, « ok »). Un nom écrit dans un autre alphabet (« Ajoute Acamol à יוסי
    כהן ») ne décide pas : les petits mots d'abord, l'alphabet seulement s'il fait la moitié des lettres au moins."""
    lettres = [c for c in texte or "" if c.isalpha()]
    if not lettres:
        return None
    parts = {code: sum(_alphabet(c) == code for c in lettres) / len(lettres) for code in ALPHABETS}
    alphabet = max(parts, key=parts.get)
    if parts[alphabet] >= 0.5:
        return alphabet
    mots = [m for m in re.split(r"[^\w]+", texte.lower()) if m and not m.isdigit()]
    scores = sorted(((sum(m in liste for m in mots) + (code == "es") * ("¿" in texte or "¡" in texte) * 2, code)
                     for code, liste in MOTS_DE_LA_LANGUE.items()), reverse=True)
    if scores[0][0] >= 1 and scores[0][0] > scores[1][0]:
        return scores[0][1]
    if parts[alphabet] >= 0.3:
        return alphabet
    return "latin" if len(mots) > 3 else None


def _texte_du_message(contenu) -> str:
    """Texte d'un message de la conversation : une chaîne, ou une liste de blocs (image jointe + texte)."""
    if isinstance(contenu, str):
        return contenu
    return " ".join(b.get("text", "") for b in contenu or [] if isinstance(b, dict) and b.get("type") == "text")


def langue_de_reponse(message: str, historique, langue_compte: str) -> str | None:
    """Langue de la réponse, comme le dit la règle de Jarvis et de Zikaron : celle du message ; sinon (un nom, des
    chiffres) celle du dernier message du médecin qui en montre une ; sinon celle du compte. None : lettres latines
    sans langue nette, l'IA juge elle-même."""
    for texte in (message, *(_texte_du_message(m.content) for m in reversed(historique or []) if m.role == "user")):
        code = langue_du_texte(texte)
        if code == "latin":
            return None
        if code:
            return code
    return langue_compte if langue_compte in LANGUES else LANGUE_DEFAUT
