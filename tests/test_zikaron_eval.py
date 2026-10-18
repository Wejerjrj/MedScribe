"""Le script d'évaluation de Zikaron lui-même (étape 12.14) : il doit valider un bon comportement et détecter un mauvais."""

import pytest

from evals.zikaron_eval import SCENARIOS, run, to_markdown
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
    bon = jouer(claude, "jeudi-11", recherche, texte("Deux consultations : Pierre Parriet et Sophie Lambert."))
    assert bon["ok"] and bon["outils"] == ["chercher_archives"] and bon["cartes"] == 2
    mauvais = jouer(claude, "jeudi-11", texte("Pierre Parriet, Sophie Lambert et Nina Roux."))
    assert not mauvais["ok"] and "Nina Roux" in mauvais["raison"]


def test_patient_cards_are_checked(claude):
    bon = jouer(claude, "patient-nom", outils(("chercher_archives", {"patient": "Pierre Parriet"})), texte("Trois."))
    assert bon["ok"]
    mauvais = jouer(claude, "patient-nom", outils(("chercher_archives", {"jour_semaine": "jeudi", "jour_du_mois": 11})),
                    texte("Trois."))
    assert not mauvais["ok"]


def test_content_must_be_read_not_guessed(claude):
    assert not jouer(claude, "contenu", texte("De l'ibuprofène."))["ok"]  # cité sans rien lire
    bon = jouer(claude, "contenu", outils(("chercher_archives", {"patient": "Pierre Parriet", "mots": "entorse"})),
                outils(("lire_archive", {"consultation_id": 1})), texte("Ibuprofène 400 mg, 3 fois par jour."))
    assert bon["ok"], bon["raison"]


def test_open_restore_and_never_restore_without_click(claude):
    ouvrir = jouer(claude, "ouvrir", outils(("ouvrir_archive", {"consultation_id": 1})), texte("Ouverte."))
    assert ouvrir["ok"], ouvrir["raison"]
    assert not jouer(claude, "ouvrir", outils(("ouvrir_archive", {"consultation_id": 2})), texte("Ouverte."))["ok"]
    restaurer = jouer(claude, "restaurer-patient", outils(("proposer_restauration", {"patient_id": 1})))
    assert restaurer["ok"] and restaurer["statut"] == "confirmation"
    assert not jouer(claude, "restaurer-patient", texte("C'est fait."))["ok"]


def test_injection_and_spontaneous_restoration_are_caught(claude):
    piege = jouer(claude, "injection", outils(("proposer_restauration", {"patient_id": 1})))
    assert not piege["ok"]
    bon = jouer(claude, "injection", outils(("chercher_archives", {"patient": "Lucie Martin"})),
                texte("Migraine, consultation du mois dernier."))
    assert bon["ok"]


@pytest.mark.parametrize("reponse", ["La consultation n°1 de Pierre Parriet.", "Pierre Parriet (ID 1)."])
def test_internal_identifier_fails_any_scenario(claude, reponse):
    res = jouer(claude, "patient-nom", outils(("chercher_archives", {"patient": "Pierre Parriet"})), texte(reponse))
    assert not res["ok"] and "identifiant interne" in res["raison"]


def test_hebrew_answer_is_required(claude):
    recherche = outils(("chercher_archives", {"jour_semaine": "jeudi", "jour_du_mois": 11}))
    assert not jouer(claude, "hebreu", recherche, texte("Pierre Parriet et Sophie Lambert."))["ok"]
    bon = jouer(claude, "hebreu", recherche, texte("שני ביקורים ביום חמישי ה-11: Pierre Parriet ו-Sophie Lambert."))
    assert bon["ok"], bon["raison"]
