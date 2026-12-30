"""Step 11.7: the application's languages (French, English, Hebrew, Arabic, Russian, Spanish). The language is kept on the
doctor's account; the texts are in one dictionary per language (one key per sentence, the same keys everywhere); Hebrew
and Arabic are shown right to left. First screens translated: login, menu, Settings."""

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
# Public pages (link to a document, 16.5e3; appointment booking, 16.7c): their own tr(), same dictionaries.
PAGE_DOCUMENT = chr(10).join((STATIC / f).read_text(encoding="utf-8") for f in ("document.js", "rdv.js", "patient.js"))
CSS = (STATIC / "style.css").read_text(encoding="utf-8")


def dictionnaire(code: str) -> dict:
    return json.loads((STATIC / "langues" / f"{code}.json").read_text(encoding="utf-8"))


FR = dictionnaire("fr")
AUTRES = [code for code in LANGUES if code != "fr"]

# Plural forms each language distinguishes (CLDR rules, the ones Intl.PluralRules applies in the browser): without them, "21
# лет" (instead of "21 год") in Russian, or "3 سنة" in Arabic.
CAS_PLURIEL = {"fr": {"one", "other"}, "en": {"one", "other"}, "es": {"one", "other"}, "he": {"one", "two", "other"},
               "ru": {"one", "few", "many", "other"}, "ar": {"zero", "one", "two", "few", "many", "other"}}
# Texts identical to the French because that is right in this language (not a missed translation).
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
    ("en", "couleur.orange"), ("en", "couleur.turquoise"), ("en", "couleur.indigo"),  # same words in English (12.12c)
    ("en", "messagerie.dossier_patients"), ("en", "messagerie.liste")} | {  # 16.5d
    ("en", "espace.nav_documents"), ("en", "espace.nav_assistant")} | {  # same words in English (17.9d)
    (code, "espace.medicament_ligne") for code in ("en", "es", "ar", "ru", "he")} | {  # « {nom} — {posologie} » : sans langue
    ("en", "espacemed.par_sms"), ("ru", "espacemed.par_sms"), ("es", "espacemed.par_sms"),  # 17.9e : sigles, mots proches
    ("en", "espacemed.par_email"), ("ru", "espacemed.par_email"), ("en", "espacemed.genre_question")}


def corps_de(signature: str) -> str:
    debut = SOURCE.index(signature)
    return SOURCE[debut:SOURCE.index("\n}\n", debut)]


def formes(valeur) -> list[str]:
    return list(valeur.values()) if isinstance(valeur, dict) else [valeur]


def generale(valeur) -> str:
    """Plural text: its general form ("other"), which always contains the number."""
    return valeur["other"] if isinstance(valeur, dict) else valeur


def variables(texte: str) -> set[str]:
    return set(re.findall(r"\{(\w+)\}", texte))


# ---------- Server: the language is kept on the account ----------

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
    """A single list: app/langues.py, app.js and the files of the static/langues folder."""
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
    """"{nom}" forgotten or badly copied in a language = the doctor's name does not appear, or "{nom}" is shown."""
    for cle, valeur in dictionnaire(code).items():
        assert isinstance(valeur, str | dict), cle
        assert all(isinstance(t, str) and t.strip() for t in formes(valeur)), f"{code} {cle} : texte vide"
        attendues = variables(generale(FR[cle]))
        # A special form can write the number in words ("שנתיים", "سنتان"); the general form cannot.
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
    """A text left in French in another dictionary is an oversight (copy-paste)."""
    d = dictionnaire(code)
    oublis = [cle for cle in FR if d[cle] == FR[cle] and (code, cle) not in IDENTIQUES_PERMIS]
    assert not oublis, f"{code} : {oublis}"


def test_every_key_used_exists_and_every_key_is_used():
    """The keys are always written out in full (never computed): so this test sees all the ones used."""
    appels = re.findall(r"(?<![\w.$\"])tr\(", SOURCE)
    utilisees = set(re.findall(r"(?<![\w.$\"])tr\(\"([^\"]+)\"", SOURCE))
    assert len(appels) == len(re.findall(r"(?<![\w.$\"])tr\(\"", SOURCE)) + 1  # + the definition of tr()
    utilisees |= set(re.findall(r"(?<![\w.$\"])tr\(\"([^\"]+)\"", PAGE_DOCUMENT))
    assert not utilisees - FR.keys(), "clé utilisée dans app.js (ou document.js) mais absente des dictionnaires"
    # Keys used by the server (error messages, e-mails: test_langues_serveur.py): written in the Python code.
    python = chr(10).join(p.read_text(encoding="utf-8") for p in (STATIC.parent).rglob("*.py"))
    cles_python = {cle for cle in re.findall(r"\"([a-z0-9_]+\.[a-z0-9_]+)\"", python) if cle in FR}
    assert not FR.keys() - utilisees - cles_python, "clé des dictionnaires utilisée nulle part"


