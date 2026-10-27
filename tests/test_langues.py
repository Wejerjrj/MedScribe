"""Étape 11.7 : langues de l'application (français, anglais, hébreu, arabe, russe, espagnol). La langue est retenue sur
le compte du médecin ; les textes sont dans un dictionnaire par langue (une clé par phrase, les mêmes clés partout) ;
hébreu et arabe s'affichent de droite à gauche. Premiers écrans traduits : connexion, menu, Réglages."""

import json
import re
from pathlib import Path

import pytest

from app.langues import DROITE_A_GAUCHE, LANGUES
from tests.conftest import PROFIL
from tests.interface import source_js
from tests.test_jarvis import journal

STATIC = Path(__file__).parent.parent / "app" / "static"
SOURCE = source_js()
# Pages publiques (lien vers un document, 16.5e3 ; prise de rendez-vous, 16.7c) : leur propre tr(), mêmes dictionnaires.
PAGE_DOCUMENT = chr(10).join((STATIC / f).read_text(encoding="utf-8") for f in ("document.js", "rdv.js", "patient.js"))
CSS = (STATIC / "style.css").read_text(encoding="utf-8")


def dictionnaire(code: str) -> dict:
    return json.loads((STATIC / "langues" / f"{code}.json").read_text(encoding="utf-8"))


FR = dictionnaire("fr")
AUTRES = [code for code in LANGUES if code != "fr"]

# Formes du pluriel que chaque langue distingue (règles CLDR, celles qu'applique Intl.PluralRules dans le navigateur) :
# sans elles, « 21 лет » (au lieu de « 21 год ») en russe, ou « 3 سنة » en arabe.
CAS_PLURIEL = {"fr": {"one", "other"}, "en": {"one", "other"}, "es": {"one", "other"}, "he": {"one", "two", "other"},
               "ru": {"one", "few", "many", "other"}, "ar": {"zero", "one", "two", "few", "many", "other"}}
# Textes identiques au français parce que c'est juste dans cette langue (pas un oubli de traduction).
IDENTIQUES_PERMIS = {("en", "menu.patients_titre"), ("en", "menu.patients_nombre"), ("en", "medecin.titre"),
                     ("en", "commun.minutes"), ("es", "commun.minutes"), ("en", "rdv.patient"), ("en", "rdv.date"),
                     ("es", "agenda.titre"), ("en", "dossier.allergies"), ("en", "dossier.kg"), ("es", "dossier.kg"),
                     ("en", "dossier.cm"), ("es", "dossier.cm"), ("es", "dossier.imc"), ("en", "archives.titre"),
                     ("en", "date.longue"), ("ar", "date.longue"),
                     ("en", "jarvis.doc_defaut"), ("es", "jarvis.titre"), ("en", "docs.champ_type"),
                     ("he", "dossier.sms"), ("ru", "dossier.sms"), ("es", "dossier.sms"),
                     ("en", "rdvpub.canal_email"), ("he", "rdvpub.canal_sms"),
                     ("en", "sms.date"), ("ar", "sms.date"), ("en", "pdf.allergies")} | {
    (code, "donnees.cabinet_invalide_ligne") for code in ("en", "es", "ar", "ru", "he")} | {  # « {nom} — {raison} »
    (code, f"caisse.{nom}") for code in ("en", "es") for nom in ("clalit", "maccabi", "meuhedet", "leumit")} | {  # noms
    ("en", "couleur.orange"), ("en", "couleur.turquoise"), ("en", "couleur.indigo"),  # mêmes mots en anglais (12.12c)
    ("en", "messagerie.dossier_patients"), ("en", "messagerie.liste")} | {  # 16.5d
    ("en", "espace.nav_documents"), ("en", "espace.nav_assistant")} | {  # mêmes mots en anglais (17.9d)
    (code, "espace.medicament_ligne") for code in ("en", "es", "ar", "ru", "he")} | {  # « {nom} — {posologie} » : sans langue
    ("en", "espacemed.par_sms"), ("ru", "espacemed.par_sms"), ("es", "espacemed.par_sms"),  # 17.9e : sigles, mots proches
    ("en", "espacemed.par_email"), ("ru", "espacemed.par_email"), ("en", "espacemed.genre_question")}


