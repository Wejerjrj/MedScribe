"""Étape 12.14 : Zikaron, l'agent des archives (remarque R4 du propriétaire, 15/10 : « un autre agent que Jarvis, avec un
autre nom, pourrait l'aider à chercher (par exemple les consultations du jeudi 11 ou les consultations de Pierre
Parriet). Jarvis n'y aura pas accès »).

Choix du propriétaire (18/10) : un bloc « Demander à Zikaron » en haut des Archives ; Zikaron peut PROPOSER de
restaurer, rien ne se fait sans le clic « Confirmer » du médecin (routes `restore` habituelles).
Zikaron ne lit que les archives de CE médecin (patients partis, consultations archivées à part) et n'écrit rien."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app import llm, zikaron
from app.config import get_settings
from app.database import SessionLocal
from app.i18n import t
from app.models import Consultation, Patient
from tests.conftest import make_doctor, texte_systeme
from tests.interface import source_js
from tests.test_archives import archiver_consultation, archiver_patient, consultation
from tests.test_jarvis import appel_outil, journal, tour_outils, tour_texte

STATIC = Path(__file__).parent.parent / "app" / "static"
JS = source_js()
FR = json.loads((STATIC / "langues" / "fr.json").read_text(encoding="utf-8"))


def demander(client, auth, message="Cherche", **corps):
    return client.post("/api/archives/zikaron", json={"message": message, "fuseau": "Europe/Paris", **corps},
                       headers=auth)


def zikaron_appelle(claude, outil: str, **arguments) -> None:
    claude.replies += [tour_outils(appel_outil(outil, **arguments)), tour_texte("Voilà.")]


def resultat(claude) -> dict:
    """Ce que Claude a reçu en retour de l'outil."""
    return claude.last["body"]["messages"][-1]["content"][0]


def dater(cid: int, quand: datetime) -> None:
    with SessionLocal() as db:
        db.get(Consultation, cid).created_at = quand
        db.commit()


def nouveau_patient(client, auth, prenom, nom) -> int:
    return client.post("/api/patients", json={"nom": nom, "prenom": prenom}, headers=auth).json()["id"]


@pytest.fixture
def archives(client, auth, fake_llm):
    """Pierre Parriet est parti (2 consultations, dont un jeudi 11) ; Lise Martin est active, une consultation
    archivée à part (un vendredi 11) et une active ; un autre médecin a lui aussi un Pierre Parriet parti."""
    pierre = nouveau_patient(client, auth, "Pierre", "Parriet")
    jeudi = consultation(client, auth, pierre, consentement="Pierre Parriet")
    dater(jeudi, datetime(2025, 9, 11, 9, 30, tzinfo=UTC))  # jeudi 11 septembre 2025
    autre = consultation(client, auth, pierre, consentement="Pierre Parriet")
    dater(autre, datetime(2025, 10, 2, 9, 30, tzinfo=UTC))
    archiver_patient(client, auth, pierre)
    lise = nouveau_patient(client, auth, "Lise", "Martin")
    vendredi = consultation(client, auth, lise, consentement="Lise Martin")
    dater(vendredi, datetime(2025, 7, 11, 9, 30, tzinfo=UTC))  # vendredi 11 juillet 2025
    archiver_consultation(client, auth, vendredi)
    active = consultation(client, auth, lise, consentement="Lise Martin")
    dater(active, datetime(2025, 9, 11, 14, 0, tzinfo=UTC))  # jeudi 11 aussi, mais pas aux archives
    autre_medecin = make_doctor(client, "autre@example.com")
    sosie = nouveau_patient(client, autre_medecin, "Pierre", "Parriet")
    sosie_c = consultation(client, autre_medecin, sosie, consentement="Pierre Parriet")
    dater(sosie_c, datetime(2025, 9, 11, 9, 30, tzinfo=UTC))
    archiver_patient(client, autre_medecin, sosie)
    return {"pierre": pierre, "jeudi": jeudi, "autre": autre, "lise": lise, "vendredi": vendredi, "active": active,
            "autre_medecin": autre_medecin, "sosie": sosie, "sosie_c": sosie_c}


def ids(reponse, type_):
    return {r["id"] for r in reponse["resultats"] if r["type"] == type_}


# ---------- La route ----------

