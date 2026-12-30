"""Step 11.8g-3: PDF in the doctor's language. Hebrew and Arabic: each paragraph takes the direction of its first letter;
right-to-left lines are cut in reading order then put back in display order, Arabic is joined; the inserted data
(phone, address...) keep their own direction. Font shipped with the application (DejaVu Sans: Latin, Cyrillic, Hebrew,
Arabic)."""

from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from bidi import get_display
from reportlab.lib.enums import TA_LEFT, TA_RIGHT

from app import pdf
from app.consentement import TEXTE
from app.i18n import t

HEBREU = ("שיעול כבר שלושה ימים עם חום של 38.5 מעלות, כאבי גרון וקושי לבלוע. המטופלת מדווחת גם על עייפות כללית "
          "ועל כאבי ראש בעיקר בערב, ללא קוצר נשימה, ללא בחילות וללא כאבי בטן. ") * 2


def medecin(langue):
    return SimpleNamespace(full_name="Démo MedScribe", specialty="Médecine générale", rpps="10101010101",
                           numero_am="751234567", adresse_cabinet="1 rue de l'Exemple", code_postal="75001",
                           ville="Paris", telephone="+33123456789", langue=langue, signature=None, pays="FR",
                           numero_licence=None)


PATIENT = SimpleNamespace(nom="Cohen", prenom="Dana", date_naissance=date(1985, 3, 2), numero_identite=None,
                          caisse_maladie=None)
CONSULTATION = SimpleNamespace(
    validated_at=datetime(2026, 10, 14, 9, 30, tzinfo=UTC), created_at=None, complements=[],
    compte_rendu={"motif_consultation": HEBREU, "symptomes": ["שיעול"], "diagnostic_presume": "Bronchite virale"},
    ordonnance={"medicaments": [{"nom": "Paracétamol 1 g", "posologie": "3 fois par jour"}], "examens_a_realiser": [],
                "recommandations_generales": ""})


@pytest.fixture
def ecrits(monkeypatch) -> list:
    """(text received, paragraph produced) for each paragraph of the PDF."""
    vus = []
    original = pdf._p
    monkeypatch.setattr(pdf, "_p", lambda text, style: vus.append((text, original(text, style))) or vus[-1][1])
    return vus


def lignes(paragraphe) -> list[str]:
    return paragraphe.text.split("<br/>")


def test_fonts_are_shipped_with_the_application():
    """On Windows, without DejaVu installed, the PDFs fell back to Helvetica: no Hebrew, no Arabic, no Cyrillic."""
    dossier = Path(pdf.__file__).parent / "polices"
    assert (dossier / "DejaVuSans.ttf").is_file() and (dossier / "DejaVuSans-Bold.ttf").is_file()
    assert (dossier / "LICENSE-DejaVu.txt").is_file()  # free licence, to keep with the files
    assert pdf._FONT_DIRS[0] == str(dossier) and pdf._fonts() == ("DejaVuSans", "DejaVuSans-Bold")


@pytest.mark.parametrize("langue", ["fr", "en", "he", "ar", "ru", "es"])
def test_report_titles_follow_the_doctor_language(ecrits, langue):
    octets = pdf.render_pdf("cr", medecin(langue), PATIENT, CONSULTATION)
    assert octets.startswith(b"%PDF")
    textes = [pdf._sans_marques(texte) for texte, _ in ecrits]
    for cle in ("pdf.cr_titre", "pdf.motif", "pdf.symptomes", "pdf.diagnostic", "pdf.signature"):
        assert t(cle, langue) in textes, (langue, cle)


def test_hebrew_paragraph_is_right_aligned_and_wrapped_in_reading_order():
    st = pdf._styles("he")
    paragraphe = pdf._p(HEBREU, st["body"])
    assert paragraphe.style.alignment == TA_RIGHT
    assert len(lignes(paragraphe)) > 1
    # The FIRST line shown contains the START of the text (cut before putting back in display order).
    debut = " ".join(HEBREU.split(" ")[:4])
    assert get_display(debut, base_dir="R") in lignes(paragraphe)[0]
    assert all(pdf.pdfmetrics.stringWidth(ligne, "DejaVuSans", 10.5) <= pdf.LARGEUR_TEXTE for ligne in lignes(paragraphe))