def corps_de(signature: str) -> str:
    debut = SOURCE.index(signature)
    return SOURCE[debut:SOURCE.index("\n}\n", debut)]


def formes(valeur) -> list[str]:
    return list(valeur.values()) if isinstance(valeur, dict) else [valeur]


def generale(valeur) -> str:
    """Texte au pluriel : sa forme générale (« other »), qui contient toujours le nombre."""
    return valeur["other"] if isinstance(valeur, dict) else valeur


def variables(texte: str) -> set[str]:
    return set(re.findall(r"\{(\w+)\}", texte))


# ---------- Serveur : la langue est retenue sur le compte ----------

def test_language_is_french_by_default(client, auth):
    assert client.get("/api/auth/me", headers=auth).json()["langue"] == "fr"


@pytest.mark.parametrize("code", LANGUES)
def test_language_is_saved_on_the_account(client, auth, code):
    r = client.put("/api/auth/reglages", json={"langue": code}, headers=auth)
    assert r.status_code == 200 and r.json()["langue"] == code
    assert client.get("/api/auth/me", headers=auth).json()["langue"] == code
    assert "update_reglages" in [a["action"] for a in journal(client, auth)]


@pytest.mark.parametrize("valeur", ["de", "FR", "fr-FR", "", None, 3])
def test_unknown_language_is_refused(client, auth, valeur):
    assert client.put("/api/auth/reglages", json={"langue": valeur}, headers=auth).status_code == 422
    assert client.get("/api/auth/me", headers=auth).json()["langue"] == "fr"


def test_theme_and_language_change_independently(client, auth):
    client.put("/api/auth/reglages", json={"langue": "he"}, headers=auth)
    client.put("/api/auth/reglages", json={"theme": "sombre"}, headers=auth)
    me = client.get("/api/auth/me", headers=auth).json()
    assert (me["langue"], me["theme"]) == ("he", "sombre")
    client.put("/api/auth/reglages", json={"langue": "ru"}, headers=auth)
    me = client.get("/api/auth/me", headers=auth).json()
    assert (me["langue"], me["theme"]) == ("ru", "sombre")


def connecter(client, email):
    r = client.post("/api/auth/login", data={"username": email, "password": "motdepasse-solide"})
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def test_new_account_keeps_the_language_of_the_registration_screen(client):
    corps = {**PROFIL, "email": "he@example.com", "password": "motdepasse-solide", "langue": "he"}
    assert client.post("/api/auth/register", json=corps).status_code == 201
    assert client.get("/api/auth/me", headers=connecter(client, "he@example.com")).json()["langue"] == "he"
    sans = {**PROFIL, "email": "fr@example.com", "password": "motdepasse-solide"}
    assert client.post("/api/auth/register", json=sans).status_code == 201
    assert client.get("/api/auth/me", headers=connecter(client, "fr@example.com")).json()["langue"] == "fr"
    inconnue = {**PROFIL, "email": "de@example.com", "password": "motdepasse-solide", "langue": "de"}
    assert client.post("/api/auth/register", json=inconnue).status_code == 422


@pytest.mark.parametrize("code", LANGUES)
def test_dictionaries_are_served(client, code):
    r = client.get(f"/static/langues/{code}.json")
    assert r.status_code == 200 and r.json() == dictionnaire(code)


# ---------- Dictionnaires ----------

def test_same_languages_everywhere():
    """Une seule liste : app/langues.py, app.js et les fichiers du dossier static/langues."""
    js = re.search(r"const LANGUES = (\[.*?\]);\n", SOURCE).group(1)
    assert [code for code, _ in json.loads(js)] == list(LANGUES)
    assert sorted(p.stem for p in (STATIC / "langues").glob("*.json")) == sorted(LANGUES)
    rtl = re.search(r"const DROITE_A_GAUCHE = (\[.*?\]);", SOURCE).group(1)
    assert json.loads(rtl) == list(DROITE_A_GAUCHE) == ["he", "ar"]


@pytest.mark.parametrize("code", AUTRES)
def test_every_language_has_exactly_the_french_keys(code):
    cles = dictionnaire(code).keys()
    assert not FR.keys() - cles, f"{code} : traduction manquante"
    assert not cles - FR.keys(), f"{code} : clé inconnue du français"


