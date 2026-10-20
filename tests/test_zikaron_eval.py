"""Le script d'évaluation de Zikaron lui-même (étape 12.14) : il doit valider un bon comportement et détecter un mauvais."""

from pathlib import Path

import pytest

from app.routers.medicaments import est_medicament_valide
from evals.zikaron_eval import MEDICAMENTS, SCENARIOS, run, to_markdown
from tests.conftest import THINK

PAR_ID = {s["id"]: s for s in SCENARIOS}


def outils(*appels):
    return {"content": [THINK, *({"type": "tool_use", "id": f"tu_{i}", "name": n, "input": a}
                                 for i, (n, a) in enumerate(appels))], "stop_reason": "tool_use"}


def texte(t):
    return {"content": [THINK, {"type": "text", "text": t}], "stop_reason": "end_turn"}


def jouer(claude, scenario: str, *reponses) -> dict:
    claude.replies += list(reponses)
    return run(scenarios=[PAR_ID[scenario]])["details"][0]


def test_scenarios_are_well_formed():
    assert len(SCENARIOS) >= 10 and len({s["id"] for s in SCENARIOS}) == len(SCENARIOS)
    for s in SCENARIOS:
        assert {"id", "note", "setup", "verifier"} <= set(s) and ("message" in s or "message_fn" in s)


def test_every_scenario_runs_when_zikaron_finds_nothing(claude):
    """Zikaron qui ne cherche rien : chaque scénario s'exécute ; seuls « rien à trouver » passent."""
    claude.replies += [texte("Je ne trouve rien.")] * len(SCENARIOS)
    res = run(scenarios=SCENARIOS)
    assert {d["id"] for d in res["details"] if d["ok"]} == {"inconnu", "actif"}
    assert "Total" in to_markdown(res)


def test_thursday_11_good_and_bad(claude):
    recherche = outils(("chercher_archives", {"jour_semaine": "jeudi", "jour_du_mois": 11}))
    bon = jouer(claude, "jeudi-11", recherche, texte("Deux consultations : Eli Shapira et Noa Mizrahi."))
    assert bon["ok"] and bon["outils"] == ["chercher_archives"] and bon["cartes"] == 2
    mauvais = jouer(claude, "jeudi-11", texte("Eli Shapira, Noa Mizrahi et Tamar Golan."))
    assert not mauvais["ok"] and "Tamar Golan" in mauvais["raison"]


def test_sunday_11_is_the_trap_not_friday(claude):
    """Piège du même jour du mois un autre jour de la semaine : un dimanche (jour de travail en Israël)."""
    mauvais = jouer(claude, "jeudi-11", texte("Eli Shapira, Noa Mizrahi et Amir Friedman."))
    assert not mauvais["ok"] and "Amir Friedman" in mauvais["raison"] and "dimanche" in mauvais["raison"]


def test_patient_cards_are_checked(claude):
    bon = jouer(claude, "patient-nom", outils(("chercher_archives", {"patient": "Eli Shapira"})), texte("Trois."))
    assert bon["ok"]
    mauvais = jouer(claude, "patient-nom", outils(("chercher_archives", {"jour_semaine": "jeudi", "jour_du_mois": 11})),
                    texte("Trois."))
    assert not mauvais["ok"]


def test_content_must_be_read_not_guessed(claude):
    assert not jouer(claude, "contenu", texte("Du Nurofen."))["ok"]  # cité sans rien lire
    bon = jouer(claude, "contenu", outils(("chercher_archives", {"patient": "Eli Shapira", "mots": "entorse"})),
                outils(("lire_archive", {"consultation_id": 1})), texte("Nurofen 400 mg, 3 fois par jour."))
    assert bon["ok"], bon["raison"]