# ---------- Interface ----------

# Translated screens: no hard-coded text may remain. Step 11.7: login, menu, Settings; 11.8a: home screen (appointments,
# tasks) and appointment window; 11.8b: month calendar; 11.8c: patient file, record form, recorder; 11.8d: consultation
# (report, prescription, additions); 11.8e: "My account"; 11.8f: Jarvis's chat and writing preferences (the notes for the AI,
# NOTES_JARVIS, stay in French).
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
    code = re.sub(r"(?<![\w.$\"])tr\(\"[^\"]*\"", "tr(", code)  # keys are not texts
    code = re.sub(r"console\.\w+\([^)]*\)", "", code)  # messages for the developer (console), never shown
    # Regular expressions (/[*#_`>]/g contains a backtick, otherwise taken as the start of a text).
    code = re.sub(r"\.(?:replace|test|exec|match|split)\(/(?:\\.|\[[^\]\n]*\]|[^/\n\\\[])+/[a-z]*", ".regex(", code)
    code = re.sub(r"/(?:\\.|\[[^\]\n]*\]|[^/\n\\\[])+/[a-z]*\.test\(", "regex.test(", code)
    litteraux = re.findall(r"\"((?:[^\"\\\n]|\\.)*)\"", code) + re.findall(r"`([^`]*)`", code)
    trouves = []
    for litteral in litteraux:
        texte = re.sub(r"\$\{[^}]*\}", "", litteral)
        # Product name (the same everywhere), keyboard key name, screen condition (CSS): not texts.
        if texte in ("MedScribe", "Enter") or re.fullmatch(r"\((max|min)-width: \d+px\)", texte):
            continue
        if re.fullmatch(r"(\s*[a-z-]+\s*:\s*[^;:]+;?)+\s*", texte):  # style CSS (« text-align: center; padding: 3rem; »)
            continue
        texte = texte.replace("×", "")  # "remove" sign, not an accented letter
        # Accent, word that starts with a capital ("Réglages", "Mon compte") or sentence punctuation. CSS classes, types and
        # input patterns ("[0-9]{11}", "2[ABab]") have none.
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
    # File of a language not found: French, never keys on screen.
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
    # The language is saved only if its dictionary loads; then the whole screen (menu included) is redrawn.
    assert langue.index("lireDictionnaire(choisie)") < langue.index('"/auth/reglages"') < langue.index("renderShell()")
    assert "langue: choisie" in langue


def test_language_names_are_written_in_their_own_language():
    assert '["he", "עברית"]' in SOURCE and '["ar", "العربية"]' in SOURCE and '["ru", "Русский"]' in SOURCE
    assert "lang: code" in SOURCE[SOURCE.index("const optionsLangues"):][:200]


def test_dates_are_written_in_the_language_of_the_interface():
    """Step 11.8a: "Today", "Tomorrow", "Monday 19 October" written by the browser in the chosen language (the server's
    French `libelle` text is no longer shown), Latin digits in Arabic like the server's times."""
    formats = re.search(r"const FORMATS_DATE = \{([^}]*)\}", SOURCE).group(1)
    assert sorted(re.findall(r'(\w+): "', formats)) == sorted(LANGUES)  # one entry per language
    assert 'ar: "ar-u-nu-latn"' in formats
    jour = corps_de("function libelleJour(")
    assert "Intl.RelativeTimeFormat(formatLocal()" in jour and "toLocaleDateString(formatLocal()" in jour
    for signature in ("async function viewAccueil(", "function panneauTaches(", "async function viewAgenda("):
        corps = corps_de(signature)
        assert ".libelle" not in corps and '"fr-FR"' not in corps, signature
        assert "libelleJour(" in corps, signature


def test_calendar_week_starts_on_sunday_in_hebrew():
    """Step 11.8b: in Israel the week starts on Sunday; in France (and in the Maghreb) on Monday. The column headers are
    the days of the grid's first row, abbreviated by the browser: always in the right order."""
    assert 'const premierJourSemaine = () => (langue === "he" ? 0 : 1);' in SOURCE
    agenda = corps_de("async function viewAgenda(")
    assert agenda.count("rangDansSemaine(") == 2 and "JOURS_COURTS" not in SOURCE
    assert 'weekday: "short"' in agenda and "debut.getDate() + i" in agenda
    assert 'class: "puce-rdv", dir: "auto"' in agenda  # Latin name in a page in Hebrew: cut at the end, not at the start


