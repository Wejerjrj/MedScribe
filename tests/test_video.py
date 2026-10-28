"""Montage de la vidéo de présentation (21.1) : voix off au lieu des sous-titres, musique sous la voix, zooms.

Rien ici ne lance Chrome ni n'appelle la voix en ligne : seulement les calculs du montage.
"""

import inspect
import re

import numpy as np

from tools import video

PLEIN = (0, 0, video.LARGEUR, video.HAUTEUR)
TAUX = video.TAUX_AUDIO


# ---------- Voix off ----------

def test_the_subtitles_are_gone():
    assert "sous-titre" not in video.HABILLAGE and "SousTitre" not in video.HABILLAGE
    assert "sous_titre" not in inspect.getsource(video)


def test_every_line_is_spoken_once_and_every_spoken_line_is_written():
    dites = re.findall(r'\.voix\("([a-z_]+)"', inspect.getsource(video.scenario))
    assert sorted(dites) == sorted(video.NARRATION)
    assert len(dites) == len(set(dites))


def test_the_voice_reads_only_hebrew():
    # Hila lit mal l'alphabet latin : « MedScribe », « JARVIS », « PDF » s'écrivent en hébreu.
    for cle, texte in video.NARRATION.items():
        assert re.search(r"[א-ת]", texte), cle
        assert not re.search(r"[A-Za-z]", texte), cle


def test_the_video_stays_short():
    # ~14 caractères hébreux par seconde de parole : la voix seule doit tenir sous 2 minutes.
    assert sum(len(t) for t in video.NARRATION.values()) / 14 < 120


def test_each_line_is_synthesized_once_then_read_from_the_cache(tmp_path, monkeypatch):
    appels = []

    def parler(texte, chemin):
        appels.append(texte)
        chemin.write_bytes(b"mp3")

    monkeypatch.setattr(video, "_parler", parler)
    lignes = {"a": "שלום", "b": "תודה"}
    premiers = video.synthetiser(lignes, tmp_path)
    seconds = video.synthetiser(lignes, tmp_path)
    assert appels == ["שלום", "תודה"]
    assert premiers == seconds and all(p.read_bytes() == b"mp3" for p in premiers.values())


def test_a_changed_line_is_synthesized_again(tmp_path, monkeypatch):
    appels = []
    monkeypatch.setattr(video, "_parler", lambda texte, chemin: (appels.append(texte), chemin.write_bytes(b"x")))
    video.synthetiser({"a": "שלום"}, tmp_path)
    video.synthetiser({"a": "שלום לכם"}, tmp_path)
    assert appels == ["שלום", "שלום לכם"]


# ---------- Son : voix posée à son instant, musique qui s'efface sous elle ----------

def test_the_voice_lands_at_its_moment_and_the_music_steps_back_under_it():
    voix = np.full(TAUX, 0.5, dtype=np.float32)  # 1 s
    musique = np.full(5 * TAUX, 0.2, dtype=np.float32)
    piste = video.mixer(5.0, [(2.0, voix)], musique)
    assert len(piste) == 5 * TAUX
    assert abs(piste[int(0.5 * TAUX)] - 0.2) < 1e-4  # loin de la voix : musique pleine
    assert abs(piste[int(2.5 * TAUX)] - (0.5 + 0.2 * video.MUSIQUE_SOUS_VOIX)) < 1e-3


def test_a_voice_running_past_the_end_is_cut_not_crashing():
    piste = video.mixer(1.0, [(0.5, np.full(TAUX, 0.3, dtype=np.float32))], np.zeros(TAUX, dtype=np.float32))
    assert len(piste) == TAUX


def test_the_mix_never_clips():
    voix = np.full(TAUX, 0.9, dtype=np.float32)
    piste = video.mixer(2.0, [(0.0, voix), (0.2, voix)], np.full(2 * TAUX, 0.9, dtype=np.float32))
    assert np.abs(piste).max() <= 0.98


def test_the_music_fades_in_and_out_and_is_not_silent():
    son = video.musique(6.0)
    assert len(son) == 6 * TAUX and son.dtype == np.float32
    assert np.abs(son).max() <= 1
    assert np.abs(son[: TAUX // 100]).max() < 0.05 and np.abs(son[-TAUX // 100:]).max() < 0.05
    assert np.abs(son[2 * TAUX: 4 * TAUX]).max() > 0.2


def test_lines_are_placed_on_the_video_clock():
    # Chrome date chaque image ; Python date le début de chaque phrase : même horloge, à l'écart près.
    assert video.placer([(105.0, "a"), (110.5, "b")], decalage=0.2, debut=100.0) == [(4.8, "a"), (10.3, "b")]


# ---------- Zooms ----------

def test_without_zoom_the_whole_screen_is_shown():
    assert video.cadrage(3.0, []) == PLEIN


def test_a_zoom_frames_its_target_and_stays_inside_the_screen():
    coin = (2.0, 6.0, (1500, 820, 100, 50), 2.0)  # cible dans le coin en bas à droite
    assert video.cadrage(4.0, [coin]) == (800, 450, 1600, 900)
    centre = (2.0, 6.0, (700, 400, 200, 100), 2.0)
    assert video.cadrage(4.0, [centre]) == (400, 225, 1200, 675)


def test_a_zoom_comes_in_and_goes_out_smoothly():
    zoom = (2.0, 6.0, (700, 400, 200, 100), 2.0)
    assert video.cadrage(1.9, [zoom]) == PLEIN
    x0, _, x1, _ = video.cadrage(2.0 + video.TRANSITION / 2, [zoom])
    assert 800 < x1 - x0 < 1600
    assert video.cadrage(6.0 + video.TRANSITION + 0.01, [zoom]) == PLEIN
    x0, _, x1, _ = video.cadrage(6.0 + video.TRANSITION / 2, [zoom])
    assert 800 < x1 - x0 < 1600
