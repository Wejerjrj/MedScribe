"""Étape 12.3 : PDF de présentation et de vente (docs/presentation). Le propriétaire l'envoie à des médecins : il ne doit
promettre que ce qui existe. Ce qui n'est pas encore fait ne peut apparaître que dans « En préparation »."""

import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from pypdf import PdfReader

DOSSIER = Path(__file__).parent.parent / "docs" / "presentation"
HTML = (DOSSIER / "presentation_fr.html").read_text(encoding="utf-8")


class _Sections(HTMLParser):
    """Texte de chaque <section id="..."> et de la partie « En préparation » (id="bientot")."""

    def __init__(self):
        super().__init__()
        self.pile, self.textes = [], {}

    def handle_starttag(self, tag, attrs):
        ident = dict(attrs).get("id")
        self.pile.append(ident if tag in ("section", "div") and ident else None)

    def handle_endtag(self, tag):
        if self.pile:
            self.pile.pop()

    def handle_data(self, data):
        for ident in filter(None, self.pile):
            self.textes[ident] = self.textes.get(ident, "") + data


SECTIONS = _Sections()
SECTIONS.feed(HTML)
TEXTE = re.sub(r"\s+", " ", " ".join(SECTIONS.textes[i] for i in ("couverture", "ecoute", "jarvis", "cabinet",
                                                                   "securite", "tarif")))
BIENTOT = re.sub(r"\s+", " ", SECTIONS.textes["bientot"])


def test_the_four_promises_of_the_owner_are_there():
    """Remarque R5 : 1) écoute et transcription (temps et argent), 2) Jarvis de A à Z, 3) sécurité ; et un prix."""
    for attendu in ("Démarrer l'enregistrement", "1 h 40", "Jarvis", "Agenda", "Double authentification",
                    "349 ₪", "Un mois d'essai gratuit"):
        assert attendu in TEXTE, attendu


@pytest.mark.parametrize("faux", ["validé par un avocat", "validée par un avocat", "certifié", "HDS", "100 % conforme",
                                  "conforme au RGPD", "aucune donnée ne quitte", "l'audio ne quitte jamais"])
def test_no_false_or_unproven_claim(faux):
    assert faux.lower() not in HTML.lower()


@pytest.mark.parametrize("pas_encore", ["nouveau design",
                                        "envoi réel des SMS"])
def test_what_does_not_exist_yet_is_only_announced_as_coming(pas_encore):
    """Ce qui n'est pas encore fait n'est cité que dans « En préparation » (à déplacer quand l'étape est faite)."""
    assert pas_encore.lower() in BIENTOT.lower()
    assert pas_encore.lower() not in TEXTE.lower().replace(BIENTOT.lower(), "")


def test_measured_figures_match_the_last_evaluations():
    assert "24 comptes-rendus sur 24" in TEXTE and "60 sur 60" in TEXTE


def test_done_steps_are_presented_as_available():
    """Étapes faites (12.5 à 12.10) : présentées comme disponibles, plus dans « En préparation »."""
    assert "chaque version est gardée" in TEXTE and "résumé médical en PDF" in TEXTE
    assert "Votre signature" in TEXTE
    assert "Cabinet en Israël ou en France" in TEXTE and "les SMS ne partent que vers ses numéros" in TEXTE  # 12.8
    assert "קופת חולים" in TEXTE and "קופת חולים" not in BIENTOT and "numéro de licence" in TEXTE  # 12.9
    assert "le patient lit ce consentement en hébreu" in TEXTE and "hébreu" not in BIENTOT  # 12.11
    assert "registre du ministère de la Santé en Israël" in TEXTE and "médicaments" not in BIENTOT  # 12.10
    assert "lisible dans l'espace « Archives » et se restaure au choix" in TEXTE  # 12.13
    assert "espace d'archives" not in BIENTOT and "Zikaron" not in BIENTOT  # 12.14
    assert "Zikaron</strong>, l'assistant des archives" in HTML and "Jarvis, lui, n'y a pas accès" in TEXTE
    for fait in ("résumé médical", "historique", "signature"):
        assert fait not in BIENTOT.lower(), fait


def test_pdf_is_built_and_up_to_date_with_its_source():
    pdf = DOSSIER / "MedScribe_presentation_fr.pdf"
    texte = re.sub(r"\s+", " ", " ".join(page.extract_text() or "" for page in PdfReader(pdf).pages))
    assert len(PdfReader(pdf).pages) == 6
    for attendu in ("Vos consultations s'écrivent toutes seules", "349", "En préparation", "Le secret médical"):
        assert attendu in texte, attendu
    for image in re.findall(r'src="(captures/[^"]+)"', HTML):
        assert (DOSSIER / image).exists(), image
