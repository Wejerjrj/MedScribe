"""Étapes 12.3 et 12.15 : PDF de présentation et de vente (docs/presentation), en français, hébreu et anglais. Le
propriétaire l'envoie à des médecins : il ne doit promettre que ce qui existe. Ce qui n'est pas encore fait ne peut
apparaître que dans « En préparation ». Les trois langues disent la même chose, et aucune page ne déborde."""

import re
import sys
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

import pytest
from pypdf import PdfReader

DOSSIER = Path(__file__).parent.parent / "docs" / "presentation"
LANGUES = ("fr", "he", "en")
IDS = ("couverture", "ecoute", "jarvis", "cabinet", "securite", "tarif")
STRUCTURE = {"section", "div", "h1", "h2", "h3", "p", "ul", "li", "img"}


class _Sections(HTMLParser):
    """Texte de chaque <section id="..."> et de la partie « En préparation » (id="bientot"), et ses balises."""

    def __init__(self):
        super().__init__()
        self.pile, self.textes, self.balises = [], {}, {}

    def handle_starttag(self, tag, attrs):
        ident = dict(attrs).get("id")
        self.pile.append(ident if tag in ("section", "div") and ident else None)
        if tag in STRUCTURE:  # le plan (pas la mise en valeur : <strong>, <bdi> varient d'une langue à l'autre)
            for i in filter(None, self.pile):
                self.balises.setdefault(i, []).append(tag + (dict(attrs).get("src") or ""))

    def handle_endtag(self, tag):
        if self.pile:
            self.pile.pop()

    def handle_data(self, data):
        for ident in filter(None, self.pile):
            self.textes[ident] = self.textes.get(ident, "") + data


def _lire(langue: str) -> tuple[str, _Sections, str, str]:
    html = (DOSSIER / f"presentation_{langue}.html").read_text(encoding="utf-8")
    sections = _Sections()
    sections.feed(html)
    texte = re.sub(r"\s+", " ", " ".join(sections.textes[i] for i in IDS))
    return html, sections, texte, re.sub(r"\s+", " ", sections.textes["bientot"])


SOURCES = {langue: _lire(langue) for langue in LANGUES}
HTML, _, TEXTE, BIENTOT = SOURCES["fr"]

# Remarque R5 : 1) écoute et transcription (temps et argent), 2) Jarvis de A à Z, 3) sécurité ; et un prix. Les mots
# des boutons sont ceux de l'application dans cette langue (« Démarrer l'enregistrement », « Agenda »).
PROMESSES = {
    "fr": ("Démarrer l'enregistrement", "1 h 40", "Jarvis", "Agenda", "Double authentification", "349 ₪",
           "Un mois d'essai gratuit"),
    "he": ("התחלת הקלטה", "שעה ו-40 דקות", "Jarvis", "יומן", "אימות דו-שלבי", "349 ₪", "חודש ניסיון חינם"),
    "en": ("Start recording", "1 h 40 min", "Jarvis", "Calendar", "Two-factor authentication", "349 ₪",
           "One month free trial"),
}
FAUX = {
    "fr": ("validé par un avocat", "validée par un avocat", "certifié", "100 % conforme", "conforme au RGPD",
           "aucune donnée ne quitte", "l'audio ne quitte jamais"),
    "he": ("אושר על ידי עורך דין", "אושרה על ידי עורך דין", "נבדק על ידי עורך דין", "מוסמך", "תואם לחלוטין",
           "עומד בכל התקנות", "שום מידע לא יוצא", "ההקלטה לא יוצאת"),
    "en": ("validated by a lawyer", "approved by a lawyer", "reviewed by a lawyer", "certified", "100% compliant",
           "100 % compliant", "GDPR compliant", "HIPAA", "no data leaves", "audio never leaves"),
}
PAS_ENCORE = {"fr": ("envoi réel des SMS",), "he": ("שליחת SMS בפועל",), "en": ("real sending of SMS",)}
EVALS = {"fr": ("24 comptes-rendus sur 24", "60 sur 60"), "he": ("24 מתוך 24 סיכומים", "60 מתוך 60"),
         "en": ("24 reports out of 24", "60 out of 60")}
# Texte que pypdf relit dans chaque PDF (l'hébreu ressort à l'envers : seuls les mots latins y sont cherchés).
DANS_LE_PDF = {
    "fr": ("Vos consultations s'écrivent toutes seules", "349", "En préparation", "Le secret médical"),
    "he": ("MedScribe", "349", "Jarvis", "Zikaron", "SMS"),
    "en": ("Your consultations write themselves", "349", "Coming soon", "Medical confidentiality first"),
}


@pytest.mark.parametrize("langue", LANGUES)
def test_the_four_promises_of_the_owner_are_there(langue):
    for attendu in PROMESSES[langue]:
        assert attendu in SOURCES[langue][2], attendu


