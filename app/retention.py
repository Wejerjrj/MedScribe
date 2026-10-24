"""Conservation et effacement (étape 14.4b). Le journal des accès a le sien (`audit.purger`) ; les écoutes en direct
abandonnées aussi (`flux.purger_abandonnes`, 14.3c). Ici : l'audio chiffré qui attend le worker dans `AUDIO_TMP_DIR`
et que personne n'a repris (worker arrêté en pleine analyse, vu en 14.3f2)."""

import logging
import os
import time

log = logging.getLogger("medscribe.retention")

# Une analyse dure au plus `AUDIO_PROCESSING_TIMEOUT_MINUTES` (60) avant d'être passée en erreur : 24 h, c'est large.
AUDIO_ORPHELIN_HEURES = 24


def purger_audio_orphelin(dossier: str | None) -> int:
    """Efface les `.audio` de plus de 24 h du dossier partagé API / worker. Renvoie leur nombre. Un fichier qu'on ne
    peut pas effacer ne bloque pas les autres. Le journal ne contient que des nombres (jamais un nom de fichier)."""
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
