"""Étapes 12.3 et 12.15 : PDF de présentation et de vente (docs/presentation), en hébreu et en anglais (la version française a été retirée le 30/12/2026). Le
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
LANGUES = ("he", "en")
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
HTML, _, TEXTE, BIENTOT = SOURCES["en"]

# Remarque R5 : 1) écoute et transcription (temps et argent), 2) Jarvis de A à Z, 3) sécurité ; et un prix. Les mots
# des boutons sont ceux de l'application dans cette langue (« Démarrer l'enregistrement », « Agenda »).
PROMESSES = {
    "he": ("התחלת הקלטה", "שעה ו-40 דקות", "Jarvis", "יומן", "אימות דו-שלבי", "349 ₪", "חודש ניסיון חינם"),
    "en": ("Start recording", "1 h 40 min", "Jarvis", "Calendar", "Two-factor authentication", "349 ₪",
           "One month free trial"),
}
FAUX = {
    "he": ("אושר על ידי עורך דין", "אושרה על ידי עורך דין", "נבדק על ידי עורך דין", "מוסמך", "תואם לחלוטין",
           "עומד בכל התקנות", "שום מידע לא יוצא", "ההקלטה לא יוצאת"),
    "en": ("validated by a lawyer", "approved by a lawyer", "reviewed by a lawyer", "certified", "100% compliant",
           "100 % compliant", "GDPR compliant", "HIPAA", "no data leaves", "audio never leaves"),
}
PAS_ENCORE = {"he": ("שליחת SMS בפועל",), "en": ("real sending of SMS",)}
EVALS = {"he": ("24 מתוך 24 סיכומים", "60 מתוך 60"),
         "en": ("24 reports out of 24", "60 out of 60")}
# Texte que pypdf relit dans chaque PDF (l'hébreu ressort à l'envers : seuls les mots latins y sont cherchés).
DANS_LE_PDF = {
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
    assert "every version is kept" in TEXTE and "medical summary as PDF" in TEXTE
    assert "Your signature" in TEXTE
    assert "reminder times are those of the practice" in TEXTE and "Israeli mobile phones" in TEXTE  # 12.8
    assert "France" not in TEXTE and "ANSM" not in HTML  # 13.5c: sold in Israel only
    assert "קופת חולים" in TEXTE and "קופת חולים" not in BIENTOT and "licence number" in TEXTE  # 12.9
    assert "the patient reads this consent in Hebrew" in TEXTE and "Hebrew" not in BIENTOT  # 12.11
    assert "Ministry of Health registry in Israel" in TEXTE and "drugs" not in BIENTOT.lower()  # 12.10
    assert "space and can be restored as you choose" in TEXTE  # 12.13
    assert "archives space" not in BIENTOT and "Zikaron" not in BIENTOT  # 12.14
    assert "Zikaron</strong>, the archives assistant" in HTML and "Jarvis has no access to it" in TEXTE
    for fait in ("medical summary", "history", "signature"):
        assert fait not in BIENTOT.lower(), fait


def test_what_is_ready_but_not_open_is_announced_as_coming_and_the_rest_is_described_as_available():
    """12.15e (29/10) : ce qui est écrit et testé mais pas encore ouvert (messagerie et rendez-vous en ligne : fournisseurs ;
    espace patient : avocat ; application iPhone) est « En préparation » ; l'écoute d'une heure, les notes en direct, l'examen
    clinique, la double authentification obligatoire, le journal scellé et les sauvegardes sont décrits comme disponibles."""
    for fait in ("up to an hour", "live notes", "(weight, height)", "Two-factor authentication</strong> is mandatory",
                 "sealed, so a line changed afterwards shows", "Encrypted backups", "Your data belongs to you"):
        assert fait in HTML, fait
        assert fait.replace("</strong>", "") not in BIENTOT
    for annonce in ("MedScribe mailbox", "online booking", "The patient space", "after a lawyer's opinion",
                    "The iPhone app"):
        assert annonce in BIENTOT, annonce
        assert annonce not in TEXTE.replace(BIENTOT, "")


@pytest.mark.parametrize("langue", ("he",))
def test_the_hebrew_says_the_same_thing_as_the_english(langue):
    """Même plan, mêmes listes, mêmes captures (dans leur langue) : une promesse ajoutée en français et oubliée dans
    une traduction (ou l'inverse) fait échouer ce test."""
    _, en, _, _ = SOURCES["en"]
    html, autre, texte, bientot = SOURCES[langue]
    for ident in IDS + ("bientot",):
        assert autre.balises[ident] == [b.replace("captures/en/", f"captures/{langue}/") for b in en.balises[ident]], \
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

    _ouvrir(document, "en")
    document.evaluate("""() => { const ul = document.querySelector("#ecoute ul");
      for (let i = 0; i < 6; i++) ul.insertAdjacentHTML("beforeend", "<li>Une ligne de plus.</li>"); }""")
    problemes = debordements(document)
    assert problemes and all("#ecoute" in p for p in problemes)
    assert any("capture" in p or "img" in p for p in problemes)


def test_cover_text_running_into_the_screenshot_is_refused(document):
    from tools.presentation import debordements

    _ouvrir(document, "en")
    document.evaluate("""() => document.querySelector("#couverture .chapeau").insertAdjacentHTML("beforeend",
      " Une phrase beaucoup trop longue pour la couverture.".repeat(12))""")
    problemes = debordements(document)
    assert problemes and all("#couverture" in p for p in problemes)


def test_content_wider_than_the_sheet_is_refused(document):
    from tools.presentation import debordements

    _ouvrir(document, "en")
    document.evaluate("""() => document.querySelector("#tarif .contact").style.width = "260mm" """)
    assert any("#tarif" in p and "sort de la feuille" in p for p in debordements(document))
