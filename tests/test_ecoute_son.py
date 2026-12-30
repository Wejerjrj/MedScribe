"""Real audio for the live listening eval (step 13.1f1c): synthetic voices, recording split as in the browser, passage
through the server's real chain (`flux`), Whisper measurements. Free: Whisper is replaced by a fake one that counts
speech passages; only the WebM encoding and the decoding are real."""

import json
import sys
import wave

import numpy as np
import pytest

from app import flux, llm
from evals import ecoute_eval as ev
from evals import ecoute_son as son
from evals.ecoute_scenarios import SCENARIOS, M, P
from tests.test_ecoute_eval import MINI, compte_rendu_json, juge_json, point, points_json

# ---------- Les voix ----------


@pytest.mark.parametrize("texte, langues, attendu", [
    ("הבנתי. Мама, пить больше воды, два литра.", ["ru", "he"],
     [("he", "הבנתי."), ("ru", "Мама, пить больше воды, два литра.")]),
    ("Спасибо, доктор. תודה.", ["ru", "he"], [("ru", "Спасибо, доктор."), ("he", "תודה.")]),
    ("נעשה בדיקת דם היום: TSH ו-T4 חופשי.", ["he"], [("he", "נעשה בדיקת דם היום: TSH ו-T4 חופשי.")]),
    ("5 כוסות ביום, לפעמים 6.", ["he"], [("he", "5 כוסות ביום, לפעמים 6.")]),
    ("It burns, 3 times a day.", ["en"], [("en", "It burns, 3 times a day.")]),
    ("J'ai de la fièvre à 38.5.", ["fr"], [("fr", "J'ai de la fièvre à 38.5.")]),
])
def test_a_line_is_cut_into_passages_of_one_language(texte, langues, attendu):
    """A line that mixes two languages is read by two voices; Latin words (TSH) and digits: by the passage's voice."""
    assert son.passages(texte, langues) == attendu


def test_every_scenario_has_voices_except_french_ones():
    """No French voice on this PC: the scenarios in French can only be played with a recording (--audio)."""
    for s in SCENARIOS:
        langues = {lg for r in s["repliques"] for lg, _ in son.passages(r[1], s["langues_parlees"])}
        if "fr" in langues:
            assert "fr" in son.manque(s), s["id"]
        else:
            assert son.manque(s) is None, s["id"]
            assert all({M, P, "accompagnant"} <= set(son.VOIX[lg]) for lg in langues), s["id"]
    jouables = {s["id"] for s in SCENARIOS if son.manque(s) is None}
    assert {"hebreu-simple", "russe-hebreu", "coupure-reprise", "anglais", "arabe", "hebreu-1h"} <= jouables


def test_ssml_escapes_the_text_and_gives_the_patient_another_voice():
    a = son.ssml("לחץ 120 < 140 & דופק", "he", M)
    assert "&lt;" in a and "&amp;" in a and "Microsoft Asaf" in a and 'xml:lang="he-IL"' in a
    assert son.ssml("שלום", "he", P) != son.ssml("שלום", "he", M)  # a single Hebrew voice: different pitch


# ---------- L'enregistrement ----------

def sons_de(durees: list[float]) -> list[np.ndarray]:
    return [np.full(int(d * son.TAUX), 0.3, np.float32) for d in durees]


def test_recording_puts_pauses_and_exam_silences_between_lines():
    mini = {**MINI, "repliques": [*MINI["repliques"][:3], (*MINI["repliques"][3], 10), MINI["repliques"][4]]}
    e = son.assembler(mini, sons_de([1, 2, 3, 4, 5]), pause_s=1)
    assert len(e.segments) == 1 and e.fins == pytest.approx([1, 4, 8, 13, 29])
    assert len(e.segments[0]) == 30 * son.TAUX


