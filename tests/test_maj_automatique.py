"""Étape 13.8c : la liste israélienne se met à jour toute seule chaque semaine (D3 : « à jour »).

Le worker télécharge le registre (Celery beat, dimanche 4 h en Israël), le contrôle comme `python -m
app.data.maj_israel` (une liste refusée ne remplace jamais la bonne) et l'écrit dans un dossier partagé avec l'API
(`MEDICAMENTS_MAJ_DIR`, volume Docker). L'API prend la plus récente des deux listes (livrée ou mise à jour, d'après la
date écrite dans l'en-tête) et la relit d'elle-même, sans redémarrage."""

from pathlib import Path

import pytest

from app import worker
from app.data import maj_israel
from app.routers import medicaments
from app.routers.medicaments import est_medicament_valide, marque_etrangere
from tests.test_medicaments_israel import fiche, reponse


@pytest.fixture
def petit_registre(monkeypatch):
    monkeypatch.setattr(maj_israel, "MINIMUM_NOMS", 1)
    monkeypatch.setattr(maj_israel, "MINIMUM_RETIRES", 1)
    actifs = [fiche(f"{nom} 500 MG", "", (nom,)) for nom in maj_israel.ESSENTIELS if nom.isascii()]
    actifs += [fiche("ACAMOL", "אקמול", ("PARACETAMOL",)), fiche("ZORGLUMAB 10 MG", "זורגלומב", ("ZORGLUMAB",))]
    tous = [*actifs, fiche("OLDZORG", "", ("ZORGLUMAB",), annule=True)]
    return reponse(*actifs), reponse(*tous)


def faux_telechargement(actifs: bytes, tous: bytes):
    return lambda demande=maj_israel.DEMANDE: tous if demande.get("includeCanceled") else actifs


# ---------- Le téléchargement contrôlé, écrit dans le dossier partagé ----------

def test_update_writes_the_three_lists_in_the_shared_folder(tmp_path, petit_registre):
    livree = maj_israel.CIBLE.read_bytes()
    assert maj_israel.mettre_a_jour(tmp_path, faux_telechargement(*petit_registre)) is True
    assert {p.name for p in tmp_path.iterdir()} == {maj_israel.CIBLE.name, maj_israel.CIBLE_MARQUES.name,
                                                   maj_israel.CIBLE_RETIRES.name}
    assert "ZORGLUMAB 10 MG\tZORGLUMAB" in (tmp_path / maj_israel.CIBLE.name).read_text(encoding="utf-8")
    assert "OLDZORG\tZORGLUMAB" in (tmp_path / maj_israel.CIBLE_RETIRES.name).read_text(encoding="utf-8")
    assert maj_israel.CIBLE.read_bytes() == livree  # la liste livrée avec l'application n'est jamais touchée


@pytest.mark.parametrize("panne", ["page HTML", "réseau"])
def test_refused_or_failed_download_keeps_the_previous_lists(tmp_path, petit_registre, panne):
    assert maj_israel.mettre_a_jour(tmp_path, faux_telechargement(*petit_registre))
    avant = (tmp_path / maj_israel.CIBLE.name).read_bytes()

    def telecharge(demande=maj_israel.DEMANDE):
        if panne == "réseau":
            raise OSError("réseau coupé")
        return b"<html>erreur</html>"

    assert maj_israel.mettre_a_jour(tmp_path, telecharge) is False
    assert (tmp_path / maj_israel.CIBLE.name).read_bytes() == avant


# ---------- L'API prend la liste la plus récente et la relit d'elle-même ----------

def _liste(dossier: Path, jour: str, *noms: str) -> None:
    (dossier / "medicaments_il.txt").write_text(
        f"# Source : registre\n# Médicaments, mis à jour le {jour} (x noms).\n# Généré par : maj_israel\n"
        + "".join(f"{n}\n" for n in noms), encoding="utf-8")


def test_the_most_recent_list_is_chosen(tmp_path):
    livree = Path(medicaments.DOSSIER_DATA) / "medicaments_il.txt"
    assert medicaments.plus_recente("medicaments_il.txt", str(tmp_path)) == str(livree)  # rien de mis à jour
    _liste(tmp_path, "01/01/2020", "ACAMOL")
    assert medicaments.plus_recente("medicaments_il.txt", str(tmp_path)) == str(livree)  # plus ancienne
    _liste(tmp_path, "31/12/2999", "ACAMOL")
    assert medicaments.plus_recente("medicaments_il.txt", str(tmp_path)) == str(tmp_path / "medicaments_il.txt")
    assert medicaments.plus_recente("medicaments_il.txt", None) == str(livree)  # pas de dossier réglé


@pytest.fixture
def dossier_maj(tmp_path, monkeypatch):
    monkeypatch.setattr(medicaments, "dossier_maj", lambda: str(tmp_path))
    yield tmp_path
    monkeypatch.undo()
    medicaments.rafraichir(force=True)  # les autres tests retrouvent la liste livrée
    assert not est_medicament_valide("Zorglumab")


def test_new_list_is_read_without_restarting(dossier_maj, petit_registre):
    assert not est_medicament_valide("Zorglumab")
    assert maj_israel.mettre_a_jour(dossier_maj, faux_telechargement(*petit_registre))
    medicaments.rafraichir(force=True)
    assert est_medicament_valide("Zorglumab 10 mg") and est_medicament_valide("זורגלומב")
    assert marque_etrangere("Oldzorg").molecules == ["Zorglumab"]  # marques retirées relues aussi


def test_the_list_is_rechecked_by_itself_after_a_while(dossier_maj, petit_registre, monkeypatch):
    medicaments.rafraichir(force=True)
    assert maj_israel.mettre_a_jour(dossier_maj, faux_telechargement(*petit_registre))
    assert not est_medicament_valide("Zorglumab")  # vérifiée il y a moins de REVERIFIER_S secondes
    monkeypatch.setattr(medicaments, "_prochaine_verification", 0.0)
    assert est_medicament_valide("Zorglumab")


# ---------- Planification et Docker ----------

def test_beat_runs_the_update_every_week():
    tache = worker.celery_app.conf.beat_schedule["maj-registre-israel"]
    assert tache["task"] == "maj_registre_israel"
    assert tache["schedule"].day_of_week == {0} and tache["schedule"].hour == {1}  # dimanche 1 h UTC = 4 h en Israël


def test_worker_task_never_raises(monkeypatch, tmp_path):
    monkeypatch.setattr(worker.get_settings(), "medicaments_maj_dir", str(tmp_path))
    vus = []
    monkeypatch.setattr(maj_israel, "mettre_a_jour", lambda dossier, *a: vus.append(dossier) or False)
    assert worker.maj_registre_israel_celery() is False and vus == [Path(tmp_path)]
    monkeypatch.setattr(worker.get_settings(), "medicaments_maj_dir", None)
    assert worker.maj_registre_israel_celery() is False  # aucun dossier réglé : rien à faire


def test_docker_shares_the_updated_lists_between_worker_and_api():
    compose = (Path(__file__).parent.parent / "docker-compose.yml").read_text(encoding="utf-8")
    api = compose.split("\n  api:")[1].split("\n  worker:")[0]
    worker_ = compose.split("\n  worker:")[1].split("\n  beat:")[0]
    for bloc in (api, worker_):
        assert "MEDICAMENTS_MAJ_DIR: /home/medscribe/medicaments" in bloc
        assert "- medicaments:/home/medscribe/medicaments" in bloc
    assert "\n  medicaments:" in compose.split("\nvolumes:")[-1]
