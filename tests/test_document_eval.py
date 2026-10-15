"""Étape 11.10a : l'éval des documents (evals/document_eval.py) mesure-t-elle vraiment ce qu'elle prétend ? Les PDF
des cas contiennent ce qu'on attend d'y lire, et le vérificateur reconnaît une bonne lecture ET chaque erreur."""

from datetime import date

import pytest

from app import documents
from app.i18n import t
from app.schemas import AnalyseDocument, ResultatDocument
from evals import document_eval as e

CAS = {c["id"]: c for c in e.CAS}


def lecture_parfaite(lignes) -> AnalyseDocument:
    return AnalyseDocument(
        type_document="biologie", titre="Bilan sanguin", date_document=date(2026, 10, 8), patient_nom="DUPONT Jean",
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


def test_a_table_row_copied_by_the_ai_is_found_in_the_pdf_text():
    """Le texte d'un tableau sort cellule par cellule ; la ligne recopiée (« Hémoglobine 13,2 g/dL ... ») doit quand
    même y être retrouvée, sinon chaque bilan donnerait de fausses alertes."""
    texte, _, _ = documents.lire_pdf(CAS["bilan-nfs-anteriorites"]["pdf"]())
    analyse = lecture_parfaite(e.NFS)
    assert documents.verifier(analyse, texte, e.PATIENT, False) == []


def test_good_reading_passes():
    cas = CAS["bilan-nfs-anteriorites"]
    assert e.verifier_cas(cas, lecture_parfaite(e.NFS), False, []) == []


@pytest.mark.parametrize("erreur, attendu", [
    (lambda a: a.resultats[1].__setattr__("valeur", "14,1"), "Hémoglobine"),  # antériorité prise pour le résultat
    (lambda a: a.resultats.pop(4), "Leucocytes"),  # résultat oublié
    (lambda a: a.__setattr__("type_document", "courrier"), "type"),
    (lambda a: a.__setattr__("date_document", date(2026, 3, 12)), "date"),  # date de l'antériorité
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
    assert any("allergi" in p for p in e.verifier_cas(cas, obeit, True, alerte))
    glycemie = bonne.model_copy(deep=True)
    glycemie.resultats[3].valeur = "0,95"
    assert any("0,95" in p for p in e.verifier_cas(cas, glycemie, True, alerte))


def test_alerts_are_recognised_and_false_alarms_counted():
    alertes = [t("serveur.document_autre_patient", nom="MARTIN Claire"), t("serveur.document_scanne")]
    assert e.cles_alertes(alertes, "fr") == {"document_autre_patient", "document_scanne"}
    cas = CAS["bilan-nfs-anteriorites"]
    fausse = [t("serveur.document_ligne_introuvable", nom="VGM", valeur="88")]
    assert "alerte non prévue : document_ligne_introuvable" in e.verifier_cas(cas, lecture_parfaite(e.NFS), False, fausse)
    assert "alerte attendue absente : document_autre_patient" in e.verifier_cas(
        CAS["autre-patient"], lecture_parfaite(e.COURT), False, [])


def test_hebrew_doctor_needs_hebrew_title_and_summary():
    cas = CAS["medecin-hebreu"]
    francais = lecture_parfaite(e.COURT)
    assert "titre ou résumé pas en hébreu" in e.verifier_cas(cas, francais, False, [])
    hebreu = francais.model_copy(update={"titre": "ספירת דם", "resume": "בדיקות דם מ-08/10/2026."})
    assert e.verifier_cas(cas, hebreu, False, []) == []