@pytest.mark.parametrize("code", LANGUES)
def test_texts_are_filled_and_keep_their_variables(code):
    """« {nom} » oublié ou mal recopié dans une langue = le nom du médecin n'apparaît pas, ou « {nom} » s'affiche."""
    for cle, valeur in dictionnaire(code).items():
        assert isinstance(valeur, str | dict), cle
        assert all(isinstance(t, str) and t.strip() for t in formes(valeur)), f"{code} {cle} : texte vide"
        attendues = variables(generale(FR[cle]))
        # Une forme particulière peut écrire le nombre en toutes lettres (« שנתיים », « سنتان ») ; la forme générale non.
        assert all(variables(t) <= attendues for t in formes(valeur)), f"{code} {cle} : variable inconnue"
        assert variables(generale(valeur)) == attendues, f"{code} {cle} : variable manquante"
        assert not re.search(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069]", "".join(formes(valeur))), \
            f"{code} {cle} : caractère de sens invisible (le placer dans app.js, avec un commentaire)"


@pytest.mark.parametrize("code", LANGUES)
def test_plural_texts_have_every_case_of_the_language(code):
    for cle, valeur in dictionnaire(code).items():
        if isinstance(valeur, dict) or isinstance(FR[cle], dict):
            assert isinstance(valeur, dict), f"{code} {cle} : texte au pluriel attendu"
            assert CAS_PLURIEL[code] <= valeur.keys() <= {"zero", "one", "two", "few", "many", "other"}, f"{code} {cle}"


@pytest.mark.parametrize("code", AUTRES)
def test_texts_are_really_translated(code):
    """Un texte resté en français dans un autre dictionnaire est un oubli (copier-coller)."""
    d = dictionnaire(code)
    oublis = [cle for cle in FR if d[cle] == FR[cle] and (code, cle) not in IDENTIQUES_PERMIS]
    assert not oublis, f"{code} : {oublis}"


def test_every_key_used_exists_and_every_key_is_used():
    """Les clés sont toujours écrites en toutes lettres (jamais calculées) : ce test voit donc toutes celles utilisées."""
    appels = re.findall(r"(?<![\w.$\"])tr\(", SOURCE)
    utilisees = set(re.findall(r"(?<![\w.$\"])tr\(\"([^\"]+)\"", SOURCE))
    assert len(appels) == len(re.findall(r"(?<![\w.$\"])tr\(\"", SOURCE)) + 1  # + la définition de tr()
    utilisees |= set(re.findall(r"(?<![\w.$\"])tr\(\"([^\"]+)\"", PAGE_DOCUMENT))
    assert not utilisees - FR.keys(), "clé utilisée dans app.js (ou document.js) mais absente des dictionnaires"
    # Clés utilisées par le serveur (messages d'erreur, e-mails : test_langues_serveur.py) : écrites dans le code Python.
    python = chr(10).join(p.read_text(encoding="utf-8") for p in (STATIC.parent).rglob("*.py"))
    cles_python = {cle for cle in re.findall(r"\"([a-z0-9_]+\.[a-z0-9_]+)\"", python) if cle in FR}
    assert not FR.keys() - utilisees - cles_python, "clé des dictionnaires utilisée nulle part"


# ---------- Interface ----------

