"""Step 14.3f2: the audio of a consultation sent as a single file waits for the worker ENCRYPTED on the disk
(`AUDIO_TMP_DIR`, Docker volume shared by the API and the worker); it is decrypted only in memory, for Whisper. A
dictation to Jarvis is no longer written to the disk at all.

Format (`app.crypto.FichierChiffre`): a random key for each file, itself encrypted by the server's key (Fernet: also read
by the old keys, 14.3f), then the audio in numbered AES-GCM chunks, the last one marked: a chunk changed, removed, moved
or added makes the file unreadable."""

import io
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

from app import crypto, llm, security
from app.database import SessionLocal
from app.models import Consultation
from app.worker import process_audio_task_celery
from tests.conftest import AUDIO, fake_extraction

SON = b"OggS\x00\x02" + "voix du patient : allergie à la pénicilline ".encode() * 3000  # ~140 Ko


def _ecrire(chemin, contenu: bytes, morceau: int = 1024 * 1024) -> None:
    with open(chemin, "wb") as f:
        ecrivain = crypto.FichierChiffre(f)
        for i in range(0, len(contenu), morceau):
            ecrivain.write(contenu[i:i + morceau])
        ecrivain.close()


@pytest.fixture
def petits_morceaux(monkeypatch):
    """Morceaux de 16 octets : un petit contenu suffit pour en avoir plusieurs."""
    monkeypatch.setattr(crypto, "MORCEAU_AUDIO", 16)


@pytest.fixture
def partage(monkeypatch, tmp_path):
    dossier = tmp_path / "audio-partage"
    monkeypatch.setattr(security.get_settings(), "audio_tmp_dir", str(dossier))
    return dossier


def _envoyer(client, auth, patient, contenu=SON):
    return client.post(f"/api/patients/{patient['id']}/consultations/audio", data=AUDIO,
                       files={"audio": ("consultation.webm", contenu, "audio/webm")}, headers=auth)


# ---------- What the shared disk sees ----------

def test_the_shared_folder_never_holds_the_audio_in_clear(client, auth, patient, partage, monkeypatch):
    from app.routers import consultations

    taches = []
    monkeypatch.setattr(consultations.process_audio_task_celery, "delay", lambda *args: taches.append(args))
    assert _envoyer(client, auth, patient).status_code == 202
    chemin = taches[0][2]
    brut = Path(chemin).read_bytes()
    assert b"OggS" not in brut and "pénicilline".encode() not in brut and b"voix du patient" not in brut
    assert crypto.lire_chiffre(chemin) == SON


def test_the_worker_gives_whisper_the_decrypted_audio_in_memory_then_deletes_the_file(client, auth, patient,
                                                                                    partage, monkeypatch):
    recu = []

    def espion(source, *_):
        assert not isinstance(source, str | bytes)  # jamais un chemin vers un fichier en clair
        recu.append(source.read())
        return fake_extraction()

    monkeypatch.setattr(llm.compte_rendu, "extract_from_audio", espion)
    r = _envoyer(client, auth, patient)
    assert recu == [SON]
    assert client.get(f"/api/consultations/{r.json()['id']}", headers=auth).json()["status"] == "draft"
    assert list(partage.iterdir()) == []


def test_an_unreadable_waiting_file_puts_the_consultation_in_error_and_is_deleted(client, auth, patient, partage,
                                                                                monkeypatch):
    """File changed on the disk (or dropped in clear text, before 14.3f2): nothing is given to Whisper."""
    from app.routers import consultations

    taches = []
    monkeypatch.setattr(consultations.process_audio_task_celery, "delay", lambda *args: taches.append(args))
    monkeypatch.setattr(llm.compte_rendu, "extract_from_audio", lambda *_: pytest.fail("Whisper ne doit rien recevoir"))
    _envoyer(client, auth, patient)
    cid, doctor_id, chemin = taches[0]
    with open(chemin, "wb") as f:
        f.write(SON)
    process_audio_task_celery(cid, doctor_id, chemin)
    with SessionLocal() as db:
        c = db.get(Consultation, cid)
        assert c.status == "error" and c.warnings and "pénicilline" not in c.warnings[0]
    assert list(partage.iterdir()) == []


# ---------- Le format ----------

@pytest.mark.parametrize("taille", [0, 1, 16, 17, 3 * 16 + 5], ids=["vide", "un_octet", "un_morceau_plein",
                                                                      "morceau_plus_un", "plusieurs"])
