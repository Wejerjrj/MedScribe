"""Étape 17.5 : l'enregistrement continue dans tout le site (demande du propriétaire, 27/10 : « l'enregistrement en
continu jusqu'à ce que le docteur l'arrête »).

Avant : ouvrir une autre page (agenda, autre patient, Jarvis…) coupait l'écoute en direct (13.1c2 : rien n'était
perdu, mais il fallait « Reprendre »). Maintenant le MÊME enregistreur reste vivant hors de la fiche ; une barre visible
sur toutes les pages dit qu'on enregistre (patient, durée, alerte éventuelle) avec « Revenir à la fiche » et
« Terminer » ; la fiche rouverte rebranche cet enregistreur au lieu d'en créer un autre. Seuls « Terminer », la
déconnexion, la fermeture de l'onglet ou une coupure du micro l'arrêtent. Un deuxième enregistrement en même temps est
refusé. Le navigateur ne se teste pas ici sans micro : le comportement réel est vérifié par l'aperçu (faux micro de
Chrome, `tools.apercu_ui` : écrans « enregistrement_ailleurs » et « enregistrement_retour »)."""

import json
from pathlib import Path

from tests.interface import source_js

STATIC = Path(__file__).parent.parent / "app" / "static"
SOURCE = source_js()


def corps(signature: str) -> str:
    debut = SOURCE.index(signature)
    return SOURCE[debut:SOURCE.index("\n}\n", debut)]


def test_leaving_the_patient_page_keeps_a_live_recording():
    fiche = corps("async function viewPatient(")
    # La fiche quittée : l'enregistreur n'est remis à zéro que s'il n'enregistre pas en direct.
    assert "main.releaseMic = () => { if (!panes.rec.actif()) panes.rec.reset(); };" in fiche
    rec = corps("function recorderPane(")
    assert "root.actif = " in rec and "root.etat = " in rec and "root.rebrancher = " in rec


def test_the_live_recorder_is_reused_when_coming_back():
    fiche = corps("async function viewPatient(")
    assert "enregistrementGlobal && enregistrementGlobal.patientId === id" in fiche
    assert "rebrancher(" in fiche
    # Le bandeau « interrompue — Reprendre » n'est pas proposé pour la consultation qui s'enregistre en ce moment.
    assert "bandeauxDirect(p, panes.rec, finDirect, enCours && enCours.pane.cid())" in fiche
    assert "if (s.id === enDirect) continue;" in corps("async function bandeauxDirect(")


def test_callbacks_follow_the_current_page():
    """Le panneau rebranché sur une nouvelle fiche appelle le consentement, le message et la fin de CETTE fiche (pas
    ceux de la fiche quittée, détachés de la page)."""
    rec = corps("function recorderPane(")
    assert "liens.consentOk()" in rec and "liens.avantEnregistrement()" in rec and "liens.onAudio(" in rec
    assert "consentOk()" not in rec.replace("liens.consentOk()", "")


def test_a_bar_shows_the_recording_on_every_page():
    barre = corps("function majBarreEnregistrement(")
    assert "tr(\"enreg.barre\"" in barre and "tr(\"enreg.barre_revenir\")" in barre and "tr(\"enreg.barre_terminer\")" in barre
    assert 'role: "status"' in corps("function renderShell(") or "barre-enregistrement" in corps("function renderShell(")
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    assert ".barre-enregistrement" in css


def test_only_one_recording_at_a_time():
    rec = corps("function recorderPane(")
    # Bloqué seulement si l'autre est vraiment en cours (ou coupé) : pendant la rédaction du précédent, le médecin
    # peut déjà commencer le patient suivant.
    assert rec.count("enregistrementGlobal.pane !== root") == 2 and rec.count("enregistrementGlobal.pane.etat().enCours") == 2
    assert 'tr("enreg.deja_ailleurs"' in rec


def test_logout_stops_everything():
    deconnexion = SOURCE[SOURCE.index("routeSeq++; clearTimeout(pollTimer); releaseMic();") - 400:
                         SOURCE.index("routeSeq++; clearTimeout(pollTimer); releaseMic();") + 400]
    assert "arreterEnregistrementGlobal()" in deconnexion


def test_texts_exist_in_every_language():
    for code in ("fr", "en", "he", "ar", "ru", "es"):
        textes = json.loads((STATIC / "langues" / f"{code}.json").read_text(encoding="utf-8"))
        for cle in ("enreg.barre", "enreg.barre_revenir", "enreg.barre_terminer", "enreg.deja_ailleurs",
                    "enreg.barre_redaction"):
            assert textes.get(cle), f"{cle} manque dans {code}.json"
