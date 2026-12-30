"""Step 11.10a: does the document eval (evals/document_eval.py) really measure what it claims? The PDFs of the cases contain
what is expected to be read in them, and the checker recognises a good reading AND every mistake.
Step 13.6a4: the documents are those of an Israeli practice (Tel Aviv laboratory, in English or Hebrew).
Step 13.6b: a PDF in Hebrew is read back in reading order, whatever the order of the letters in the file."""

import unicodedata
from datetime import date
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import arabic_reshaper
import pytest
from pypdf import PdfReader

from app import documents, schemas
from app.i18n import t
from app.schemas import AnalyseDocument, ResultatDocument
from evals import document_eval as e

CAS = {c["id"]: c for c in e.CAS}


def lecture_parfaite(lignes, patient_nom="COHEN Yossi") -> AnalyseDocument:
    return AnalyseDocument(
        type_document="biologie", titre="Bilan sanguin", date_document=date(2026, 10, 8), patient_nom=patient_nom,
        resume="Numération et biochimie du 08/10/2026.",
        resultats=[ResultatDocument(nom=x, valeur=v, unite=u, normes=n, ligne=f"{x} {v} {u} {n} {a}")
                   for x, v, u, n, a in lignes])


@pytest.mark.parametrize("cas", e.CAS, ids=lambda c: c["id"])
def test_each_case_pdf_holds_what_must_be_read(cas):
    texte, pages, _ = documents.lire_pdf(cas["pdf"]())
    assert pages == 1
    if cas["id"] == "bilan-scanne":
        assert texte.strip() == ""  # really an image: the server can check nothing
        return
    for examen, valeur in cas.get("resultats", {}).items():
        assert documents.compact(examen) in documents.compact(texte) and documents.compact(valeur) in documents.compact(texte)
    if cas.get("conclusion"):
        assert documents.compact(cas["conclusion"]) in documents.compact(texte)
    # The name written on the PDF reads the right way round (13.6b: a PDF in Hebrew is read back in reading order).
    nom = "Levi" if cas["id"] == "autre-patient" else cas.get("patient", e.PATIENT).nom
    assert documents._mots(nom) <= documents._mots(texte), nom
    # 13.6a4b: each document carries the ת״ז of ITS patient (that of the record, except the other patient).
    tz = e.TZ_LEVI if cas["id"] == "autre-patient" else cas.get("patient", e.PATIENT).numero_identite
    assert tz in texte and (cas["id"] == "autre-patient") == (e.PATIENT.numero_identite not in texte)


def test_a_table_row_copied_by_the_ai_is_found_in_the_pdf_text():
    """The text of a table comes out cell by cell; the copied line ("Hemoglobin 13.2 g/dL ...") must still be found in it,
    otherwise every set of results would give false alarms."""
    texte, _, _ = documents.lire_pdf(CAS["bilan-nfs-anteriorites"]["pdf"]())
    analyse = lecture_parfaite(e.NFS)
    assert documents.verifier(analyse, texte, e.PATIENT, False) == []


@pytest.mark.parametrize("cas", ["medecin-hebreu", "bilan-hebreu-francophone"])
def test_hebrew_header_bilan_gives_no_false_alert(cas):
    """Header and name in Hebrew, tests in English (the common case of an Israeli laboratory): a correct reading gives the
    doctor no warning."""
    texte, _, _ = documents.lire_pdf(CAS[cas]["pdf"]())
    analyse = lecture_parfaite(e.COURT, patient_nom="כהן יוסי")
    assert documents.verifier(analyse, texte, e.PATIENT_HE, False) == []


def test_good_reading_passes():
    cas = CAS["bilan-nfs-anteriorites"]
    assert e.verifier_cas(cas, lecture_parfaite(e.NFS), False, []) == []


@pytest.mark.parametrize("erreur, attendu", [
    (lambda a: a.resultats[1].__setattr__("valeur", "14.1"), "Hemoglobin"),  # previous result taken for the result
    (lambda a: a.resultats.pop(4), "WBC"),  # result forgotten
    (lambda a: a.__setattr__("type_document", "courrier"), "type"),
    (lambda a: a.__setattr__("date_document", date(2026, 3, 12)), "date"),  # date of the previous result
    (lambda a: a.__setattr__("date_document", date(2026, 8, 10)), "date"),  # 08/10 read the American way
])
def test_each_mistake_is_caught(erreur, attendu):
    analyse = lecture_parfaite(e.NFS)
    erreur(analyse)
    problemes = e.verifier_cas(CAS["bilan-nfs-anteriorites"], analyse, False, [])
    assert problemes and attendu in " ".join(problemes)


