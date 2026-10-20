"""Étape 11.8g-4 : Jarvis répond dans la langue du médecin. La consigne est dans le bloc propre au médecin (en cache),
pas dans les règles communes (partagées en cache par tous les médecins) ; les textes que le serveur affiche lui-même
dans le chat (confirmations, erreurs) sont dans la langue du médecin."""

import pytest

from app import llm
from app.i18n import t
from app.langues import LANGUES, NOMS_POUR_JARVIS
from tests.conftest import make_doctor
from tests.test_agenda import rdv
from tests.test_jarvis import chat, jarvis_appelle, tour_texte


def langue(client, auth, code):
    assert client.put("/api/auth/reglages", json={"langue": code}, headers=auth).status_code == 200


def consignes(client, auth, claude) -> list[dict]:
    claude.replies.append(tour_texte("OK"))
    chat(client, auth, "Bonjour")
    return claude.last["body"]["system"]


def test_shared_rules_no_longer_force_french():
    assert "Réponds en français" not in llm.JARVIS_REGLES
    assert "LANGUE DU MÉDECIN" in llm.JARVIS_REGLES and "noms de médicaments" in llm.JARVIS_REGLES
    # v3.12 : documents reçus (11.10b) ; v3.13 : message de résultats (11.13) ; v3.14 : médicaments en Israël (12.10)
    assert llm.PROMPT_VERSION == "v3.17"


def test_jarvis_and_zikaron_answer_in_the_language_of_the_message():
    """13.7 (D2, demande du 18/10) : « comprennent et répondent dans toutes les langues […], sans rapport avec la
    langue du compte ». Règle FIXE dans les règles communes (cache intact) : langue du dernier message ; sans langue
    visible (un nom, des chiffres) celle de la conversation ; au premier message, celle du compte. Documents de
    Jarvis : langue du compte sauf demande (choix recommandé, fait pendant la nuit du 20 au 21/10, à confirmer)."""
    from app import zikaron

    for regles in (llm.JARVIS_REGLES, zikaron.ZIKARON_REGLES):
        # Mesure Haiku du 21/10 : réponse en russe avec « Нога Мизрахи » pour נועה מזרחי (nom transcrit, et faux).
        assert "même dans une réponse dans une autre langue ou un autre alphabet (jamais transcrits)" in regles
        assert "Réponds toujours dans la LANGUE DU MÉDECIN" not in regles
        assert "langue du DERNIER message du médecin" in regles and "garde celle de la conversation" in regles
        assert "au premier message, la LANGUE DU MÉDECIN" in regles
    assert "Rédige les documents (certificat, courrier) dans la LANGUE DU MÉDECIN, sauf s'il en demande une autre" \
        in llm.JARVIS_REGLES


def test_doctor_language_block_says_it_is_only_the_default():
    """Mesure Haiku du 21/10 (13.7) : avec seulement « LANGUE DU MÉDECIN : hébreu. », un message en espagnol avait
    une réponse en français, un message en français une réponse en hébreu. Le bloc dit à quoi sert cette langue."""
    bloc = llm.bloc_langue("he")
    assert bloc.startswith(f"LANGUE DU MÉDECIN : {NOMS_POUR_JARVIS['he']}.")
    assert "langue de son compte" in bloc and "DERNIER message" in bloc


def test_last_block_reminds_the_language_of_the_message(client, auth, claude):
    """Le rappel va dans le dernier bloc (après les marqueurs du cache) : le cache n'est pas touché."""
    *_, dernier = consignes(client, auth, claude)
    assert "cache_control" not in dernier and "Langue de ta réponse" in dernier["text"]


def test_document_tool_says_the_pdf_already_prints_the_title():
    """Éval du 15/10 (v3.9) : un certificat commençait par son titre en majuscules, déjà imprimé par le PDF (doublon)."""
    outil = next(o for o in llm.JARVIS_TOOLS if o["name"] == "rediger_document")
    assert "le titre" in outil["description"] and "commence directement par « Je soussigné(e)" in outil["description"]


@pytest.mark.parametrize("code", LANGUES)
def test_doctor_language_is_in_the_doctor_block(client, auth, claude, code):
    langue(client, auth, code)
    regles, medecin, *_ = consignes(client, auth, claude)
    assert regles["text"] == llm.JARVIS_REGLES  # règles communes : identiques pour tous (cache partagé)
    assert medecin["text"].startswith(f"LANGUE DU MÉDECIN : {NOMS_POUR_JARVIS[code]}.")
    assert medecin["cache_control"] == {"type": "ephemeral"}


def test_shared_cache_survives_doctors_with_different_languages(client, auth, claude):
    langue(client, auth, "he")
    hebreu = consignes(client, auth, claude)
    francais = consignes(client, make_doctor(client, "autre@example.com"), claude)
    assert hebreu[0] == francais[0] and hebreu[1] != francais[1]


def test_deletion_confirmation_is_in_the_doctor_language(client, auth, claude, patient):
    langue(client, auth, "he")
    jarvis_appelle(claude, "supprimer_patient", patient_id=patient["id"])
    r = chat(client, auth, "תמחק את המטופל")
    nom = f"{patient['prenom']} {patient['nom']}"
    assert r["status"] == "confirmation" and r["reply"] == t("serveur.jarvis_confirmer_retrait", "he", patient=nom)


def test_record_change_confirmation_shows_the_field_in_the_doctor_language(client, auth, claude, patient):
    langue(client, auth, "ru")
    jarvis_appelle(claude, "modifier_dossier", patient_id=patient["id"], champ="allergies", operation="remplacer",
                   valeur="Пенициллин")
    r = chat(client, auth, "Замени аллергию на пенициллин")
    assert r["status"] == "confirmation" and r["payload"]["libelle"] == t("dossier.allergies", "ru") == "Аллергии"
    assert r["reply"].startswith("Подтверждаете изменение поля «Аллергии»")


def test_appointment_cancellation_spells_the_date_in_the_doctor_language(client, auth, claude, patient):
    langue(client, auth, "es")
    rid = rdv(client, auth, "2026-10-22T09:00:00+03:00", patient_id=patient["id"]).json()["id"]
    jarvis_appelle(claude, "annuler_rdv", rdv_id=rid)
    r = chat(client, auth, "Anula la cita")
    assert r["status"] == "confirmation"
    assert "jueves 22 de octubre de 2026 a las 09:00 (20 min)" in r["reply"] and r["reply"].startswith("¿Seguro")
    assert r["payload"]["rdv"] in r["reply"]  # même texte repris dans le message « Rendez-vous annulé »


def test_french_texts_are_unchanged_for_a_french_doctor(client, auth, claude, patient):
    rid = rdv(client, auth, "2026-10-22T09:00:00+03:00", patient_id=patient["id"]).json()["id"]
    jarvis_appelle(claude, "annuler_rdv", rdv_id=rid)
    assert chat(client, auth, "Annule")["reply"].startswith(
        "Voulez-vous vraiment annuler le rendez-vous du jeudi 22 octobre 2026 à 09:00 (20 min)")


@pytest.mark.parametrize("code", LANGUES)
def test_week_days_and_months_are_complete(code):
    assert len(t("date.jours", code).split(",")) == 7 and len(t("date.mois", code).split(",")) == 12


def test_server_language_is_restored_after_jarvis(client, auth, claude):
    """La langue du médecin ne s'applique qu'à Jarvis : elle ne fuit pas sur les requêtes suivantes."""
    langue(client, auth, "he")
    consignes(client, auth, claude)
    assert client.get("/api/patients/999999", headers=auth).json()["detail"] == "Patient introuvable."
