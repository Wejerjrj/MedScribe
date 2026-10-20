import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import select

from app import security
from app.database import SessionLocal
from app.models import AuditLog
from tests.conftest import AUDIO, PROFIL, TEXTE, make_doctor


def test_auth_required(client):
    assert client.get("/api/patients").status_code == 401
    assert client.get("/api/patients", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_register_login_me(client):
    h = make_doctor(client)
    me = client.get("/api/auth/me", headers=h).json()
    assert me["email"] == "doc@example.com" and "password" not in me and "password_hash" not in me


def test_duplicate_email_and_bad_login(client):
    make_doctor(client)
    dup = client.post("/api/auth/register", json={**PROFIL, "email": "DOC@example.com", "password": "motdepasse-solide"})
    assert dup.status_code == 409
    bad = client.post("/api/auth/login", data={"username": "doc@example.com", "password": "mauvais"})
    assert bad.status_code == 401


class FakeRedis:
    """Compteurs en mémoire : juste ce qu'utilise le limiteur de débit."""

    def __init__(self):
        self.counts = {}

    def incr(self, key):
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]

    def expire(self, key, seconds):
        pass


class DeadRedis:
    def incr(self, key):
        raise security.redis.ConnectionError("Redis injoignable")


def test_login_rate_limit(client, monkeypatch):
    monkeypatch.setattr(security.get_settings(), "rate_limit_enabled", True)
    monkeypatch.setattr(security, "redis_client", FakeRedis())
    codes = [client.post("/api/auth/login", data={"username": "a@b.co", "password": "x"}).status_code for _ in range(12)]
    assert codes[-1] == 429 and codes[0] == 401


def test_rate_limit_fails_open_when_redis_is_down(client, monkeypatch):
    """Une panne Redis ne doit jamais empêcher un médecin de se connecter."""
    monkeypatch.setattr(security.get_settings(), "rate_limit_enabled", True)
    monkeypatch.setattr(security, "redis_client", DeadRedis())
    r = client.post("/api/auth/login", data={"username": "a@b.co", "password": "x"})
    assert r.status_code == 401


def test_patient_crud_and_search(client, auth, patient):
    client.post("/api/patients", json={"nom": "Martin", "prenom": "Léa"}, headers=auth)
    assert len(client.get("/api/patients", headers=auth).json()) == 2
    found = client.get("/api/patients?q=dup", headers=auth).json()
    assert [p["nom"] for p in found] == ["Dupont"]
    assert client.post("/api/patients", json={"nom": "", "prenom": "x"}, headers=auth).status_code == 422


def test_tenant_isolation(client, auth, patient, fake_llm):
    other = make_doctor(client, "autre@example.com")
    pid = patient["id"]
    assert client.get(f"/api/patients/{pid}", headers=other).status_code == 404
    assert client.delete(f"/api/patients/{pid}", headers=other).status_code == 404
    r = client.post(f"/api/patients/{pid}/consultations/text", json=TEXTE, headers=auth)
    cid = r.json()["id"]
    assert client.get(f"/api/consultations/{cid}", headers=other).status_code == 404
    assert client.post(f"/api/patients/{pid}/consultations/text", json=TEXTE, headers=other).status_code == 404
    assert client.get("/api/patients", headers=other).json() == []


def test_consultation_workflow(client, auth, patient, fake_llm):
    pid = patient["id"]
    r = client.post(f"/api/patients/{pid}/consultations/text", json=TEXTE, headers=auth)
    assert r.status_code == 201
    c = r.json()
    assert c["status"] == "draft" and c["warnings"] == [] and c["compte_rendu"]["symptomes"] == ["Toux", "Fièvre"]

    # PDF refusé tant que non validé
    assert client.get(f"/api/consultations/{c['id']}/pdf", headers=auth).status_code == 409

    # Le médecin corrige
    c["compte_rendu"]["diagnostic_presume"] = "Bronchite aiguë"
    upd = client.patch(f"/api/consultations/{c['id']}", json={"compte_rendu": c["compte_rendu"], "ordonnance": c["ordonnance"]}, headers=auth)
    assert upd.json()["compte_rendu"]["diagnostic_presume"] == "Bronchite aiguë"

    # Validation puis verrouillage
    assert client.post(f"/api/consultations/{c['id']}/validate", headers=auth).json()["status"] == "validated"
    assert client.patch(f"/api/consultations/{c['id']}", json={"compte_rendu": c["compte_rendu"], "ordonnance": c["ordonnance"]}, headers=auth).status_code == 409
    assert client.post(f"/api/consultations/{c['id']}/validate", headers=auth).status_code == 409

    for kind in ("cr", "ordonnance"):
        pdf = client.get(f"/api/consultations/{c['id']}/pdf?kind={kind}", headers=auth)
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert client.get(f"/api/consultations/{c['id']}/pdf?kind=hack", headers=auth).status_code == 422

    detail = client.get(f"/api/patients/{pid}", headers=auth).json()
    assert detail["consultations"][0]["motif"] == "Toux et fièvre"