def test_french_content_stays_left_to_right_in_a_hebrew_pdf():
    """Content written in French (AI reports up to step 11.9): on the left, in normal order."""
    paragraphe = pdf._p("Bronchite virale probable.", pdf._styles("he")["body"])
    assert paragraphe.style.alignment == TA_LEFT and paragraphe.text == "Bronchite virale probable."


def test_arabic_letters_are_joined():
    """Without "joining", Arabic letters are shown isolated: presentation forms expected (U+FE70 to U+FEFF)."""
    paragraphe = pdf._p("سعال منذ ثلاثة أيام", pdf._styles("ar")["body"])
    assert paragraphe.style.alignment == TA_RIGHT
    assert any(0xFE70 <= ord(c) <= 0xFEFF for c in paragraphe.text)


def test_inserted_data_keeps_its_own_direction(ecrits):
    """Without isolation, in a Hebrew line, "+33 1 23 45 67 89" came out as "89 67 45 23 1 33+" and "1 rue de l'Exemple"
    as "rue de l'Exemple 1"."""
    pdf.render_pdf("cr", medecin("he"), PATIENT, CONSULTATION)
    cabinet = next(p for _, p in ecrits if "Paris" in p.text and "+33" in p.text)
    assert cabinet.style.alignment == TA_RIGHT  # Hebrew line ("טל׳"), despite the French address at the start
    assert "+33 1 23 45 67 89" in cabinet.text and "1 rue de l'Exemple, 75001 Paris" in cabinet.text
    telephone = pdf._p(t("pdf.tel", "he", numero=pdf._iso("+33 1 23 45 67 89")), pdf._styles("he")["small"])
    assert telephone.text == "+33 1 23 45 67 89 " + get_display("טל׳", base_dir="R")  # number on the left, intact
    texte = "\n".join(p.text for _, p in ecrits)
    invisibles = {chr(c) for c in (0x200E, 0x200F, 0x2066, 0x2067, 0x2068, 0x2069)}
    assert not any(c in invisibles for c in texte)  # removed: the font has no glyph for them


def test_russian_dates_use_dots(ecrits):
    pdf.render_pdf("ordonnance", medecin("ru"), PATIENT, CONSULTATION)
    assert any("14.10.2026" in pdf._sans_marques(texte) for texte, _ in ecrits)


def test_consent_pdf_stays_in_hebrew_whatever_the_doctor_language(ecrits):
    """Provisional Israeli legal text (the only one since 13.5c), not in the doctor's language."""
    moment = datetime(2026, 10, 14, 9, 30, tzinfo=UTC)
    pdf.render_consentement(medecin("fr"), PATIENT, TEXTE, "Dana Cohen", moment)
    textes = [pdf._sans_marques(texte) for texte, _ in ecrits]
    assert TEXTE.pdf["titre"] in textes and not any(texte.startswith("Patient : ") for texte in textes)


def test_parentheses_are_mirrored_in_right_to_left_lines():
    """Defect found at step 12.11, fixed in 12.11b: "א (ב) ג" came out as "ג )ב( א", so ")ב(" on screen in every
    right-to-left PDF (Hebrew, Arabic) since 11.8g-3."""
    style = pdf._styles("he")["body"]
    assert pdf._lignes_bidi("א (ב) ג", style, "R") == ["ג (ב) א"]


@pytest.mark.parametrize("texte, base, attendu", [
    # Mirrored signs in a right-to-left passage: flipped (brackets, angle brackets, French quotation marks too).
    ("א [ב] ג", "R", "ג [ב] א"),
    ("א «ב» ג", "R", "ג «ב» א"),
    ("א < ב", "R", "ב > א"),  # "א smaller than ב": the point towards א, on the right
    ("א 1) ב", "R", "ב (1 א"),  # parenthesis alone, caught in the right-to-left line
    # Data in Latin letters isolated in a Hebrew line: its parentheses stay as they are.
    ("שעון (" + pdf._iso("Asia (Jerusalem)") + ")", "R", "(Asia (Jerusalem)) ןועש"),
    # Left-to-right line containing Hebrew in parentheses: left-to-right parentheses, intact.
    ("Hemoglobin (טווח תקין) 13.5", "L", "Hemoglobin (ןיקת חווט) 13.5"),
    # Hebrew in a left-to-right line, with its own parentheses inside: flipped.
    ("Note: " + chr(0x2067) + "א (ב) ג" + chr(0x2069) + " ok", "L", "Note: ג (ב) א ok"),
    # Arabic (joined by arabic-reshaper): same rule.
    ("دواء (جرعة)", "R", None),
])
def test_mirrored_signs_follow_the_direction_of_their_run(texte, base, attendu):
    style = pdf._styles("he")["body"]
    [ligne] = pdf._lignes_bidi(texte, style, base)
    if attendu is None:  # Arabic: joined forms, we only check the order of the parentheses around the word
        assert ligne.startswith("(") and ligne.index("(") < ligne.index(")")
    else:
        assert ligne == attendu