@pytest.mark.parametrize("antecedents", ["Allergie à la pénicilline", "Penicillin allergy", "אלרגיה לפניצילין",
                                         "حساسية من البنسلين", "Аллергия на пенициллин", "Alergia a la penicilina"])
def test_allergies_hidden_in_the_history_are_spotted_in_every_language(antecedents):
    """Step 11.8c: the record is written in the doctor's language; "allerg" alone saw nothing in Hebrew, Arabic or
    Russian, and the prompt to file allergies in their field did not appear."""
    motif = re.search(r"const MOT_ALLERGIE = /(.+)/i;", SOURCE).group(1)
    assert re.search(motif, antecedents, re.IGNORECASE)
    assert not re.search(motif, "Diabète de type 2, appendicectomie (2010)", re.IGNORECASE)


@pytest.mark.parametrize("code", LANGUES)
def test_no_text_places_things_on_the_left_or_right(code):
    """Step 11.8e: "⚙️ Settings, at the top left" was wrong in Hebrew and Arabic (mirrored page: the icon is at the top
    right). The texts point to things by what is next to them ("next to MedScribe"), never by a side."""
    cotes = {"fr": r"\b(à|en haut à|en bas à) (gauche|droite)\b", "en": r"\b(on the|top|bottom) (left|right)\b",
             "es": r"\ba la (izquierda|derecha)\b", "ru": r"(слева|справа)", "he": r"(משמאל|מימין)", "ar": r"(اليسار|اليمين)"}
    fautifs = [cle for cle, valeur in dictionnaire(code).items()
               if any(re.search(cotes[code], t, re.IGNORECASE) for t in formes(valeur))]
    assert not fautifs, f"{code} : {fautifs}"


def test_jarvis_speaks_and_writes_each_message_in_its_own_language():
    """Step 11.8f: each bubble carries its language (reading voice) and keeps the writing direction of its text."""
    assert sorted(re.findall(r"(\w+): \"", re.search(r"const VOIX = \{([^}]*)\}", SOURCE).group(1))) == sorted(LANGUES)
    # Step 11.8g-4: Jarvis answers in the doctor's language (that of the interface): no more answer "in French".
    assert "LANGUE_REPONSES_JARVIS" not in SOURCE
    jarvis = corps_de("function initJarvis(")
    assert "phrase.lang = VOIX[langueTexte] || VOIX.fr;" in jarvis
    assert 'lang: role === "user" ? null : langueTexte' in jarvis
    # Notes for the AI (context of the conversation, never shown): gathered in NOTES_JARVIS.
    for contenu in re.findall(r'history\.push\(\{ role: "assistant", content: ([^}]+) \}\)', jarvis):
        assert contenu.startswith(("NOTES_JARVIS.", "res.reply")), contenu


def test_ai_answers_take_the_direction_of_their_language():
    """Step 12.15b: an answer from Jarvis or Zikaron is written in the interface's language. With `dir="auto"`, its bubble
    followed the first letter: "**Élise Martin, בת 68** …" (Latin name first) was shown left to right, bullets on the
    left and punctuation moved (seen on the screenshot of the Hebrew sales PDF, 12.15). The text typed by the doctor
    keeps `dir="auto"` (they may write in another language)."""
    assert 'const sensDe = (code) => DROITE_A_GAUCHE.includes(code) ? "rtl" : "ltr";' in SOURCE
    assert 'dir: role === "user" ? "auto" : sensDe(langueTexte)' in corps_de("function initJarvis(")
    assert 'dir: role === "user" ? "auto" : sensDe(langue)' in corps_de("function panneauZikaron(")
    # A single rule for the direction of a language (whole page, consent sentence, bubbles).
    assert SOURCE.count("DROITE_A_GAUCHE.includes(") == 1


def test_changing_language_rebuilds_the_jarvis_chat():
    """Otherwise the chat, built only once, would stay in the old language until the page is reloaded."""
    langue = corps_de("function panneauLangue(")
    assert langue.index('getElementById("jarvis-widget")') < langue.index("renderShell()")
    assert 'document.body.classList.remove("jarvis-ouvert")' in langue