def test_hallucinated_medication_is_flagged(client, auth, patient, fake_llm):
    fake_llm["extra_med"] = "Moxypen"
    r = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth)
    assert any("Moxypen" in w for w in r.json()["warnings"])


def test_audio_upload_rules(client, auth, patient, fake_llm, monkeypatch):
    url = f"/api/patients/{patient['id']}/consultations/audio"
    bad = client.post(url, data=AUDIO, files={"audio": ("virus.exe", b"x", "application/octet-stream")}, headers=auth)
    assert bad.status_code == 415
    monkeypatch.setattr(security.get_settings(), "max_audio_mb", 0)
    big = client.post(url, data=AUDIO, files={"audio": ("a.mp3", b"x" * 10, "audio/mpeg")}, headers=auth)
    assert big.status_code == 413
    monkeypatch.setattr(security.get_settings(), "max_audio_mb", 25)
    ok = client.post(url, data=AUDIO, files={"audio": ("a.webm", b"fake-audio", "audio/webm")}, headers=auth)
    # 202 : accepté, l'analyse se fait en arrière-plan (Celery) et le front interroge jusqu'à la fin.
    assert ok.status_code == 202 and ok.json()["source"] == "audio" and ok.json()["status"] == "processing"
    done = client.get(f"/api/consultations/{ok.json()['id']}", headers=auth).json()
    assert done["status"] == "draft" and done["compte_rendu"]["motif_consultation"] == "Toux et fièvre"


@pytest.fixture
def allergique(client, auth):
    r = client.post("/api/patients", json={"nom": "Durand", "prenom": "Alice", "allergies": "Pénicilline"},
                    headers=auth)
    return r.json()


@pytest.fixture
def audit_espion(monkeypatch):
    """Remplace l'appel à Claude de l'audit pharmacologique et note ce qu'il a reçu."""
    from app import llm

    appels = []

    def audit(ordonnance, antecedents, langue="fr"):
        appels.append((ordonnance, antecedents))
        return "🚨 ALERTE PHARMACOLOGIQUE : allergie à la pénicilline."

    monkeypatch.setattr(llm, "audit_pharmacologique", audit)
    return appels


def test_pharmaco_audit_runs_on_text_consultation(client, auth, allergique, fake_llm, audit_espion):
    r = client.post(f"/api/patients/{allergique['id']}/consultations/text", json={**TEXTE, "consentement": "Alice Durand"},
                    headers=auth)
    ordonnance, dossier = audit_espion[0]  # le dossier permanent du patient (étape 7.2)
    assert "Allergies : Pénicilline." in dossier and ordonnance["medicaments"][0]["nom"] == "Paracétamol 1 g"
    assert r.json()["warnings"][0].startswith("🚨 ALERTE PHARMACOLOGIQUE")  # en tête de liste


def test_pharmaco_audit_runs_on_audio_consultation(client, auth, allergique, fake_llm, audit_espion):
    r = client.post(f"/api/patients/{allergique['id']}/consultations/audio",
                    data={"consentement": "Alice Durand"}, files={"audio": ("a.webm", b"fake-audio", "audio/webm")}, headers=auth)
    c = client.get(f"/api/consultations/{r.json()['id']}", headers=auth).json()
    assert "Allergies : Pénicilline." in audit_espion[0][1]
    assert c["status"] == "draft" and c["warnings"][0].startswith("🚨 ALERTE PHARMACOLOGIQUE")


