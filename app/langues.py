"""Langues de l'application (étape 11.7) : la liste unique. Le compte du médecin (`doctors.langue`), l'interface
(`LANGUES` dans app.js) et les dictionnaires (`static/langues/<code>.json`) la suivent ; un test vérifie qu'ils
restent identiques. Hébreu et arabe s'écrivent de droite à gauche (mise en page miroir, et plus tard les PDF)."""

LANGUES = ("fr", "en", "he", "ar", "ru", "es")
LANGUE_DEFAUT = "fr"
DROITE_A_GAUCHE = ("he", "ar")
