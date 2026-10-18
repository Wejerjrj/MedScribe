"""Langues de l'application (étape 11.7) : la liste unique. Le compte du médecin (`doctors.langue`), l'interface
(`LANGUES` dans app.js) et les dictionnaires (`static/langues/<code>.json`) la suivent ; un test vérifie qu'ils
restent identiques. Hébreu et arabe s'écrivent de droite à gauche (mise en page miroir, et plus tard les PDF)."""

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