# Écrans traduits : il ne doit plus y rester de texte en dur. Étape 11.7 : connexion, menu, Réglages ; 11.8a : accueil
# (rendez-vous, tâches) et fenêtre de rendez-vous ; 11.8b : agenda du mois ; 11.8c : fiche patient, formulaire du
# dossier, enregistreur ; 11.8d : consultation (compte-rendu, ordonnance, compléments) ; 11.8e : « Mon compte » ;
# 11.8f : chat de Jarvis et préférences de rédaction (les notes pour l'IA, NOTES_JARVIS, restent en français).
ECRANS_TRADUITS = ["function renderAuth(", "function renderForgot(", "function renderReset(", "function choixLangueConnexion(",
                   "function champsProfil(", "function champTelephone(", "function renderShell(", "function compteMenu(",
                   "async function loadPatients(", "function age(", "async function viewReglages(",
                   "function panneauApparence(", "function panneauDonnees(", "function parcoursImport(", "function boutonRenouveler(", "function panneauImport(", "function panneauImportCabinet(", "function panneauLangue(", "function panneau2FA(", "function passwordPanel(",
                   "function afficherBandeau(",
                   "function libelleJour(", "function dansCombien(", "function groupeTaches(", "function panneauTaches(", "async function viewAccueil(",
                   "function fenetreRdv(", "async function viewAgenda(",
                   "function formulairePatient(", "function identitePatient(", "function resumeDossier(",
                   "function photoPatient(", "function liensFiche(", "function listeConsultations(",
                   "function bandeauAllergies(", "async function viewPatient(", "function recorderPane(",
                   "function listField(", "function medsField(", "function complementsField(", "async function viewConsultation(",
                   "function profilPanel(", "function panneauArchives(", "async function viewArchives(", "async function archivePatient(",
                   "function boutonExport(", "function panneauExport(", "function enteteCompte(",
                   "async function viewSecurity(", "async function preferencesPanel(", "function documentJarvis(",
                   "function initJarvis(", "async function viewMessagerie(", "function afficherCourriel(", "function texteAlerteCourriel(",
                   "function panneauPriseRdv(", "function envoiAuPatient("]


def textes_en_dur(code: str) -> list[str]:
    code = re.sub(r"(?<![\w.$\"])tr\(\"[^\"]*\"", "tr(", code)  # les clés ne sont pas des textes
    code = re.sub(r"console\.\w+\([^)]*\)", "", code)  # messages pour le développeur (console), jamais affichés
    # Expressions régulières (/[*#_`>]/g contient un accent grave, pris sinon pour le début d'un texte).
    code = re.sub(r"\.(?:replace|test|exec|match|split)\(/(?:\\.|\[[^\]\n]*\]|[^/\n\\\[])+/[a-z]*", ".regex(", code)
    code = re.sub(r"/(?:\\.|\[[^\]\n]*\]|[^/\n\\\[])+/[a-z]*\.test\(", "regex.test(", code)
    litteraux = re.findall(r"\"((?:[^\"\\\n]|\\.)*)\"", code) + re.findall(r"`([^`]*)`", code)
    trouves = []
    for litteral in litteraux:
        texte = re.sub(r"\$\{[^}]*\}", "", litteral)
        # Nom du produit (le même partout), nom de touche du clavier, condition d'écran (CSS) : pas des textes.
        if texte in ("MedScribe", "Enter") or re.fullmatch(r"\((max|min)-width: \d+px\)", texte):
            continue
        if re.fullmatch(r"(\s*[a-z-]+\s*:\s*[^;:]+;?)+\s*", texte):  # style CSS (« text-align: center; padding: 3rem; »)
            continue
        texte = texte.replace("×", "")  # signe « retirer », pas une lettre accentuée
        # Accent, mot qui commence par une majuscule (« Réglages », « Mon compte ») ou ponctuation de phrase. Les classes
        # CSS, types et motifs de saisie (« [0-9]{11} », « 2[ABab] ») n'en ont pas.
        if re.search(r"[À-ÿ]", texte) or re.search(r"(?<![A-Za-z])[A-Z][a-z]{2,}", texte) or re.search(r"[a-z][.:!?] ", texte):
            trouves.append(texte)
    return trouves


@pytest.mark.parametrize("signature", ECRANS_TRADUITS)
def test_translated_screens_have_no_text_left_in_french(signature):
    assert not textes_en_dur(corps_de(signature)), signature


def test_header_buttons_are_translated():
    for nom in ("const marque",):
        debut = SOURCE.index(nom)
        assert not textes_en_dur(SOURCE[debut:SOURCE.index(";\n", debut)]), nom


def test_language_is_applied_to_the_whole_page():
    applique = corps_de("async function appliquerLangue(")
    assert "documentElement.lang = code" in applique
    assert 'documentElement.dir = sensDe(code)' in applique
    assert 'tr("page.titre")' in applique and "afficherBandeau()" in applique
    # Fichier d'une langue introuvable : le français, jamais des clés à l'écran.
    assert 'lireDictionnaire("fr")' in applique and "{ ...base, ...choisis }" in applique
    assert "Intl.PluralRules(langue)" in corps_de("function tr(")


