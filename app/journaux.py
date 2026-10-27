"""Étape 14.3f : aucun texte venu des données dans les journaux du serveur, du worker et des outils.

Le message d'une exception peut contenir des données de santé (valeur refusée par Pydantic, clé absente d'un
dictionnaire, réponse de l'IA illisible...). Chaque ligne du journal garde donc le type des exceptions et l'endroit
du code (fichier, ligne, fonction), jamais leur message. L'adresse des requêtes écrite par uvicorn perd ses
paramètres (`/api/patients?q=Cohen` → `/api/patients`) : la recherche d'un nom ou d'un ת״ז n'y apparaît plus.

Installé une fois pour tout le processus par `app/__init__.py` (fabrique des enregistrements de `logging`) : vaut
pour tous les journaux, quels que soient les gestionnaires posés ensuite par uvicorn, Celery ou pytest.
"""

import logging
import re
import traceback

_installe = False


def _nom(exc: BaseException) -> str:
    return type(exc).__qualname__


def trace_sans_message(exc: BaseException) -> str:
    """Pile d'appels de l'exception et de celles qui l'ont provoquée, avec leur type mais sans leur message."""
    chaine, vues = [], set()
    while exc is not None and id(exc) not in vues:
        vues.add(id(exc))
        chaine.append(exc)
        exc = exc.__cause__ or (None if exc.__suppress_context__ else exc.__context__)
    parties = []
    for exc in reversed(chaine):
        if parties:
            parties.append("\nL'exception ci-dessus a provoqué la suivante :\n\n")
        parties.append("Traceback (most recent call last):\n")
        parties.extend(traceback.format_list(traceback.extract_tb(exc.__traceback__)))
        parties.append(f"{type(exc).__module__}.{_nom(exc)} (message masqué)\n")
    return "".join(parties).rstrip("\n")


# Liens vers un PDF (16.5e3), demande de rendez-vous et lien d'annulation (16.7c).
_JETONS = re.compile(r"(/document/|/rdv/annuler/|/rdv-annulation/|/demandes/|/patient/|/api/public/patient/)[^/?#\s]+")


def masquer_jetons(chemin: str) -> str:
    """« /document/<jeton> » → « /document/… » : un jeton (lien vers un PDF, demande ou annulation de rendez-vous)
    donne un pouvoir à qui le lit."""
    return _JETONS.sub(r"\1…", chemin)


def _nettoyer(record: logging.LogRecord) -> None:
    if isinstance(record.msg, BaseException):
        record.msg = _nom(record.msg)
    if record.exc_info and record.exc_info[1] is not None:
        record.exc_text = trace_sans_message(record.exc_info[1])  # le Formatter n'appelle plus formatException
    args = record.args
    if isinstance(args, dict):
        if record.name == "celery.app.trace" and "exc" in args:
            # Échec d'une tâche : Celery écrit le repr de l'exception et sa pile en texte. Modifiés sur place : le
            # même dictionnaire est aussi joint à l'enregistrement (`extra={"data": ...}`).
            exc = record.exc_info[1] if record.exc_info and record.exc_info[1] is not None else None
            args["exc"] = _nom(exc) if exc is not None else str(args["exc"]).split("(", 1)[0]
            args["traceback"] = ""
        if any(isinstance(v, BaseException) for v in args.values()):
            record.args = {k: _nom(v) if isinstance(v, BaseException) else v for k, v in args.items()}
    elif isinstance(args, tuple):
        args = tuple(_nom(a) if isinstance(a, BaseException) else a for a in args)
        if record.name == "uvicorn.access" and len(args) >= 3 and isinstance(args[2], str):
            args = (*args[:2], masquer_jetons(args[2].split("?", 1)[0]), *args[3:])  # client, méthode, chemin ?..
        record.args = args


def proteger() -> None:
    """Installe le nettoyage de chaque enregistrement du journal (une seule fois par processus)."""
    global _installe
    if _installe:
        return
    fabrique = logging.getLogRecordFactory()

    def fabrique_protegee(*args, **kwargs) -> logging.LogRecord:
        record = fabrique(*args, **kwargs)
        try:
            _nettoyer(record)
        except Exception:  # dans le doute, rien du contenu : la ligne garde seulement son origine
            record.msg, record.args, record.exc_info, record.exc_text = "(ligne du journal masquée)", (), None, None
        return record

    logging.setLogRecordFactory(fabrique_protegee)
    _installe = True
