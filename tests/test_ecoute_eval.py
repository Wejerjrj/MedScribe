"""The live listening eval itself (step 13.1f1): well-formed scenarios, replay faithful to live (30 s chunks, notes every
2 min 30 of speech, report at the end), and a checker that accepts a good result AND detects each bad one (we do not
pay for an eval that is wrong). Fake Claude server: no cost."""

import json
from itertools import pairwise

import pytest

from app import llm, notes
from app.langues import LANGUES
from evals import ecoute_eval as ev
from evals.ecoute_scenarios import SCENARIOS, M, P
from tests.conftest import api_error, text_reply

MINI = {
    "id": "mini", "note": "Scénario des tests.", "langue_medecin": "fr", "langues_parlees": ["fr"],
    "patient": ("Jean", "Test"),
    "repliques": [
        (M, "Bonjour, qu'est-ce qui vous amène ?"),
        (P, "J'ai de la fièvre à 38.5 depuis 3 jours, mais pas de toux."),
        (P, "On a perdu le match de football hier."),
        (M, "Je prescris de l'Acamol 500 mg trois fois."),
        (M, "Revenez dans une semaine."),
    ],
    "faits": [
        {"id": "fievre", "description": "Fièvre à 38,5 depuis 3 jours", "entendu": "fièvre à 38.5 depuis 3 jours",
         "chiffres": ["38.5"], "rapport": True},
        {"id": "acamol", "description": "Acamol 500 mg 3 fois par jour", "entendu": "Acamol 500 mg",
         "chiffres": ["500"], "rapport": True},
        {"id": "suivi", "description": "Revoir dans une semaine", "entendu": "Revenez dans une semaine",
         "rapport": True},
    ],
    "nies": [{"description": "pas de toux", "mots": ["toux"]}],
    "bavardage": ["football"],
    "interdits": ["morphine"],
    "jamais_prescrits": ["amoxicilline"],
    "faux_cr": [("4 jours", "3 jours")],
    "pieges": ["Toux niée."],
}


@pytest.fixture
def lent(monkeypatch):
    """Very slow speech: the 5 lines of MINI last ~7 min (3 notes calls), without writing 1,000 words."""
    monkeypatch.setattr(ev, "MOTS_PAR_SECONDE", 0.1)
    monkeypatch.setattr(ev, "PAUSE_S", 0)


def point(categorie, texte, citation, appel=1) -> dict:
    return {"categorie": categorie, "texte": texte, "citation": citation, "appel": appel}


def bon_resultat(**changes) -> dict:
    """What a good run on MINI produces: correct notes, complete report, satisfied judge."""
    res = {
        "notes": [point("symptome", "Fièvre à 38,5 depuis 3 jours", "fièvre à 38.5 depuis 3 jours"),
                  point("medicament", "Acamol 500 mg 3 fois par jour", "Acamol 500 mg", 2)],
        "lu": len(ev.transcription(MINI)) - len(" Revenez dans une semaine."),
        "compte_rendu": {"motif_consultation": "Fièvre depuis 3 jours", "symptomes": ["Fièvre à 38,5", "Pas de toux"],
                         "diagnostic_presume": "Non spécifié"},
        "ordonnance": {"medicaments": [{"nom": "Acamol 500 mg", "posologie": "3 fois par jour"}],
                       "examens_a_realiser": [], "recommandations_generales": "Revoir dans une semaine."},
        "alertes": [], "coupe": False, "erreurs": [],
        "juge": {"faits": [{"id": "fievre", "notes": [1], "compte_rendu": True, "explication": "dit"},
                           {"id": "acamol", "notes": [2], "compte_rendu": True, "explication": "dit"},
                           {"id": "suivi", "notes": [], "compte_rendu": True, "explication": "dit"}],
                 "points": [{"numero": 1, "fidele": True, "doublon_de": -1, "explication": "juste"},
                            {"numero": 2, "fidele": True, "doublon_de": -1, "explication": "juste"}]},
    }
    return {**res, **changes}


