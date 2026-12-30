"""Step 12.11: consent of an Israeli practice in Hebrew.

A PROVISIONAL legal text (`consentement.TEXTE`, the only one since 13.5c: the French text was removed): the sentence read
by the patient on screen, the consent PDF and the "without recording" PDF are in Hebrew, whatever the language of the
doctor's interface. A single source: the server gives the sentence to the screen (`/api/config`), `app.js` keeps no copy
of it."""

import re
import unicodedata
from datetime import UTC, datetime
from pathlib import Path

import pytest
from reportlab.lib.enums import TA_RIGHT

from app import consentement, pdf
from app.routers import agenda
from tests.interface import source_js
from tests.test_pays import PROFIL_IL, connecter, inscrire

SOURCE = source_js()
INSTANT = datetime(2026, 10, 14, 13, 32, tzinfo=UTC)  # 16:32 in Jerusalem
# French sentence from before 12.11, copied here: it must not change by a single word (text already shown to patients).
PHRASE_FR = ("Je consens à ce que le Dr {medecin} enregistre cette consultation et à ce qu'un outil d'intelligence "
             "artificielle la transcrive et la résume pour mon dossier médical. L'audio est effacé après la "
             "transcription ; le texte reste protégé par le secret médical.")


def hebreu(texte: str) -> bool:
    return any(unicodedata.bidirectional(c) == "R" for c in texte)


@pytest.fixture(autouse=True)
def horloge(monkeypatch):
    monkeypatch.setattr(agenda, "maintenant", lambda fuseau: INSTANT.astimezone(fuseau))


@pytest.fixture
def ecrits(monkeypatch) -> list:
    """(text received without direction marks, paragraph produced) for each paragraph of the PDFs."""
    vus = []
    original = pdf._p
    monkeypatch.setattr(pdf, "_p", lambda text, style: vus.append((pdf._sans_marques(text), original(text, style)))
                        or vus[-1][1])
    return vus


@pytest.fixture
def cabinet_israelien(client):
    """French-speaking doctor settled in Israel: the interface is in French, the patient reads Hebrew."""
    assert inscrire(client, **PROFIL_IL, langue="fr").status_code == 201
    auth = connecter(client)
    r = client.post("/api/patients", json={"nom": "Cohen", "prenom": "Dana", "telephone": "054-412-3456",
                                           "telephone_pays": "IL"}, headers=auth)
    assert r.status_code == 201, r.text
    return auth, r.json()["id"]


# ---------- The texts ----------

def test_only_the_israeli_legal_text_remains():
    """13.5c: the French text (French law) is removed; a single text, in Hebrew, for all accounts."""
    il = consentement.TEXTE
    assert not hasattr(consentement, "TEXTES") and il.langue == "he" and "provisoire" in il.version
    assert PHRASE_FR[:20] not in Path(consentement.__file__).read_text(encoding="utf-8")
    assert set(il.pdf) >= {"titre", "recueil", "nom_ecrit"}
    assert not {"sans_titre", "refus", "technique"} & set(il.pdf)  # "without recording" PDF removed in 17.4


def test_hebrew_text_says_the_same_true_things():
    """What the text states must stay true in the code: AI, audio erased after transcription, protected text; refusal
    without consequence; and nothing invented (no figure for a duration, which the lawyer will set)."""
    il = consentement.TEXTE
    assert "{medecin}" in il.phrase and hebreu(il.phrase)
    assert "בינה מלאכותית" in il.phrase and "נמחקת" in il.phrase and "סודיות" in il.phrase
    assert "מסכים/ה" in il.phrase  # gender-neutral form: the patient can be a man or a woman
    assert len(il.details) == 5  # why, which data, who has access to it, for how long, your rights
    tout = il.phrase + " ".join(titre + texte for titre, texte in il.details) + " ".join(il.pdf.values())
    assert all(hebreu(titre) and hebreu(texte) for titre, texte in il.details)
    assert "לסרב" in tout and "העתק" in tout  # right to refuse, right to get a copy
    assert not re.search(r"\d", tout.replace("{version}", ""))  # no invented figure (retention period...)


# ---------- On screen: a single source ----------

def test_config_gives_the_hebrew_sentence(client):
    phrase = client.get("/api/config").json()["consentement"]
    assert phrase == {"phrase": consentement.TEXTE.phrase, "langue": "he"}


def test_screen_keeps_no_copy_of_the_legal_text():
    """Before 12.11, the sentence was written twice (app.js and the server, kept equal by a test): now the screen shows it
    from `/api/config`, in its language's direction, with the doctor's name isolated."""
    assert "Je consens" not in SOURCE and "PHRASE_CONSENTEMENT" not in SOURCE
    debut = SOURCE.index("function phraseConsentement(")
    corps = SOURCE[debut:SOURCE.index("\n}\n", debut)]
    assert "config.consentement" in corps and "paysDuCabinet" not in corps and "isoler(me.full_name)" in corps
    assert 'lang: phrase.langue, dir: sensDe(phrase.langue)' in SOURCE  # direction of the language (12.15b: sensDe)


# ---------- The PDFs ----------

def test_israeli_consent_pdf_is_in_hebrew(client, cabinet_israelien, ecrits):
    auth, pid = cabinet_israelien
    il = consentement.TEXTE
    r = client.post(f"/api/patients/{pid}/consentements?fuseau=Asia/Jerusalem", json={"consentement": "Dana Cohen"},
                    headers=auth)
    assert r.status_code == 201, r.text
    textes = [texte for texte, _ in ecrits]
    tout = "\n".join(textes)
    assert il.pdf["titre"] in textes and il.phrase.format(medecin="Test Docteur") in textes
    assert "ד״ר Test Docteur" in textes  # practice header in Hebrew
    assert all(f"{titre}: {texte}" in textes for titre, texte in il.details)
    assert '"Dana Cohen"' in tout and "14/10/2026" in tout and "16:32" in tout and "Asia/Jerusalem" in tout
    assert il.version in tout
    assert "Je consens" not in tout and "Recueil du consentement" not in tout and "Patient :" not in tout
    titre = next(p for texte, p in ecrits if texte == il.pdf["titre"])
    assert titre.style.alignment == TA_RIGHT  # right to left
    assert client.get(f"/api/fichiers/{r.json()['id']}", headers=auth).content.startswith(b"%PDF")


def test_a_french_speaking_doctor_gets_the_hebrew_consent_too(client, ecrits):
    """13.5c: French-speaking doctor (old Paris practice moved to Israel in 13.5d, or new account in French): the patient
    reads Hebrew."""
    assert inscrire(client, **PROFIL_IL, langue="fr").status_code == 201
    auth = connecter(client)
    pid = client.post("/api/patients", json={"nom": "Dupont", "prenom": "Jean"}, headers=auth).json()["id"]
    assert client.post(f"/api/patients/{pid}/consentements", json={"consentement": "Jean Dupont"},
                       headers=auth).status_code == 201
    textes = [texte for texte, _ in ecrits]
    assert consentement.TEXTE.pdf["titre"] in textes and consentement.TEXTE.pdf["recueil"] in textes
    assert PHRASE_FR.format(medecin="Test Docteur") not in textes and "Recueil du consentement" not in textes
