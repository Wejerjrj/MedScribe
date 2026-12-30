"""Step 14.3f: no text coming from the data in the logs of the server, the worker and the tools.

An exception's message can contain health data (a value refused by Pydantic, a key missing from a dictionary, an unreadable
AI answer...). So each log line keeps the type of the exceptions and the place in the code (file, line, function), never
their message. The request address written by uvicorn loses its parameters (`/api/patients?q=Cohen` → `/api/patients`): a
search for a name or an Israeli ID no longer appears there.

Installed once for the whole process by `app/__init__.py` (the `logging` record factory): it applies to every log, whatever
handlers uvicorn, Celery or pytest add afterwards.
"""

import logging
import re
import traceback

_installe = False


def _nom(exc: BaseException) -> str:
    return type(exc).__qualname__


def trace_sans_message(exc: BaseException) -> str:
    """Call stack of the exception and of those that caused it, with their type but without their message."""
    chaine, vues = [], set()
    while exc is not None and id(exc) not in vues:
        vues.add(id(exc))
        chaine.append(exc)
        exc = exc.__cause__ or (None if exc.__suppress_context__ else exc.__context__)
    parties = []
    for exc in reversed(chaine):
        if parties:
            parties.append("\nThe above exception was the direct cause of the following exception:\n\n")
        parties.append("Traceback (most recent call last):\n")
        parties.extend(traceback.format_list(traceback.extract_tb(exc.__traceback__)))
        parties.append(f"{type(exc).__module__}.{_nom(exc)} (message hidden)\n")
    return "".join(parties).rstrip("\n")


# Links to a PDF (16.5e3), appointment request and cancellation link (16.7c).
_JETONS = re.compile(r"(/document/|/rdv/annuler/|/rdv-annulation/|/demandes/|/patient/|/api/public/patient/)[^/?#\s]+")


def masquer_jetons(chemin: str) -> str:
    """"/document/<token>" → "/document/…": a token (link to a PDF, appointment request or cancellation) gives power to
    whoever reads it."""
    return _JETONS.sub(r"\1…", chemin)


def _nettoyer(record: logging.LogRecord) -> None:
    if isinstance(record.msg, BaseException):
        record.msg = _nom(record.msg)
    if record.exc_info and record.exc_info[1] is not None:
        record.exc_text = trace_sans_message(record.exc_info[1])  # the Formatter no longer calls formatException
    args = record.args
    if isinstance(args, dict):
        if record.name == "celery.app.trace" and "exc" in args:
            # Failure of a task: Celery writes the exception's repr and its stack as text. Changed in place: the same
            # dictionary is also attached to the record (`extra={"data": ...}`).
            exc = record.exc_info[1] if record.exc_info and record.exc_info[1] is not None else None
            args["exc"] = _nom(exc) if exc is not None else str(args["exc"]).split("(", 1)[0]
            args["traceback"] = ""
        if any(isinstance(v, BaseException) for v in args.values()):
            record.args = {k: _nom(v) if isinstance(v, BaseException) else v for k, v in args.items()}
    elif isinstance(args, tuple):
        args = tuple(_nom(a) if isinstance(a, BaseException) else a for a in args)
        if record.name == "uvicorn.access" and len(args) >= 3 and isinstance(args[2], str):
            args = (*args[:2], masquer_jetons(args[2].split("?", 1)[0]), *args[3:])  # client, method, path?..
        record.args = args


def proteger() -> None:
    """Installs the cleaning of each log record (only once per process)."""
    global _installe
    if _installe:
        return
    fabrique = logging.getLogRecordFactory()

    def fabrique_protegee(*args, **kwargs) -> logging.LogRecord:
        record = fabrique(*args, **kwargs)
        try:
            _nettoyer(record)
        except Exception:  # when in doubt, nothing of the content: the line keeps only its origin
            record.msg, record.args, record.exc_info, record.exc_text = "(log line hidden)", (), None, None
        return record

    logging.setLogRecordFactory(fabrique_protegee)
    _installe = True