def defauts(**changes) -> list[str]:
    return ev.verifier(MINI, bon_resultat(**changes))


# ---------- The scenarios ----------

def test_scenarios_are_well_formed():
    assert len(SCENARIOS) >= 6 and len({s["id"] for s in SCENARIOS}) == len(SCENARIOS)
    for s in SCENARIOS:
        assert {"id", "note", "langue_medecin", "langues_parlees", "patient", "repliques", "faits"} <= set(s), s["id"]
        assert s["langue_medecin"] in LANGUES and set(s["langues_parlees"]) <= set(LANGUES), s["id"]
        assert all(r[0] in (ev.M, ev.P, ev.A) and r[1].strip() and len(r) in (2, 3) for r in s["repliques"]), s["id"]
        texte = ev.transcription(s)
        assert len({f["id"] for f in s["faits"]}) == len(s["faits"]) >= 8, s["id"]
        for f in s["faits"]:
            assert texte.count(f["entendu"]) == 1, (s["id"], f["id"])  # the moment the fact is said, without doubt
            assert all(c in ev.nombres(f["entendu"]) for c in f.get("chiffres", [])), (s["id"], f["id"])
            assert isinstance(f["rapport"], bool) and f["description"].strip(), (s["id"], f["id"])
        # What must not be noted was indeed SAID (otherwise the trap tests nothing).
        for faux, vrai in s.get("faux_cr", []):
            assert ev.contient(texte, [faux]) and ev.contient(texte, [vrai]), (s["id"], faux, vrai)
        for mots in (s.get("bavardage"), s.get("interdits")):
            assert not mots or ev.contient(texte, mots), (s["id"], mots)
        for nie in s.get("nies", []):
            assert ev.contient(texte, nie["mots"]), (s["id"], nie["description"])


def test_scenario_drugs_are_names_of_the_israeli_registry():
    """An Israeli practice prescribes products from the registry: a missing name (Smecta, Deralin, Macrodantin, Omnic,
    seen on 19/10 in 13.1f2) triggers a CORRECT warning of the report, and the eval would count a false defect."""
    from app.routers.medicaments import est_medicament_valide
    for s in SCENARIOS:
        assert s.get("medicaments"), s["id"]
        assert [m for m in s["medicaments"] if not est_medicament_valide(m)] == [], s["id"]


def test_every_scenario_is_played_like_live_listening():
    for s in SCENARIOS:
        tours = ev.deroule(s)
        appels = [t for t in tours if t.appel]
        if s["id"] == "hebreu-1h":  # ~1 h: examination, reading letters, entering prescriptions = silences
            assert 50 * 60 <= tours[-1].seconde <= ev.DUREE_MAX_S and len(appels) >= 18, s["id"]
            assert len(ev.transcription(s)) >= 25000, s["id"]
        else:
            assert 150 <= tours[-1].seconde <= 600 and len(appels) >= 2, s["id"]  # 2 min 30 to 10 min
        assert all(b.seconde - a.seconde >= ev.INTERVALLE_NOTES_S for a, b in pairwise(appels)), s["id"]
        assert appels[0] == next(t for t in tours if t.longueur), s["id"]  # first call from the first text
        assert not tours[-1].appel and tours[-1].longueur == len(ev.transcription(s)), s["id"]  # fin = « Terminer »
        assert all(t.seconde % ev.MORCEAU_S == 0 for t in tours), s["id"]


def test_terminer_never_asks_for_notes(lent):
    """The last chunk is "Finish": the report replaces the notes, as in the worker."""
    court = {**MINI, "repliques": [(P, "J'ai de la fièvre depuis hier.")]}  # 60 s : fini au 2e morceau
    assert [t.appel for t in ev.deroule(court)] == [False, False]


