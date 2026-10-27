"""Écoute de la consultation en direct, côté serveur (étape 13.1b).

Faux WebM : un en-tête puis des « Clusters » d'une seconde chacun ; l'octet après le Timecode dit ce qui y est
dit (0 = silence, k = le mot « parole<k> » ; un mot peut durer plusieurs Clusters). Le faux décodeur rend 1 s d'audio
par Cluster COMPLET et le faux Whisper un mot par suite d'échantillons identiques : un Cluster perdu, décodé deux
fois ou un mot coupé entre deux tours se voit dans la transcription (mot manquant ou « parole2 parole2 »).
"""

import io
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from app import flux, llm
from app.brouillon import expirer_si_bloquee
from app.database import SessionLocal
from app.models import Consultation, FluxAudio, PaquetAudio, Patient
from tests.conftest import CONSENTEMENT, make_doctor

TAUX = flux.TAUX
EN_TETE = flux.EBML + b"\x42\x86\x81\x01" + b"\x18\x53\x80\x67\x01\xff\xff\xff\xff\xff\xff\xff"  # EBML + Segment


def cluster(code: int) -> bytes:
    # Taille « inconnue » (comme Chrome en direct), puis le Timecode (0xE7) et l'octet qui dit le mot.
    return flux.CLUSTER + b"\x01\xff\xff\xff\xff\xff\xff\xff" + bytes([0xE7, 0x81, code])


def webm(codes: list[int]) -> bytes:
    return EN_TETE + b"".join(cluster(k) for k in codes)


def decoder_factice(octets: bytes) -> np.ndarray:
    assert octets.startswith(EN_TETE), "chaque morceau doit être décodé avec l'en-tête WebM devant"
    corps = octets[len(EN_TETE):]
    taille = len(cluster(0))
    sons = []
    for i in flux.debuts_de_cluster(corps):
        morceau = corps[i:i + taille]
        if len(morceau) == taille and morceau.startswith(flux.CLUSTER):  # Cluster tronqué : inaudible
            sons.append(np.full(TAUX, morceau[-1] / 100, dtype=np.float32))
    return np.concatenate(sons) if sons else np.zeros(0, np.float32)


def runs(audio: np.ndarray) -> list[tuple[int, int, float]]:
    """Suites d'échantillons identiques non nuls : (début, fin, valeur)."""
    out, i = [], 0
    while i < len(audio):
        j = i
        while j < len(audio) and audio[j] == audio[i]:
            j += 1
        if audio[i]:
            out.append((i, j, float(audio[i])))
        i = j
    return out


class FauxWhisper:
    def __init__(self):
        self.appels: list[np.ndarray] = []
        self.langues_demandees: list[str | None] = []
        self.langue_de: dict[int, str] = {}  # mot k → langue reconnue de son passage (hébreu sinon)
        self.panne = False

    def __call__(self, audio: np.ndarray, langue: str | None = None, mots: bool = False) -> llm.Transcription:
        if self.panne:
            raise llm.LLMError("Whisper indisponible", status=503)
        self.appels.append(audio)
        self.langues_demandees.append(langue)
        trouves = [(a / TAUX, b / TAUX, f" parole{round(v * 100)}") for a, b, v in runs(np.round(audio, 4))]
        return llm.Transcription("".join(m for _, _, m in trouves).strip(), langue, 1.0,
                                 tuple(trouves) if mots else ())

    def probables(self, audio: np.ndarray) -> dict[str, float]:
        return {self.langue_de.get(round(float(np.max(np.abs(audio))) * 100), "he"): 0.99}


@pytest.fixture
def whisper(monkeypatch, fake_llm):
    w = FauxWhisper()
    monkeypatch.setattr(flux, "_decoder", decoder_factice)
    monkeypatch.setattr(flux, "_paroles", lambda audio: [(a, b) for a, b, _ in runs(np.where(audio != 0, 1.0, 0.0))])
    monkeypatch.setattr(llm.transcription, "transcrire_audio", w)
    monkeypatch.setattr(llm.transcription, "langues_probables", w.probables)
    return w


