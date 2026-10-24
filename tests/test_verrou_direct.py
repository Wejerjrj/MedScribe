"""Étape 14.3g : le verrou « un tour à la fois » de l'écoute en direct vaut pour plusieurs processus (verrou Redis)."""

import threading
import time

import pytest
import redis

from app import flux


class FauxRedis:
    """Un Redis partagé entre deux « processus » : set(nx, ex) et eval (suppression si c'est bien notre jeton)."""

    def __init__(self):
        self.cles: dict[str, str] = {}
        self.ttl: dict[str, int] = {}
        self.panne = False

    def set(self, cle, valeur, nx=False, ex=None):
        if self.panne:
            raise redis.ConnectionError("injoignable")
        if nx and cle in self.cles:
            return None
        self.cles[cle] = valeur
        self.ttl[cle] = ex
        return True

    def eval(self, script, nb, cle, jeton):
        if self.panne:
            raise redis.ConnectionError("injoignable")
        if self.cles.get(cle) == jeton:
            del self.cles[cle]
            return 1
        return 0


@pytest.fixture
def r(monkeypatch):
    faux = FauxRedis()
    monkeypatch.setattr(flux, "redis_client", faux)
    monkeypatch.setattr(flux, "ATTENTE_VERROU_S", 0.01)
    return faux


def processus_voisin(cid):
    """Simule un AUTRE processus : il a pris le verrou Redis, pas le verrou local de celui-ci."""
    flux.redis_client.set(flux.cle_verrou(cid), "autre", nx=True, ex=60)


def test_paquet_pendant_un_tour_d_un_autre_processus_n_attend_pas(r):
    processus_voisin(7)
    with flux.verrou(7, attendre=False) as pris:
        assert pris is False


def test_la_fin_attend_le_tour_d_un_autre_processus(r):
    processus_voisin(7)
    threading.Timer(0.1, lambda: r.cles.clear()).start()
    debut = time.monotonic()
    with flux.verrou(7, attendre=True) as pris:
        assert pris is True
    assert time.monotonic() - debut >= 0.09


def test_le_verrou_est_pris_puis_rendu(r):
    with flux.verrou(3, attendre=False) as pris:
        assert pris is True
        assert flux.cle_verrou(3) in r.cles
        assert r.ttl[flux.cle_verrou(3)] == flux.DUREE_VERROU_S  # un processus tué ne bloque pas pour toujours
    assert flux.cle_verrou(3) not in r.cles


def test_deux_consultations_ne_se_bloquent_pas(r):
    processus_voisin(1)
    with flux.verrou(2, attendre=False) as pris:
        assert pris is True


def test_on_ne_rend_pas_le_verrou_d_un_autre(r):
    """Notre verrou a expiré et un autre processus l'a repris : on ne l'efface pas."""
    with flux.verrou(5, attendre=False):
        r.cles[flux.cle_verrou(5)] = "repris-par-un-autre"
    assert r.cles[flux.cle_verrou(5)] == "repris-par-un-autre"


def test_verrou_local_toujours_actif(r):
    """Deux tours dans le même processus : le second n'attend pas."""
    with flux.verrou(9, attendre=False) as premier:
        assert premier is True
        with flux.verrou(9, attendre=False) as second:
            assert second is False
    with flux.verrou(9, attendre=False) as apres:
        assert apres is True


def test_verrou_local_rendu_si_redis_refuse(r):
    processus_voisin(4)
    with flux.verrou(4, attendre=False) as pris:
        assert pris is False
    r.cles.clear()
    with flux.verrou(4, attendre=False) as pris:
        assert pris is True  # le verrou local n'est pas resté pris


def test_redis_en_panne_le_verrou_local_suffit(r):
    r.panne = True
    with flux.verrou(6, attendre=False) as pris:
        assert pris is True
        with flux.verrou(6, attendre=False) as second:
            assert second is False


def test_redis_en_panne_pendant_le_tour_ne_casse_rien(r):
    with flux.verrou(8, attendre=False) as pris:
        assert pris is True
        r.panne = True  # la libération échoue : le verrou Redis expirera tout seul
    with flux.verrou(8, attendre=False) as pris:
        assert pris is True