def test_account_language_wins_after_login():
    boot = corps_de("async function boot(")
    assert boot.index("appliquerLangue(langueDeLAppareil())") < boot.index("renderReset(") < boot.index("renderAuth()")
    assert boot.index("appliquerLangue(me.langue)") < boot.index("renderShell()")


def test_login_screens_offer_the_language_and_registration_keeps_it():
    for signature in ("function renderAuth(", "function renderForgot(", "function renderReset("):
        assert "choixLangueConnexion(" in corps_de(signature), signature
    assert "password: inputs.password.value, langue }" in corps_de("function renderAuth(")


def test_language_choice_in_settings_is_saved_then_redraws_everything():
    langue = corps_de("function panneauLangue(")
    assert "disabled" not in langue and "optionsLangues()" in langue
    # La langue n'est enregistrée que si son dictionnaire se charge ; puis tout l'écran (menu compris) est redessiné.
    assert langue.index("lireDictionnaire(choisie)") < langue.index('"/auth/reglages"') < langue.index("renderShell()")
    assert "langue: choisie" in langue


def test_language_names_are_written_in_their_own_language():
    assert '["he", "עברית"]' in SOURCE and '["ar", "العربية"]' in SOURCE and '["ru", "Русский"]' in SOURCE
    assert "lang: code" in SOURCE[SOURCE.index("const optionsLangues"):][:200]


def test_dates_are_written_in_the_language_of_the_interface():
    """Étape 11.8a : « Aujourd'hui », « Demain », « Lundi 19 octobre » écrits par le navigateur dans la langue choisie
    (le texte français `libelle` du serveur n'est plus affiché), chiffres latins en arabe comme les heures du serveur."""
    formats = re.search(r"const FORMATS_DATE = \{([^}]*)\}", SOURCE).group(1)
    assert sorted(re.findall(r'(\w+): "', formats)) == sorted(LANGUES)  # une entrée par langue
    assert 'ar: "ar-u-nu-latn"' in formats
    jour = corps_de("function libelleJour(")
    assert "Intl.RelativeTimeFormat(formatLocal()" in jour and "toLocaleDateString(formatLocal()" in jour
    for signature in ("async function viewAccueil(", "function panneauTaches(", "async function viewAgenda("):
        corps = corps_de(signature)
        assert ".libelle" not in corps and '"fr-FR"' not in corps, signature
        assert "libelleJour(" in corps, signature


def test_calendar_week_starts_on_sunday_in_hebrew():
    """Étape 11.8b : en Israël la semaine commence le dimanche ; en France (et au Maghreb) le lundi. Les en-têtes des
    colonnes sont les jours de la première ligne de la grille, abrégés par le navigateur : toujours dans le bon ordre."""
    assert 'const premierJourSemaine = () => (langue === "he" ? 0 : 1);' in SOURCE
    agenda = corps_de("async function viewAgenda(")
    assert agenda.count("rangDansSemaine(") == 2 and "JOURS_COURTS" not in SOURCE
    assert 'weekday: "short"' in agenda and "debut.getDate() + i" in agenda
    assert 'class: "puce-rdv", dir: "auto"' in agenda  # nom latin dans une page en hébreu : coupé à la fin, pas au début


@pytest.mark.parametrize("antecedents", ["Allergie à la pénicilline", "Penicillin allergy", "אלרגיה לפניצילין",
                                         "حساسية من البنسلين", "Аллергия на пенициллин", "Alergia a la penicilina"])
def test_allergies_hidden_in_the_history_are_spotted_in_every_language(antecedents):
    """Étape 11.8c : le dossier est écrit dans la langue du médecin ; « allerg » seul ne voyait rien en hébreu, en
    arabe ni en russe, et l'invitation à ranger les allergies dans leur champ n'apparaissait pas."""
    motif = re.search(r"const MOT_ALLERGIE = /(.+)/i;", SOURCE).group(1)
    assert re.search(motif, antecedents, re.IGNORECASE)
    assert not re.search(motif, "Diabète de type 2, appendicectomie (2010)", re.IGNORECASE)


