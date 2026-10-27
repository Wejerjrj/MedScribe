"""Transcription locale par Whisper : modèles (général, hébreu, langue), vocabulaire, phrases inventées retirées, langue
de chaque passage."""

import logging
import threading
from typing import BinaryIO, NamedTuple

from app.config import get_settings
from app.i18n import t as traduire
from app.llm.client import LLMError
from app.llm.contexte import _norm

log = logging.getLogger("medscribe.llm")


# Mots donnés à Whisper avant chaque passage, dans la langue où il est transcrit (étape 13.1f1e3 ; avant : en hébreu
# seulement) : mots d'une consultation et 14 marques courantes en Israël, du registre du ministère de la Santé (arabe
# et russe : les mêmes, écrites comme on les dit). Whisper les lit comme « le texte d'avant » : ils l'aident à écrire
# « Acamol » plutôt que « a comal ». Jamais de chiffre (recopié sur un son peu clair, ce serait une tension ou une dose
# inventée) ; écrits dans l'alphabet de la langue ; au plus `JETONS_CONSIGNE_MAX` jetons (faster-whisper ne garde que
# la fin d'une consigne plus longue). Tests : tests/test_vocabulaire_whisper.py.
JETONS_CONSIGNE_MAX = 223


MEDICAMENTS_WHISPER = {
    "he": ("אקמול", "נורופן", "אופטלגין", "מוקסיפן", "אוגמנטין", "אזניל", "ונטולין", "קונקור", "נורווסק", "ליפיטור",
           "ג׳ארדיאנס", "אלטרוקסין", "מיקרופירין", "אומפרדקס"),
    "ar": ("أكامول", "نوروفين", "أوبتالجين", "موكسيبن", "أوغمنتين", "أزينيل", "فنتولين", "كونكور", "نورفاسك", "ليبيتور",
           "جارديانس", "إلتروكسين", "ميكروبيرين", "أوميبرادكس"),
    "ru": ("Акамол", "Нурофен", "Оптальгин", "Моксипен", "Аугментин", "Азенил", "Вентолин", "Конкор", "Норваск",
           "Липитор", "Джардинс", "Эльтроксин", "Микропирин", "Омепрадекс"),
    **dict.fromkeys(("en", "fr", "es"), ("Acamol", "Nurofen", "Optalgin", "Moxypen", "Augmentin", "Azenil", "Ventolin",
                                        "Concor", "Norvasc", "Lipitor", "Jardiance", "Eltroxin", "Micropirin",
                                        "Omepradex")),
}


_MOTS_DE_CONSULTATION = {
    "he": "ביקור אצל רופא המשפחה. לחץ דם, דופק, חום, אק״ג, ספירת דם, משטח גרון, אנטיביוטיקה, מ״ג, כדור, סירופ. "
          "אני משתעל, מקיא, כואב לי, יש לי חום, שלשול.",
    "ar": "زيارة عند طبيب العائلة. ضغط الدم، النبض، حرارة، تخطيط قلب، فحص دم، مضاد حيوي، ملغ، حبة، سيروب.",
    "en": "Family doctor visit in Israel. Blood pressure, pulse, fever, ECG, blood count, urine culture, antibiotics, "
          "mg, tablet, syrup.",
    "ru": "Приём у семейного врача. Давление, пульс, температура, ЭКГ, анализ крови, антибиотик, мг, таблетка, сироп.",
    "fr": "Consultation chez le médecin de famille. Tension, pouls, fièvre, ECG, prise de sang, antibiotique, mg, "
          "comprimé, sirop.",
    "es": "Consulta con el médico de familia. Presión arterial, pulso, fiebre, ECG, análisis de sangre, antibiótico, "
          "mg, comprimido, jarabe.",
}


VOCABULAIRE_WHISPER = {lg: f"{phrase} {('، ' if lg == 'ar' else ', ').join(MEDICAMENTS_WHISPER[lg])}."
                       for lg, phrase in _MOTS_DE_CONSULTATION.items()}


_modeles_whisper: dict = {}  # nom → WhisperModel, chargé une seule fois (jusqu'à 3 en mémoire, 13.1f1e2)


_whisper_lock = threading.Lock()


_inference_lock = threading.Lock()


# Nouvelles tentatives de Whisper sur une fenêtre de 30 s mal sortie (texte répété, peu sûr) : faster-whisper en
# fait jusqu'à 5 de plus (températures 0,2 à 1), chacune aussi longue que la première → un paquet de 30 s pouvait
# prendre 48 à 68 s (13.1f1c). Au plus UNE nouvelle tentative (13.1f1e2).
WHISPER_TEMPERATURES = (0.0, 0.4)