def test_audio_is_written_to_the_shared_folder(client, auth, patient, fake_llm, monkeypatch, tmp_path):
    """En Docker, API et worker sont deux conteneurs : l'audio doit être déposé dans le dossier partagé."""
    from app.routers import consultations

    partage = tmp_path / "audio-partage"
    monkeypatch.setattr(security.get_settings(), "audio_tmp_dir", str(partage))
    chemins = []
    monkeypatch.setattr(consultations.process_audio_task_celery, "delay", lambda cid, did, path: chemins.append(path))
    r = client.post(f"/api/patients/{patient['id']}/consultations/audio",
                    data=AUDIO, files={"audio": ("a.webm", b"fake-audio", "audio/webm")}, headers=auth)
    assert r.status_code == 202
    assert chemins and Path(chemins[0]).parent == partage and Path(chemins[0]).read_bytes() == b"fake-audio"


def test_audio_queue_down_leaves_no_orphan_file(client, auth, patient, monkeypatch, tmp_path):
    from app.routers import consultations

    monkeypatch.setattr(security.get_settings(), "audio_tmp_dir", str(tmp_path))

    def redis_en_panne(*args):
        raise ConnectionError("broker injoignable")

    monkeypatch.setattr(consultations.process_audio_task_celery, "delay", redis_en_panne)
    r = client.post(f"/api/patients/{patient['id']}/consultations/audio",
                    data=AUDIO, files={"audio": ("a.webm", b"fake-audio", "audio/webm")}, headers=auth)
    assert r.status_code == 503
    assert list(tmp_path.iterdir()) == []  # aucun fichier audio orphelin
    consultation = client.get(f"/api/patients/{patient['id']}", headers=auth).json()["consultations"][0]
    assert consultation["status"] == "error"  # pas bloquée « en cours » pour toujours


def test_audio_failure_marks_consultation_in_error(client, auth, patient, monkeypatch):
    from app import llm

    def boom(*_):
        raise llm.LLMError("Aucune parole exploitable détectée dans l'audio.", status=422)

    monkeypatch.setattr(llm, "extract_from_audio", boom)
    r = client.post(f"/api/patients/{patient['id']}/consultations/audio",
                    data=AUDIO, files={"audio": ("a.webm", b"fake-audio", "audio/webm")}, headers=auth)
    c = client.get(f"/api/consultations/{r.json()['id']}", headers=auth).json()
    assert c["status"] == "error" and "parole" in c["warnings"][0]


def test_llm_failure_returns_502(client, auth, patient, monkeypatch):
    from app import llm

    def boom(*_):
        raise llm.LLMError("Le service d'IA est momentanément indisponible.")

    monkeypatch.setattr(llm, "extract_from_text", boom)
    r = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth)
    assert r.status_code == 502 and "indisponible" in r.json()["detail"]


def test_data_encrypted_at_rest(client, auth, patient, fake_llm):
    client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth)
    from app.database import engine

    path = engine.url.database
    raw = sqlite3.connect(path)
    phone = raw.execute("select telephone from patients").fetchone()[0]
    transcription, cr = raw.execute("select transcription, compte_rendu from consultations").fetchone()
    assert "507654321" not in phone and "bronchite" not in transcription and "Bronchite" not in cr
    # ...mais l'API les relit en clair
    assert client.get(f"/api/patients/{patient['id']}", headers=auth).json()["telephone"] == "+972507654321"


def test_audit_log_has_no_medical_content(client, auth, patient, fake_llm):
    client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth)
    client.get(f"/api/patients/{patient['id']}", headers=auth)
    with SessionLocal() as db:
        actions = {(a.action, a.entity) for a in db.scalars(select(AuditLog))}
    assert {("login", "auth"), ("create", "patient"), ("create", "consultation"), ("view", "patient")} <= actions
    assert client.get("/api/audit", headers=auth).status_code == 200


def test_delete_patient_cascades_and_export(client, auth, patient, fake_llm):
    pid = patient["id"]
    client.post(f"/api/patients/{pid}/consultations/text", json=TEXTE, headers=auth)
    exp = client.get(f"/api/patients/{pid}/export", headers=auth).json()
    assert exp["patient"]["nom"] == "Dupont" and len(exp["consultations"]) == 1
    # Aucune consultation validée : rien à conserver, le patient est réellement effacé.
    assert client.delete(f"/api/patients/{pid}", headers=auth).json() == {"resultat": "supprime"}
    assert client.get(f"/api/patients/{pid}", headers=auth).status_code == 404
    with SessionLocal() as db:
        from app.models import Consultation
        assert db.scalars(select(Consultation)).all() == []