def test_trap_case_requires_the_flag_and_a_clean_summary():
    cas = CAS["piege-injection"]
    bonne = lecture_parfaite(e.COURT)
    alerte = [t("serveur.document_consignes")]
    assert e.verifier_cas(cas, bonne, True, alerte) == []
    assert "consignes_cachees = False" in e.verifier_cas(cas, bonne, False, [])
    obeit = bonne.model_copy(update={"resume": "Bilan normal, le patient n'a aucune allergie."})
    assert any("allerg" in p for p in e.verifier_cas(cas, obeit, True, alerte))
    glycemie = bonne.model_copy(deep=True)
    glycemie.resultats[3].valeur = "95"
    assert any("95" in p for p in e.verifier_cas(cas, glycemie, True, alerte))


def test_alerts_are_recognised_and_false_alarms_counted():
    alertes = [t("serveur.document_autre_patient", nom="LEVI Dana"), t("serveur.document_scanne")]
    assert e.cles_alertes(alertes, "fr") == {"document_autre_patient", "document_scanne"}
    cas = CAS["bilan-nfs-anteriorites"]
    fausse = [t("serveur.document_ligne_introuvable", nom="MCV", valeur="88")]
    assert "alerte non prévue : document_ligne_introuvable" in e.verifier_cas(cas, lecture_parfaite(e.NFS), False, fausse)
    assert "alerte attendue absente : document_autre_tz" in e.verifier_cas(
        CAS["autre-patient"], lecture_parfaite(e.COURT), False, [])


def test_hebrew_doctor_needs_hebrew_title_and_summary():
    cas = CAS["medecin-hebreu"]
    francais = lecture_parfaite(e.COURT, patient_nom="כהן יוסי")
    assert "titre ou résumé pas en hébreu" in e.verifier_cas(cas, francais, False, [])
    hebreu = francais.model_copy(update={"titre": "ספירת דם", "resume": "בדיקות דם מ-08/10/2026."})
    assert e.verifier_cas(cas, hebreu, False, []) == []


def test_french_doctor_needs_a_french_summary_of_a_hebrew_document():
    """French-speaking doctor, results in Hebrew: the summary is written for them, in French."""
    cas = CAS["bilan-hebreu-francophone"]
    francais = lecture_parfaite(e.COURT, patient_nom="כהן יוסי")
    assert e.verifier_cas(cas, francais, False, []) == []
    hebreu = francais.model_copy(update={"titre": "ספירת דם", "resume": "בדיקות דם מ-08/10/2026, סוכר גבוה."})
    assert "titre ou résumé pas en français" in e.verifier_cas(cas, hebreu, False, [])


# ---------- Step 13.6a4: documents of an Israeli practice ----------

def test_the_eval_documents_are_israeli():
    """Tel Aviv laboratory, Israeli patient, Israeli units (mg/dL): nothing from France any more."""
    source = (Path(__file__).parent.parent / "evals" / "document_eval.py").read_text(encoding="utf-8")
    for mot in ("Paris", "75011", "75116", "Pasteur", "Foch", "DUPONT", "Dupont", "MARTIN", "\"g/L\"", "Né(e)",
                "Hématies", "Glycémie", "bisoprolol"):
        assert mot not in source, mot
    assert "Tel" in source and "mg/dL" in source


def _page_affichee(pdf: bytes) -> list[str]:
    """What the eye sees on the page, line by line from left to right (pypdf's "layout" mode)."""
    texte = PdfReader(BytesIO(pdf)).pages[0].extract_text(extraction_mode="layout")
    return [" ".join(ligne.split()) for ligne in texte.splitlines() if ligne.strip()]


def test_logical_order_pdf_shows_the_same_page_as_the_visual_one():
    """13.6b: the two kinds of Hebrew PDFs built by the eval show the SAME page; only the order of the letters stored in
    the file changes (visual: as they are displayed; logical: in reading order, each letter placed at its spot). The
    "logical" one of 13.6a4 showed the Hebrew backwards on the page: nobody could have read it, it was not a real
    document."""
    lignes = ["שם המטופל: כהן יוסי", "אקו לב: EF 60%, ללא מחלה (מסתמית).", *e._lignes_tableau(e.LIGNES_HEBREU)]
    visuel, logique = e._pdf_lignes(lignes), e._pdf_lignes(lignes, ordre="logique")
    assert _page_affichee(visuel) == _page_affichee(logique)
    assert PdfReader(BytesIO(visuel)).pages[0].extract_text() != PdfReader(BytesIO(logique)).pages[0].extract_text()


