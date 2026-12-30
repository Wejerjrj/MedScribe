"""Step 17.5: the recording continues across the whole site (owner's request, 27/10: "continuous recording until the doctor
stops it").

Before: opening another page (calendar, another patient, Jarvis…) cut the live listening (13.1c2: nothing was lost, but
"Resume" was needed). Now the SAME recorder stays alive outside the file; a bar visible on every page says that recording
is on (patient, duration, possible warning) with "Back to the file" and "Finish"; the reopened file plugs this recorder
back in instead of creating another. Only "Finish", logout, closing the tab or a microphone cut stop it. A second
recording at the same time is refused. The browser is not tested here without a microphone: the real behaviour is checked
by the preview (Chrome's fake microphone, `tools.apercu_ui`: screens "enregistrement_ailleurs" and
"enregistrement_retour")."""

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
    # The file that was left: the recorder is reset only if it is not recording live.
    assert "main.releaseMic = () => { if (!panes.rec.actif()) panes.rec.reset(); };" in fiche
    rec = corps("function recorderPane(")
    assert "root.actif = " in rec and "root.etat = " in rec and "root.rebrancher = " in rec


def test_the_live_recorder_is_reused_when_coming_back():
    fiche = corps("async function viewPatient(")
    assert "enregistrementGlobal && enregistrementGlobal.patientId === id" in fiche
    assert "rebrancher(" in fiche
    # The "interrupted — Resume" banner is not offered for the consultation being recorded right now.
    assert "bandeauxDirect(p, panes.rec, finDirect, enCours && enCours.pane.cid())" in fiche
    assert "if (s.id === enDirect) continue;" in corps("async function bandeauxDirect(")


def test_callbacks_follow_the_current_page():
    """The panel plugged back into a new file calls the consent, the message and the end of THIS file (not those of the
    file that was left, detached from the page)."""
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
    # Blocked only if the other one is really in progress (or cut): while the previous one is being written, the doctor can
    # already start the next patient.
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