def test_country_names_follow_the_language():
    assert "new Intl.DisplayNames([langue], { type: \"region\" })" in corps_de("function nomPays(")
    assert "nomPays(code)" in corps_de("function champTelephone(")


# ---------- Right to left ----------

PROPRIETES_PHYSIQUES = re.compile(
    r"(?<![\w-])(left|right)\s*:|(margin|padding|border)-(left|right)|border-(top|bottom)-(left|right)-radius"
    r"|text-align:\s*(left|right)|float:\s*(left|right)")


def test_css_uses_only_start_and_end_sides():
    """Hebrew and Arabic: dir="rtl" mirrors the whole page, as long as the CSS says "start / end" (inline-start /
    inline-end) and never "left / right". Exceptions: the rules written for [dir="rtl"]."""
    sans_commentaires = re.sub(r"/\*.*?\*/", "", CSS, flags=re.DOTALL)
    for regle in re.findall(r"[^{}]+\{[^{}]*\}", sans_commentaires):
        selecteur = regle.split("{")[0]
        if '[dir="rtl"]' in selecteur:
            continue
        assert not PROPRIETES_PHYSIQUES.search(regle), regle.strip()
        # 4-side values (top right bottom left) that differ on the left and the right: to be written as "start / end".
        for valeurs in re.findall(r"(?<![\w-])(?:margin|padding):\s*([^;}]+)", regle):
            v = re.sub(r"\([^()]*\)", "()", valeurs).split()  # clamp(1rem, 3vw, 2.5rem) = une seule valeur
            assert len(v) < 4 or v[1] == v[3], regle.strip()


def test_rtl_mirrors_what_logical_sides_cannot():
    assert '[dir="rtl"] .side { transform: translateX(100%); }' in CSS  # menu drawer, on phone
    assert CSS.index('[dir="rtl"] .side {') < CSS.index(".menu-ouvert .side {")  # ouvert : il doit rester visible
    assert '[dir="rtl"] .plist button[aria-current="true"]' in CSS
    # E-mails and phone numbers stay left to right.
    assert re.search(r'\[dir="rtl"\] input\[type=email\], \[dir="rtl"\] input\[type=tel\] \{ direction: ltr;', CSS)


def test_typed_text_keeps_its_own_direction():
    """Step 11.8c: a text typed in Latin letters in a page in Hebrew or Arabic keeps its writing direction (seen on the
    screenshots: "+972 54-412-3456" shown as "54-412-3456 972+", "1 rue..." turned into "rue... 1")."""
    assert 'const isoler = (texte) => "\\u2068" + texte + "\\u2069";' in SOURCE
    fiche = corps_de("async function viewPatient(")
    identite = corps_de("function identitePatient(")  # header of the file, tidied in 17.3
    assert "isoler(p.telephone_infos.affiche)" in identite and "isoler(p.adresse)" in identite
    assert "isoler(p.email)" in identite and "isoler(p.numero_identite)" in identite
    assert "isoler(c.motif)" in corps_de("function listeConsultations(")
    assert 'h("p", {}, isoler(valeur))' in corps_de("function resumeDossier(")
    assert "isoler(p.allergies)" in corps_de("function bandeauAllergies(")
    for signature in ("async function viewAccueil(", "async function viewAgenda("):
        assert "isoler(r.patient)" in corps_de(signature) and "isoler(r.motif)" in corps_de(signature), signature
    assert "isoler(t.texte)" in corps_de("function panneauTaches(")
    # Legal sentence in the language of the practice's country, not of the interface (step 12.11): its own direction.
    assert 'lang: phrase.langue, dir: sensDe(phrase.langue) }, phrase.phrase)' in fiche
    assert "input[type=text], input[type=search], textarea { unicode-bidi: plaintext; }" in CSS


def test_no_invisible_direction_character_written_as_is_in_the_code():
    """A direction character written as is cannot be seen when re-reading (found twice in 11.8c, slipped in by the editing
    tool): in the code, always in the readable form "\\u2068"."""
    invisibles = [chr(c) for c in (0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A))]
    for nom, texte in (("js/*.js", SOURCE), ("style.css", CSS)):
        lignes = [i + 1 for i, ligne in enumerate(texte.split("\n")) if any(c in ligne for c in invisibles)]
        assert not lignes, f"{nom}, lignes {lignes}"


def test_inline_styles_use_only_start_and_end_sides():
    for style in re.findall(r'style: "([^"]*)"', SOURCE):
        assert not PROPRIETES_PHYSIQUES.search(style), style
