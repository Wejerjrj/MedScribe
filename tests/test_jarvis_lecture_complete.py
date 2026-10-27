"""Étape 17.8 : Jarvis du médecin sait-il vraiment tout ? (demande du propriétaire, 27/10).

Trous trouvés et comblés : (1) la TRANSCRIPTION d'une consultation (ce qui a été dit mot pour mot) et les notes d'une
consultation manuelle n'étaient jamais lisibles → outil `lire_consultation` (une consultation en entier, lecture
seule, isolée, journalisée, longueur bornée ; un brouillon est signalé comme non validé) ; (2) les recommandations de
l'ordonnance manquaient aux résumés → ajoutées ; (3) les SMS envoyés au patient étaient invisibles → dans le résumé
du patient (jamais les rappels automatiques, que le médecin ne voit pas non plus).

Volontairement fermés (inchangé) : les archives (Zikaron, étape 12.13) et le contenu des documents « à relire »
(pas encore vérifiés par le médecin)."""

from app import llm
from app.database import SessionLocal
from app.models import Consultation, Message
from tests.conftest import TRANSCRIPTION, make_doctor
from tests.test_archives import archiver_consultation, consultation
from tests.test_jarvis import chat, jarvis_appelle, journal
from tests.test_jarvis_patients import resultat_outil


def test_reading_a_consultation_gives_what_was_said_word_for_word(client, auth, patient, fake_llm, claude):
    cid = consultation(client, auth, patient["id"])
    c = client.get(f"/api/consultations/{cid}", headers=auth).json()
    client.post(f"/api/consultations/{cid}/complements", json={"texte": "Radio du thorax normale"}, headers=auth)
    jarvis_appelle(claude, "lire_consultation", consultation_id=cid)
    chat(client, auth, "Qu'a dit exactement le patient sur sa fièvre ?")
    r = resultat_outil(claude)
    assert not r.get("is_error"), r
    texte = r["content"]
    assert TRANSCRIPTION in texte and "Transcription" in texte  # mot pour mot
    assert "Bronchite virale" in texte and "Radio du thorax normale" in texte
    assert c["compte_rendu"]["motif_consultation"] in texte
    assert ("jarvis_lecture_consultation", cid) in {(a["action"], a["entity_id"]) for a in journal(client, auth)}


def test_a_draft_is_readable_but_flagged(client, auth, patient, fake_llm, claude):
    cid = consultation(client, auth, patient["id"], valider=False)
    jarvis_appelle(claude, "lire_consultation", consultation_id=cid)
    chat(client, auth, "Que dit le brouillon de ce matin ?")
    texte = resultat_outil(claude)["content"]
    assert "BROUILLON NON VALIDÉ" in texte and TRANSCRIPTION in texte


def test_manual_consultation_notes_are_named_as_doctor_notes(client, auth, patient, claude):
    cid = client.post(f"/api/patients/{patient['id']}/consultations/manuelle", json={}, headers=auth).json()["id"]
    with SessionLocal() as db:
        db.get(Consultation, cid).transcription = "Patiente fatiguée, revoir dans 15 jours."
        db.commit()
    jarvis_appelle(claude, "lire_consultation", consultation_id=cid)
    chat(client, auth, "Relis mes notes")
    texte = resultat_outil(claude)["content"]
    assert "Notes du médecin (consultation sans enregistrement)" in texte and "revoir dans 15 jours" in texte
    assert "Transcription" not in texte


def test_another_doctors_or_archived_consultation_is_refused(client, auth, patient, fake_llm, claude):
    cid = consultation(client, auth, patient["id"])
    pirate = make_doctor(client, "pirate@example.com")
    jarvis_appelle(claude, "lire_consultation", consultation_id=cid)
    chat(client, pirate, "Lis la consultation")
    r = resultat_outil(claude)
    assert r["is_error"] and TRANSCRIPTION not in r["content"] and "Dupont" not in r["content"]
    archiver_consultation(client, auth, cid)
    jarvis_appelle(claude, "lire_consultation", consultation_id=cid)
    chat(client, auth, "Lis la consultation")
    r = resultat_outil(claude)
    assert r["is_error"] and TRANSCRIPTION not in r["content"]  # archivée : aux archives (Zikaron), pas à Jarvis


def test_a_very_long_transcription_is_cut_and_says_so(client, auth, patient, fake_llm, claude, monkeypatch):
    monkeypatch.setattr(llm.jarvis_dossiers, "TRANSCRIPTION_JARVIS_MAX", 50)
    cid = consultation(client, auth, patient["id"])
    jarvis_appelle(claude, "lire_consultation", consultation_id=cid)
    chat(client, auth, "Lis tout")
    texte = resultat_outil(claude)["content"]
    assert TRANSCRIPTION[:50] in texte and TRANSCRIPTION not in texte and "coupée" in texte


def test_history_and_summary_include_the_recommendations(client, auth, patient, fake_llm, claude):
    cid = consultation(client, auth, patient["id"], valider=False)
    c = client.get(f"/api/consultations/{cid}", headers=auth).json()
    c["ordonnance"]["recommandations_generales"] = "Boire beaucoup d'eau"
    client.patch(f"/api/consultations/{cid}", json={"compte_rendu": c["compte_rendu"], "ordonnance": c["ordonnance"]},
                 headers=auth)
    client.post(f"/api/consultations/{cid}/validate", headers=auth)
    jarvis_appelle(claude, "consulter_historique", patient_id=patient["id"])
    chat(client, auth, "Qu'est-ce que je lui ai conseillé ?")
    assert "Recommandations : Boire beaucoup d'eau" in resultat_outil(claude)["content"]


def test_summary_lists_the_sms_sent_to_the_patient_but_not_the_automatic_reminders(client, auth, claude):
    p = client.post("/api/patients", headers=auth, json={"nom": "Levi", "prenom": "Dana", "telephone": "054-412-3456",
                                                         "telephone_pays": "IL", "sms_accepte": True}).json()
    client.post(f"/api/patients/{p['id']}/messages/resultats", headers=auth,
                json={"texte": "Bonjour Dana, vos résultats sont bons."})
    with SessionLocal() as db:
        db.add(Message(doctor_id=1, patient_id=p["id"], type="rappel_rdv", destinataire="+972544123456",
                       texte="Rappel : rendez-vous demain", segments=1, statut="simule"))
        db.commit()
    jarvis_appelle(claude, "resume_patient", patient_id=p["id"])
    chat(client, auth, "Briefe-moi sur Dana Levi")
    texte = resultat_outil(claude)["content"]
    assert "vos résultats sont bons" in texte and "Rappel : rendez-vous demain" not in texte


def test_reading_tool_is_read_only_and_described_for_the_ai():
    assert "lire_consultation" in llm.OUTILS_LECTURE  # utilisable même après avoir lu des e-mails (16.5f)
    outil = next(o for o in llm.JARVIS_TOOLS if o["name"] == "lire_consultation")
    assert "mot pour mot" in outil["description"] and "brouillon" in outil["description"].lower()
    assert "lire_consultation" in llm.JARVIS_REGLES