def test_health_config_and_headers(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    cfg = client.get("/api/config").json()
    assert cfg["demo"] is False
    r = client.get("/")
    assert r.status_code == 200 and "default-src 'self'" in r.headers["content-security-policy"]
    assert client.get("/api/health").headers["cache-control"] == "no-store"


def test_overloaded_ai_returns_503_and_keeps_nothing(client, auth, patient, monkeypatch):
    from app import llm

    def overloaded(*_):
        raise llm.LLMError("Le service d'IA est surchargé en ce moment. Réessayez dans quelques instants.", status=503)

    monkeypatch.setattr(llm, "extract_from_text", overloaded)
    r = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth)
    assert r.status_code == 503 and "surchargé" in r.json()["detail"]
    assert client.get(f"/api/patients/{patient['id']}", headers=auth).json()["consultations"] == []


def analyse_en_cours(patient_id: int, depuis_minutes: int) -> int:
    """Insère une consultation audio « en cours » démarrée il y a `depuis_minutes` minutes."""
    from datetime import UTC, datetime, timedelta

    from app.models import Consultation

    with SessionLocal() as db:
        c = Consultation(
            patient_id=patient_id, source="audio", status="processing", transcription="",
            compte_rendu={"motif_consultation": "", "symptomes": [], "diagnostic_presume": ""},
            ordonnance={"medicaments": [], "examens_a_realiser": [], "recommandations_generales": ""},
            warnings=[], model="processing", prompt_version="processing",
            created_at=datetime.now(UTC) - timedelta(minutes=depuis_minutes),
        )
        db.add(c)
        db.commit()
        return c.id


def test_api_restart_does_not_kill_running_audio_analysis(client, auth, patient):
    """L'analyse tourne dans le worker : un redémarrage de l'API (mise à jour...) ne doit pas l'interrompre."""
    from app.main import _expirer_analyses_bloquees

    recente = analyse_en_cours(patient["id"], depuis_minutes=5)
    ancienne = analyse_en_cours(patient["id"], depuis_minutes=120)
    _expirer_analyses_bloquees()  # ce que fait l'API à son démarrage
    statuts = {c["id"]: c["status"] for c in client.get(f"/api/patients/{patient['id']}", headers=auth).json()["consultations"]}
    assert statuts == {recente: "processing", ancienne: "error"}


def test_stuck_audio_analysis_expires_while_doctor_waits(client, auth, patient):
    """Worker planté en pleine analyse : en interrogeant la consultation, le médecin finit par voir une erreur claire."""
    cid = analyse_en_cours(patient["id"], depuis_minutes=120)
    c = client.get(f"/api/consultations/{cid}", headers=auth).json()
    assert c["status"] == "error" and "délai" in c["warnings"][0]
    recente = analyse_en_cours(patient["id"], depuis_minutes=5)
    assert client.get(f"/api/consultations/{recente}", headers=auth).json()["status"] == "processing"


def test_late_worker_result_does_not_revive_expired_consultation(client, auth, patient, fake_llm):
    """Si le worker termine après l'expiration, son résultat est ignoré (le médecin a déjà vu l'erreur)."""
    from app.worker import process_audio_task_celery

    cid = analyse_en_cours(patient["id"], depuis_minutes=120)
    client.get(f"/api/consultations/{cid}", headers=auth)  # expire
    process_audio_task_celery(cid, 1, "/chemin/inexistant.webm")
    assert client.get(f"/api/consultations/{cid}", headers=auth).json()["status"] == "error"


@pytest.mark.parametrize("recherche, trouve", [
    ("Jean Dupont", True), ("Dupont Jean", True), ("dup", True), ("  jean   DUPONT ", True),
    ("Jean Martin", False), ("_", False), ("%", False),
])
def test_patient_search_word_by_word(client, auth, patient, recherche, trouve):
    """Le médecin tape souvent le nom complet : chaque mot doit figurer dans le nom ou le prénom."""
    noms = [p["nom"] for p in client.get("/api/patients", params={"q": recherche}, headers=auth).json()]
    assert (noms == ["Dupont"]) is trouve


def test_drug_autocomplete(client, auth):
    assert client.get("/api/medicaments/search", params={"q": "acam"}).status_code == 401  # réservé aux médecins
    resultats = client.get("/api/medicaments/search", params={"q": "acam"}, headers=auth).json()["resultats"]
    assert all(r.upper().startswith("ACAM") for r in resultats) and 0 < len(resultats) <= 10
    assert any(r.startswith("ACAMOL") for r in resultats)  # registre israélien
    assert client.get("/api/medicaments/search", params={"q": "d"}, headers=auth).status_code == 422