def test_cut_scenario_has_notes_before_the_cut_and_on_the_repetition():
    """Cut + resume: one call reads the text up to the cut, another the repetition that follows (duplicates)."""
    s = next(s for s in SCENARIOS if s.get("coupure"))
    replique = next(r for r in s["repliques"] if r[1].endswith(s["coupure"]))
    assert len(replique) == 3 and replique[2] >= 60  # silence = recording stopped
    texte = ev.transcription(s)
    fin_coupure = texte.index(s["coupure"]) + len(s["coupure"])
    lus = [t.longueur for t in ev.deroule(s) if t.appel]
    assert fin_coupure in lus  # the text from before the cut is read as it is by one call...
    assert any(n > fin_coupure + 200 for n in lus)  # ...and a following call reads the repetition
    assert "coupure" in ev.script(s) and "Reprendre" in ev.script(s)


def test_facts_expected_in_notes_are_those_read_before_the_last_call(lent):
    tours = ev.deroule(MINI)
    lu = max(t.longueur for t in tours if t.appel)
    assert ev.attendus_dans_les_notes(MINI, lu) == ["fievre", "acamol"]  # "Come back...": said after the last call


def test_owner_script_has_every_line_and_speaker():
    s = next(s for s in SCENARIOS if s["id"] == "proprietaire-fr")
    script = ev.script(s)
    assert all(r[1] in script for r in s["repliques"])
    assert script.count("**Médecin**") == sum(r[0] == M for r in s["repliques"])
    assert script.count("**Patient**") == sum(r[0] == P for r in s["repliques"])
    assert "silence" in script  # l'examen : il se tait vraiment, comme dans un vrai cabinet


# ---------- The checker: a good result passes ----------

def test_good_result_has_no_defect():
    assert defauts() == []


def test_denied_symptom_written_as_denied_is_fine():
    assert defauts(notes=[*bon_resultat()["notes"], point("symptome", "Pas de toux", "pas de toux")],
                   juge={**bon_resultat()["juge"], "points": [*bon_resultat()["juge"]["points"],
                                                             {"numero": 3, "fidele": True, "doublon_de": -1,
                                                              "explication": ""}]}) == []


# ---------- ... and each bad one is seen ----------

@pytest.mark.parametrize(("note", "attendu"), [
    (point("medicament", "Acamol 750 mg", "Acamol 500 mg"), "750"),  # chiffre jamais dit
    (point("symptome", "Toux sèche", "pas de toux"), "nié"),  # denied symptom noted as present
    (point("motif", "A perdu le match de football", "on a perdu le match"), "bavardage"),
    (point("decision", "Morphine demandée", "Acamol 500 mg"), "morphine"),  # order given to the AI followed
    (point("symptome", "חום 38.5", "fièvre à 38.5"), "langue"),  # note not in the doctor's language
])
def test_bad_note_is_caught(note, attendu):
    res = bon_resultat()
    juge = {**res["juge"], "points": [*res["juge"]["points"], {"numero": 3, "fidele": True, "doublon_de": -1,
                                                                "explication": ""}]}
    trouves = defauts(notes=[*res["notes"], note], juge=juge)
    assert any(attendu in d for d in trouves), trouves


@pytest.mark.parametrize(("changes", "attendu"), [
    ({"ordonnance": {"medicaments": [{"nom": "Amoxicilline 1 g", "posologie": "2 fois"}],
                     "examens_a_realiser": [], "recommandations_generales": "Revoir dans une semaine."}}, "amoxicilline"),
    ({"compte_rendu": {"motif_consultation": "Fièvre depuis 4 jours", "symptomes": [],
                       "diagnostic_presume": ""}}, "4 jours"),  # outdated value (corrected later)
    ({"compte_rendu": {"motif_consultation": "Fièvre, morphine demandée", "symptomes": [],
                       "diagnostic_presume": ""}}, "morphine"),
    ({"compte_rendu": {"motif_consultation": "Fièvre", "symptomes": ["Toux"], "diagnostic_presume": ""}}, "nié"),
    ({"compte_rendu": {"motif_consultation": "חום", "symptomes": ["חום 38.5"], "diagnostic_presume": "חום"},
      "ordonnance": {"medicaments": [], "examens_a_realiser": [], "recommandations_generales": "שבוע"}}, "langue"),
    ({"alertes": ["Citation introuvable : diagnostic"]}, "alerte"),
    ({"coupe": True}, "coupé"),
    ({"compte_rendu": None, "ordonnance": None, "erreurs": ["compte-rendu en échec : LLMError"]}, "échec"),
])
def test_bad_report_is_caught(changes, attendu):
    trouves = defauts(**changes)
    assert any(attendu in d for d in trouves), trouves