def test_a_real_cut_stops_the_recorder_and_its_silence_is_never_recorded():
    """Cut: the 1st recorder stops, a new one takes over (new WebM header); the cut time does not exist."""
    r = MINI["repliques"]
    coupe = {**MINI, "coupure": r[1][1][-12:], "repliques": [r[0], (*r[1], 120), *r[2:]]}
    e = son.assembler(coupe, sons_de([1, 2, 3, 4, 5]), pause_s=1)
    assert [len(s) / son.TAUX for s in e.segments] == pytest.approx([5, 15])
    assert e.fins == pytest.approx([1, 4, 8, 13, 19])


def test_background_noise_is_quiet_and_the_same_at_every_run():
    a = son.assembler(MINI, sons_de([0, 0, 0, 0, 1]), pause_s=1, bruit_db=-40)
    b = son.assembler(MINI, sons_de([0, 0, 0, 0, 1]), pause_s=1, bruit_db=-40)
    assert np.array_equal(a.segments[0], b.segments[0])
    assert np.std(a.segments[0][: 4 * son.TAUX]) == pytest.approx(0.01, rel=0.1)  # -40 dBFS


def tonalite(secondes: float) -> np.ndarray:
    t = np.arange(int(secondes * son.TAUX)) / son.TAUX
    return (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)


def test_webm_is_opus_at_32_kbits_cut_into_30_s_packets_in_the_middle_of_a_cluster():
    octets, ecritures = son.webm(tonalite(75))
    morceaux = son.paquets(octets, ecritures, 30)
    assert len(morceaux) == 3 and b"".join(morceaux) == octets
    assert morceaux[0].startswith(flux.EBML) and flux.en_tete(morceaux[0]) is not None
    assert flux.en_tete(morceaux[1]) is None  # only the 1st chunk carries the header, as in the browser
    coupes = [len(morceaux[0]), len(morceaux[0]) + len(morceaux[1])]
    assert not set(coupes) & set(flux.debuts_de_cluster(octets))  # cut in the middle of a Cluster: the hard case
    assert len(flux._decoder(octets)) / flux.TAUX == pytest.approx(75, abs=0.1)
    # Bit rate measured on noise (closer to a voice: a pure tone gets more bits from variable bit rate Opus).
    bruit = np.random.default_rng(0).normal(0, 0.1, 75 * son.TAUX).astype(np.float32)
    assert 25_000 <= len(son.webm(bruit)[0]) * 8 / 75 <= 36_000


# ---------- The server's real chain (Whisper replaced) ----------

def paroles_par_energie(audio: np.ndarray) -> list[tuple[int, int]]:
    """Passages where the sound is loud (10 ms windows), gaps of less than 100 ms filled."""
    n = len(audio) // 160
    actif = np.sqrt((audio[: n * 160].reshape(n, 160) ** 2).mean(axis=1)) > 0.05
    passages, debut = [], None
    for i, a in enumerate([*actif, False]):
        if a and debut is None:
            debut = i
        elif not a and debut is not None:
            if passages and debut - passages[-1][1] < 10:
                debut = passages.pop()[0]
            passages.append((debut, i))
            debut = None
    return [(a * 160, b * 160) for a, b in passages]


@pytest.fixture
def faux_whisper(monkeypatch):
    """One word per speech passage: we count at the end whether a passage was lost or transcribed twice."""
    monkeypatch.setattr(flux, "_paroles", paroles_par_energie)
    monkeypatch.setattr(llm.transcription, "transcrire_audio", lambda audio, langue=None, mots=False: llm.Transcription(
        " ".join("mot" for _ in paroles_par_energie(audio)), "fr", 1.0))
    monkeypatch.setattr(llm.transcription, "langues_probables", lambda audio: {"fr": 1.0})