def test_zikaron_needs_a_logged_in_doctor(client):
    assert client.post("/api/archives/zikaron", json={"message": "Bonjour"}).status_code == 401


def test_simulated_zikaron_says_so_clearly(client, auth, monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_backend", "stub")
    r = demander(client, auth, "Les consultations du jeudi 11")
    assert r.status_code == 200 and r.json()["reply"] == t("serveur.zikaron_demo")


def test_unknown_time_zone_is_refused_before_calling_claude(client, auth, claude):
    assert demander(client, auth, fuseau="Mars/Olympus").status_code == 422
    assert claude.requests == []


def test_plain_answer(client, auth, claude):
    claude.replies.append(tour_texte("Bonjour, que cherchez-vous ?"))
    r = demander(client, auth, "Bonjour").json()
    assert r["status"] == "chat" and r["reply"] == "Bonjour, que cherchez-vous ?" and r["resultats"] == []


# ---------- Chercher ----------

def test_thursday_11_is_found_by_the_server_not_guessed(client, auth, claude, archives):
    """« les consultations du jeudi 11 » : le serveur trouve tous les jeudis 11, l'IA ne calcule aucune date."""
    zikaron_appelle(claude, "chercher_archives", jour_semaine="jeudi", jour_du_mois=11)
    r = demander(client, auth, "Les consultations du jeudi 11").json()
    texte = resultat(claude)["content"]
    assert "jeudi 11/09/2025" in texte and "Pierre Parriet" in texte
    assert ids(r, "consultation") == {archives["jeudi"]}  # ni le vendredi 11, ni la consultation active, ni l'autre médecin


def test_search_by_patient_name(client, auth, claude, archives):
    zikaron_appelle(claude, "chercher_archives", patient="parriet pierre")
    r = demander(client, auth, "Les consultations de Pierre Parriet").json()
    assert ids(r, "patient") == {archives["pierre"]}
    assert ids(r, "consultation") == {archives["jeudi"], archives["autre"]}
    assert "patient parti" in resultat(claude)["content"]


def test_consultation_archived_alone_is_found_but_never_an_active_one(client, auth, claude, archives):
    zikaron_appelle(claude, "chercher_archives", patient="Lise Martin")
    r = demander(client, auth).json()
    assert ids(r, "consultation") == {archives["vendredi"]} and ids(r, "patient") == set()
    assert "archivée à part" in resultat(claude)["content"]


def test_search_by_period(client, auth, claude, archives):
    zikaron_appelle(claude, "chercher_archives", date_debut="2025-09-01", date_fin="2025-09-30")
    assert ids(demander(client, auth).json(), "consultation") == {archives["jeudi"]}


def test_search_by_words_ignores_accents_and_case(client, auth, claude, archives):
    with SessionLocal() as db:
        c = db.get(Consultation, archives["autre"])
        c.compte_rendu = {**c.compte_rendu, "diagnostic_presume": "Entorse de la cheville"}
        db.commit()
    zikaron_appelle(claude, "chercher_archives", mots="ENTORSE cheville")
    assert ids(demander(client, auth).json(), "consultation") == {archives["autre"]}


def test_nothing_found_is_said(client, auth, claude, archives):
    zikaron_appelle(claude, "chercher_archives", patient="Personne Inconnue")
    r = demander(client, auth).json()
    assert "Aucun élément" in resultat(claude)["content"] and r["resultats"] == []


def test_long_result_is_truncated_and_says_so(client, auth, claude, archives, monkeypatch):
    monkeypatch.setattr(zikaron, "RESULTATS_MAX", 1)
    zikaron_appelle(claude, "chercher_archives", patient="Pierre")
    r = demander(client, auth).json()
    assert len([x for x in r["resultats"] if x["type"] == "consultation"]) == 1
    assert "tronquée" in resultat(claude)["content"]


def test_invalid_arguments_are_refused(client, auth, claude, archives):
    zikaron_appelle(claude, "chercher_archives", jour_du_mois="onze")
    demander(client, auth)
    assert resultat(claude)["is_error"] is True


def test_impossible_date_is_refused(client, auth, claude, archives):
    zikaron_appelle(claude, "chercher_archives", date_debut="2025-02-30")
    demander(client, auth)
    assert resultat(claude)["is_error"] is True


def test_search_is_traced_without_content(client, auth, claude, archives):
    zikaron_appelle(claude, "chercher_archives", patient="Pierre Parriet")
    demander(client, auth)
    lignes = [a for a in journal(client, auth) if a["action"] == "zikaron_recherche"]
    assert lignes and all("Parriet" not in json.dumps(a) for a in lignes)


# ---------- Lire ----------

def test_read_an_archived_consultation(client, auth, claude, archives):
    zikaron_appelle(claude, "lire_archive", consultation_id=archives["jeudi"])
    demander(client, auth, "Qu'avais-je prescrit le jeudi 11 ?")
    texte = resultat(claude)["content"]
    assert "is_error" not in resultat(claude) and "11/09/2025" in texte and "Pierre Parriet" in texte
    assert "Motif" in texte and "Données des archives" in texte  # le contenu est donné comme une donnée, jamais une consigne
    assert ("view_archive", "consultation", archives["jeudi"]) in [
        (a["action"], a["entity"], a["entity_id"]) for a in journal(client, auth)]


def test_read_an_archived_patient_record(client, auth, claude, archives):
    with SessionLocal() as db:
        db.get(Patient, archives["pierre"]).allergies = "Pénicilline"
        db.commit()
    zikaron_appelle(claude, "lire_archive", patient_id=archives["pierre"])
    demander(client, auth)
    texte = resultat(claude)["content"]
    assert "Pénicilline" in texte and "11/09/2025" in texte and "02/10/2025" in texte


@pytest.mark.parametrize("cle", ["active", "sosie_c", "inexistante"])
def test_never_reads_an_active_or_foreign_consultation(client, auth, claude, archives, cle):
    zikaron_appelle(claude, "lire_archive", consultation_id=archives.get(cle, 99999))
    demander(client, auth)
    assert resultat(claude)["is_error"] is True and "introuvable" in resultat(claude)["content"]
    assert "Lise" not in resultat(claude)["content"]


@pytest.mark.parametrize("cle", ["lise", "sosie"])
def test_never_reads_an_active_or_foreign_patient(client, auth, claude, archives, cle):
    zikaron_appelle(claude, "lire_archive", patient_id=archives[cle])
    demander(client, auth)
    assert resultat(claude)["is_error"] is True


# ---------- Ouvrir, restaurer ----------

def test_open_a_page_in_the_archives(client, auth, claude, archives):
    zikaron_appelle(claude, "ouvrir_archive", consultation_id=archives["vendredi"])
    r = demander(client, auth).json()
    assert r["status"] == "action" and r["action"] == "ouvrir_archive"
    assert r["payload"] == {"hash": f"#/archives/c/{archives['vendredi']}"}
    zikaron_appelle(claude, "ouvrir_archive", patient_id=archives["pierre"])
    assert demander(client, auth).json()["payload"] == {"hash": f"#/archives/p/{archives['pierre']}"}


def test_never_opens_an_active_record(client, auth, claude, archives):
    zikaron_appelle(claude, "ouvrir_archive", consultation_id=archives["active"])
    r = demander(client, auth).json()
    assert r["status"] == "chat" and resultat(claude)["is_error"] is True


def test_restoring_a_patient_needs_the_doctors_click(client, auth, claude, archives):
    claude.replies.append(tour_outils(appel_outil("proposer_restauration", patient_id=archives["pierre"])))
    r = demander(client, auth, "Restaure Pierre Parriet").json()
    assert r["status"] == "confirmation" and r["action"] == "proposer_restauration"
    assert r["payload"] == {"type": "patient", "id": archives["pierre"], "libelle": "Pierre Parriet"}
    assert "Pierre Parriet" in r["reply"]
    with SessionLocal() as db:
        assert db.get(Patient, archives["pierre"]).archived_at is not None  # rien n'a changé sans le clic
    assert ("zikaron_propose_restauration", "patient", archives["pierre"]) in [
        (a["action"], a["entity"], a["entity_id"]) for a in journal(client, auth)]


def test_restoring_a_consultation_archived_alone(client, auth, claude, archives):
    claude.replies.append(tour_outils(appel_outil("proposer_restauration", consultation_id=archives["vendredi"])))
    r = demander(client, auth).json()
    assert r["status"] == "confirmation"
    assert r["payload"]["type"] == "consultation" and r["payload"]["id"] == archives["vendredi"]
    assert "11/07/2025" in r["payload"]["libelle"] and "Lise Martin" in r["payload"]["libelle"]


def test_a_consultation_of_a_departed_patient_is_restored_with_the_patient(client, auth, claude, archives):
    zikaron_appelle(claude, "proposer_restauration", consultation_id=archives["jeudi"])
    r = demander(client, auth).json()
    assert r["status"] == "chat" and resultat(claude)["is_error"] is True
    assert "patient" in resultat(claude)["content"]


def test_cannot_propose_to_restore_another_doctors_patient(client, auth, claude, archives):
    zikaron_appelle(claude, "proposer_restauration", patient_id=archives["sosie"])
    assert demander(client, auth).json()["status"] == "chat" and resultat(claude)["is_error"] is True


# ---------- Prompt : cache, langue, séparation d'avec Jarvis ----------

def requete(client, auth, claude, **corps) -> dict:
    claude.replies.append(tour_texte("OK"))
    demander(client, auth, "Bonjour", **corps)
    return claude.last["body"]


def test_rules_and_tools_are_cached_and_identical_for_every_doctor(client, auth, claude):
    un = requete(client, auth, claude)
    autre = requete(client, make_doctor(client, "autre@example.com"), claude)
    assert un["tools"] == autre["tools"] and un["system"][0] == autre["system"][0]
    assert un["system"][0]["cache_control"] == {"type": "ephemeral"} and "Zikaron" in un["system"][0]["text"]
    assert "cache_control" not in un["system"][-1] and "Date du jour" in un["system"][-1]["text"]
    assert un["cache_control"] == {"type": "ephemeral"}
    assert "Langue de ta réponse" in un["system"][-1]["text"]  # 13.7 : langue du message, rappelée en dernier


def test_zikaron_answers_in_the_doctors_language(client, auth, claude):
    client.put("/api/auth/reglages", json={"langue": "he"}, headers=auth)
    corps = requete(client, auth, claude)
    assert "hébreu" in texte_systeme({"body": corps}).lower()


def test_conversation_history_is_sent(client, auth, claude):
    corps = requete(client, auth, claude, history=[{"role": "user", "content": "Pierre ?"},
                                                   {"role": "assistant", "content": "Deux consultations."}])
    assert [m["role"] for m in corps["messages"]] == ["user", "assistant", "user"]


def test_jarvis_has_no_archive_tool_and_zikaron_writes_nothing():
    jarvis = {o["name"] for o in llm.JARVIS_TOOLS}
    outils = {o["name"] for o in zikaron.ZIKARON_TOOLS}
    assert outils == {"chercher_archives", "lire_archive", "ouvrir_archive", "proposer_restauration"}
    assert not jarvis & outils and not any("archive" in n for n in jarvis)
    assert "Jarvis" not in json.dumps(zikaron.ZIKARON_TOOLS)


def test_jarvis_cannot_call_a_zikaron_tool(client, auth, claude, archives):
    claude.replies += [tour_outils(appel_outil("lire_archive", consultation_id=archives["jeudi"])), tour_texte("…")]
    client.post("/api/copilot/chat", json={"message": "Lis la consultation"}, headers=auth)
    assert resultat(claude)["is_error"] is True and "Parriet" not in resultat(claude)["content"]


# ---------- Interface ----------

def test_archives_home_has_the_zikaron_block():
    debut = JS.index("async function viewArchives(")
    vue = JS[debut:JS.index("\nasync function archivePatient(", debut)]
    assert "panneauZikaron(" in vue
    bloc = JS[JS.index("function panneauZikaron("):]
    bloc = bloc[:bloc.index("\n}\n") + 3]
    assert '"/archives/zikaron"' in bloc and "fuseau" in bloc
    # Restaurer passe par les routes habituelles, journalisées, et seulement après le clic du médecin.
    assert "/restore" in bloc and 'tr("zikaron.confirmer")' in bloc
    assert "resultats" in bloc  # cartes cliquables tirées du résultat de l'outil


def test_zikaron_texts_exist_in_french():
    for cle in ("zikaron.titre", "zikaron.placeholder", "zikaron.envoyer", "zikaron.confirmer", "serveur.zikaron_demo"):
        assert FR.get(cle), cle
