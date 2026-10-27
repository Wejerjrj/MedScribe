"""Étape 13.1f1e4 : les modèles de Whisper (~3 Go : turbo, ivrit.ai, base) sont téléchargés AVANT le premier
enregistrement, pas pendant la première consultation (elle aurait attendu ~10 min), puis chargés dès le démarrage du
worker (le premier paquet ne paie pas le chargement). Rien n'est téléchargé ici : faux téléchargeur."""
import re
from pathlib import Path

import pytest
import yaml

from app import llm, modeles
from app.config import Settings, get_settings

RACINE = Path(__file__).resolve().parent.parent


@pytest.fixture
def reglages(monkeypatch):
    s = get_settings()
    for cle, valeur in (("llm_backend", "anthropic"), ("whisper_model", "general"), ("whisper_model_hebreu", "hebreu"),
                        ("whisper_model_langue", "langue")):
        monkeypatch.setattr(s, cle, valeur)
    return s


@pytest.fixture
def depot(monkeypatch, tmp_path):
    """Faux Hugging Face : `presents` sont déjà sur le disque, `incomplets` aussi mais sans leur model.bin
    (téléchargement interrompu) ; les autres se téléchargent (ou échouent)."""
    etat = {"presents": set(), "incomplets": set(), "telecharges": [], "panne": False}

    def dossier(nom, complet):
        d = tmp_path / "cache" / nom
        d.mkdir(parents=True, exist_ok=True)
        if complet:
            (d / "model.bin").write_bytes(b"poids")
        return str(d)

    def download_model(nom, local_files_only=False, **_):
        if nom in etat["presents"] or (local_files_only and nom in etat["incomplets"]):
            return dossier(nom, nom in etat["presents"])
        if local_files_only:
            raise FileNotFoundError(nom)
        if etat["panne"]:
            raise OSError("réseau coupé")
        etat["telecharges"].append(nom)
        etat["presents"].add(nom)
        return dossier(nom, True)

    monkeypatch.setattr(modeles, "download_model", download_model)
    return etat


def test_the_three_models_of_the_settings_are_needed_once_each(reglages, monkeypatch):
    assert modeles.necessaires() == ["general", "hebreu", "langue"]
    monkeypatch.setattr(reglages, "whisper_model_hebreu", "")  # un seul modèle de transcription
    monkeypatch.setattr(reglages, "whisper_model_langue", "general")
    assert modeles.necessaires() == ["general"]


def test_simulated_ai_needs_no_model(reglages, monkeypatch):
    monkeypatch.setattr(reglages, "llm_backend", "stub")
    assert modeles.necessaires() == []


def test_missing_models_are_downloaded_present_ones_are_not(reglages, depot):
    depot["presents"].add("langue")
    assert [Path(c).name for c in modeles.telecharger().values()] == ["general", "hebreu", "langue"]
    assert depot["telecharges"] == ["general", "hebreu"]
    modeles.telecharger()  # 2e lancement : rien à télécharger, et pas besoin du réseau
    assert depot["telecharges"] == ["general", "hebreu"]


def test_an_interrupted_download_is_done_again(reglages, depot):
    """Docker arrêté pendant le téléchargement : le dossier existe mais sans model.bin ; « hors ligne », Hugging Face
    le rendait quand même, et le worker aurait échoué à chaque démarrage."""
    depot["presents"].update({"general", "langue"})
    depot["incomplets"].add("hebreu")
    modeles.telecharger()
    assert depot["telecharges"] == ["hebreu"]


def test_a_model_given_as_a_local_folder_is_used_as_is(reglages, depot, tmp_path, monkeypatch):
    monkeypatch.setattr(reglages, "whisper_model_hebreu", str(tmp_path))
    assert modeles.telecharger()[str(tmp_path)] == str(tmp_path)
    assert str(tmp_path) not in depot["telecharges"]


def test_a_failed_download_stops_with_a_clear_message(reglages, depot):
    depot["panne"] = True
    with pytest.raises(SystemExit) as e:
        modeles.main()
    assert e.value.code == 1


def test_main_succeeds_when_everything_is_there(reglages, depot):
    depot["presents"].update({"general", "hebreu", "langue"})
    modeles.main()


# ---------- Le worker les charge dès son démarrage ----------

def test_preload_loads_each_model_once(reglages, monkeypatch):
    charges = []
    monkeypatch.setattr(llm.transcription, "_charger_whisper", lambda nom: charges.append(nom))
    llm.precharger_whisper()
    assert charges == ["general", "hebreu", "langue"]


@pytest.mark.parametrize("cle, valeur", [("llm_backend", "stub"), ("audio_traitement_local", True)])
def test_no_preload_without_real_worker(reglages, monkeypatch, cle, valeur):
    """IA simulée (démo) ou audio traité par l'API elle-même : rien à charger au démarrage."""
    from app import worker

    monkeypatch.setattr(reglages, cle, valeur)
    charges = []
    monkeypatch.setattr(llm.transcription, "_charger_whisper", lambda nom: charges.append(nom))
    worker.precharger()
    assert charges == []


def test_worker_preloads_at_process_start(reglages, monkeypatch):
    from celery.signals import worker_process_init

    from app import worker  # noqa: F401  (branche le signal)

    monkeypatch.setattr(reglages, "audio_traitement_local", False)
    charges = []
    monkeypatch.setattr(llm.transcription, "_charger_whisper", lambda nom: charges.append(nom))
    worker_process_init.send(sender=None)
    assert charges == ["general", "hebreu", "langue"]


def test_preload_failure_never_stops_the_worker(reglages, monkeypatch):
    """Modèle illisible : le worker démarre quand même (la transcription donnera l'erreur claire habituelle)."""
    from app import worker

    monkeypatch.setattr(reglages, "audio_traitement_local", False)

    def panne(nom):
        raise RuntimeError("fichier abîmé")

    monkeypatch.setattr(llm.transcription, "_charger_whisper", panne)
    worker.precharger()


# ---------- Docker et .env.example ----------

def test_docker_downloads_the_models_before_api_and_worker_start():
    compose = yaml.safe_load((RACINE / "docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    assert services["modeles"]["command"] == ["python", "-m", "app.modeles"]
    assert services["modeles"]["restart"] == "no"
    for nom in ("api", "worker"):
        assert services[nom]["depends_on"]["modeles"] == {"condition": "service_completed_successfully"}
        # Même volume au même endroit : ce que `modeles` télécharge, l'API et le worker le trouvent.
        assert set(services["modeles"]["volumes"]) <= set(services[nom]["volumes"])


def test_env_example_proposes_the_models_of_the_sale():
    """Défaut trouvé le 19/10 : `.env.example` disait encore `WHISPER_MODEL=small` (21 % de mots mal entendus contre
    10 %) ; copié pour un nouveau serveur, il aurait remis le petit modèle."""
    lignes = dict(re.findall(r"^(WHISPER_[A-Z_]+)=(.*)$", (RACINE / ".env.example").read_text(encoding="utf-8"),
                             re.MULTILINE))
    defauts = Settings.model_fields
    for cle in ("WHISPER_MODEL", "WHISPER_MODEL_HEBREU", "WHISPER_MODEL_LANGUE"):
        assert lignes.get(cle) == defauts[cle.lower()].default, cle