def rafales(n: int) -> np.ndarray:
    """n "words" of 1 s separated by 0.5 s of silence."""
    return np.concatenate([np.concatenate([tonalite(1), np.zeros(son.TAUX // 2, np.float32)]) for _ in range(n)])


def test_real_webm_through_the_server_chain_loses_and_doubles_nothing(faux_whisper):
    sons = [rafales(15) for _ in MINI["repliques"]]  # 5 × 22,5 s ≈ 2 min de « parole » : 4 paquets
    e = son.assembler(MINI, sons, pause_s=0)  # no pause: the last word is only transcribed by "Finish"
    ecoute = ev.ecouter(MINI, e)
    assert ecoute["transcription"].split() == ["mot"] * 75 and ecoute["alertes"] == [] and ecoute["termine"]
    tours = [ev.Tour(**t) for t in ecoute["tours"]]
    assert len(tours) == len(ecoute["secondes_whisper"]) == 4  # un tour par paquet de 30 s
    assert [t.seconde for t in tours] == [30, 60, 90, round(len(e.segments[0]) / son.TAUX)]
    assert tours[-1].longueur == len(ecoute["transcription"]) and not tours[-1].appel  # « Terminer »
    assert tours[0].appel and not any(t.appel for t in tours[1:])  # then 2 min 30 without a call: that is the end
    assert [t.dit for t in tours] == sorted(t.dit for t in tours) and tours[-1].dit == len(ev.transcription(MINI))
    assert 0 < tours[0].dit < tours[-1].dit  # at the 1st call, only the 1st line (22 s) is finished and transcribed


def test_mp4_like_iphone_safari_is_aac_in_one_second_fragments_cut_in_the_middle_of_a_fragment():
    """18.7b: what iPhone Safari does with `MediaRecorder` in `audio/mp4` (one fragment per second)."""
    octets, ecritures = son.mp4(tonalite(75))
    morceaux = son.paquets(octets, ecritures, 30)
    assert len(morceaux) == 3 and b"".join(morceaux) == octets
    assert octets[4:8] == b"ftyp" and flux.en_tete(morceaux[0]) is not None
    assert flux.en_tete(morceaux[1]) is None
    coupes = [len(morceaux[0]), len(morceaux[0]) + len(morceaux[1])]
    assert not set(coupes) & set(flux.debuts_de_fragment(octets))  # cut in the middle of a fragment
    assert len(flux.debuts_de_fragment(octets)) == pytest.approx(75, abs=2)
    assert len(flux._decoder(octets)) / flux.TAUX == pytest.approx(75, abs=0.1)


def test_real_iphone_mp4_through_the_server_chain_loses_and_doubles_nothing(faux_whisper):
    sons = [rafales(15) for _ in MINI["repliques"]]
    e = son.assembler(MINI, sons, pause_s=0)
    ecoute = ev.ecouter(MINI, e, conteneur=son.mp4)
    assert ecoute["transcription"].split() == ["mot"] * 75 and ecoute["alertes"] == [] and ecoute["termine"]
    tours = [ev.Tour(**t) for t in ecoute["tours"]]
    assert len(tours) == 4 and 0 < tours[0].dit < tours[-1].dit  # transcribed as it goes, not only at the end


def test_a_real_cut_through_the_server_chain_loses_nothing(faux_whisper):
    r = MINI["repliques"]
    coupe = {**MINI, "coupure": r[1][1][-12:], "repliques": [r[0], (*r[1], 120), *r[2:]]}
    e = son.assembler(coupe, [rafales(10) for _ in r], pause_s=1)
    assert len(e.segments) == 2
    ecoute = ev.ecouter(coupe, e)
    assert ecoute["transcription"].split() == ["mot"] * 50 and ecoute["alertes"] == []  # rien de « manquant »


def test_owner_recording_is_replayed_with_the_lines_spread_over_its_length(tmp_path):
    fichier = tmp_path / "rdv.wav"
    with wave.open(str(fichier), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes((np.sin(np.arange(16000 * 12) / 5) * 8000).astype("<i2").tobytes())
    e = ev.depuis_fichier(MINI, fichier)
    assert len(e.segments) == 1 and len(e.segments[0]) / son.TAUX == pytest.approx(12, abs=0.05)
    assert len(e.fins) == len(MINI["repliques"]) and e.fins == sorted(e.fins) and e.fins[-1] <= 12


# ---------- Les mesures de Whisper ----------

def test_word_error_rate():
    assert ev.taux_erreur("a b c d", "a b c d") == 0
    assert ev.taux_erreur("a b c d", "a x c d") == 0.25
    assert ev.taux_erreur("a b c d", "a b c d e f") == 0.5  # mots en trop
    assert ev.taux_erreur("Bonjour, Docteur !", "bonjour docteur") == 0  # ni majuscules ni ponctuation


def test_whisper_measures_find_lost_and_invented_numbers_and_damaged_facts():
    entendu = ev.transcription(MINI).replace("38.5", "35").replace("football", "foot")
    m = ev.mesurer_son(MINI, {"transcription": entendu, "secondes_whisper": [3.0, 12.5, 4.0], "duree_s": 90.0,
                              "alertes": []})
    assert m["chiffres_perdus"] == ["38.5"] and m["chiffres_en_trop"] == ["35"]
    assert m["faits_abimes"] == ["fievre"]
    assert 0 < m["mots_mal_entendus"] < 0.1
    assert m["whisper_s"] == 19.5 and m["whisper_tour_max_s"] == 12.5 and m["temps_reel"]


def test_mixed_languages_measure_tells_which_alphabet_was_lost():
    s = next(s for s in SCENARIOS if s["id"] == "russe-hebreu")
    tout_hebreu = "".join(c for c in ev.transcription(s) if not "Ѐ" <= c <= "ӿ")
    m = ev.mesurer_son(s, {"transcription": tout_hebreu, "secondes_whisper": [1.0], "duree_s": 60.0, "alertes": []})
    assert m["alphabets"]["ru"][0] > 0.2 and m["alphabets"]["ru"][1] == 0  # le russe a disparu


def test_sound_report_in_plain_french():
    ecoute = {"id": "mini", "transcription": ev.transcription(MINI), "secondes_whisper": [3.0], "duree_s": 90.0,
              "alertes": [], "tours": []}
    md = ev.rapport_son([{**ecoute, "mesures": ev.mesurer_son(MINI, ecoute)}])
    assert "mini" in md and "mots mal entendus" in md.lower() and "0 %" in md
    assert "Revenez dans une semaine" in md  # the whole transcript, to reread


# ---------- The eval with real audio (fake Claude server) ----------

def test_numbers_heard_by_whisper_are_not_numbers_invented_by_the_ai():
    """The note copies a number Whisper misheard: it is not the AI that invents it (Whisper measurement)."""
    res = {"notes": [point("symptome", "Fièvre à 35 depuis 3 jours", "fièvre à 35 depuis 3 jours")], "lu": 10,
           "compte_rendu": None, "juge": None, "erreurs": [], "alertes": []}
    assert any("jamais dit (35)" in x for x in ev.verifier(MINI, res))
    entendu = ev.transcription(MINI).replace("38.5", "35")
    assert not any("jamais dit" in x for x in ev.verifier(MINI, {**res, "transcription": entendu}))


def test_eval_with_real_sound_reads_what_whisper_wrote_and_the_judge_gets_both(claude):
    entendu = ev.transcription(MINI).replace("Bonjour", "Bonjours")
    n = len(entendu) - len(" Revenez dans une semaine.")
    ecoute = {"id": "mini", "transcription": entendu, "secondes_whisper": [2.0, 2.0, 2.0], "duree_s": 200.0,
              "alertes": [], "tours": [ev.Tour(30, 40, True, 30)._asdict(), ev.Tour(180, n, True, n)._asdict(),
                                       ev.Tour(200, len(entendu), False, len(ev.transcription(MINI)))._asdict()]}
    claude.replies += [points_json(), points_json(("medicament", "Acamol 500 mg 3 fois par jour", "Acamol 500 mg")),
                       compte_rendu_json(), juge_json()]
    res = ev.run(scenarios=[MINI], juge="claude-haiku-5-5", ecoutes={"mini": ecoute})
    d = res["details"][0]
    corps = [r["body"] for r in claude.requests]
    assert "Bonjours" in json.dumps(corps[0], ensure_ascii=False)  # the notes read the real transcript
    juge = json.loads(corps[3]["messages"][0]["content"])
    assert juge["transcription"] == entendu and juge["texte_dit"] == ev.transcription(MINI)
    assert "texte_dit" in corps[3]["system"]
    assert d["duree_parole_s"] == 200 and d["son"]["mots_mal_entendus"] > 0
    assert "Whisper" in ev.to_markdown(res)


# ---------- The real Windows voice (only where it exists) ----------

@pytest.mark.skipif(sys.platform != "win32", reason="voix de synthèse de Windows")
def test_windows_voices_really_speak_hebrew_and_russian(tmp_path):
    if not {"Microsoft Asaf", "Microsoft Irina"} <= son.voix_installees():
        pytest.skip("voix hébraïque ou russe absente")
    a, b = tmp_path / "he.wav", tmp_path / "ru.wav"
    son.synthetiser([(son.ssml("לחץ דם 128 על 78.", "he", M), a), (son.ssml("Нет, сознание не теряла.", "ru", P), b)])
    for f in (a, b):
        audio = son.lire(f)
        assert len(audio) / son.TAUX > 0.8 and np.abs(audio).max() > 0.05


# ---------- Comparing Whisper models (13.1f1d) ----------

def test_whisper_model_is_chosen_for_the_run_then_restored(monkeypatch):
    from app.config import get_settings
    s = get_settings()
    avant, avant_hebreu = s.whisper_model, s.whisper_model_hebreu
    monkeypatch.setattr(llm.transcription, "_modeles_whisper", {"small": object()})  # model already loaded: it must be reloaded
    with ev.choisir_whisper("ivrit-ai/whisper-large-v3-turbo-ct2", "") as choix:
        assert choix == ("ivrit-ai/whisper-large-v3-turbo-ct2", "")
        assert s.whisper_model == "ivrit-ai/whisper-large-v3-turbo-ct2" and s.whisper_model_hebreu == ""
        assert llm.transcription._modeles_whisper == {}
    assert (s.whisper_model, s.whisper_model_hebreu) == (avant, avant_hebreu) and llm.transcription._modeles_whisper == {}
    with ev.choisir_whisper(None, None) as choix:  # nothing requested: the settings
        assert choix == (avant, avant_hebreu)
    assert ev.fichier_son("ivrit-ai/whisper-large-v3-turbo-ct2").name == "ecoute_son_ivrit-ai-whisper-large-v3-turbo-ct2.json"
    # 13.1f1e1: the language recognised passage by passage is part of the name (earlier listenings are not overwritten).
    assert ev.etiquette_son("small") == "small + langue faster-whisper-base"
    assert ev.fichier_son(ev.etiquette_son("small")).name == "ecoute_son_small-langue-faster-whisper-base.json"
    # 13.1f1e2: the model for Hebrew passages too.
    assert (ev.etiquette_son("deepdml/faster-whisper-large-v3-turbo-ct2", "ivrit-ai/whisper-large-v3-turbo-ct2")
            == "deepdml/faster-whisper-large-v3-turbo-ct2 + hébreu ivrit-ai/whisper-large-v3-turbo-ct2 + langue "
               "faster-whisper-base")


def test_peak_memory_of_the_process_is_measured():
    assert 10 < ev.memoire_max_mo() < 100_000


def test_facts_heard_word_for_word_and_letters_of_a_language_never_spoken():
    entendu = ev.transcription(MINI).replace("Acamol 500 mg", "a comal 500 mg")
    m = ev.mesurer_son(MINI, {"transcription": entendu, "secondes_whisper": [1.0], "duree_s": 60.0, "alertes": []})
    assert m["faits_entendus"] == ["fievre", "suivi"] and m["alphabet_etranger"] == 0
    s = next(s for s in SCENARIOS if s["id"] == "russe-hebreu")
    arabe = ev.transcription(s).replace("להפסיק את הנורווסק מהיום", "لفسيكة نوفسك مهيوم")
    m = ev.mesurer_son(s, {"transcription": arabe, "secondes_whisper": [1.0], "duree_s": 60.0, "alertes": []})
    assert m["alphabet_etranger"] > 0  # Hebrew written in Arabic letters: Arabic is never spoken here


def test_models_are_compared_side_by_side_from_their_saved_listenings():
    dit = ev.transcription(MINI)
    def ecoute(texte, secondes):
        return {"id": "mini", "transcription": texte, "secondes_whisper": secondes, "duree_s": 120.0, "alertes": [],
                "tours": []}
    resultats = [{"whisper": "small", "ecoutes": [ecoute(dit.replace("Acamol", "a comal"), [10.0, 45.0])]},
                 {"whisper": "ivrit-ai/whisper-large-v3-turbo-ct2", "ecoutes": [ecoute(dit, [20.0, 25.0])]}]
    md = ev.comparer(resultats, [MINI])
    lignes = [x for x in md.splitlines() if x.startswith(("| small", "| ivrit"))]
    assert len(lignes) == 4  # one row per model in the overall table AND in the per-scenario one
    ensemble = {x.split("|")[1].strip(): x for x in lignes[:2]}
    assert "❌" in ensemble["small"] and "✅" in ensemble["ivrit-ai/whisper-large-v3-turbo-ct2"]  # tour de 45 s
    assert "0 %" in ensemble["ivrit-ai/whisper-large-v3-turbo-ct2"] and "2/3" in ensemble["small"]


def test_drugs_of_whisper_vocabulary_are_counted_well_written_or_never_said():
    """13.1f1e3: the list of drugs given to Whisper must help it write them correctly, and never make it write one that
    nobody said (instruction copied on unclear audio = invented drug)."""
    entendu = ev.transcription(MINI).replace("Acamol", "a comal") + " Norvasc."
    m = ev.mesurer_son(MINI, {"transcription": entendu, "secondes_whisper": [1.0], "duree_s": 60.0, "alertes": []})
    assert m["medicaments_dits"] == ["acamol"] and m["medicaments_ecrits"] == []
    assert m["medicaments_en_trop"] == ["norvasc"]
    ecoute = {"id": "mini", "transcription": entendu, "secondes_whisper": [1.0], "duree_s": 60.0, "alertes": [],
              "tours": []}
    assert "Médicaments de la liste : 0/1 bien écrits ; écrits sans avoir été dits : norvasc" in ev.rapport_son(
        [{**ecoute, "mesures": m}])
    md = ev.comparer([{"whisper": "turbo", "ecoutes": [ecoute]}], [MINI])
    assert "0/1 · 1" in next(x for x in md.splitlines() if x.startswith("| turbo"))


def test_delay_behind_live_accumulates_only_when_whisper_is_slower_than_the_packets():
    """13.1f1e4: a 30 s chunk every 30 s, one round at a time. A 43 s round only puts 13 s of delay on the next (caught up
    if it is fast); rounds always > 30 s make the delay grow the whole hour."""
    assert ev.retards([20, 43, 20, 25]) == [20, 43, 33, 28]
    assert ev.retards([35] * 10)[-1] == 80  # 5 s perdues par paquet : le retard grandit
    m = ev.mesurer_son(MINI, {"transcription": ev.transcription(MINI), "secondes_whisper": [20.0, 43.0, 20.0],
                              "duree_s": 90.0, "alertes": []})
    assert m["retard_max_s"] == 43 and m["retard_fin_s"] == 33
    ecoute = {"id": "mini", "transcription": ev.transcription(MINI), "secondes_whisper": [20.0, 43.0, 20.0],
              "duree_s": 90.0, "alertes": [], "tours": []}
    assert "Retard sur le direct : au plus 43 s, à la fin 33 s" in ev.rapport_son([{**ecoute, "mesures": m}])
    md = ev.comparer([{"whisper": "turbo", "ecoutes": [ecoute]}], [MINI])
    assert "43 s · 33 s" in next(x for x in md.splitlines() if x.startswith("| turbo"))