def _charger_whisper(nom: str):
    with _whisper_lock:
        if nom not in _modeles_whisper:
            from faster_whisper import WhisperModel
            s = get_settings()
            log.info("Chargement du modèle Faster-Whisper '%s' (%s, %s, %d cœurs)...", nom, s.whisper_device,
                     s.whisper_compute_type, s.whisper_cpu_threads)
            _modeles_whisper[nom] = WhisperModel(nom, device=s.whisper_device, compute_type=s.whisper_compute_type,
                                                 cpu_threads=s.whisper_cpu_threads)
    return _modeles_whisper[nom]


def modele_whisper(langue: str | None) -> str:
    """Le modèle qui transcrit cette langue : ivrit.ai pour l'hébreu (s'il est réglé), le modèle général sinon."""
    s = get_settings()
    return s.whisper_model_hebreu.strip() if langue == "he" and s.whisper_model_hebreu.strip() else s.whisper_model


def precharger_whisper() -> None:
    """Charge tous les modèles des réglages (worker qui démarre, étape 13.1f1e4) : le premier paquet de la première
    consultation ne paie pas leur chargement."""
    from app.modeles import necessaires

    for nom in necessaires():
        _charger_whisper(nom)


def _get_whisper(langue: str | None = None):
    return _charger_whisper(modele_whisper(langue))


def _get_whisper_langue():
    """Petit modèle qui ne sert qu'à reconnaître la langue de chaque passage (étape 13.1f1e1 : `base`, 0,9 s par
    passage sur le PC du propriétaire, contre 12 s pour turbo)."""
    return _charger_whisper(get_settings().whisper_model_langue)


class Transcription(NamedTuple):
    texte: str
    langue: str | None
    probabilite: float  # confiance de Whisper dans la langue détectée (1 si elle est imposée par la configuration)
    mots: tuple = ()  # (début s, fin s, mot) si demandés : pour remettre chaque mot à la place de son passage


# Phrases que Whisper invente (étape 13.1f1e3). Vu le 19/10 sur le vrai son : quand la dernière fenêtre de 30 s d'un
# morceau ne contient presque plus de son, Whisper y écrit une phrase de ses données d'apprentissage (« אדוני
# היושב-ראש, חבריי חברי הכנסת » : ivrit.ai a appris sur les débats de la Knesset ; « اشتركوا في القناة » : « abonnez-
# vous à la chaîne ») et la fait durer bien APRÈS la fin du son (34,6 s pour 30,8 s ; 69,8 s pour 40 s), alors que
# les vrais segments finissent tous avant (au plus 0,1 s après). S'y ajoutent les fins de vidéos et génériques de
# sous-titres connus de Whisper, retirés seulement quand ils forment un segment ENTIER.
MARGE_FIN_S = 0.5


PHRASES_INVENTEES = frozenset(_norm(p) for p in (
    "Thank you for watching", "Thanks for watching", "Please subscribe", "Subtitles by the Amara.org community",
    "Sous-titres réalisés par la communauté d'Amara.org", "Merci d'avoir regardé cette vidéo",
    "Subtítulos realizados por la comunidad de Amara.org", "Gracias por ver el video",
    "Субтитры сделал DimaTorzok", "Субтитры создавал DimaTorzok", "Продолжение следует", "Спасибо за просмотр",
    "اشتركوا في القناة", "شكرا للمشاهدة", "ترجمة نانسي قنقر",
    "תודה שצפיתם", "תודה רבה שצפיתם", "אדוני היושב-ראש, חבריי חברי הכנסת", "אדוני היושב-ראש, חברי הכנסת",
))


def _invente(segment, duree: float | None) -> bool:
    if duree is not None and segment.end > duree + MARGE_FIN_S:
        log.info("Segment de Whisper retiré : il finit après la fin du son.")  # jamais le texte (données de santé)
        return True
    if _norm(segment.text) in PHRASES_INVENTEES:
        log.info("Segment de Whisper retiré : phrase inventée connue.")
        return True
    return False


