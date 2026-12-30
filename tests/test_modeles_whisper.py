"""Step 13.1f1e4: the Whisper models (~3 GB: turbo, ivrit.ai, base) are downloaded BEFORE the first recording, not during
the first consultation (it would have waited ~10 min), then loaded as soon as the worker starts (the first chunk does
not pay for the loading). Nothing is downloaded here: fake downloader."""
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
    """Fake Hugging Face: `presents` are already on disk, `incomplets` too but without their model.bin (interrupted
    download); the others download (or fail)."""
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
    monkeypatch.setattr(reglages, "whisper_model_hebreu", "")  # a single transcription model
    monkeypatch.setattr(reglages, "whisper_model_langue", "general")
    assert modeles.necessaires() == ["general"]


def test_simulated_ai_needs_no_model(reglages, monkeypatch):
    monkeypatch.setattr(reglages, "llm_backend", "stub")
    assert modeles.necessaires() == []


def test_missing_models_are_downloaded_present_ones_are_not(reglages, depot):
    depot["presents"].add("langue")
    assert [Path(c).name for c in modeles.telecharger().values()] == ["general", "hebreu", "langue"]
    assert depot["telecharges"] == ["general", "hebreu"]
    modeles.telecharger()  # 2nd launch: nothing to download, and no network needed
    assert depot["telecharges"] == ["general", "hebreu"]


def test_an_interrupted_download_is_done_again(reglages, depot):
    """Docker stopped during the download: the folder exists but without model.bin; "offline", Hugging Face returned it
    anyway, and the worker would have failed at every start."""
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


# ---------- The worker loads them as soon as it starts ----------

def test_preload_loads_each_model_once(reglages, monkeypatch):
    charges = []
    monkeypatch.setattr(llm.transcription, "_charger_whisper", lambda nom: charges.append(nom))
    llm.precharger_whisper()
    assert charges == ["general", "hebreu", "langue"]


@pytest.mark.parametrize("cle, valeur", [("llm_backend", "stub"), ("audio_traitement_local", True)])
def test_no_preload_without_real_worker(reglages, monkeypatch, cle, valeur):
    """Simulated AI (demo) or audio handled by the API itself: nothing to load at start-up."""
    from app import worker

    monkeypatch.setattr(reglages, cle, valeur)
    charges = []
    monkeypatch.setattr(llm.transcription, "_charger_whisper", lambda nom: charges.append(nom))
    worker.precharger()
    assert charges == []


def test_worker_preloads_at_process_start(reglages, monkeypatch):
    from celery.signals import worker_process_init

    from app import worker  # noqa: F401  (connects the signal)

    monkeypatch.setattr(reglages, "audio_traitement_local", False)
    charges = []
    monkeypatch.setattr(llm.transcription, "_charger_whisper", lambda nom: charges.append(nom))
    worker_process_init.send(sender=None)
    assert charges == ["general", "hebreu", "langue"]


def test_preload_failure_never_stops_the_worker(reglages, monkeypatch):
    """Unreadable model: the worker starts anyway (the transcription will give the usual clear error)."""
    from app import worker

    monkeypatch.setattr(reglages, "audio_traitement_local", False)

    def panne(nom):
        raise RuntimeError("fichier abîmé")

    monkeypatch.setattr(llm.transcription, "_charger_whisper", panne)
    worker.precharger()


# ---------- Docker and .env.example ----------

def test_docker_downloads_the_models_before_api_and_worker_start():
    compose = yaml.safe_load((RACINE / "docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    assert services["modeles"]["command"] == ["python", "-m", "app.modeles"]
    assert services["modeles"]["restart"] == "no"
    for nom in ("api", "worker"):
        assert services[nom]["depends_on"]["modeles"] == {"condition": "service_completed_successfully"}
        # Same volume in the same place: what `modeles` downloads, the API and the worker find.
        assert set(services["modeles"]["volumes"]) <= set(services[nom]["volumes"])


def test_env_example_proposes_the_models_of_the_sale():
    """Defect found on 19/10: `.env.example` still said `WHISPER_MODEL=small` (21% of words misheard against 10%); copied
    for a new server, it would have brought back the small model."""
    lignes = dict(re.findall(r"^(WHISPER_[A-Z_]+)=(.*)$", (RACINE / ".env.example").read_text(encoding="utf-8"),
                             re.MULTILINE))
    defauts = Settings.model_fields
    for cle in ("WHISPER_MODEL", "WHISPER_MODEL_HEBREU", "WHISPER_MODEL_LANGUE"):
        assert lignes.get(cle) == defauts[cle.lower()].default, cle
