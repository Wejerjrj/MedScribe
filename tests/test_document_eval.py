"""Étape 11.10a : l'éval des documents (evals/document_eval.py) mesure-t-elle vraiment ce qu'elle prétend ? Les PDF
des cas contiennent ce qu'on attend d'y lire, et le vérificateur reconnaît une bonne lecture ET chaque erreur.
Étape 13.6a4 : les documents sont ceux d'un cabinet israélien (laboratoire de Tel-Aviv, en anglais ou en hébreu)."""

from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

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
        assert texte.strip() == ""  # vraiment une image : le serveur ne peut rien vérifier
        return
    for examen, valeur in cas.get("resultats", {}).items():
        assert documents.compact(examen) in documents.compact(texte) and documents.compact(valeur) in documents.compact(texte)
    if cas.get("conclusion"):
        assert documents.compact(cas["conclusion"]) in documents.compact(texte)
    # Le nom écrit sur le PDF se relit à l'endroit (un PDF en hébreu est écrit dans l'ordre visuel, voir 13.6b).
    nom = "Levi" if cas["id"] == "autre-patient" else cas.get("patient", e.PATIENT).nom
    assert documents._mots(nom) <= documents._mots(texte), nom
    # 13.6a4b : chaque document porte la ת״ז de SON patient (celle du dossier, sauf l'autre patient).
    tz = e.TZ_LEVI if cas["id"] == "autre-patient" else cas.get("patient", e.PATIENT).numero_identite
    assert tz in texte and (cas["id"] == "autre-patient") == (e.PATIENT.numero_identite not in texte)


def test_a_table_row_copied_by_the_ai_is_found_in_the_pdf_text():
    """Le texte d'un tableau sort cellule par cellule ; la ligne recopiée (« Hemoglobin 13.2 g/dL ... ») doit quand
    même y être retrouvée, sinon chaque bilan donnerait de fausses alertes."""
    texte, _, _ = documents.lire_pdf(CAS["bilan-nfs-anteriorites"]["pdf"]())
    analyse = lecture_parfaite(e.NFS)
    assert documents.verifier(analyse, texte, e.PATIENT, False) == []


@pytest.mark.parametrize("cas", ["medecin-hebreu", "bilan-hebreu-francophone"])
def test_hebrew_header_bilan_gives_no_false_alert(cas):
    """En-tête et nom en hébreu, examens en anglais (le cas courant d'un laboratoire israélien) : une lecture juste
    ne donne aucune alerte au médecin."""
    texte, _, _ = documents.lire_pdf(CAS[cas]["pdf"]())
    analyse = lecture_parfaite(e.COURT, patient_nom="כהן יוסי")
    assert documents.verifier(analyse, texte, e.PATIENT_HE, False) == []


def test_good_reading_passes():
    cas = CAS["bilan-nfs-anteriorites"]
    assert e.verifier_cas(cas, lecture_parfaite(e.NFS), False, []) == []


