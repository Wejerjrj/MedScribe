"""Whisper models downloaded BEFORE the first recording (step 13.1f1e4).

The production settings (`WHISPER_MODEL` turbo, `WHISPER_MODEL_HEBREU` ivrit.ai, `WHISPER_MODEL_LANGUE` base) are ~3 GB.
Without this command, they were downloaded during the FIRST consultation (~10 min of waiting). In Docker, the `modeles`
service runs it at the first `docker compose up` (the API and the worker wait until it has succeeded); the following times,
everything is already in the volume and nothing goes through the network.

    python -m app.modeles
"""

import logging
import os
import sys

from faster_whisper.utils import download_model

from app.config import get_settings

log = logging.getLogger("medscribe.modeles")
POIDS = "model.bin"  # the weights of a CTranslate2 model (the rest weighs only a few MB)


def necessaires() -> list[str]:
    """The models in the settings, each once; none with the simulated AI (demo, tests)."""
    s = get_settings()
    if s.llm_backend == "stub":
        return []
    noms = (s.whisper_model, s.whisper_model_hebreu, s.whisper_model_langue)
    return list(dict.fromkeys(n.strip() for n in noms if n.strip()))


def telecharger() -> dict[str, str]:
    """{model: folder on disk}. A model already there is not downloaded again (nor checked online); a local folder given
    in the settings is taken as it is."""
    chemins = {}
    for nom in necessaires():
        if os.path.isdir(nom):
            chemins[nom] = nom
            continue
        if (present := _present(nom)) is not None:
            chemins[nom] = present
            log.info("Modèle déjà présent : %s", nom)
            continue
        log.info("Téléchargement du modèle %s (jusqu'à ~1,5 Go, plusieurs minutes)…", nom)
        chemins[nom] = download_model(nom)
        if not os.path.isfile(os.path.join(chemins[nom], POIDS)):
            raise FileNotFoundError(f"{POIDS} absent après le téléchargement de {nom}")
        log.info("Modèle téléchargé : %s", nom)
    return chemins


def _present(nom: str) -> str | None:
    """Folder of the model if it is COMPLETE on disk. An interrupted download (Docker stopped in the middle) leaves a
    folder that Hugging Face returns anyway offline, without the weights: it must be downloaded again."""
    try:
        chemin = download_model(nom, local_files_only=True)
    except Exception:
        return None
    return chemin if os.path.isfile(os.path.join(chemin, POIDS)) else None


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        chemins = telecharger()
    except Exception as e:
        log.error("Téléchargement des modèles de Whisper impossible (%s : %s). Vérifiez la connexion à Internet "
                  "(huggingface.co) et la place sur le disque, puis relancez.", type(e).__name__, e)
        sys.exit(1)
    log.info("Modèles de Whisper prêts : %s", ", ".join(chemins) or "aucun (IA simulée)")


if __name__ == "__main__":
    main()
