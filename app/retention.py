"""Retention and erasing (step 14.4b). The access log has its own (`audit.purger`); so do abandoned live listenings
(`flux.purger_abandonnes`, 14.3c). Here: the encrypted audio waiting for the worker in `AUDIO_TMP_DIR` that nobody
picked up (worker stopped in the middle of an analysis, seen in 14.3f2)."""

import logging
import os
import time

log = logging.getLogger("medscribe.retention")

# An analysis lasts at most `AUDIO_PROCESSING_TIMEOUT_MINUTES` (60) before being set to error: 24 h is plenty.
AUDIO_ORPHELIN_HEURES = 24


def purger_audio_orphelin(dossier: str | None) -> int:
    """Erases the `.audio` files older than 24 h from the folder shared by the API and the worker. Returns their number. A
    file that cannot be erased does not block the others. The log contains only numbers (never a file name)."""
    if not dossier or not os.path.isdir(dossier):
        return 0
    limite = time.time() - AUDIO_ORPHELIN_HEURES * 3600
    n = echecs = 0
    for nom in os.listdir(dossier):
        chemin = os.path.join(dossier, nom)
        if not nom.endswith(".audio") or not os.path.isfile(chemin):
            continue
        try:
            if os.path.getmtime(chemin) < limite:
                os.remove(chemin)
                n += 1
        except OSError:
            echecs += 1
    if n or echecs:
        log.info("Audio en attente oublié : %d effacé(s), %d impossible(s) à effacer", n, echecs)
    return n
