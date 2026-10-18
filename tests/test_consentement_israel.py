"""Étape 12.11 : consentement d'un cabinet israélien en hébreu.

Un texte juridique PROVISOIRE par pays du cabinet (`consentement.TEXTES`) : la phrase lue par le patient à l'écran,
le PDF de consentement et le PDF « sans enregistrement » sont dans la langue de ce texte (hébreu en Israël, français
en France), quelle que soit la langue de l'interface du médecin. Une seule source : le serveur donne la phrase à
l'écran (`/api/config`), `app.js` n'en garde pas de copie."""

import re
import unicodedata
from datetime import UTC, datetime
from pathlib import Path

import pytest
from reportlab.lib.enums import TA_RIGHT

from app import consentement, pdf
from app.pays import CODES
from app.routers import agenda
from tests.test_pays import PROFIL_IL, connecter, inscrire

SOURCE = (Path(__file__).parent.parent / "app" / "static" / "app.js").read_text(encoding="utf-8")
INSTANT = datetime(2026, 10, 14, 13, 32, tzinfo=UTC)  # 16 h 32 à Jérusalem
# Phrase française d'avant 12.11, recopiée ici : elle ne doit pas changer d'un mot (texte déjà présenté aux patients).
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
    """(texte reçu sans marques de sens, paragraphe produit) pour chaque paragraphe des PDF."""
    vus = []
    original = pdf._p
    monkeypatch.setattr(pdf, "_p", lambda text, style: vus.append((pdf._sans_marques(text), original(text, style)))
                        or vus[-1][1])
    return vus


@pytest.fixture
def cabinet_israelien(client):
    """Médecin francophone installé en Israël : l'interface est en français, le patient lit l'hébreu."""
    assert inscrire(client, **PROFIL_IL, langue="fr").status_code == 201
    auth = connecter(client)
    r = client.post("/api/patients", json={"nom": "Cohen", "prenom": "Dana", "telephone": "054-412-3456",
                                           "telephone_pays": "IL"}, headers=auth)
    assert r.status_code == 201, r.text
    return auth, r.json()["id"]


# ---------- Les textes ----------

def test_each_country_of_the_practice_has_its_legal_text():
    assert set(consentement.TEXTES) == set(CODES)
    fr, il = consentement.TEXTES["FR"], consentement.TEXTES["IL"]
    assert (fr.langue, il.langue) == ("fr", "he")
    assert fr.version == "v1-provisoire" and il.version != fr.version and "provisoire" in il.version
    assert fr.phrase == PHRASE_FR  # France : mot pour mot le texte d'avant
    assert [titre for titre, _ in fr.details] == ["Pourquoi", "Quelles données", "Qui y a accès", "Combien de temps",
                                                  "Vos droits"]
    assert set(fr.pdf) == set(il.pdf)  # les mêmes rubriques dans le PDF


def test_hebrew_text_says_the_same_true_things():
    """Ce que le texte affirme doit rester vrai dans le code : IA, audio effacé après la transcription, texte
    protégé ; refus sans conséquence ; et rien d'inventé (pas de durée chiffrée, que l'avocat fixera)."""
    il = consentement.TEXTES["IL"]
    assert "{medecin}" in il.phrase and hebreu(il.phrase)
    assert "בינה מלאכותית" in il.phrase and "נמחקת" in il.phrase and "סודיות" in il.phrase
    assert "מסכים/ה" in il.phrase  # formulaire épicène : le patient peut être un homme ou une femme
    assert len(il.details) == len(consentement.TEXTES["FR"].details)
    tout = il.phrase + " ".join(titre + texte for titre, texte in il.details) + " ".join(il.pdf.values())
    assert all(hebreu(titre) and hebreu(texte) for titre, texte in il.details)
    assert "לסרב" in tout and "העתק" in tout  # droit de refuser, droit d'obtenir une copie
    assert not re.search(r"\d", tout.replace("{version}", ""))  # aucun chiffre inventé (durée de conservation...)
    assert not re.search(r"[()\[\]]", tout)  # elles sortiraient inversées dans le PDF tant que 12.11b n'est pas faite


def test_text_follows_the_country_of_the_practice_not_the_interface_language():
    class Medecin:
        langue = "fr"
        pays = "IL"
    assert consentement.texte(Medecin()) is consentement.TEXTES["IL"]
    Medecin.pays, Medecin.langue = "FR", "he"
    assert consentement.texte(Medecin()) is consentement.TEXTES["FR"]