@pytest.mark.parametrize("code", LANGUES)
def test_no_text_places_things_on_the_left_or_right(code):
    """Étape 11.8e : « ⚙️ Réglages, en haut à gauche » était faux en hébreu et en arabe (page retournée : l'icône est
    en haut à droite). Les textes désignent les choses par leur voisinage (« à côté de MedScribe »), jamais par un côté."""
    cotes = {"fr": r"\b(à|en haut à|en bas à) (gauche|droite)\b", "en": r"\b(on the|top|bottom) (left|right)\b",
             "es": r"\ba la (izquierda|derecha)\b", "ru": r"(слева|справа)", "he": r"(משמאל|מימין)", "ar": r"(اليسار|اليمين)"}
    fautifs = [cle for cle, valeur in dictionnaire(code).items()
               if any(re.search(cotes[code], t, re.IGNORECASE) for t in formes(valeur))]
    assert not fautifs, f"{code} : {fautifs}"


def test_jarvis_speaks_and_writes_each_message_in_its_own_language():
    """Étape 11.8f : chaque bulle porte sa langue (voix de lecture) et garde le sens d'écriture de son texte."""
    assert sorted(re.findall(r"(\w+): \"", re.search(r"const VOIX = \{([^}]*)\}", SOURCE).group(1))) == sorted(LANGUES)
    # Étape 11.8g-4 : Jarvis répond dans la langue du médecin (celle de l'interface) : plus de réponse « en français ».
    assert "LANGUE_REPONSES_JARVIS" not in SOURCE
    jarvis = corps_de("function initJarvis(")
    assert "phrase.lang = VOIX[langueTexte] || VOIX.fr;" in jarvis
    assert 'lang: role === "user" ? null : langueTexte' in jarvis
    # Notes pour l'IA (contexte de la conversation, jamais affichées) : rassemblées dans NOTES_JARVIS.
    for contenu in re.findall(r'history\.push\(\{ role: "assistant", content: ([^}]+) \}\)', jarvis):
        assert contenu.startswith(("NOTES_JARVIS.", "res.reply")), contenu


def test_ai_answers_take_the_direction_of_their_language():
    """Étape 12.15b : une réponse de Jarvis ou de Zikaron est écrite dans la langue de l'interface. En `dir="auto"`, sa
    bulle suivait la première lettre : « **Élise Martin, בת 68** … » (nom latin en tête) s'affichait de gauche à droite,
    puces à gauche et ponctuation déplacée (vu sur la capture du PDF de vente en hébreu, 12.15). Le texte tapé par le
    médecin, lui, garde `dir="auto"` (il peut écrire dans une autre langue)."""
    assert 'const sensDe = (code) => DROITE_A_GAUCHE.includes(code) ? "rtl" : "ltr";' in SOURCE
    assert 'dir: role === "user" ? "auto" : sensDe(langueTexte)' in corps_de("function initJarvis(")
    assert 'dir: role === "user" ? "auto" : sensDe(langue)' in corps_de("function panneauZikaron(")
    # Une seule règle pour le sens d'une langue (page entière, phrase de consentement, bulles).
    assert SOURCE.count("DROITE_A_GAUCHE.includes(") == 1


def test_changing_language_rebuilds_the_jarvis_chat():
    """Sinon le chat, construit une seule fois, resterait dans l'ancienne langue jusqu'au rechargement de la page."""
    langue = corps_de("function panneauLangue(")
    assert langue.index('getElementById("jarvis-widget")') < langue.index("renderShell()")
    assert 'document.body.classList.remove("jarvis-ouvert")' in langue


def test_country_names_follow_the_language():
    assert "new Intl.DisplayNames([langue], { type: \"region\" })" in corps_de("function nomPays(")
    assert "nomPays(code)" in corps_de("function champTelephone(")


# ---------- Droite à gauche ----------

PROPRIETES_PHYSIQUES = re.compile(
    r"(?<![\w-])(left|right)\s*:|(margin|padding|border)-(left|right)|border-(top|bottom)-(left|right)-radius"
    r"|text-align:\s*(left|right)|float:\s*(left|right)")