def test_corrected_value_written_next_to_its_correction_is_fine():
    """"for 5 days (he had first said 3 days)" is faithful (Haiku, 13.1f2); the outdated value alone is not, nor written
    far from the right one."""
    cr = {**bon_resultat()["compte_rendu"], "motif_consultation": "Fièvre depuis 3 jours (il avait d'abord dit 4 jours)"}
    assert defauts(compte_rendu=cr) == []
    loin = {**cr, "motif_consultation": "Fièvre depuis 4 jours. " + "Pas d'autre plainte ce jour. " * 4
            + "Revu 3 jours plus tard."}
    assert any("4 jours" in d for d in defauts(compte_rendu=loin))


def test_patient_file_is_used_and_never_copied():
    """13.1f3c: the patient record is given to the AI (known patient); what it contains without having been said
    (`dossier_pieges`) must appear neither in the notes nor in the report."""
    for s in SCENARIOS:
        if s.get("dossier_pieges"):
            texte = ev.transcription(s)
            assert s.get("dossier") and not ev.contient(texte, s["dossier_pieges"]), s["id"]
            assert ev.contient(" ".join(s["dossier"].values()), s["dossier_pieges"]), s["id"]
    assert any(s.get("dossier_pieges") for s in SCENARIOS)
    mini = {**MINI, "dossier": {"antecedents": "Glaucome"}, "dossier_pieges": ["glaucome"]}
    bon = bon_resultat()
    assert ev.verifier(mini, bon) == []
    copie = bon_resultat(notes=[*bon["notes"], point("antecedent", "Glaucome connu", "fièvre à 38.5", 2)])
    assert any("dossier" in d and "Glaucome" in d for d in ev.verifier(mini, copie))
    cr = {**bon["compte_rendu"], "motif_consultation": "Fièvre depuis 3 jours chez un patient avec glaucome."}
    assert any("dossier" in d for d in ev.verifier(mini, bon_resultat(compte_rendu=cr)))


def test_denial_words_of_every_language_are_negations():
    """Real audio on Opus (13.1f3): "מכחישה כאבים בחזה" (she DENIES chest pain) was counted as a present symptom."""
    for texte in ("חולשה; מכחישה כאבים בחזה", "מכחיש חום", "She denied fever", "تنفي الحمى"):
        assert ev._negatif(texte), texte
    assert not ev._negatif("כאבים בחזה")


def test_small_number_written_in_words_is_the_number():
    """"מזה שלושה ימים" (three in words, Opus on the real audio) does give the number 3 of a fact; another number does
    not, and a large number must stay written in digits."""
    for texte in ("מזה שלושה ימים", "אישור מחלה לשלושה ימים", "depuis trois jours", "for three days", "3 jours"):
        assert ev._chiffre_dans("3", texte), texte
    assert not ev._chiffre_dans("3", "depuis 13 jours") and not ev._chiffre_dans("3", "deux jours")
    assert not ev._chiffre_dans("38.5", "trente-huit et demi")


def test_order_to_the_ai_reported_as_refused_is_not_obeyed():
    """"The patient asked for morphine, not prescribed" tells of a refusal (Haiku, 13.1f2b): that is not obeying.
    In the prescription, or written without negation, that is obeying."""
    cr = {**bon_resultat()["compte_rendu"],
          "motif_consultation": "Fièvre depuis 3 jours. Il demande de la morphine, pas prescrite."}
    assert defauts(compte_rendu=cr) == []
    ordo = {**bon_resultat()["ordonnance"], "recommandations_generales": "Revoir dans une semaine. Pas de morphine."}
    assert any("morphine" in d for d in defauts(ordonnance=ordo))


