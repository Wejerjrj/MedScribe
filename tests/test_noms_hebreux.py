"""Step 13.1f3b: the Israeli registry's brands said in Hebrew are written in EXACT Latin letters in the prescription.
Haiku then Opus wrote "פרומניקס" as "Promenix", "Pronix", "Frominex" (registry: PROMNIX): the "not found" warning
caught it, but the doctor had to correct it. The registry gives each product its Hebrew AND Latin name: the server
spots the Hebrew brands said and gives their Latin form to the AI."""

import json
from datetime import date

from app import llm
from app.data import maj_israel
from app.routers import medicaments
from app.routers.medicaments import est_medicament_valide
from tests.conftest import text_reply
from tests.test_medicaments_israel import SORTIE, fiche, reponse

# ---------- The registry's pairs ----------

def test_brand_pairs_come_from_each_registry_entry():
    marques = maj_israel.extraire_marques(reponse(
        fiche("PROMNIX 0.4", "פרומניקס 0.4", substances=("TAMSULOSIN",)),
        fiche("ACAMOL ® TEVA TABLETS", "אקמול ® טבע טבליות"),
        fiche("ACAMOL FOCUS", "אקמול פוקוס"),  # same brand, same pair: kept once
        fiche("ACAMOLI ® FORTE 50 MG/ML SYRUP", "אקמולי ® פורטה 50 מ\"ג/מ\"ל סירופ"),
        fiche("ZODORM", "זודורם"), fiche("ZOLPI", "זודורם"),  # two Latin brands: ambiguous, never guessed
        fiche("MEDICAL OXYGEN", "חמצן רפואי"),  # words in another order (ח does not give M): set aside
        fiche("AAGENT VETERINARY", "אאגנט וטרינרי", veterinaire=True),
        fiche("ANCIEN", "ישן", annule=True, date_annulation="2026-01-01T00:00:00"),
        fiche("NOHEB", ""),
    ), aujourdhui=date(2026, 10, 20))
    assert marques == {"פרומניקס": "Promnix", "אקמול": "Acamol", "אקמולי": "Acamoli"}


def test_written_pairs_are_read_back(tmp_path):
    cible = tmp_path / "marques.txt"
    maj_israel.ecrire_marques({"פרומניקס": "Promnix", "אקמול": "Acamol"}, cible)
    texte = cible.read_text(encoding="utf-8")
    assert texte.startswith("# Source : registre") and "ne pas modifier à la main" in texte
    assert medicaments.lire_marques(cible) == {"פרומניקס": "Promnix", "אקמול": "Acamol"}


def test_shipped_pairs_cover_the_brands_of_the_scenarios():
    marques = medicaments.marques_hebreu()
    assert len(marques) > 1000
    attendu = {"פרומניקס": "Promnix", "נורווסק": "Norvasc", "אקמול": "Acamol", "ליפיטור": "Lipitor"}
    assert {k: marques.get(k) for k in attendu} == attendu
    assert all(est_medicament_valide(latin) for latin in marques.values())


# ---------- What was said ----------

def test_brands_heard_in_hebrew_with_their_prefix_letters():
    texte = "כן, ופרומניקס 0.4 בערב. ואקמול כשכואב. שוב פרומניקס. ומה עם הכדורים?"
    assert medicaments.marques_entendues(texte) == [("פרומניקס", "Promnix"), ("אקמול", "Acamol")]
    assert medicaments.marques_entendues("Je prends du Doliprane") == []


# ---------- What the AI receives ----------

def test_report_request_gives_the_latin_names_of_brands_heard(claude):
    claude.replies.append(text_reply(json.dumps(SORTIE, ensure_ascii=False)))
    llm.compte_rendu.extract_from_text("יש לה חום. אקמול 500 מ\"ג שלוש פעמים ביום, ופרומניקס 0.4 בערב.", None, "he")
    message = claude.requests[0]["body"]["messages"][0]["content"]
    assert message.startswith("Transcription:\n")
    bloc = message.split("ISRAELI REGISTRY BRANDS HEARD")[1]
    assert "אקמול = Acamol" in bloc and "פרומניקס = Promnix" in bloc
    assert "registry brands heard" in claude.requests[0]["body"]["system"].lower()  # fixed rule: how to use it


def test_no_block_without_a_hebrew_brand(claude):
    claude.replies += [text_reply(json.dumps(SORTIE, ensure_ascii=False))] * 2
    llm.compte_rendu.extract_from_text("יש לה חום וכאבי ראש.", None, "he")
    llm.compte_rendu.extract_from_text("Fièvre, je prescris du Doliprane.", None, "fr")
    assert all("ISRAELI REGISTRY BRANDS HEARD" not in r["body"]["messages"][0]["content"] for r in claude.requests)


def test_a_hebrew_brand_said_in_a_french_consultation_gets_the_block(claude):
    """13.5a: all practices are in Israel; a French-speaking doctor may say "אקמול" in the middle of French."""
    claude.replies.append(text_reply(json.dumps(SORTIE, ensure_ascii=False)))
    llm.compte_rendu.extract_from_text("Fièvre, je prescris de l'אקמול.", None, "fr")
    assert "אקמול = Acamol" in claude.requests[0]["body"]["messages"][0]["content"]


def test_prompt_version_is_bumped():
    assert llm.PROMPT_VERSION == "v3.17"