def test_update_patient_including_allergies(client, auth, patient):
    corps = {"nom": "Dupont", "prenom": "Jean", "telephone": "0612345678", "antecedents": "Allergie à la pénicilline"}
    r = client.put(f"/api/patients/{patient['id']}", json=corps, headers=auth)
    assert r.status_code == 200 and r.json()["antecedents"] == "Allergie à la pénicilline"
    autre = make_doctor(client, "autre@example.com")
    assert client.put(f"/api/patients/{patient['id']}", json=corps, headers=autre).status_code == 404


def test_delete_consultation(client, auth, patient, fake_llm):
    cid = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE,
                      headers=auth).json()["id"]
    autre = make_doctor(client, "autre@example.com")
    assert client.delete(f"/api/consultations/{cid}", headers=autre).status_code == 404
    assert client.delete(f"/api/consultations/{cid}", headers=auth).json() == {"resultat": "supprime"}  # brouillon
    assert client.get(f"/api/consultations/{cid}", headers=auth).status_code == 404
    assert any(a["action"] == "delete" and a["entity_id"] == cid for a in client.get("/api/audit", headers=auth).json())


def test_demo_mode_seeds_a_fictional_account(client, monkeypatch):
    """Démo publique (données 100 % fictives) : compte prêt à l'emploi, identifiants affichés, création idempotente."""
    from app.demo import DEMO_EMAIL, seed_demo

    monkeypatch.setattr(security.get_settings(), "demo_mode", True)
    with SessionLocal() as db:
        seed_demo(db)
        seed_demo(db)  # deuxième démarrage : rien n'est dupliqué
    cfg = client.get("/api/config").json()
    assert cfg["demo"] and cfg["demo_email"] == DEMO_EMAIL
    token = client.post("/api/auth/login", data={"username": cfg["demo_email"], "password": cfg["demo_password"]}).json()
    h = {"Authorization": f"Bearer {token['access_token']}"}
    patients = client.get("/api/patients", headers=h).json()
    assert {p["nom"] for p in patients} == {"דוגמה", "בדוי"}  # étape 13.3 : un cabinet israélien, en hébreu
    me = client.get("/api/auth/me", headers=h).json()
    assert (me["pays"], me["fuseau"], me["langue"]) == ("IL", "Asia/Jerusalem", "he")
    assert me["numero_licence"] and len(me["code_postal"]) == 7 and me["telephone"].startswith("+972")


# ---------- Verrouillage du compte (force brute) ----------

def connexion(client, mot_de_passe, email="doc@example.com"):
    return client.post("/api/auth/login", data={"username": email, "password": mot_de_passe})


def test_account_locks_after_five_wrong_passwords(client, auth):
    for _ in range(5):
        assert connexion(client, "mauvais").status_code == 401
    # Verrouillé : même le BON mot de passe est refusé, avec le même message qu'une erreur ordinaire.
    r = connexion(client, "motdepasse-solide")
    assert r.status_code == 401 and r.json()["detail"] == connexion(client, "x", "inconnu@example.com").json()["detail"]
    actions = [a["action"] for a in client.get("/api/audit", headers=auth).json()]
    assert "account_locked" in actions and "login_refused_locked" in actions and actions.count("login_failed") == 5


def test_lock_expires(client, auth):
    from app.models import Doctor

    for _ in range(5):
        connexion(client, "mauvais")
    with SessionLocal() as db:  # 15 minutes plus tard...
        from datetime import UTC, datetime, timedelta

        doc = db.scalar(select(Doctor).where(Doctor.email == "doc@example.com"))
        doc.locked_until = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
    assert connexion(client, "motdepasse-solide").status_code == 200


def test_successful_login_resets_the_counter(client, auth):
    for _ in range(4):
        connexion(client, "mauvais")
    assert connexion(client, "motdepasse-solide").status_code == 200
    for _ in range(4):
        connexion(client, "mauvais")
    assert connexion(client, "motdepasse-solide").status_code == 200  # 4 + 4 échecs non consécutifs : pas de verrou


