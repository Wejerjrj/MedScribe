"""Languages of the application (step 11.7): the single list. The doctor's account (`doctors.langue`), the interface
(`LANGUES` in js/noyau.js) and the dictionaries (`static/langues/<code>.json`) follow it; a test checks that they stay
identical. Hebrew and Arabic are written from right to left (mirrored layout, and later the PDFs)."""

import re

LANGUES = ("fr", "en", "he", "ar", "ru", "es")
LANGUE_DEFAUT = "fr"
DROITE_A_GAUCHE = ("he", "ar")
VIRGULE_DECIMALE = {"fr", "es", "ru"}  # "4,5 g"; the other languages write "4.5 g" (PDF, warnings)
# Name of each language as Jarvis's instruction writes it (step 11.8g-4): in French, like its rules, with the native name to
# remove any ambiguity.
# Language in which the report is written (step 11.9), for its instructions written in English.
NOMS_EN_ANGLAIS = {"fr": "French", "en": "English", "he": "Hebrew", "ar": "Arabic", "ru": "Russian", "es": "Spanish"}
NOMS_POUR_JARVIS = {"fr": "français", "en": "anglais (English)", "he": "hébreu (עברית)", "ar": "arabe (العربية)",
                    "ru": "russe (Русский)", "es": "espagnol (Español)"}


# ---------- Language of a doctor's message (step 13.7) ----------
# Jarvis and Zikaron answer in the language of the message, "regardless of the account's language". Haiku measurement of
# 21/10: the rule alone was not enough (message in Russian → answer in French, the language of their rules); so the server
# recognises the language and tells the AI. Hebrew, Arabic, Russian: by their letters. French, English, Spanish: by their
# small words, only when it is clear; never by proper names or drug names.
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
    """Language code of a message; "latin": Latin letters whose language is not clear (the AI decides); None: no visible
    language (a name, digits, "ok"). A name written in another alphabet ("Ajoute Acamol à יוסי כהן") does not decide:
    the small words first, the alphabet only if it makes up at least half of the letters."""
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
    """Text of a conversation message: a string, or a list of blocks (attached image + text)."""
    if isinstance(contenu, str):
        return contenu
    return " ".join(b.get("text", "") for b in contenu or [] if isinstance(b, dict) and b.get("type") == "text")


def langue_de_reponse(message: str, historique, langue_compte: str) -> str | None:
    """Language of the answer, as Jarvis's and Zikaron's rule says: that of the message; otherwise (a name, digits) that
    of the doctor's last message that shows one; otherwise the account's. None: Latin letters without a clear language,
    the AI decides itself."""
    for texte in (message, *(_texte_du_message(m.content) for m in reversed(historique or []) if m.role == "user")):
        code = langue_du_texte(texte)
        if code == "latin":
            return None
        if code:
            return code
    return langue_compte if langue_compte in LANGUES else LANGUE_DEFAUT