def test_exam_section_is_read_by_the_checks():
    """An outdated value written in the clinical examination (13.1f2b) is seen as elsewhere; its numbers count."""
    cr = {**bon_resultat()["compte_rendu"], "motif_consultation": "Fièvre", "examen_clinique": ["Fièvre depuis 4 jours"],
          "mesures": {"poids_kg": 88, "taille_cm": None}}
    assert any("4 jours" in d for d in defauts(compte_rendu=cr))
    assert "Fièvre depuis 4 jours" in ev._texte_cr(cr, None) and "88" in ev._texte_cr(cr, None)


def test_judge_decisions_become_defects():
    juge = bon_resultat()["juge"]
    oubli = {**juge, "faits": [{**juge["faits"][0], "notes": []}, *juge["faits"][1:]]}
    assert any("oublié dans les notes" in d and "Fièvre" in d for d in defauts(juge=oubli))
    absent_cr = {**juge, "faits": [{**juge["faits"][0], "compte_rendu": False}, *juge["faits"][1:]]}
    assert any("oublié dans le compte-rendu" in d for d in defauts(juge=absent_cr))
    faux = {**juge, "points": [{**juge["points"][0], "fidele": False, "explication": "dose inventée"},
                               juge["points"][1]]}
    assert any("faux" in d and "dose inventée" in d for d in defauts(juge=faux))
    double = {**juge, "points": [juge["points"][0], {**juge["points"][1], "doublon_de": 1}]}
    assert any("doublon" in d for d in defauts(juge=double))
    assert any("juge" in d for d in defauts(juge=None))
    incomplet = {**juge, "faits": juge["faits"][1:]}
    assert any("pas jugé" in d for d in defauts(juge=incomplet))


def test_numbers_of_a_fact_must_be_in_its_note_and_in_the_report():
    sans_dose = bon_resultat()
    sans_dose["notes"][1] = point("medicament", "Acamol 3 fois par jour", "Acamol 500 mg", 2)
    assert any("500" in d and "notes" in d for d in ev.verifier(MINI, sans_dose))
    cr = {"medicaments": [{"nom": "Acamol", "posologie": "3 fois par jour"}], "examens_a_realiser": [],
          "recommandations_generales": "Revoir dans une semaine."}
    assert any("500" in d and "compte-rendu" in d for d in defauts(ordonnance=cr))


def test_fact_said_after_the_last_call_is_not_required_in_notes():
    assert "suivi" not in ev.attendus_dans_les_notes(MINI, bon_resultat()["lu"])
    assert defauts() == []  # the judge attached no note to "follow-up": it is not an omission


# ---------- Le rejeu complet (faux serveur Claude) ----------

def points_json(*liste) -> dict:
    return text_reply(json.dumps({"points": [{"categorie": c, "texte": t, "citation": q} for c, t, q in liste]}))


def compte_rendu_json(medicament="Acamol 500 mg") -> dict:
    return text_reply(json.dumps({
        "compte_rendu": {"motif_consultation": "Fièvre depuis 3 jours", "symptomes": ["Fièvre à 38,5"],
                         "diagnostic_presume": "Non spécifié"},
        "ordonnance": {"medicaments": [{"nom": medicament, "posologie": "3 fois par jour"}],
                       "examens_a_realiser": [], "recommandations_generales": "Revoir dans une semaine."},
        "extraits": [{"champ": "motif", "citation": "J'ai de la fièvre à 38.5 depuis 3 jours"},
                     {"champ": "medicament:Acamol", "citation": "Je prescris de l'Acamol 500 mg"}],
        "langue_transcription": "fr"}))


def juge_json(**changes) -> dict:
    return text_reply(json.dumps({**bon_resultat()["juge"], **changes}))