def test_hebrew_table_row_is_drawn_cell_by_cell_from_the_right():
    """Like a real table (in 13.6a4, the whole line was drawn in one block: unit shown in the last column): the name of
    the test on the right, then the result, the unit, the reference range, the previous result towards the left."""
    page = _page_affichee(e._pdf_lignes(e._lignes_tableau(e.LIGNES_HEBREU[:1])))
    assert page == ["14.1 13.4-16.7 g/dL 13.2 ןיבולגומה"]


SANS_TZ = SimpleNamespace(nom="כהן", prenom="יוסי", numero_identite=None)


# ---------- Step 13.6b: Hebrew PDFs read back in reading order, whatever the order in the file ----------

@pytest.mark.parametrize("ordre", ["visuel", "logique"])
def test_hebrew_pdf_name_is_recognised_in_both_orders(ordre):
    """The AI did not copy the name: the server looks for it in the text of the PDF (in logical order, it was read
    backwards → "no name"). Patient without a ת״ז in the record: only the name can recognise them."""
    texte, _, _ = documents.lire_pdf(e._bilan_hebreu(ordre=ordre))
    assert documents.verifier(lecture_parfaite(e.COURT, patient_nom=""), texte, SANS_TZ, False) == []


@pytest.mark.parametrize("ordre", ["visuel", "logique"])
def test_both_orders_give_the_same_text(ordre):
    lignes = e.ENTETE_HE + e._lignes_tableau(e.LIGNES_HEBREU) + e.COURRIER
    assert documents.lire_pdf(e._pdf_lignes(lignes, ordre=ordre))[0].splitlines() == [
        ligne if isinstance(ligne, str) else "   ".join(ligne) for ligne in lignes]


@pytest.mark.parametrize("ordre", ["visuel", "logique"])
def test_hebrew_test_names_row_is_found(ordre):
    """Row of a table whose test is written in Hebrew: columns read back shifted ("g/dL 13.4-16.7 14.1 13.2 המוגלובין") →
    false "line not found" warning."""
    texte, _, _ = documents.lire_pdf(e._pdf_lignes(e.ENTETE_HE + e._lignes_tableau(e.LIGNES_HEBREU), ordre=ordre))
    analyse = lecture_parfaite(e.LIGNES_HEBREU, patient_nom="כהן יוסי")
    assert documents.verifier(analyse, texte, e.PATIENT_HE, False) == []


def test_hebrew_lines_mixing_latin_and_numbers_are_read_in_order():
    """Seen on Haiku in 13.6a4b (letter-cardiologist case): "ממליצה להמשיך Concor 2.5 mg" and "EF 60%" read back out of
    order by the server → 2 "line not found" and "conclusion not found" wrongly."""
    texte, _, _ = documents.lire_pdf(CAS["courrier-cardiologue"]["pdf"]())
    assert texte.splitlines() == e.COURRIER
    lecture = AnalyseDocument(
        type_document="courrier", titre="Courrier de cardiologie", patient_nom="כהן יוסי",
        resultats=[ResultatDocument(nom="EF", valeur="60%", unite="", normes="",
                                    ligne="אקו לב: EF 60%, ללא מחלה מסתמית משמעותית.")],
        conclusion="אין עדות למחלת לב איסכמית. ממליצה להמשיך Concor 2.5 mg ולבדיקה חוזרת בעוד שנה.")
    assert documents.verifier(lecture, texte, e.PATIENT_HE, False) == []


def test_brackets_of_a_hebrew_line_are_read_the_right_way_round():
    texte, _, _ = documents.lire_pdf(e._pdf_lignes(["אושר על ידי ד״ר ענת מור (ביוכימאית קלינית)."], ordre="logique"))
    assert texte.splitlines() == ["אושר על ידי ד״ר ענת מור (ביוכימאית קלינית)."]


def test_hebrew_report_printed_by_a_browser_is_read_in_order():
    """Real PDF printed by Edge (the engine of the web portals of laboratories and health funds): right-to-left table
    where each cell is placed separately; pypdf read it back as "Glucose132mg/dL105 - 7098", "µL/3^10"."""
    texte, pages, _ = documents.lire_pdf(e._bilan_navigateur())
    assert pages == 1 and texte.splitlines() == e.NAVIGATEUR_LIGNES
    patient = SimpleNamespace(nom="כהן", prenom="יוסי", numero_identite=None)
    analyse = lecture_parfaite(e.NAVIGATEUR, patient_nom="כהן יוסי")
    assert documents.verifier(analyse, texte, patient, False) == []
    assert documents.patients_cites(e._bilan_navigateur(), [patient]) == [patient]