@pytest.mark.parametrize("langue", LANGUES)
def test_no_false_or_unproven_claim(langue):
    html = SOURCES[langue][0].lower()
    for faux in FAUX[langue] + ("HDS",):
        assert faux.lower() not in html, faux


@pytest.mark.parametrize("langue", LANGUES)
def test_what_does_not_exist_yet_is_only_announced_as_coming(langue):
    """Ce qui n'est pas encore fait n'est cité que dans « En préparation » (à déplacer quand l'étape est faite)."""
    _, _, texte, bientot = SOURCES[langue]
    for pas_encore in PAS_ENCORE[langue]:
        assert pas_encore.lower() in bientot.lower()
        assert pas_encore.lower() not in texte.lower().replace(bientot.lower(), "")


def test_the_new_design_is_no_longer_announced_as_coming():
    """12.12b-c : le design Indigo et la couleur au choix sont faits (vu en 12.13 : encore « En préparation »)."""
    for langue in LANGUES:
        assert "design" not in SOURCES[langue][3].lower() and "עיצוב" not in SOURCES[langue][3]


@pytest.mark.parametrize("langue", LANGUES)
def test_measured_figures_match_the_last_evaluations(langue):
    for attendu in EVALS[langue]:
        assert attendu in SOURCES[langue][2], attendu


def test_done_steps_are_presented_as_available():
    """Étapes faites (12.5 à 12.14) : présentées comme disponibles, plus dans « En préparation »."""
    assert "chaque version est gardée" in TEXTE and "résumé médical en PDF" in TEXTE
    assert "Votre signature" in TEXTE
    assert "Cabinet en Israël : l'heure des rappels est celle du cabinet" in TEXTE and "portables israéliens" in TEXTE  # 12.8
    assert "France" not in TEXTE and "ANSM" not in HTML  # 13.5c : produit vendu en Israël seulement
    assert "קופת חולים" in TEXTE and "קופת חולים" not in BIENTOT and "numéro de licence" in TEXTE  # 12.9
    assert "le patient lit ce consentement en hébreu" in TEXTE and "hébreu" not in BIENTOT  # 12.11
    assert "registre du ministère de la Santé en Israël" in TEXTE and "médicaments" not in BIENTOT  # 12.10
    assert "lisible dans l'espace « Archives » et se restaure au choix" in TEXTE  # 12.13
    assert "espace d'archives" not in BIENTOT and "Zikaron" not in BIENTOT  # 12.14
    assert "Zikaron</strong>, l'assistant des archives" in HTML and "Jarvis, lui, n'y a pas accès" in TEXTE
    for fait in ("résumé médical", "historique", "signature"):
        assert fait not in BIENTOT.lower(), fait


def test_what_is_ready_but_not_open_is_announced_as_coming_and_the_rest_is_described_as_available():
    """12.15e (29/10) : ce qui est écrit et testé mais pas encore ouvert (messagerie et rendez-vous en ligne : fournisseurs ;
    espace patient : avocat ; application iPhone) est « En préparation » ; l'écoute d'une heure, les notes en direct, l'examen
    clinique, la double authentification obligatoire, le journal scellé et les sauvegardes sont décrits comme disponibles."""
    for fait in ("jusqu'à une heure", "notes en direct", "(poids, taille)", "Double authentification</strong> obligatoire",
                 "scellé : une modification après coup se voit", "Sauvegardes chiffrées", "Vos données vous appartiennent"):
        assert fait in HTML, fait
        assert fait.replace("</strong>", "") not in BIENTOT
    for annonce in ("La messagerie MedScribe", "rendez-vous en ligne", "L'espace patient", "après l'avis d'un avocat",
                    "L'application iPhone"):
        assert annonce in BIENTOT, annonce
        assert annonce not in TEXTE.replace(BIENTOT, "")


@pytest.mark.parametrize("langue", ("he", "en"))
def test_translations_say_the_same_thing_as_the_french(langue):
    """Même plan, mêmes listes, mêmes captures (dans leur langue) : une promesse ajoutée en français et oubliée dans
    une traduction (ou l'inverse) fait échouer ce test."""
    _, fr, _, _ = SOURCES["fr"]
    html, autre, texte, bientot = SOURCES[langue]
    for ident in IDS + ("bientot",):
        assert autre.balises[ident] == [b.replace("captures/fr/", f"captures/{langue}/") for b in fr.balises[ident]], \
            ident
    assert "Zikaron" in texte and "Zikaron" not in bientot and "Jarvis" in texte
    assert "ת״ז" in texte and "קופת חולים" in texte
    assert f'lang="{langue}"' in html and ('dir="rtl"' in html) == (langue == "he")