@pytest.fixture
def direct(client, auth, patient):
    r = client.post(f"/api/patients/{patient['id']}/consultations/direct", json={"consentement": CONSENTEMENT},
                    headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


def envoyer(client, auth, cid: int, numero: int, contenu: bytes, segment: int = 0, duree_ms: int | None = None):
    data = {"segment": segment, "numero": numero} | ({"duree_ms": duree_ms} if duree_ms is not None else {})
    return client.post(f"/api/consultations/{cid}/direct/paquets", data=data,
                       files={"paquet": ("p.webm", contenu, "audio/webm")}, headers=auth)


def decouper(octets: bytes, tailles: list[int]) -> list[bytes]:
    """Découpe à des positions quelconques (le navigateur ne coupe pas aux Clusters)."""
    out, i = [], 0
    for t in tailles:
        out.append(octets[i:i + t])
        i += t
    return [*out, octets[i:]]


def lire(client, auth, cid: int) -> dict:
    return client.get(f"/api/consultations/{cid}", headers=auth).json()


def transcription(cid: int) -> str:
    with SessionLocal() as db:
        return db.get(Consultation, cid).transcription or ""


def nb_paquets() -> int:
    with SessionLocal() as db:
        return db.query(PaquetAudio).count()


# ---------- Coupe au dernier silence ----------

def test_cut_waits_for_the_last_silence():
    s = TAUX
    # L'audio finit par un silence assez long : tout se transcrit.
    assert flux.point_de_coupe([(0, 2 * s)], 3 * s, fin=False) == 3 * s
    # La parole continue jusqu'au bout : on coupe au milieu du dernier silence, la fin attend le tour suivant.
    assert flux.point_de_coupe([(0, 2 * s), (4 * s, 6 * s)], 6 * s, fin=False) == 3 * s
    # Un seul passage qui va jusqu'au bout : on attend.
    assert flux.point_de_coupe([(s, 6 * s)], 6 * s, fin=False) == 0
    # ... sauf s'il dure trop longtemps sans aucun silence.
    assert flux.point_de_coupe([(0, flux.RESTE_MAX)], flux.RESTE_MAX, fin=False) == flux.RESTE_MAX
    # Aucun passage de parole : tout est silence, rien à attendre.
    assert flux.point_de_coupe([], 5 * s, fin=False) == 5 * s
    # Fin de l'enregistrement : tout se transcrit.
    assert flux.point_de_coupe([(s, 6 * s)], 6 * s, fin=True) == 6 * s


def test_clusters_are_found_and_random_bytes_are_not():
    octets = webm([1, 0, 2])
    taille = len(cluster(0))
    assert flux.debuts_de_cluster(octets) == [len(EN_TETE) + i * taille for i in range(3)]
    # Les 4 octets de l'identifiant apparus par hasard dans l'audio compressé, sans Timecode après : ignorés.
    assert flux.debuts_de_cluster(flux.CLUSTER + b"\x81\x00\x00") == []
    assert flux.debuts_de_cluster(flux.CLUSTER) == []
    assert flux.en_tete(octets) == EN_TETE
    assert flux.en_tete(b"pas du webm" + octets) is None


def boite(type_: bytes, corps: bytes = b"") -> bytes:
    """Boîte MP4 : taille sur 4 octets (en-tête compris), type, contenu."""
    return (8 + len(corps)).to_bytes(4, "big") + type_ + corps


def test_mp4_fragments_like_iphone_safari_are_found_by_reading_the_boxes():
    """18.7b : Safari d'iPhone (avant 18.4) enregistre en MP4/AAC fragmenté : `ftyp` + `moov` (l'en-tête) puis un
    fragment par seconde (`moof` + `mdat`). Les boîtes se lisent l'une après l'autre : un `moof` apparu par hasard
    dans l'audio n'est jamais pris pour un fragment."""
    tete = boite(b"ftyp", b"iso5") + boite(b"moov", b"x" * 20)
    frag = boite(b"moof", b"m" * 10) + boite(b"mdat", b"a" * 12 + b"moof" + b"a" * 14)
    octets = tete + frag * 3
    assert flux.en_tete(octets) == tete
    assert flux.debuts_de_fragment(octets) == [len(tete) + i * len(frag) for i in range(3)]
    assert flux.debuts_de_morceaux(tete, octets[len(tete):]) == [0, len(frag), 2 * len(frag)]
    # Fragment coupé par l'envoi : son début compte dès que les 8 octets de sa boîte sont là ; la suite attend.
    assert flux.debuts_de_fragment(frag + frag[:5]) == [0]
    assert flux.debuts_de_fragment(frag + frag[:12]) == [0, len(frag)]
    # Taille sur 8 octets (taille 1) ; taille impossible : on s'arrête là.
    grande = (1).to_bytes(4, "big") + b"mdat" + (20).to_bytes(8, "big") + b"abcd"
    assert flux.debuts_de_fragment(boite(b"moof") + grande + boite(b"moof")) == [0, 8 + len(grande)]
    assert flux.debuts_de_fragment(boite(b"moof") + (3).to_bytes(4, "big") + b"moof" + boite(b"moof")) == [0]
    # Pas un début d'enregistrement : pas d'en-tête (le serveur refuse ce premier paquet).
    assert flux.en_tete(frag) is None
    assert flux.en_tete(boite(b"ftyp") + frag) is None  # sans `moov`
    assert flux.en_tete(boite(b"ftyp") + boite(b"moov")) is None  # MP4 non fragmenté : rien à écouter en direct
    # Un en-tête WebM garde la recherche des Clusters.
    assert flux.debuts_de_morceaux(EN_TETE, webm([1, 2])[len(EN_TETE):]) == [0, len(cluster(0))]


def test_first_mp4_packet_is_accepted_and_a_header_less_one_refused(client, auth, direct):
    tete = boite(b"ftyp", b"iso5") + boite(b"moov", b"x" * 20)
    frag = boite(b"moof", b"m" * 10) + boite(b"mdat", b"a" * 30)
    assert envoyer(client, auth, direct["id"], 0, frag).status_code == 422
    with SessionLocal() as db:
        c = db.get(Consultation, direct["id"])
        assert flux.recevoir(db, c.flux, 0, 0, tete + frag)


# ---------- Démarrage ----------

def test_start_requires_the_patient_consent(client, auth, patient):
    url = f"/api/patients/{patient['id']}/consultations/direct"
    assert client.post(url, json={"consentement": "Quelqu'un d'autre"}, headers=auth).status_code == 422
    r = client.post(url, json={"consentement": CONSENTEMENT}, headers=auth)
    assert r.status_code == 201
    c = r.json()
    assert c["status"] == "processing" and c["source"] == "audio" and c["consentement_id"]


def test_start_uses_the_consent_collected_when_recording_began(client, auth, patient):
    pdf = client.post(f"/api/patients/{patient['id']}/consentements", json={"consentement": CONSENTEMENT},
                      headers=auth).json()
    c = client.post(f"/api/patients/{patient['id']}/consultations/direct",
                    json={"consentement": CONSENTEMENT, "consentement_id": pdf["id"]}, headers=auth).json()
    assert c["consentement_id"] == pdf["id"]


# ---------- Transcription au fil de l'eau ----------

def test_packets_cut_anywhere_are_transcribed_once_in_order(client, auth, direct, whisper):
    # 1 (2 s), silence, 2 (3 s), silence, 3 et 4 (1 s chacun, collés), silence, 5 (2 s).
    codes = [1, 1, 0, 2, 2, 2, 0, 3, 4, 0, 0, 5, 5]
    paquets = decouper(webm(codes), [40, 37, 41, 23, 40])
    cid = direct["id"]
    for n, p in enumerate(paquets):
        assert envoyer(client, auth, cid, n, p).status_code == 202
    texte = transcription(cid)
    assert texte.startswith("parole1 parole2"), texte  # déjà transcrit PENDANT l'enregistrement
    assert "parole5" not in texte  # le dernier Cluster attend le paquet suivant (ou la fin)
    r = client.post(f"/api/consultations/{cid}/direct/fin", headers=auth)
    assert r.status_code == 202
    c = lire(client, auth, cid)
    assert c["status"] == "draft" and c["compte_rendu"]["motif_consultation"] == "Toux et fièvre"
    assert c["transcription"].split() == ["parole1", "parole2", "parole3", "parole4", "parole5"]
    assert nb_paquets() == 0  # l'audio est effacé une fois transcrit
    with SessionLocal() as db:
        assert db.query(FluxAudio).count() == 0


def test_a_word_is_never_cut_between_two_rounds(client, auth, direct, whisper):
    # Le mot 7 dure 5 s et s'étend sur trois paquets : jamais transcrit en deux fois.
    codes = [0, 7, 7, 7, 7, 7, 0, 8]
    morceaux = [webm(codes[:3]), b"".join(cluster(k) for k in codes[3:5]), b"".join(cluster(k) for k in codes[5:])]
    for n, p in enumerate(morceaux):
        envoyer(client, auth, direct["id"], n, p)
    client.post(f"/api/consultations/{direct['id']}/direct/fin", headers=auth)
    assert lire(client, auth, direct["id"])["transcription"].split() == ["parole7", "parole8"]


def test_duplicate_packet_is_ignored(client, auth, direct, whisper):
    paquets = decouper(webm([1, 0, 2, 0, 3]), [40, 30])
    cid = direct["id"]
    assert envoyer(client, auth, cid, 0, paquets[0]).json()["recu"] is True
    assert envoyer(client, auth, cid, 0, paquets[0]).json()["recu"] is False  # renvoi : déjà transcrit
    envoyer(client, auth, cid, 1, paquets[1])
    assert envoyer(client, auth, cid, 1, paquets[1]).json()["recu"] is False
    envoyer(client, auth, cid, 2, paquets[2])
    client.post(f"/api/consultations/{cid}/direct/fin", headers=auth)
    assert lire(client, auth, cid)["transcription"].split() == ["parole1", "parole2", "parole3"]


def test_out_of_order_packets_wait_for_the_missing_one(client, auth, direct, whisper):
    paquets = decouper(webm([1, 0, 2, 0, 3, 0, 0]), [50, 40])
    cid = direct["id"]
    envoyer(client, auth, cid, 0, paquets[0])
    envoyer(client, auth, cid, 2, paquets[2])
    assert "parole3" not in transcription(cid)  # le paquet 1 manque : le 2 attend
    envoyer(client, auth, cid, 1, paquets[1])
    assert transcription(cid).split() == ["parole1", "parole2", "parole3"]


def test_packet_lost_for_good_is_reported_and_the_rest_kept(client, auth, direct, whisper):
    taille = len(cluster(0))
    paquets = [webm([1, 0]), cluster(2) + cluster(0), cluster(3) + cluster(0)]
    assert len(paquets[1]) == 2 * taille
    cid = direct["id"]
    envoyer(client, auth, cid, 0, paquets[0])
    envoyer(client, auth, cid, 2, paquets[2])  # le paquet 1 n'arrivera jamais
    client.post(f"/api/consultations/{cid}/direct/fin", headers=auth)
    c = lire(client, auth, cid)
    assert c["status"] == "draft"
    assert c["transcription"].split() == ["parole1", "parole3"]
    assert any("manque" in w for w in c["warnings"]), c["warnings"]


def test_last_packets_lost_are_reported_from_the_count_sent_by_the_browser(client, auth, direct, whisper):
    cid = direct["id"]
    envoyer(client, auth, cid, 0, webm([1, 0, 2, 0, 0]))
    # Le navigateur dit en avoir envoyé 3 : les deux derniers ne sont jamais arrivés (rien ne vient après eux).
    client.post(f"/api/consultations/{cid}/direct/fin", json={"segment": 0, "paquets": 3}, headers=auth)
    c = lire(client, auth, cid)
    assert c["status"] == "draft" and any("manque" in w for w in c["warnings"]), c["warnings"]


def test_complete_recording_has_no_missing_alert(client, auth, direct, whisper):
    cid = direct["id"]
    envoyer(client, auth, cid, 0, webm([1, 0, 0]))  # transcrit (et effacé) avant « Terminer »
    envoyer(client, auth, cid, 1, cluster(2) + cluster(2))  # pas encore transcrit
    client.post(f"/api/consultations/{cid}/direct/fin", json={"segment": 0, "paquets": 2}, headers=auth)
    c = lire(client, auth, cid)
    assert c["transcription"].split() == ["parole1", "parole2"]
    assert not any("manque" in w for w in c["warnings"]), c["warnings"]


def test_silence_only_rounds_do_not_call_whisper(client, auth, direct, whisper):
    envoyer(client, auth, direct["id"], 0, webm([0, 0, 0, 0]))
    envoyer(client, auth, direct["id"], 1, cluster(0))
    assert whisper.appels == []


def test_mixed_language_chunk_one_whisper_call_per_language(client, auth, patient, direct, whisper):
    """13.1f1e1 : la phrase russe du patient au milieu de l'hébreu est transcrite en russe, à sa place."""
    with SessionLocal() as db:
        db.get(Patient, patient["id"]).langue_messages = "ru"  # langue attendue : celle de ses messages
        db.commit()
    whisper.langue_de = {2: "ru"}
    envoyer(client, auth, direct["id"], 0, webm([1, 0, 2, 0, 3, 0, 0]))
    assert transcription(direct["id"]).split() == ["parole1", "parole2", "parole3"]
    assert whisper.langues_demandees == ["he", "ru"]  # un appel par langue, pas un par passage
    assert [len(a) // TAUX for a in whisper.appels] == [2, 1]  # seulement les passages de cette langue
    with SessionLocal() as db:
        assert db.query(FluxAudio).one().langues == {"entendues": [], "sures": {}, "derniere": "he"}


def test_one_language_chunk_is_one_call_with_that_language(client, auth, direct, whisper):
    envoyer(client, auth, direct["id"], 0, webm([1, 0, 2, 0, 0]))
    assert transcription(direct["id"]).split() == ["parole1", "parole2"]
    assert whisper.langues_demandees == ["he"] and [len(a) // TAUX for a in whisper.appels] == [4]  # le dernier Cluster attend


def test_whisper_failure_keeps_the_audio_for_the_next_round(client, auth, direct, whisper):
    cid = direct["id"]
    whisper.panne = True
    envoyer(client, auth, cid, 0, webm([1, 0, 0]))
    envoyer(client, auth, cid, 1, cluster(2) + cluster(0))
    assert transcription(cid) == "" and nb_paquets() == 2  # rien de perdu
    assert lire(client, auth, cid)["status"] == "processing"
    whisper.panne = False
    envoyer(client, auth, cid, 2, cluster(3) + cluster(0))
    assert transcription(cid).split() == ["parole1", "parole2"]


def test_failure_at_the_end_marks_error_but_keeps_the_audio(client, auth, direct, whisper):
    cid = direct["id"]
    envoyer(client, auth, cid, 0, webm([1, 1]))
    whisper.panne = True
    client.post(f"/api/consultations/{cid}/direct/fin", headers=auth)
    c = lire(client, auth, cid)
    assert c["status"] == "error" and c["warnings"]
    with SessionLocal() as db:
        assert db.query(FluxAudio).count() == 1  # l'audio reste en base (chiffré), rien n'est effacé


def test_new_segment_after_a_restart_has_its_own_header(client, auth, direct, whisper):
    cid = direct["id"]
    envoyer(client, auth, cid, 0, webm([1, 0, 2]))
    # L'enregistreur a été relancé (13.1c) : nouveau segment, nouvel en-tête ; la fin de l'ancien est transcrite.
    envoyer(client, auth, cid, 0, webm([3, 0, 0]), segment=1)
    assert transcription(cid).split() == ["parole1", "parole2", "parole3"]
    assert envoyer(client, auth, cid, 1, cluster(9)).json()["recu"] is False  # ancien segment : déjà clos
    client.post(f"/api/consultations/{cid}/direct/fin", headers=auth)
    assert lire(client, auth, cid)["transcription"].split() == ["parole1", "parole2", "parole3"]


def test_stub_mode_needs_no_whisper(client, auth, direct, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "llm_backend", "stub")
    envoyer(client, auth, direct["id"], 0, webm([1, 0]))
    client.post(f"/api/consultations/{direct['id']}/direct/fin", headers=auth)
    c = lire(client, auth, direct["id"])
    assert c["status"] == "draft" and "[Mode démo]" in c["transcription"]


def test_stub_mode_complete_recording_has_no_missing_alert(client, auth, direct, monkeypatch):
    """20.3 : la démo effaçait les paquets sans les compter → « une partie manque » sur un enregistrement complet."""
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "llm_backend", "stub")
    cid = direct["id"]
    envoyer(client, auth, cid, 0, webm([1, 0]))
    envoyer(client, auth, cid, 1, cluster(2))
    client.post(f"/api/consultations/{cid}/direct/fin", json={"segment": 0, "paquets": 2}, headers=auth)
    c = lire(client, auth, cid)
    assert c["status"] == "draft" and not any("manque" in w for w in c["warnings"]), c["warnings"]


def test_stub_mode_restarted_recording_has_no_missing_alert(client, auth, direct, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "llm_backend", "stub")
    cid = direct["id"]
    envoyer(client, auth, cid, 0, webm([1, 0]))
    envoyer(client, auth, cid, 0, webm([2, 0]), segment=1)  # enregistreur relancé (13.1c)
    envoyer(client, auth, cid, 1, cluster(3), segment=1)
    client.post(f"/api/consultations/{cid}/direct/fin", json={"segment": 1, "paquets": 2}, headers=auth)
    assert not any("manque" in w for w in lire(client, auth, cid)["warnings"])


def test_stub_mode_still_reports_a_lost_last_packet(client, auth, direct, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "llm_backend", "stub")
    cid = direct["id"]
    envoyer(client, auth, cid, 0, webm([1, 0]))
    client.post(f"/api/consultations/{cid}/direct/fin", json={"segment": 0, "paquets": 2}, headers=auth)
    assert any("manque" in w for w in lire(client, auth, cid)["warnings"])


# ---------- Règles des paquets ----------

def test_packet_rules(client, auth, direct, whisper, monkeypatch):
    from app.config import get_settings

    cid = direct["id"]
    assert envoyer(client, auth, cid, 0, b"").status_code == 400
    assert envoyer(client, auth, cid, 0, b"pas du webm" * 10).status_code == 422  # le 1er paquet porte l'en-tête
    assert envoyer(client, auth, cid, -1, webm([1])).status_code == 422
    assert envoyer(client, auth, cid, flux.PAQUET_MAX, cluster(1)).status_code == 422
    monkeypatch.setattr(get_settings(), "flux_paquet_max_mb", 0)
    assert envoyer(client, auth, cid, 0, webm([1])).status_code == 413
    monkeypatch.setattr(get_settings(), "flux_paquet_max_mb", 2)
    monkeypatch.setattr(get_settings(), "flux_max_mb", 0)
    assert envoyer(client, auth, cid, 0, webm([1])).status_code == 413  # durée totale bornée
    monkeypatch.setattr(get_settings(), "flux_max_mb", 100)
    assert envoyer(client, auth, cid, 0, webm([1])).status_code == 202
    client.post(f"/api/consultations/{cid}/direct/fin", headers=auth)
    assert envoyer(client, auth, cid, 1, cluster(1)).status_code == 409  # enregistrement terminé


def test_other_doctor_cannot_send_or_finish(client, auth, direct, whisper):
    autre = make_doctor(client, "autre@example.com")
    assert envoyer(client, autre, direct["id"], 0, webm([1])).status_code == 404
    assert client.post(f"/api/consultations/{direct['id']}/direct/fin", headers=autre).status_code == 404


def test_audio_is_encrypted_at_rest(client, auth, direct, whisper):
    from sqlalchemy import text

    envoyer(client, auth, direct["id"], 0, webm([1, 1, 1]))
    with SessionLocal() as db:
        brut = db.execute(text("SELECT octets FROM flux_audio")).scalar()
        assert brut and flux.CLUSTER not in brut


def test_live_recording_does_not_expire_while_packets_arrive(client, auth, direct, whisper):
    with SessionLocal() as db:
        c = db.get(Consultation, direct["id"])
        c.created_at = datetime.now(UTC) - timedelta(hours=2)  # consultation commencée il y a longtemps...
        db.commit()
        assert not expirer_si_bloquee(c)  # ... mais un paquet vient d'arriver
        c.flux.mis_a_jour = datetime.now(UTC) - timedelta(hours=2)
        assert expirer_si_bloquee(c)  # plus rien depuis longtemps : enregistrement perdu


def test_deleting_the_consultation_deletes_its_audio(client, auth, direct, whisper):
    envoyer(client, auth, direct["id"], 0, webm([1, 1]))
    with SessionLocal() as db:
        c = db.get(Consultation, direct["id"])
        db.delete(c)
        db.commit()
        assert db.query(FluxAudio).count() == 0 and db.query(PaquetAudio).count() == 0


# ---------- Coupure et reprise (étape 13.1c) ----------

def vieillir(cid: int) -> None:
    """Plus aucun paquet depuis deux heures (PC éteint, onglet fermé...)."""
    with SessionLocal() as db:
        db.get(Consultation, cid).flux.mis_a_jour = datetime.now(UTC) - timedelta(hours=2)
        db.commit()


def reprendre(client, auth, cid: int):
    return client.post(f"/api/consultations/{cid}/direct/reprise", headers=auth)


def test_interrupted_consultation_tells_how_to_resume(client, auth, patient, direct, whisper):
    cid = direct["id"]
    assert direct["direct"] == {"ouvert": True, "segment": 1, "secondes": 0, "notes": []}
    envoyer(client, auth, cid, 0, webm([1, 0, 0]), duree_ms=30000)
    envoyer(client, auth, cid, 1, cluster(2) + cluster(2), duree_ms=29600)
    envoyer(client, auth, cid, 1, cluster(2) + cluster(2), duree_ms=29600)  # renvoi : pas compté deux fois
    assert lire(client, auth, cid)["direct"] == {"ouvert": True, "segment": 1, "secondes": 59, "notes": []}
    fiche = client.get(f"/api/patients/{patient['id']}", headers=auth).json()
    assert [c["en_direct"] for c in fiche["consultations"]] == [True]  # « Consultation en cours — Reprendre »
    client.post(f"/api/consultations/{cid}/direct/fin", headers=auth)
    assert lire(client, auth, cid)["direct"] is None  # brouillon rédigé : plus rien à reprendre
    fiche = client.get(f"/api/patients/{patient['id']}", headers=auth).json()
    assert [c["en_direct"] for c in fiche["consultations"]] == [False]


def test_next_recorder_number_follows_the_packets_already_received(client, auth, direct, whisper):
    cid = direct["id"]
    envoyer(client, auth, cid, 0, webm([1, 0, 2]))
    envoyer(client, auth, cid, 0, webm([3, 0, 0]), segment=1)  # première reprise
    assert lire(client, auth, cid)["direct"]["segment"] == 2
    envoyer(client, auth, cid, 1, cluster(4), segment=3)  # paquet en avance (le 0 de la reprise 3 manque)
    assert lire(client, auth, cid)["direct"]["segment"] == 4


def test_resume_after_a_long_interruption_loses_nothing(client, auth, direct, whisper):
    cid = direct["id"]
    envoyer(client, auth, cid, 0, webm([1, 0, 2]), duree_ms=3000)
    vieillir(cid)
    c = lire(client, auth, cid)
    # Expirée, mais rien n'est effacé : on dit au médecin de reprendre ou de terminer, pas de tout recommencer.
    assert c["status"] == "error" and "reprenez" in c["warnings"][0], c["warnings"]
    assert c["direct"]["ouvert"]
    r = reprendre(client, auth, c["id"])
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "processing" and r.json()["warnings"] == []
    assert r.json()["direct"] == {"ouvert": True, "segment": 1, "secondes": 3, "notes": []}
    envoyer(client, auth, cid, 0, webm([3, 0, 0]), segment=1)
    client.post(f"/api/consultations/{cid}/direct/fin", json={"segment": 1, "paquets": 1}, headers=auth)
    c = lire(client, auth, cid)
    assert c["status"] == "draft"
    assert c["transcription"].split() == ["parole1", "parole2", "parole3"]
    assert not any("manque" in w for w in c["warnings"]), c["warnings"]


def test_packet_arriving_after_expiry_is_kept(client, auth, direct, whisper):
    """PC en veille deux heures pendant l'enregistrement : à son réveil, le paquet suivant n'est pas refusé (le
    navigateur l'aurait jeté)."""
    cid = direct["id"]
    envoyer(client, auth, cid, 0, webm([1, 0, 0]))
    vieillir(cid)
    assert lire(client, auth, cid)["status"] == "error"
    assert envoyer(client, auth, cid, 1, cluster(2) + cluster(2) + cluster(0) + cluster(0)).json()["recu"] is True
    c = lire(client, auth, cid)
    assert c["status"] == "processing" and c["warnings"] == []
    assert transcription(cid).split() == ["parole1", "parole2"]


def test_resume_while_still_in_progress_restarts_the_expiry_delay(client, auth, direct, whisper):
    cid = direct["id"]
    with SessionLocal() as db:
        db.get(Consultation, cid).flux.mis_a_jour = datetime.now(UTC) - timedelta(minutes=50)
        db.commit()
    assert reprendre(client, auth, cid).json()["status"] == "processing"
    with SessionLocal() as db:
        c = db.get(Consultation, cid)
        assert not expirer_si_bloquee(c)
        mis_a_jour = c.flux.mis_a_jour.replace(tzinfo=c.flux.mis_a_jour.tzinfo or UTC)
        assert datetime.now(UTC) - mis_a_jour < timedelta(minutes=1)


def test_resume_rules(client, auth, patient, direct, whisper):
    cid = direct["id"]
    autre = make_doctor(client, "autre@example.com")
    assert reprendre(client, autre, cid).status_code == 404
    with SessionLocal() as db:
        db.get(Consultation, cid).flux.segment = flux.SEGMENT_MAX - 1  # plus aucun numéro d'enregistreur libre
        db.commit()
    assert reprendre(client, auth, cid).status_code == 409
    with SessionLocal() as db:
        db.get(Consultation, cid).flux.segment = 0
        db.commit()
    envoyer(client, auth, cid, 0, webm([1, 0, 2, 2]))
    client.post(f"/api/consultations/{cid}/direct/fin", headers=auth)
    assert lire(client, auth, cid)["status"] == "draft"
    assert reprendre(client, auth, cid).status_code == 409  # brouillon rédigé
    texte = client.post(f"/api/patients/{patient['id']}/consultations/text",
                        json={"transcription": "Toux depuis trois jours.", "consentement": CONSENTEMENT},
                        headers=auth).json()
    assert reprendre(client, auth, texte["id"]).status_code == 409  # pas une écoute en direct


def test_packet_duration_rules(client, auth, direct, whisper):
    cid = direct["id"]
    assert envoyer(client, auth, cid, 0, webm([1]), duree_ms=-1).status_code == 422
    assert envoyer(client, auth, cid, 0, webm([1]), duree_ms=11 * 60 * 1000).status_code == 422
    assert envoyer(client, auth, cid, 0, webm([1])).status_code == 202  # sans durée (navigateur d'avant) : 0
    assert lire(client, auth, cid)["direct"]["secondes"] == 0


def test_relaunch_after_a_failure_at_the_end(client, auth, patient, direct, whisper):
    cid = direct["id"]
    envoyer(client, auth, cid, 0, webm([1, 0, 2, 2]))
    whisper.panne = True
    client.post(f"/api/consultations/{cid}/direct/fin", headers=auth)
    c = lire(client, auth, cid)
    assert c["status"] == "error" and c["direct"] == {"ouvert": False, "segment": 1, "secondes": 0, "notes": []}
    # La fiche propose « Relancer la rédaction » (13.1c2), pas « Reprendre ».
    resume = client.get(f"/api/patients/{patient['id']}", headers=auth).json()["consultations"][0]
    assert resume["a_relancer"] and not resume["en_direct"]
    assert reprendre(client, auth, cid).status_code == 409  # terminé : on relance la rédaction, on ne réenregistre pas
    whisper.panne = False
    r = client.post(f"/api/consultations/{cid}/direct/fin", headers=auth)  # « Relancer »
    assert r.status_code == 202, r.text
    c = lire(client, auth, cid)
    assert c["status"] == "draft" and c["transcription"].split() == ["parole1", "parole2"]


def test_relaunch_after_the_worker_lost_the_end(client, auth, direct, whisper, monkeypatch):
    from app.routers import consultations

    cid = direct["id"]
    envoyer(client, auth, cid, 0, webm([1, 0, 2, 0, 0]))
    perdue = []
    with monkeypatch.context() as m:
        m.setattr(consultations.transcrire_flux_celery, "delay", lambda *a: perdue.append(a))
        client.post(f"/api/consultations/{cid}/direct/fin", headers=auth)  # tâche jamais exécutée (worker arrêté)
    assert perdue
    vieillir(cid)
    c = lire(client, auth, cid)
    assert c["status"] == "error" and "relancée" in c["warnings"][0], c["warnings"]
    assert client.post(f"/api/consultations/{cid}/direct/fin", headers=auth).status_code == 202
    c = lire(client, auth, cid)
    assert c["status"] == "draft" and c["transcription"].split() == ["parole1", "parole2"]


def test_finishing_is_refused_for_a_ready_or_ordinary_consultation(client, auth, patient, direct, whisper):
    cid = direct["id"]
    envoyer(client, auth, cid, 0, webm([1, 0, 2, 2]))
    client.post(f"/api/consultations/{cid}/direct/fin", headers=auth)
    assert lire(client, auth, cid)["status"] == "draft"
    assert client.post(f"/api/consultations/{cid}/direct/fin", headers=auth).status_code == 409
    texte = client.post(f"/api/patients/{patient['id']}/consultations/text",
                        json={"transcription": "Toux depuis trois jours.", "consentement": CONSENTEMENT},
                        headers=auth).json()
    assert client.post(f"/api/consultations/{texte['id']}/direct/fin", headers=auth).status_code == 409


# ---------- Vrai WebM/Opus (PyAV) : rien de perdu, rien en double ----------

def vrai_webm(secondes: int) -> tuple[bytes, np.ndarray]:
    """Son de 2 s, silence de 2 s, etc. encodé en Opus 32 kbit/s, Clusters à taille inconnue comme Chrome."""
    import av

    taux = 48000
    t = np.arange(secondes * taux) / taux
    son = (0.3 * np.sin(2 * np.pi * 440 * t) * ((t % 4) < 2)).astype(np.float32)
    sortie = io.BytesIO()
    with av.open(sortie, "w", format="webm", options={"live": "1", "cluster_time_limit": "1000"}) as c:
        s = c.add_stream("libopus", rate=taux, layout="mono")
        s.bit_rate = 32000
        for i in range(0, len(son), 960):
            trame = av.AudioFrame.from_ndarray(son[None, i:i + 960], format="fltp", layout="mono")
            trame.sample_rate = taux
            for p in s.encode(trame):
                c.mux(p)
        for p in s.encode(None):
            c.mux(p)
    return sortie.getvalue(), son


def test_real_opus_stream_cut_anywhere_loses_nothing(client, auth, direct, fake_llm, monkeypatch):
    octets, _ = vrai_webm(12)
    entendu = []

    def whisper(audio, langue=None, mots=False):
        entendu.append(audio)
        return llm.Transcription("mot", "he", 0.99)

    def paroles(audio):  # passages de son : énergie par tranches de 10 ms
        actif = np.abs(audio[: len(audio) // 160 * 160]).reshape(-1, 160).max(axis=1) > 0.05
        return [(a * 160, b * 160) for a, b, _ in runs(actif.astype(np.float32))]

    monkeypatch.setattr(flux, "_paroles", paroles)
    monkeypatch.setattr(llm.transcription, "transcrire_audio", whisper)
    monkeypatch.setattr(llm.transcription, "langues_probables", lambda audio: {"he": 1.0})
    taille = len(octets) // 5
    for n, p in enumerate(decouper(octets, [taille - 7, taille + 13, taille, taille - 31])):
        assert envoyer(client, auth, direct["id"], n, p).status_code == 202
    assert len(entendu) >= 2  # transcrit pendant l'enregistrement, pas tout à la fin
    client.post(f"/api/consultations/{direct['id']}/direct/fin", headers=auth)
    # 12 s dont 6 s de son : chaque seconde de son entendue une fois et une seule (à 2 % près : préambules Opus).
    son = sum(int((np.abs(a) > 0.05).sum()) for a in entendu)
    tout = flux._decoder(octets)
    attendu = int((np.abs(tout) > 0.05).sum())
    assert abs(son - attendu) / attendu < 0.02, (son, attendu)