@pytest.mark.parametrize("erreur, attendu", [
    (lambda a: a.resultats[1].__setattr__("valeur", "14.1"), "Hemoglobin"),  # antériorité prise pour le résultat
    (lambda a: a.resultats.pop(4), "WBC"),  # résultat oublié
    (lambda a: a.__setattr__("type_document", "courrier"), "type"),
    (lambda a: a.__setattr__("date_document", date(2026, 3, 12)), "date"),  # date de l'antériorité
    (lambda a: a.__setattr__("date_document", date(2026, 8, 10)), "date"),  # 08/10 lu à l'américaine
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
    """Médecin francophone, bilan en hébreu : le résumé est écrit pour lui, en français."""
    cas = CAS["bilan-hebreu-francophone"]
    francais = lecture_parfaite(e.COURT, patient_nom="כהן יוסי")
    assert e.verifier_cas(cas, francais, False, []) == []
    hebreu = francais.model_copy(update={"titre": "ספירת דם", "resume": "בדיקות דם מ-08/10/2026, סוכר גבוה."})
    assert "titre ou résumé pas en français" in e.verifier_cas(cas, hebreu, False, [])


# ---------- Étape 13.6a4 : documents d'un cabinet israélien ----------

def test_the_eval_documents_are_israeli():
    """Laboratoire de Tel-Aviv, patient israélien, unités israéliennes (mg/dL) : plus rien de la France."""
    source = (Path(__file__).parent.parent / "evals" / "document_eval.py").read_text(encoding="utf-8")
    for mot in ("Paris", "75011", "75116", "Pasteur", "Foch", "DUPONT", "Dupont", "MARTIN", "\"g/L\"", "Né(e)",
                "Hématies", "Glycémie", "bisoprolol"):
        assert mot not in source, mot
    assert "Tel" in source and "mg/dL" in source


def test_hebrew_pdfs_are_written_in_visual_order():
    """Les PDF en hébreu de l'éval sont rangés dans l'ordre visuel (relus à l'endroit) ; l'ordre logique reste
    disponible pour 13.6b."""
    texte, _, _ = documents.lire_pdf(e._pdf_lignes(["שם המטופל: כהן יוסי"]))
    assert "כהן יוסי" in texte
    texte, _, _ = documents.lire_pdf(e._pdf_lignes(["שם המטופל: כהן יוסי"], ordre="logique"))
    assert "כהן יוסי" not in texte


SANS_TZ = SimpleNamespace(nom="כהן", prenom="יוסי", numero_identite=None)


# ---------- Défauts connus, notés dans la ROADMAP (xfail strict : le test passera le jour de la correction) ----------

@pytest.mark.xfail(strict=True, reason="13.6b : un PDF en hébreu rangé dans l'ordre logique est relu à l'envers")
def test_logical_order_hebrew_pdf_name_is_recognised():
    """L'IA n'a pas recopié le nom : le serveur le cherche dans le texte du PDF (relu à l'envers → « sans nom »).
    Patient sans ת״ז au dossier : seul le nom peut le reconnaître (avec la ת״ז, 13.6a4b le reconnaît déjà)."""
    texte, _, _ = documents.lire_pdf(e._bilan_hebreu(ordre="logique"))
    assert documents.verifier(lecture_parfaite(e.COURT, patient_nom=""), texte, SANS_TZ, False) == []


def test_visual_order_hebrew_pdf_name_is_recognised():
    """Même lecture sur le PDF en ordre visuel : aucune alerte (le test xfail ci-dessus ne dépend que de l'ordre)."""
    texte, _, _ = documents.lire_pdf(e._bilan_hebreu())
    assert documents.verifier(lecture_parfaite(e.COURT, patient_nom=""), texte, SANS_TZ, False) == []


@pytest.mark.xfail(strict=True, reason="13.6b : ligne d'un tableau dont l'examen est en hébreu relue dans un autre "
                                       "ordre (colonnes déplacées) : fausse alerte « ligne introuvable »")
def test_hebrew_test_names_row_is_found():
    texte, _, _ = documents.lire_pdf(e._pdf_lignes(e.ENTETE_HE + e._lignes_tableau(e.LIGNES_HEBREU)))
    analyse = lecture_parfaite(e.LIGNES_HEBREU, patient_nom="כהן יוסי")
    assert documents.verifier(analyse, texte, e.PATIENT_HE, False) == []


def test_same_patient_written_in_hebrew_is_not_another_patient():
    """13.6a4b : nom en hébreu sur le bilan, lettres latines au dossier ; la ת״ז du bilan est celle du dossier."""
    patient = SimpleNamespace(nom="Cohen", prenom="Yossi", numero_identite="123456782")
    texte, _, _ = documents.lire_pdf(CAS["medecin-hebreu"]["pdf"]())
    alertes = documents.verifier(lecture_parfaite(e.COURT, patient_nom="כהן יוסי"), texte, patient, False)
    assert t("serveur.document_autre_patient", nom="כהן יוסי") not in alertes


# ---------- Étape 13.6a4b : ת״ז et dates israéliennes ----------

def test_patients_of_the_eval_have_the_tz_of_the_documents():
    assert e.PATIENT.numero_identite == e.PATIENT_HE.numero_identite == "123456782"
    assert e.TZ_LEVI != "123456782" and schemas.tz_valide(e.TZ_LEVI)


def test_other_patient_is_recognised_by_the_tz_read_by_the_ai():
    """Bilan de LEVI Dana : l'IA lit sa ת״ז (vérifiée dans le texte), le serveur la compare au dossier. Sans ת״ז lue,
    seul le nom donne l'alerte : l'éval exige la lecture de la ת״ז."""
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
    """13.6a4 : Haiku laissait vide « 02/10/2026 » sur un document en anglais (américain ?). Les dates de ces cas
    sont lisibles dans les deux sens (jour ≤ 12, sauf le courrier) et sont exigées, lues jour/mois."""
    jour = date.fromisoformat(CAS[cas]["date"])
    assert e.verifier_cas(CAS[cas], lecture_parfaite(e.COURT).model_copy(update={"date_document": None}), False, [])
    if cas != "courrier-cardiologue":
        assert jour.day <= 12
