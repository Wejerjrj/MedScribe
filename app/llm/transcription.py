"""Local transcription with Whisper: models (general, Hebrew, language), vocabulary, invented sentences removed, language
of each passage."""

import logging
import threading
from typing import BinaryIO, NamedTuple

from app.config import get_settings
from app.i18n import t as traduire
from app.llm.client import LLMError
from app.llm.contexte import _norm

log = logging.getLogger("medscribe.llm")


# Words given to Whisper before each passage, in the language it is transcribed in (step 13.1f1e3; before: in Hebrew only):
# words of a consultation and 14 brands common in Israel, from the Ministry of Health registry (Arabic and Russian: the same
# ones, written as they are said). Whisper reads them as "the text before": they help it write "Acamol" rather than "a
# comal". Never a digit (copied onto an unclear sound, it would be an invented blood pressure or dose); written in the
# language's alphabet; at most `JETONS_CONSIGNE_MAX` tokens (faster-whisper keeps only the end of a longer prompt). Tests:
# tests/test_vocabulaire_whisper.py.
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


_modeles_whisper: dict = {}  # name → WhisperModel, loaded only once (up to 3 in memory, 13.1f1e2)


_whisper_lock = threading.Lock()


_inference_lock = threading.Lock()


# Whisper's new attempts on a 30 s window that came out badly (repeated text, low confidence): faster-whisper makes up to 5
# more (temperatures 0.2 to 1), each as long as the first → a 30 s chunk could take 48 to 68 s (13.1f1c). At most ONE new
# attempt (13.1f1e2).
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
    """The model that transcribes this language: ivrit.ai for Hebrew (if set), the general model otherwise."""
    s = get_settings()
    return s.whisper_model_hebreu.strip() if langue == "he" and s.whisper_model_hebreu.strip() else s.whisper_model


def precharger_whisper() -> None:
    """Loads every model in the settings (worker starting, step 13.1f1e4): the first chunk of the first consultation does
    not pay for loading them."""
    from app.modeles import necessaires

    for nom in necessaires():
        _charger_whisper(nom)


def _get_whisper(langue: str | None = None):
    return _charger_whisper(modele_whisper(langue))


def _get_whisper_langue():
    """Small model used only to recognise the language of each passage (step 13.1f1e1: `base`, 0.9 s per passage on the
    owner's laptop, against 12 s for turbo)."""
    return _charger_whisper(get_settings().whisper_model_langue)


class Transcription(NamedTuple):
    texte: str
    langue: str | None
    probabilite: float  # Whisper's confidence in the detected language (1 if it is forced by the configuration)
    mots: tuple = ()  # (start s, end s, word) if requested: to put each word back in the place of its passage


# Sentences that Whisper invents (step 13.1f1e3). Seen on 19/10 on real sound: when the last 30 s window of a piece holds
# almost no sound, Whisper writes a sentence from its training data there ("אדוני היושב-ראש, חבריי חברי הכנסת": ivrit.ai was
# trained on Knesset debates; "اشتركوا في القناة": "subscribe to the channel") and makes it last well AFTER the end of the
# sound (34.6 s for 30.8 s; 69.8 s for 40 s), whereas the real segments all end before (at most 0.1 s after). On top of these
# come the video endings and subtitle credits known to Whisper, removed only when they form a WHOLE segment.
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
        log.info("Segment de Whisper retiré : il finit après la fin du son.")  # never the text (health data)
        return True
    if _norm(segment.text) in PHRASES_INVENTEES:
        log.info("Segment de Whisper retiré : phrase inventée connue.")
        return True
    return False


def _whisper(source, langue: str | None = None, mots: bool = False):
    """Whisper RUNNING LOCALLY on a file or on audio already decoded (16 kHz); nothing leaves the machine. Only one
    computation at a time (`_inference_lock`). `langue`: forced (otherwise the configuration's, otherwise detected)."""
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
                word_timestamps=mots,  # only +2% of time (measured on 19/10)
            )
            segments = [seg for seg in segments if not _invente(seg, getattr(info, "duration", None))]
            text = " ".join(seg.text.strip() for seg in segments).strip()
            horodates = tuple((float(w.start), float(w.end), w.word) for seg in segments for w in (seg.words or ())
                              ) if mots else ()
    except Exception as e:
        log.exception("La transcription locale a échoué.")
        raise LLMError(traduire("serveur.audio_illisible"), status=422) from e
    return text, info, horodates


# Whole file (13.1f1e2): the most likely language of the first 30 seconds, if it is at least 50% likely, is forced (Hebrew
# then goes to the Hebrew model, and each language receives its medical words: 13.1f1e3); otherwise the general model
# recognises the language itself, without a word list (ivrit.ai would write Arabic in Hebrew letters).
SEUIL_LANGUE_FICHIER = 0.5


def _lire_fichier_audio(path: str | BinaryIO):
    from faster_whisper import decode_audio
    return decode_audio(path)


def transcrire(path: str | BinaryIO) -> str:
    """Text of an audio file (a consultation sent as a single file, a dictation to Jarvis), given by its path or already
    in memory (14.3f2: never in clear text on disk). With two models, the language is first recognised by the small
    language model to choose the one that transcribes (ONE language for the whole file)."""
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
            probas = {}  # language model missing: the general model recognises the language itself
        if probas and probas[(sure := max(probas, key=probas.get))] >= SEUIL_LANGUE_FICHIER:
            langue = sure
    text, info, _ = _whisper(source, langue)
    log.info("Langue de l'audio : %s", info.language)
    log.info("Transcription terminée : %d caractères extraits.", len(text))
    return text


def transcrire_audio(audio, langue: str | None = None, mots: bool = False) -> Transcription:
    """A piece of a consultation listened to live (step 13.1b, app/flux.py), already decoded, in the `langue` recognised
    passage by passage (13.1f1e1); `mots`: each word with its timings in this piece."""
    text, info, horodates = _whisper(audio, langue, mots)
    return Transcription(text, info.language, info.language_probability, horodates)


def langues_probables(audio) -> dict[str, float]:
    """Probability of each language for ONE passage (16 kHz audio), by the small language model. Whisper always reads a 30
    s window: the passage is padded with silence (or cut at 30 s)."""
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