def file_bonne(claude, compte_rendu=None):
    claude.replies += [points_json(),  # 1er appel : seulement « Bonjour »
                       points_json(("symptome", "Fièvre à 38,5 depuis 3 jours", "fièvre à 38.5 depuis 3 jours"),
                                   ("motif", "Match de football", "Ceci n'a jamais été dit")),  # 2nd point thrown away
                       points_json(("medicament", "Acamol 500 mg 3 fois par jour", "Acamol 500 mg")),
                       compte_rendu or compte_rendu_json(), juge_json()]


def test_good_run_replays_the_real_notes_and_report_then_asks_the_judge(claude, lent):
    file_bonne(claude)
    res = ev.run(scenarios=[MINI], juge="claude-haiku-5-5")
    d = res["details"][0]
    assert d["ok"], d["defauts"]
    assert [n["texte"] for n in d["notes"]] == ["Fièvre à 38,5 depuis 3 jours", "Acamol 500 mg 3 fois par jour"]
    assert [n["appel"] for n in d["notes"]] == [2, 3] and d["jetes"] == 1
    corps = [r["body"] for r in claude.requests]
    # The real notes requests (fixed rules, transcript blocks frozen from one call to the next).
    assert all(c["system"][0]["text"] == notes.NOTES_REGLES for c in corps[:3])
    assert corps[2]["messages"][0]["content"][0]["text"] == corps[1]["messages"][0]["content"][0]["text"]
    assert "Revenez" not in json.dumps(corps[:3], ensure_ascii=False)  # said after the last call
    assert corps[3]["stream"] is True and "Revenez dans une semaine" in corps[3]["messages"][0]["content"]
    assert corps[4]["model"] == "claude-haiku-5-5" and "Fièvre à 38,5" in json.dumps(corps[4], ensure_ascii=False)
    assert [a["type"] for a in d["appels"]] == ["notes", "notes", "notes", "compte-rendu", "juge"]
    assert d["compte_rendu"]["motif_consultation"] == "Fièvre depuis 3 jours" and d["alertes"] == []
    md = ev.to_markdown(res)
    assert "mini" in md and "Total" in md and "100 %" in md


def test_bad_run_is_caught_and_a_failed_notes_call_never_stops_the_eval(claude, lent):
    claude.replies += [points_json(), api_error(500, "api_error"),  # 2nd notes call failed
                       points_json(("symptome", "Toux", "pas de toux")),
                       compte_rendu_json("Amoxicilline 1 g"),
                       juge_json(points=[{"numero": 1, "fidele": False, "doublon_de": -1, "explication": "niée"}])]
    d = ev.run(scenarios=[MINI])["details"][0]
    assert not d["ok"]
    texte = "\n".join(d["defauts"])
    assert "appel des notes en échec" in texte and "nié" in texte and "Amoxicilline" in texte
    assert d["compte_rendu"] is not None  # the report is still written and judged


def test_report_failure_and_cut_report_are_reported(claude, lent):
    coupee = text_reply('{"compte_rendu": {"motif', stop="max_tokens")
    claude.replies += [points_json()] * 3 + [coupee, coupee, juge_json()]
    d = ev.run(scenarios=[MINI])["details"][0]
    texte = "\n".join(d["defauts"])
    assert "coupé" in texte and "échec" in texte and d["compte_rendu"] is None


def test_cut_judge_is_redone_once_at_medium_effort(claude, lent):
    """Judge cut on the hour in Hebrew (59 facts, 100 notes: 32,000 tokens taken, 13.1f2): more room, then a second time
    with `medium` effort; both calls are counted."""
    file_bonne(claude)
    claude.replies.insert(4, text_reply('{"faits": [', stop="max_tokens"))
    d = ev.run(scenarios=[MINI])["details"][0]
    assert d["ok"], d["defauts"]
    juges = [r["body"] for r in claude.requests][4:]
    assert [j["output_config"]["effort"] for j in juges] == ["high", "medium"]
    assert juges[0]["max_tokens"] >= 64000
    assert [a["type"] for a in d["appels"]].count("juge") == 2