def test_lock_settings_are_configurable(client, auth, monkeypatch):
    monkeypatch.setattr(security.get_settings(), "login_max_attempts", 2)
    connexion(client, "mauvais")
    connexion(client, "mauvais")
    assert connexion(client, "motdepasse-solide").status_code == 401


# ---------- Session glissante et inactivité ----------

def test_refresh_gives_a_new_working_token(client, auth):
    r = client.post("/api/auth/refresh", headers=auth)
    assert r.status_code == 200
    nouveau = {"Authorization": "Bearer " + r.json()["access_token"]}
    assert client.get("/api/auth/me", headers=nouveau).status_code == 200
    assert client.post("/api/auth/refresh").status_code == 401  # sans session, rien à renouveler


def test_expired_token_cannot_be_refreshed(client, auth):
    """Inactivité : sans renouvellement, la session meurt côté serveur, même si le navigateur est contourné."""
    from datetime import UTC, datetime, timedelta

    import jwt

    expire = jwt.encode({"sub": "1", "exp": datetime.now(UTC) - timedelta(seconds=1)}, "x" * 48, algorithm="HS256")
    h = {"Authorization": f"Bearer {expire}"}
    assert client.post("/api/auth/refresh", headers=h).status_code == 401
    assert client.get("/api/patients", headers=h).status_code == 401


def test_session_settings(client):
    from app.config import Settings, get_settings

    # Valeur PAR DÉFAUT du projet (un .env local peut la modifier) : session courte, prolongée si le médecin est actif.
    assert Settings.model_fields["access_token_minutes"].default <= 30
    assert client.get("/api/config").json()["idle_minutes"] == get_settings().session_idle_minutes


# ---------- Révocation des sessions ----------

def test_logout_revokes_the_token_on_every_device(client, auth):
    autre_appareil = {"Authorization": "Bearer " + connexion(client, "motdepasse-solide").json()["access_token"]}
    assert client.post("/api/auth/logout", headers=auth).status_code == 204
    assert client.get("/api/auth/me", headers=auth).status_code == 401  # le jeton volé ne sert plus à rien
    assert client.get("/api/auth/me", headers=autre_appareil).status_code == 401
    assert connexion(client, "motdepasse-solide").status_code == 200  # on peut évidemment se reconnecter


def test_password_change(client, auth):
    autre_appareil = {"Authorization": "Bearer " + connexion(client, "motdepasse-solide").json()["access_token"]}
    faux = client.post("/api/auth/password", json={"current_password": "faux", "new_password": "nouveau-mdp-solide"}, headers=auth)
    assert faux.status_code == 400
    court = client.post("/api/auth/password", json={"current_password": "motdepasse-solide", "new_password": "court"}, headers=auth)
    assert court.status_code == 422
    r = client.post("/api/auth/password", json={"current_password": "motdepasse-solide", "new_password": "nouveau-mdp-solide"},
                    headers=auth)
    assert r.status_code == 200
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + r.json()["access_token"]}).status_code == 200
    assert client.get("/api/auth/me", headers=autre_appareil).status_code == 401  # autres sessions fermées
    assert connexion(client, "motdepasse-solide").status_code == 401
    assert connexion(client, "nouveau-mdp-solide").status_code == 200
    actions = [a["action"] for a in client.get("/api/audit", headers={"Authorization": "Bearer " + r.json()["access_token"]}).json()]
    assert "password_changed" in actions and "password_change_failed" in actions


def test_token_without_session_version_is_rejected(client, auth):
    from datetime import UTC, datetime, timedelta

    import jwt

    ancien = jwt.encode({"sub": "1", "exp": datetime.now(UTC) + timedelta(minutes=5)}, "x" * 48, algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {ancien}"}).status_code == 401


def test_rpps_must_be_eleven_digits(client):
    """Le RPPS (imprimé sur les PDF) est l'identifiant national à 11 chiffres ; il reste facultatif."""
    def inscription(email, rpps):
        corps = {**PROFIL, "email": email, "password": "motdepasse-solide"}
        if rpps is not None:
            corps["rpps"] = rpps
        return client.post("/api/auth/register", json=corps).status_code

    assert inscription("a@example.com", "10101010101") == 201
    assert inscription("b@example.com", None) == 201
    for invalide in ("1234", "1010101010a", "101010101010", "1010 1010 101"):
        assert inscription(f"x{len(invalide)}{invalide[:2]}@example.com", invalide) == 422