def _whisper(source, langue: str | None = None, mots: bool = False):
    """Whisper EN LOCAL sur un fichier ou un audio déjà décodé (16 kHz) ; rien ne quitte la machine. Un seul calcul à
    la fois (`_inference_lock`). `langue` : imposée (sinon celle de la configuration, sinon détectée)."""
    settings = get_settings()
    language = langue or settings.whisper_language.strip() or None
    try:
        model = _get_whisper(language)
    except Exception as e:
        log.exception("Chargement de Whisper impossible.")
        raise LLMError(traduire("serveur.whisper_indisponible"), status=503) from e

    prompt = settings.whisper_initial_prompt.strip() or VOCABULAIRE_WHISPER.get(language)
    try:
        with _inference_lock:
            segments, info = model.transcribe(
                source,
                beam_size=5,
                language=language,
                initial_prompt=prompt,
                temperature=WHISPER_TEMPERATURES,
                condition_on_previous_text=False,
                vad_filter=True,
                word_timestamps=mots,  # +2 % de temps seulement (mesuré le 19/10)
            )
            segments = [seg for seg in segments if not _invente(seg, getattr(info, "duration", None))]
            text = " ".join(seg.text.strip() for seg in segments).strip()
            horodates = tuple((float(w.start), float(w.end), w.word) for seg in segments for w in (seg.words or ())
                              ) if mots else ()
    except Exception as e:
        log.exception("La transcription locale a échoué.")
        raise LLMError(traduire("serveur.audio_illisible"), status=422) from e
    return text, info, horodates


# Fichier entier (13.1f1e2) : la langue la plus probable des 30 premières secondes, si elle l'est à au moins 50 %, est
# imposée (l'hébreu va alors au modèle hébreu, et chaque langue reçoit ses mots médicaux : 13.1f1e3) ; sinon le modèle
# général reconnaît la langue lui-même, sans liste de mots (ivrit.ai écrirait de l'arabe en lettres hébraïques).
SEUIL_LANGUE_FICHIER = 0.5


def _lire_fichier_audio(path: str | BinaryIO):
    from faster_whisper import decode_audio
    return decode_audio(path)


def transcrire(path: str | BinaryIO) -> str:
    """Texte d'un fichier audio (consultation envoyée en un seul fichier, dictée à Jarvis), donné par son chemin ou
    déjà en mémoire (14.3f2 : jamais en clair sur le disque). Avec deux modèles, la langue est d'abord reconnue par le
    petit modèle de langue pour choisir celui qui transcrit (UNE langue pour tout le fichier)."""
    s = get_settings()
    if s.llm_backend == "stub":
        return "[Mode démo] Ouvre l'agenda."
    log.info("Début de la transcription locale avec Faster-Whisper...")
    source, langue = path, None
    if s.whisper_model_hebreu.strip() and not s.whisper_language.strip():
        try:
            source = _lire_fichier_audio(path)
        except Exception as e:
            log.exception("Fichier audio illisible.")
            raise LLMError(traduire("serveur.audio_illisible"), status=422) from e
        try:
            probas = langues_probables(source)
        except LLMError:
            probas = {}  # modèle de langue absent : le modèle général reconnaît la langue lui-même
        if probas and probas[(sure := max(probas, key=probas.get))] >= SEUIL_LANGUE_FICHIER:
            langue = sure
    text, info, _ = _whisper(source, langue)
    log.info("Langue de l'audio : %s", info.language)
    log.info("Transcription terminée : %d caractères extraits.", len(text))
    return text


def transcrire_audio(audio, langue: str | None = None, mots: bool = False) -> Transcription:
    """Morceau d'une consultation écoutée en direct (étape 13.1b, app/flux.py), déjà décodé, dans la `langue`
    reconnue passage par passage (13.1f1e1) ; `mots` : chaque mot avec ses horaires dans ce morceau."""
    text, info, horodates = _whisper(audio, langue, mots)
    return Transcription(text, info.language, info.language_probability, horodates)


def langues_probables(audio) -> dict[str, float]:
    """Probabilité de chaque langue pour UN passage (audio 16 kHz), par le petit modèle de langue. Whisper lit
    toujours une fenêtre de 30 s : le passage est complété par du silence (ou coupé à 30 s)."""
    try:
        model = _get_whisper_langue()
    except Exception as e:
        log.exception("Chargement du modèle de langue impossible.")
        raise LLMError(traduire("serveur.whisper_indisponible"), status=503) from e
    import numpy as np

    try:
        with _inference_lock:
            fenetre = model.feature_extractor.nb_max_frames
            traits = model.feature_extractor(audio)[:, :fenetre]
            traits = np.pad(traits, ((0, 0), (0, fenetre - traits.shape[-1])))
            resultats = model.model.detect_language(model.encode(traits))[0]
    except Exception as e:
        log.exception("La reconnaissance de la langue a échoué.")
        raise LLMError(traduire("serveur.audio_illisible"), status=422) from e
    return {jeton[2:-2]: float(p) for jeton, p in resultats}  # « <|he|> » → « he »