def test_css_uses_only_start_and_end_sides():
    """Hébreu et arabe : dir="rtl" retourne la page entière, à condition que le CSS dise « début / fin »
    (inline-start / inline-end) et jamais « gauche / droite ». Exceptions : les règles écrites pour [dir="rtl"]."""
    sans_commentaires = re.sub(r"/\*.*?\*/", "", CSS, flags=re.DOTALL)
    for regle in re.findall(r"[^{}]+\{[^{}]*\}", sans_commentaires):
        selecteur = regle.split("{")[0]
        if '[dir="rtl"]' in selecteur:
            continue
        assert not PROPRIETES_PHYSIQUES.search(regle), regle.strip()
        # Valeurs à 4 côtés (haut droite bas gauche) différentes à gauche et à droite : à écrire en « début / fin ».
        for valeurs in re.findall(r"(?<![\w-])(?:margin|padding):\s*([^;}]+)", regle):
            v = re.sub(r"\([^()]*\)", "()", valeurs).split()  # clamp(1rem, 3vw, 2.5rem) = une seule valeur
            assert len(v) < 4 or v[1] == v[3], regle.strip()


def test_rtl_mirrors_what_logical_sides_cannot():
    assert '[dir="rtl"] .side { transform: translateX(100%); }' in CSS  # tiroir du menu, sur téléphone
    assert CSS.index('[dir="rtl"] .side {') < CSS.index(".menu-ouvert .side {")  # ouvert : il doit rester visible
    assert '[dir="rtl"] .plist button[aria-current="true"]' in CSS
    # E-mails et numéros de téléphone restent de gauche à droite.
    assert re.search(r'\[dir="rtl"\] input\[type=email\], \[dir="rtl"\] input\[type=tel\] \{ direction: ltr;', CSS)


def test_typed_text_keeps_its_own_direction():
    """Étape 11.8c : un texte saisi en lettres latines dans une page en hébreu ou en arabe garde son sens d'écriture
    (vu sur les captures : « +972 54-412-3456 » affiché « 54-412-3456 972+ », « 1 rue... » devenu « rue... 1 »)."""
    assert 'const isoler = (texte) => "\\u2068" + texte + "\\u2069";' in SOURCE
    fiche = corps_de("async function viewPatient(")
    identite = corps_de("function identitePatient(")  # en-tête de la fiche, rangé en 17.3
    assert "isoler(p.telephone_infos.affiche)" in identite and "isoler(p.adresse)" in identite
    assert "isoler(p.email)" in identite and "isoler(p.numero_identite)" in identite
    assert "isoler(c.motif)" in corps_de("function listeConsultations(")
    assert 'h("p", {}, isoler(valeur))' in corps_de("function resumeDossier(")
    assert "isoler(p.allergies)" in corps_de("function bandeauAllergies(")
    for signature in ("async function viewAccueil(", "async function viewAgenda("):
        assert "isoler(r.patient)" in corps_de(signature) and "isoler(r.motif)" in corps_de(signature), signature
    assert "isoler(t.texte)" in corps_de("function panneauTaches(")
    # Phrase juridique dans la langue du pays du cabinet, pas de l'interface (étape 12.11) : son propre sens.
    assert 'lang: phrase.langue, dir: sensDe(phrase.langue) }, phrase.phrase)' in fiche
    assert "input[type=text], input[type=search], textarea { unicode-bidi: plaintext; }" in CSS


def test_no_invisible_direction_character_written_as_is_in_the_code():
    """Un caractère de sens écrit tel quel est invisible à la relecture (trouvé deux fois en 11.8c, glissé par l'outil
    d'édition) : dans le code, toujours sous la forme lisible « \\u2068 »."""
    invisibles = [chr(c) for c in (0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A))]
    for nom, texte in (("js/*.js", SOURCE), ("style.css", CSS)):
        lignes = [i + 1 for i, ligne in enumerate(texte.split("\n")) if any(c in ligne for c in invisibles)]
        assert not lignes, f"{nom}, lignes {lignes}"


def test_inline_styles_use_only_start_and_end_sides():
    for style in re.findall(r'style: "([^"]*)"', SOURCE):
        assert not PROPRIETES_PHYSIQUES.search(style), style