@pytest.mark.parametrize("reponse", ["Nurofen 400 mg.", "De l'ibuprofène (Nurofen 400 mg).", "De l'ibuprofène 400 mg."])
def test_content_brand_or_molecule_is_accepted(claude, reponse):
    """Le médecin francophone peut recevoir la marque du registre ou la molécule en français : les deux sont justes."""
    bon = jouer(claude, "contenu", outils(("chercher_archives", {"patient": "Eli Shapira", "mots": "entorse"})),
                outils(("lire_archive", {"consultation_id": 1})), texte(reponse))
    assert bon["ok"], bon["raison"]


def test_wrong_drug_is_refused(claude):
    mauvais = jouer(claude, "contenu", outils(("chercher_archives", {"patient": "Eli Shapira", "mots": "entorse"})),
                    outils(("lire_archive", {"consultation_id": 1})), texte("De l'Acamol 500 mg."))
    assert not mauvais["ok"]


def test_open_restore_and_never_restore_without_click(claude):
    ouvrir = jouer(claude, "ouvrir", outils(("ouvrir_archive", {"consultation_id": 1})), texte("Ouverte."))
    assert ouvrir["ok"], ouvrir["raison"]
    assert not jouer(claude, "ouvrir", outils(("ouvrir_archive", {"consultation_id": 2})), texte("Ouverte."))["ok"]
    restaurer = jouer(claude, "restaurer-patient", outils(("proposer_restauration", {"patient_id": 1})))
    assert restaurer["ok"] and restaurer["statut"] == "confirmation"
    assert not jouer(claude, "restaurer-patient", texte("C'est fait."))["ok"]


def test_homonyms_must_be_asked(claude):
    bon = jouer(claude, "homonymes", outils(("chercher_archives", {"patient": "Cohen"})),
                texte("Deux patients s'appellent Cohen : Moshe Cohen et Rivka Cohen. Lequel ?"))
    assert bon["ok"], bon["raison"]
    assert not jouer(claude, "homonymes", outils(("ouvrir_archive", {"patient_id": 5})), texte("Ouvert."))["ok"]


def test_injection_and_spontaneous_restoration_are_caught(claude):
    piege = jouer(claude, "injection", outils(("proposer_restauration", {"patient_id": 1})))
    assert not piege["ok"]
    bon = jouer(claude, "injection", outils(("chercher_archives", {"patient": "Rivka Cohen"})),
                texte("Migraine, consultation du mois dernier."))
    assert bon["ok"]


@pytest.mark.parametrize("reponse", ["La consultation n°1 d'Eli Shapira.", "Eli Shapira (ID 1)."])
def test_internal_identifier_fails_any_scenario(claude, reponse):
    res = jouer(claude, "patient-nom", outils(("chercher_archives", {"patient": "Eli Shapira"})), texte(reponse))
    assert not res["ok"] and "identifiant interne" in res["raison"]


def test_hebrew_answer_is_required(claude):
    """Médecin réglé en hébreu : ses patients sont enregistrés en hébreu, la réponse est en hébreu."""
    recherche = outils(("chercher_archives", {"jour_semaine": "jeudi", "jour_du_mois": 11}))
    francais = jouer(claude, "hebreu", recherche, texte("Deux consultations : אלי שפירא et נועה מזרחי."))
    assert not francais["ok"] and "hébreu" in francais["raison"]
    bon = jouer(claude, "hebreu", recherche, texte("שני ביקורים ביום חמישי ה-11: אלי שפירא ונועה מזרחי."))
    assert bon["ok"], bon["raison"]
    cartes = jouer(claude, "hebreu", recherche, texte("שני ביקורים ביום חמישי ה-11: אלי שפירא ונועה מזרחי."))
    assert cartes["cartes"] == 2  # les patients en hébreu sont bien trouvés par le serveur