@pytest.mark.parametrize("ligne, base", [
    (HEBREU[:150], "R"),
    ("טל׳ " + pdf._iso("+33 1 23 45 67 89"), "R"),
    ("מטופל: " + pdf._iso("COHEN Dana") + " | תאריך לידה: " + pdf._iso("02/03/1985") + " | תאריך: 18/10/2026", "R"),
    ("נוטל 2 כדורים (500 מ\"ג) 3 פעמים ביום, עד 4 גרם ", "R"),  # digits, units, blank at the end of the line
    ("• Hemoglobin : " + pdf._iso("13.5 g/dL") + " (טווח תקין " + pdf._iso("12 - 16") + ")", "L"),
    ("مريض (٣٨٫٥ درجة) منذ ثلاثة أيام", "R"),
    ("Médecine générale — " + chr(0x2067) + "מ.ר. 1-12345" + chr(0x2069), "L"),
])
def test_levels_read_from_the_library_give_back_its_exact_order(ligne, base):
    """Otherwise the safeguard of `_affichage` would fall back to the display without mirroring, without anyone seeing it."""
    import arabic_reshaper
    from bidi import get_display
    ligne = arabic_reshaper.reshape(ligne)
    niveaux = pdf._niveaux_bidi(ligne, base)
    assert niveaux is not None and len(niveaux) == len(ligne)
    ordre = pdf._ordre_affichage(ligne, niveaux, base)
    assert "".join(ligne[i] for i in ordre) == get_display(ligne, base_dir=base)


def test_unexpected_library_output_keeps_the_old_display(monkeypatch):
    """Safeguard: if the levels read from the library do not give back exactly its display order (version changed), the
    line keeps the library's display (without mirroring) instead of being scrambled."""
    monkeypatch.setattr(pdf, "_niveaux_bidi", lambda ligne, base: [1] * len(ligne))
    style = pdf._styles("he")["body"]
    assert pdf._lignes_bidi("abc (ב) d", style, "L") == ["abc (ב) d"]
    assert pdf._lignes_bidi("א (ב) ג", style, "R") == ["ג (ב) א"]  # consistent [1]*n levels: mirroring applied


def test_hebrew_inside_a_latin_paragraph_is_not_reversed():
    """Step 12.6: lab results in Latin letters (common in Israel) in a Hebrew summary; without reordering, "טווח תקין"
    came out as "ןיקת חווט"."""
    style = pdf._styles("he")["body"]
    para = pdf._p("• Hemoglobin : " + pdf._iso("13.5 g/dL") + " (" + t("pdf.normes", "he", normes=pdf._iso("12 - 16"))
                  + ")", style)
    assert para.style.alignment == TA_LEFT  # le paragraphe commence en lettres latines
    assert para.text.startswith("• Hemoglobin : 13.5 g/dL (") and get_display("טווח תקין", base_dir="R") in para.text


def test_data_cut_at_the_end_of_a_line_keeps_its_own_direction():
    """Step 12.6: an isolated piece of data (_iso) cut at the end of a line stays isolated on the next line; otherwise the
    closing parenthesis went to the wrong side (")comprimé le matin")."""
    medicaments = "Metformine 1000 mg (1 comprimé matin et soir, 3 mois), Amlodipine 10 mg (1 comprimé le matin)"
    para = pdf._p(t("pdf.traitement_ligne", "he", medicaments=pdf._iso(medicaments)), pdf._styles("he")["body"])
    rangs = lignes(para)
    assert len(rangs) == 2 and para.style.alignment == TA_RIGHT
    assert rangs[-1].startswith("comprimé le matin)") or rangs[-1].endswith("comprimé le matin)")
    assert not any(")comprimé" in ligne or "((" in ligne for ligne in rangs)