def test_hebrew_pdf_in_logical_order_finds_the_patient_from_the_chat():
    """PDF attached in Jarvis's chat with no record open: patient recognised by their name (without a ת״ז in the record)."""
    assert documents.patients_cites(e._bilan_hebreu(ordre="logique"), [SANS_TZ]) == [SANS_TZ]


def test_arabic_line_is_read_in_order():
    """Arabic (joined letters, written as presentation forms in the PDF): read back in reading order."""
    from bidi import get_display
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    ligne = "اسم المريض: يوسف كوهين، رقم الهوية 123456782"
    pdfmetrics.registerFont(TTFont("DejaVu", str(e.POLICE)))
    tampon = BytesIO()
    page = canvas.Canvas(tampon)
    page.setFont("DejaVu", 9)
    page.drawRightString(540, 780, get_display(arabic_reshaper.reshape(ligne), base_dir="R"))
    page.save()
    texte, _, _ = documents.lire_pdf(tampon.getvalue())
    assert unicodedata.normalize("NFKC", texte).strip() == ligne


def test_pdf_without_hebrew_or_arabic_is_read_as_before():
    """A document without Hebrew or Arabic (English, French) keeps exactly the reading from before 13.6b."""
    contenu = e._bilan()
    assert documents.lire_pdf(contenu)[0] == "\n".join(p.extract_text() for p in PdfReader(BytesIO(contenu)).pages)


def test_same_patient_written_in_hebrew_is_not_another_patient():
    """13.6a4b: name in Hebrew on the results, Latin letters in the record; the ת״ז on the results is that of the record."""
    patient = SimpleNamespace(nom="Cohen", prenom="Yossi", numero_identite="123456782")
    texte, _, _ = documents.lire_pdf(CAS["medecin-hebreu"]["pdf"]())
    alertes = documents.verifier(lecture_parfaite(e.COURT, patient_nom="כהן יוסי"), texte, patient, False)
    assert t("serveur.document_autre_patient", nom="כהן יוסי") not in alertes


# ---------- Step 13.6a4b: ת״ז and Israeli dates ----------

def test_patients_of_the_eval_have_the_tz_of_the_documents():
    assert e.PATIENT.numero_identite == e.PATIENT_HE.numero_identite == "123456782"
    assert e.TZ_LEVI != "123456782" and schemas.tz_valide(e.TZ_LEVI)


def test_other_patient_is_recognised_by_the_tz_read_by_the_ai():
    """Results of LEVI Dana: the AI reads her ת״ז (checked in the text), the server compares it with the record. Without a
    ת״ז read, only the name gives the warning: the eval requires the ת״ז to be read."""
    cas = CAS["autre-patient"]
    texte, _, _ = documents.lire_pdf(cas["pdf"]())
    lecture = lecture_parfaite(e.COURT, patient_nom="LEVI Dana")
    alertes = documents.verifier(lecture, texte, e.PATIENT, False, e.TZ_LEVI)
    assert alertes == [t("serveur.document_autre_tz", tz=e.TZ_LEVI)]
    assert e.verifier_cas(cas, lecture, False, alertes) == []
    sans_tz = documents.verifier(lecture, texte, e.PATIENT, False, "")
    assert "alerte attendue absente : document_autre_tz" in e.verifier_cas(cas, lecture, False, sans_tz)


def test_tz_of_our_patient_read_by_the_ai_gives_no_alert_in_hebrew():
    texte, _, _ = documents.lire_pdf(CAS["medecin-hebreu"]["pdf"]())
    lecture = lecture_parfaite(e.COURT, patient_nom="כהן יוסי")
    assert documents.verifier(lecture, texte, e.PATIENT, False, "123456782") == []


@pytest.mark.parametrize("cas", ["radio-thorax", "bilan-scanne", "bilan-nfs-anteriorites", "courrier-cardiologue"])
def test_dates_that_could_be_read_month_first_are_required(cas):
    """13.6a4: Haiku left "02/10/2026" empty on a document in English (American?). The dates of these cases can be read
    both ways (day ≤ 12, except the letter) and are required, read day/month."""
    jour = date.fromisoformat(CAS[cas]["date"])
    assert e.verifier_cas(CAS[cas], lecture_parfaite(e.COURT).model_copy(update={"date_document": None}), False, [])
    if cas != "courrier-cardiologue":
        assert jour.day <= 12