@pytest.mark.parametrize("langue", LANGUES)
def test_jarvis_illustration_tells_the_israeli_demo_record(langue):
    """Étape 13.3 : les captures sont prises dans le cabinet israélien (le seul) ; la réponse de Jarvis montrée sur la
    capture dit ce qu'il y a VRAIMENT dans le dossier de démo : nom, allergie, traitements, valeurs du dernier bilan
    telles qu'écrites par le laboratoire."""
    from app import demo_cabinet_il as israel
    from tools.presentation import JARVIS, PATIENTE

    patiente = next(p for p in israel.PATIENTS if p["nom"] == PATIENTE)
    question, reponse = JARVIS[langue]
    assert f"{patiente['prenom']} {patiente['nom']}" in reponse
    bilan = next(d for d in israel.documents(datetime.now()) if d["patient"] == PATIENTE)
    hba1c, glycemie = bilan["analyse"]["resultats"][:2]
    assert f"{hba1c['valeur']} {hba1c['unite']}" in reponse and hba1c["normes"] in reponse
    assert f"{glycemie['valeur']} {glycemie['unite']}" in reponse
    for medicament in ("Glucophage 850 mg", "Norvasc 10 mg"):
        assert medicament in patiente["traitements"] and medicament in reponse
    assert "2015" in patiente["allergies"] and "2015" in reponse
    assert not [mot for mot in ("Martin", "Élise", "metformine", "1,32") if mot in question + reponse]


@pytest.mark.parametrize("langue", LANGUES)
def test_pdf_is_built_and_up_to_date_with_its_source(langue):
    pdf = DOSSIER / f"MedScribe_presentation_{langue}.pdf"
    texte = re.sub(r"\s+", " ", " ".join(page.extract_text() or "" for page in PdfReader(pdf).pages))
    assert len(PdfReader(pdf).pages) == 6
    for attendu in DANS_LE_PDF[langue]:
        assert attendu in texte, attendu
    images = re.findall(r'src="(captures/[^"]+)"', SOURCES[langue][0])
    assert len(images) == 4 and all(i.startswith(f"captures/{langue}/") for i in images)
    for image in images:
        assert (DOSSIER / image).exists(), image


# --- Étape 12.15 : aucune page ne déborde (vu en 12.10d : une ligne de plus poussait la capture sur le pied de page,
# sans qu'aucun test ne le voie). Mesure faite par le vrai moteur d'impression (Chrome ou Edge déjà installés).

@pytest.fixture(scope="module")
def document():
    # The sheets are laid out with "Segoe UI" (presentation.css), a Windows font that cannot be installed elsewhere.
    # On Linux (GitHub Actions) the browser falls back to a font with other widths, so every measured page would
    # "overflow": the measure only means something where the PDFs are actually built.
    if sys.platform != "win32":
        pytest.skip("page layout is measured with Segoe UI, a Windows font (PDFs are built on Windows)")
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    with sync_playwright() as p:
        navigateur = None
        for canal in ("msedge", "chrome"):
            try:
                navigateur = p.chromium.launch(channel=canal)
                break
            except Exception:  # navigateur absent : on essaie le suivant
                continue
        if navigateur is None:
            pytest.skip("ni Edge ni Chrome sur cette machine")
        yield navigateur.new_page()
        navigateur.close()


def _ouvrir(page, langue: str) -> None:
    page.goto((DOSSIER / f"presentation_{langue}.html").as_uri())
    page.wait_for_load_state("load")


@pytest.mark.parametrize("langue", LANGUES)
def test_no_page_overflows(document, langue):
    from tools.presentation import debordements

    _ouvrir(document, langue)
    assert debordements(document) == []


def test_a_page_whose_content_runs_under_the_footer_is_refused(document):
    """Le cas de 12.10d : quelques lignes de plus en page 2 et la capture passe sous le pied de page."""
    from tools.presentation import debordements

    _ouvrir(document, "fr")
    document.evaluate("""() => { const ul = document.querySelector("#ecoute ul");
      for (let i = 0; i < 6; i++) ul.insertAdjacentHTML("beforeend", "<li>Une ligne de plus.</li>"); }""")
    problemes = debordements(document)
    assert problemes and all("#ecoute" in p for p in problemes)
    assert any("capture" in p or "img" in p for p in problemes)


def test_cover_text_running_into_the_screenshot_is_refused(document):
    from tools.presentation import debordements

    _ouvrir(document, "fr")
    document.evaluate("""() => document.querySelector("#couverture .chapeau").insertAdjacentHTML("beforeend",
      " Une phrase beaucoup trop longue pour la couverture.".repeat(12))""")
    problemes = debordements(document)
    assert problemes and all("#couverture" in p for p in problemes)


def test_content_wider_than_the_sheet_is_refused(document):
    from tools.presentation import debordements

    _ouvrir(document, "en")
    document.evaluate("""() => document.querySelector("#tarif .contact").style.width = "260mm" """)
    assert any("#tarif" in p and "sort de la feuille" in p for p in debordements(document))