def test_any_length_is_read_back_exactly(tmp_path, petits_morceaux, taille):
    contenu = bytes(range(256)) * 2
    _ecrire(tmp_path / "a.bin", contenu[:taille], morceau=7)  # writes of a different size than the chunks
    assert crypto.lire_chiffre(tmp_path / "a.bin") == contenu[:taille]


def _morceaux(brut: bytes) -> tuple[bytes, list[bytes]]:
    """(header, encrypted chunks) of a file: to tamper with them in the tests."""
    lu = io.BytesIO(brut)
    entete = lu.read(len(crypto.ENTETE_AUDIO))
    taille_cle = lu.read(2)
    entete += taille_cle + lu.read(int.from_bytes(taille_cle, "big"))
    morceaux = []
    while taille := lu.read(4):
        morceaux.append(taille + lu.read(int.from_bytes(taille, "big")))
    return entete, morceaux


@pytest.mark.parametrize("falsifier", [
    lambda e, m: e + b"".join(m)[:-1] + bytes([b"".join(m)[-1] ^ 1]),  # one bit changed
    lambda e, m: e + b"".join(m[:-1]),  # last chunk removed (file cut)
    lambda e, m: e + m[1] + m[0] + b"".join(m[2:]),  # two chunks swapped
    lambda e, m: e + b"".join(m) + m[-1],  # chunk added after the end
    lambda e, m: e + b"".join(m) + b"\x00\x00",  # octets en trop
    lambda e, m: e[:-1],  # key cut
    lambda e, m: SON,  # fichier en clair
    lambda e, m: b"",  # fichier vide
], ids=["bit_change", "coupe", "echange", "ajout", "octets_en_trop", "cle_coupee", "en_clair", "vide"])
def test_an_altered_file_is_refused(tmp_path, petits_morceaux, falsifier):
    _ecrire(tmp_path / "a.bin", SON[:100])
    entete, morceaux = _morceaux((tmp_path / "a.bin").read_bytes())
    assert len(morceaux) == 7
    (tmp_path / "b.bin").write_bytes(falsifier(entete, morceaux))
    with pytest.raises(crypto.FichierIllisible):
        crypto.lire_chiffre(tmp_path / "b.bin")


def test_two_files_of_the_same_audio_share_nothing(tmp_path):
    """A new key per file: two uploads of the same audio do not look alike."""
    _ecrire(tmp_path / "a.bin", SON)
    _ecrire(tmp_path / "b.bin", SON)
    a, b = (tmp_path / "a.bin").read_bytes(), (tmp_path / "b.bin").read_bytes()
    assert a[100:200] != b[100:200] and a[-64:] != b[-64:]


def test_a_file_waiting_during_a_key_rotation_is_still_read(tmp_path, monkeypatch):
    reglages = security.get_settings()
    ancienne, nouvelle, autre = (Fernet.generate_key().decode() for _ in range(3))
    monkeypatch.setattr(reglages, "encryption_key", ancienne)
    monkeypatch.setattr(reglages, "encryption_old_keys", "")
    _ecrire(tmp_path / "a.bin", SON)
    monkeypatch.setattr(reglages, "encryption_key", nouvelle)
    monkeypatch.setattr(reglages, "encryption_old_keys", ancienne)
    assert crypto.lire_chiffre(tmp_path / "a.bin") == SON
    monkeypatch.setattr(reglages, "encryption_old_keys", autre)  # old key removed too early
    with pytest.raises(crypto.FichierIllisible):
        crypto.lire_chiffre(tmp_path / "a.bin")


# ---------- Dictation to Jarvis ----------

def test_a_jarvis_dictation_is_never_written_to_disk(client, auth, monkeypatch):
    import tempfile

    recu = []

    def espion(source):
        assert not isinstance(source, str | bytes)
        recu.append(source.read())
        return "Ouvre l'agenda."

    def interdit(*args, **kwargs):
        raise AssertionError("aucun fichier temporaire pour une dictée")

    monkeypatch.setattr(llm.transcription, "transcrire", espion)
    monkeypatch.setattr(tempfile, "NamedTemporaryFile", interdit)
    monkeypatch.setattr(tempfile, "mkstemp", interdit)
    r = client.post("/api/copilot/transcrire", files={"audio": ("dictee.webm", SON, "audio/webm")}, headers=auth)
    assert r.status_code == 200 and recu == [SON]
