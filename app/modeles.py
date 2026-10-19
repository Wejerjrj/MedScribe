"""Modèles de Whisper téléchargés AVANT le premier enregistrement (étape 13.1f1e4).

Les réglages de la vente (`WHISPER_MODEL` turbo, `WHISPER_MODEL_HEBREU` ivrit.ai, `WHISPER_MODEL_LANGUE` base) font
~3 Go. Sans cette commande, ils se téléchargeaient pendant la PREMIÈRE consultation (~10 min d'attente). En Docker, le
service `modeles` la lance au premier `docker compose up` (l'API et le worker attendent qu'elle ait réussi) ; les fois
suivantes, tout est déjà dans le volume et rien ne passe par le réseau.

    python -m app.modeles
"""

import logging
import os
import sys

from faster_whisper.utils import download_model

from app.config import get_settings

log = logging.getLogger("medscribe.modeles")
POIDS = "model.bin"  # les poids d'un modèle CTranslate2 (le reste ne pèse que quelques Mo)


def necessaires() -> list[str]:
    """Les modèles des réglages, chacun une fois ; aucun avec l'IA simulée (démo, tests)."""
    s = get_settings()
    if s.llm_backend == "stub":
        return []
    noms = (s.whisper_model, s.whisper_model_hebreu, s.whisper_model_langue)
    return list(dict.fromkeys(n.strip() for n in noms if n.strip()))


def telecharger() -> dict[str, str]:
    """{modèle: dossier sur le disque}. Un modèle déjà là n'est pas retéléchargé (ni vérifié en ligne) ; un dossier
    local donné dans les réglages est pris tel quel."""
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
    """Dossier du modèle s'il est COMPLET sur le disque. Un téléchargement interrompu (Docker arrêté au milieu) laisse
    un dossier que Hugging Face rend quand même hors ligne, sans les poids : il faut le refaire."""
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