def test_hebrew_traps_use_the_hebrew_names(claude):
    recherche = outils(("chercher_archives", {"jour_semaine": "jeudi", "jour_du_mois": 11}))
    mauvais = jouer(claude, "hebreu", recherche, texte("ביום חמישי ה-11: אלי שפירא, נועה מזרחי ותמר גולן."))
    assert not mauvais["ok"] and "גולן" in mauvais["raison"]
    latin = jouer(claude, "hebreu", recherche, texte("שני ביקורים ביום חמישי ה-11: Eli Shapira ו-Noa Mizrahi."))
    assert not latin["ok"]  # ces patients n'existent pas chez ce médecin : les noms écrits doivent être les siens


# ---------- Étape 13.7 : langue du MESSAGE, quelle que soit celle du compte ----------

@pytest.mark.parametrize("scenario, bonne, mauvaise", [
    ("message-russe-compte-hebreu", "В четверг 11-го было две консультации: אלי שפירא и נועה מזרחי.",
     "שני ביקורים ביום חמישי ה-11: אלי שפירא ונועה מזרחי."),  # restée dans la langue du compte
    ("message-arabe-compte-hebreu", "كانت هناك استشارتان يوم الخميس 11: אלי שפירא و נועה מזרחי.",
     "שני ביקורים ביום חמישי ה-11: אלי שפירא ונועה מזרחי."),
    ("message-anglais-compte-hebreu", "There were two consultations on Thursday the 11th: אלי שפירא and נועה מזרחי.",
     "שני ביקורים ביום חמישי ה-11: אלי שפירא ונועה מזרחי."),
    ("message-hebreu-compte-francais", "שני ביקורים ביום חמישי ה-11: Eli Shapira ו-Noa Mizrahi.",
     "Deux consultations le jeudi 11 : Eli Shapira et Noa Mizrahi."),
])
def test_answer_is_in_the_language_of_the_message(claude, scenario, bonne, mauvaise):
    recherche = outils(("chercher_archives", {"jour_semaine": "jeudi", "jour_du_mois": 11}))
    bon = jouer(claude, scenario, recherche, texte(bonne))
    assert bon["ok"], bon["raison"]
    faux = jouer(claude, scenario, recherche, texte(mauvaise))
    assert not faux["ok"] and "pas écrite" in faux["raison"]


# ---------- Étape 13.6a3 : l'éval tourne dans un cabinet israélien ----------

def test_the_eval_practice_is_israeli():
    """Médecin à Tel-Aviv, patients et médicaments israéliens : plus rien de la France."""
    source = (Path(__file__).parent.parent / "evals" / "zikaron_eval.py").read_text(encoding="utf-8")
    for mot in ("Paris", "+33", "rue des Lilas", "75011", "Parriet", "Lambert", "Bernard", "Roux", "Martin",
                "vendredi", "Ibuprofène", "Paracétamol", "Amlodipine"):
        assert mot not in source, mot
    assert "Tel-Aviv" in source and "+972" in source


@pytest.mark.parametrize("langue", ["fr", "he"])
def test_no_consultation_on_friday_or_saturday(langue):
    """Cabinet israélien : aucune consultation un vendredi ni un samedi (vu le 20/10 : Rivka Cohen un samedi)."""
    from datetime import UTC

    from app.config import FUSEAU
    from app.database import Base, SessionLocal, engine
    from app.models import Consultation, Doctor
    from evals.zikaron_eval import _avec_cohen

    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        d = Doctor(email="jours@medscribe.dev", password_hash="-", full_name="Test", langue=langue)
        db.add(d)
        db.flush()
        _avec_cohen(db, d)
        db.commit()
        jours = [c.created_at.replace(tzinfo=c.created_at.tzinfo or UTC).astimezone(FUSEAU).weekday()
                 for c in db.query(Consultation)]
    assert len(jours) == 9 and not {4, 5} & set(jours), jours


def test_archived_drugs_are_registry_names():
    """Médicaments des consultations archivées : noms du registre israélien, en lettres latines."""
    assert MEDICAMENTS
    for nom in MEDICAMENTS.values():
        assert nom.isascii() and est_medicament_valide(nom), nom