# ---------- À l'écran : une seule source ----------

def test_config_gives_the_sentence_of_each_country(client):
    phrases = client.get("/api/config").json()["consentement"]
    assert phrases == {code: {"phrase": t.phrase, "langue": t.langue} for code, t in consentement.TEXTES.items()}


def test_screen_keeps_no_copy_of_the_legal_text():
    """Avant 12.11, la phrase était écrite deux fois (app.js et serveur, tenues égales par un test) : désormais
    l'écran l'affiche depuis `/api/config`, dans le sens de sa langue, avec le nom du médecin isolé."""
    assert "Je consens" not in SOURCE and "PHRASE_CONSENTEMENT" not in SOURCE
    debut = SOURCE.index("function phraseConsentement(")
    corps = SOURCE[debut:SOURCE.index("\n}\n", debut)]
    assert "config.consentement" in corps and "paysDuCabinet()" in corps and "isoler(me.full_name)" in corps
    assert 'lang: phrase.langue, dir: DROITE_A_GAUCHE.includes(phrase.langue) ? "rtl" : "ltr"' in SOURCE


# ---------- Les PDF ----------

def test_israeli_consent_pdf_is_in_hebrew(client, cabinet_israelien, ecrits):
    auth, pid = cabinet_israelien
    il = consentement.TEXTES["IL"]
    r = client.post(f"/api/patients/{pid}/consentements?fuseau=Asia/Jerusalem", json={"consentement": "Dana Cohen"},
                    headers=auth)
    assert r.status_code == 201, r.text
    textes = [texte for texte, _ in ecrits]
    tout = "\n".join(textes)
    assert il.pdf["titre"] in textes and il.phrase.format(medecin="Test Docteur") in textes
    assert "ד״ר Test Docteur" in textes  # en-tête du cabinet en hébreu
    assert all(f"{titre}: {texte}" in textes for titre, texte in il.details)
    assert '"Dana Cohen"' in tout and "14/10/2026" in tout and "16:32" in tout and "Asia/Jerusalem" in tout
    assert il.version in tout
    assert "Je consens" not in tout and "Recueil du consentement" not in tout and "Patient :" not in tout
    titre = next(p for texte, p in ecrits if texte == il.pdf["titre"])
    assert titre.style.alignment == TA_RIGHT  # de droite à gauche
    assert client.get(f"/api/fichiers/{r.json()['id']}", headers=auth).content.startswith(b"%PDF")


@pytest.mark.parametrize("raison", ["refus", "technique"])
def test_israeli_pdf_without_recording_is_in_hebrew_and_tells_the_real_reason(client, cabinet_israelien, ecrits,
                                                                             raison):
    auth, pid = cabinet_israelien
    il = consentement.TEXTES["IL"]
    r = client.post(f"/api/patients/{pid}/consultations/manuelle?fuseau=Asia/Jerusalem", json={"raison": raison},
                    headers=auth)
    assert r.status_code == 201, r.text
    tout = "\n".join(texte for texte, _ in ecrits)
    autre = "technique" if raison == "refus" else "refus"
    assert il.pdf["sans_titre"] in tout and il.pdf[raison] in tout and il.pdf[autre] not in tout
    assert il.pdf["sans_audio"] in tout and "16:32" in tout
    assert "Consultation sans enregistrement" not in tout and "Raison indiquée" not in tout


def test_french_practice_keeps_its_french_pdf_whatever_the_interface_language(client, ecrits):
    """Cabinet parisien dont le médecin travaille en hébreu : le patient lit le français."""
    from tests.conftest import PROFIL
    assert inscrire(client, **PROFIL, langue="he").status_code == 201
    auth = connecter(client)
    pid = client.post("/api/patients", json={"nom": "Dupont", "prenom": "Jean"}, headers=auth).json()["id"]
    assert client.post(f"/api/patients/{pid}/consentements", json={"consentement": "Jean Dupont"},
                       headers=auth).status_code == 201
    textes = [texte for texte, _ in ecrits]
    assert PHRASE_FR.format(medecin="Test Docteur") in textes and "Recueil du consentement" in textes
    assert any(texte.startswith("Patient : DUPONT Jean") for texte in textes)
    assert not any(hebreu(texte) for texte in textes)