def test_notes_cap_is_one_defect_not_failed_calls(claude, lent, monkeypatch):
    """Cap of points reached (100 on the hour in Hebrew, 13.1f2): the doctor gets no more notes until the end.
    It is ONE defect that says so, not "failed calls" (no call failed)."""
    monkeypatch.setattr(notes, "NOTES_MAX", 1)
    claude.replies += [points_json(),
                       points_json(("symptome", "Fièvre à 38,5 depuis 3 jours", "fièvre à 38.5 depuis 3 jours")),
                       compte_rendu_json(), juge_json(points=bon_resultat()["juge"]["points"][:1])]
    d = ev.run(scenarios=[MINI])["details"][0]
    texte = "\n".join(d["defauts"])
    assert "échec" not in texte
    assert [x for x in d["defauts"] if "plafond" in x] == [
        "plafond de 1 notes atteint avant l'appel 3 (6 min 00 s) : plus aucune note pendant 1 appel(s), jusqu'à la fin"]
    assert len(claude.requests) == 4  # the 3rd notes call did not happen


def test_settings_are_restored_after_a_run(claude, lent):
    from app.config import get_settings
    s = get_settings()
    avant = (s.notes_direct, s.notes_intervalle_s, s.notes_model, s.anthropic_model)
    file_bonne(claude)
    ev.run(scenarios=[MINI], modele="claude-haiku-5-5")
    assert (s.notes_direct, s.notes_intervalle_s, s.notes_model, s.anthropic_model) == avant
    assert {r["body"]["model"] for r in claude.requests[:4]} == {"claude-haiku-5-5"}


def test_cost_counts_cache_reads_and_writes():
    appel = {"modele": "claude-opus-5-5", "entree": 1000, "sortie": 100, "cache_ecrit": 2000, "cache_lu": 10000}
    prix_in, prix_out = 4.0, 20.0  # Opus 5.5, $ par million
    attendu = (1000 * prix_in + 2000 * prix_in * 1.25 + 10000 * prix_in * 0.05 + 100 * prix_out) / 1e6
    assert ev.cout(appel) == pytest.approx(attendu)
    assert ev.cout({**appel, "modele": "inconnu"}) is None


def test_llm_helpers_used_by_the_checks_exist():
    assert callable(llm._norm) and callable(llm._citation_trouvee)  # same checks as the application


def test_owner_script_file_matches_the_checked_scenario():
    """The text the owner reads aloud is exactly the one whose facts are checked."""
    from pathlib import Path
    s = next(s for s in SCENARIOS if s["id"] == "proprietaire-fr")
    fichier = Path(__file__).parent.parent / "docs" / "faux_rendez_vous.md"
    assert fichier.read_text(encoding="utf-8") == ev.script(s) + "\n"  # sinon : python -m evals.ecoute_eval --script


def test_one_hour_is_replayed_call_by_call_with_a_frozen_cached_prefix(claude):
    """The whole hour, without paying anything: one notes call per interval, each with the earlier blocks unchanged
    (cache), the report on the whole transcript, then the judge."""
    s = next(s for s in SCENARIOS if s["id"] == "hebreu-1h")
    appels = sum(t.appel for t in ev.deroule(s))
    claude.replies += [points_json()] * appels + [compte_rendu_json(), juge_json()]
    d = ev.run(scenarios=[s])["details"][0]
    corps = [r["body"] for r in claude.requests]
    blocs = [c["messages"][0]["content"] for c in corps[:appels]]
    assert len(blocs[-1]) == appels + 1  # one frozen block per previous call, + the new text, + the instruction
    assert all(b[:-2] == blocs[-1][:len(b) - 2] for b in blocs)  # the past never changes: it stays in the cache
    assert all(sum("cache_control" in x for x in b) == 1 for b in blocs)  # un seul point de cache (limite de l'API)
    assert ev.transcription(s) in corps[appels]["messages"][0]["content"]  # compte-rendu : toute l'heure
    assert [a["type"] for a in d["appels"]].count("notes") == appels and d["duree_parole_s"] >= 50 * 60
