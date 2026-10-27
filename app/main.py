"""Application FastAPI : routeurs, en-têtes de sécurité (CSP, HSTS, COOP / CORP), journal des requêtes sans
donnée, erreurs traduites, état de santé (`/api/health`), réglages publics (`/api/config`, dont « code et base à jour »)
et pages de l'interface."""

import hashlib
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import Engine, inspect, text

from app import consentement, couleurs, journaux
from app.brouillon import expirer_si_bloquee
from app.config import get_settings
from app.database import SessionLocal, engine
from app.i18n import ErreurApi, langue_courante, langue_demandee
from app.models import Consultation
from app.routers import (
    agenda,
    archives,
    auth,
    consultations,
    copilot,
    documents,
    espace_patient,
    export,
    fichiers,
    import_donnees,
    liens,
    medicaments,
    messagerie,
    messages,
    patients,
    prise_rdv,
    push,
    taches,
    zikaron,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("medscribe")
STATIC = Path(__file__).parent / "static"


def empreinte_code(racine: Path = Path(__file__).parent) -> str:
    """Empreinte du code Python de l'application tel qu'il est sur le disque. L'interface (static/) est relue à chaque
    requête, le Python seulement au lancement : un serveur lancé sans --reload avant une mise à jour sert une
    interface à jour avec une API périmée (bug de l'étape 11.1). Seuls les .py comptent (pas __pycache__)."""
    h = hashlib.sha256()
    for f in sorted(p for p in racine.rglob("*.py") if "__pycache__" not in p.parts):
        h.update(f.relative_to(racine).as_posix().encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()


EMPREINTE_AU_DEMARRAGE = empreinte_code()


def _code_a_jour() -> bool:
    try:
        return empreinte_code() == EMPREINTE_AU_DEMARRAGE
    except OSError:  # fichier verrouillé un instant (OneDrive) : pas de fausse alerte
        return True


MIGRATIONS = Path(__file__).parent.parent / "migrations"


def derniere_migration() -> str:
    return ScriptDirectory(str(MIGRATIONS)).get_current_head()


def base_a_jour(moteur: Engine = engine) -> bool:
    """La base est-elle à la dernière migration ? (Étape 11.3 : la base locale était restée avant la table des tâches,
    l'accueil aurait planté.) Une base sans table `alembic_version` a été créée d'un coup avec toutes les tables
    (tests) : à jour. En cas de doute (dossier des migrations absent...), pas de fausse alerte."""
    try:
        with moteur.connect() as conn:
            if not inspect(conn).has_table("alembic_version"):
                return True
            return MigrationContext.configure(conn).get_current_revision() == derniere_migration()
    except Exception:
        log.exception("Version de la base impossible à vérifier.")
        return True


def _expirer_analyses_bloquees() -> None:
    """Les analyses audio tournent dans le worker Celery, pas dans l'API : redémarrer l'API ne les interrompt pas.
    On ne passe donc en erreur que celles « en cours » depuis trop longtemps (worker arrêté, tâche perdue)."""
    try:
        with SessionLocal() as db:
            en_cours = db.query(Consultation).filter(Consultation.status == "processing").all()
            expirees = [c for c in en_cours if expirer_si_bloquee(c)]
            if expirees:
                db.commit()
                log.warning("%d analyse(s) audio bloquée(s) passée(s) en erreur.", len(expirees))
    except Exception:
        # Base pas encore migrée, etc. : ne jamais empêcher l'API de démarrer pour ça.
        log.exception("Nettoyage des consultations en cours impossible.")


@asynccontextmanager
async def lifespan(_: FastAPI):
    _expirer_analyses_bloquees()
    if get_settings().demo_mode:
        from app.demo import seed_demo

        with SessionLocal() as db:
            seed_demo(db)
    yield


_DOCS = get_settings().docs_api  # étape 14.3e : documentation de l'API fermée en production
app = FastAPI(title="MedScribe API", version="2.0.0", lifespan=lifespan, docs_url="/docs" if _DOCS else None,
              redoc_url="/redoc" if _DOCS else None, openapi_url="/openapi.json" if _DOCS else None)
app.include_router(auth.router)
app.include_router(patients.router)
app.include_router(consultations.router)
app.include_router(medicaments.router)
app.include_router(copilot.router)
app.include_router(agenda.router)
app.include_router(taches.router)
app.include_router(fichiers.router)
app.include_router(documents.router)
app.include_router(messages.router)
app.include_router(archives.router)
app.include_router(export.router)
app.include_router(import_donnees.router)
app.include_router(zikaron.router)
app.include_router(messagerie.router)
app.include_router(liens.router)
app.include_router(prise_rdv.router)
app.include_router(espace_patient.router)
app.include_router(push.router)

CSP = ("default-src 'self'; img-src 'self' data:; media-src 'self' blob:; object-src 'none'; form-action 'self'; "
       "frame-ancestors 'none'; base-uri 'none'")
# La documentation interactive (/docs, /redoc) charge ses scripts depuis un CDN : CSP assouplie sur ces seules pages.
DOCS_CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; img-src 'self' data: https://fastapi.tiangolo.com; "
    "worker-src blob:; frame-ancestors 'none'; base-uri 'none'"
)
DOCS_PATHS = {"/docs", "/redoc"}
# Seules réponses de l'API gardées en cache : la même pour tous, sans rien de personnel (couleurs, étape 12.12c).
API_EN_CACHE = {"/api/couleurs"}


@app.middleware("http")
async def security_and_logging(request: Request, call_next):
    start = time.perf_counter()
    # Langue des messages renvoyés (étape 11.8g) : celle que l'interface affiche (en-tête Accept-Language).
    jeton_langue = langue_courante.set(langue_demandee(request.headers.get("accept-language")))
    try:
        response = await call_next(request)
    finally:
        langue_courante.reset(jeton_langue)
    path = request.url.path
    response.headers.update({
        "Content-Security-Policy": DOCS_CSP if path in DOCS_PATHS else CSP,
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
        # Étape 14.3e : aucune autre fenêtre ne garde de lien avec la nôtre, aucun autre site ne charge nos réponses.
        "Cross-Origin-Opener-Policy": "same-origin",
        "Cross-Origin-Resource-Policy": "same-origin",
    })
    if request.url.scheme == "https":  # visible derrière un proxy grâce à --proxy-headers
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if path.startswith("/api") and path not in API_EN_CACHE:
        response.headers["Cache-Control"] = "no-store"  # jamais de données médicales en cache
    elif "cache-control" not in response.headers:
        # Pages et fichiers du site (18.7a, vu sur l'iPhone le 28/10) : toujours revérifiés (304 si inchangés). Sans
        # consigne, le navigateur ressortait hors ligne une vieille page au lieu de la page « hors ligne », et pouvait
        # mêler anciens et nouveaux scripts après une mise à jour.
        response.headers["Cache-Control"] = "no-cache"
    # On journalise méthode, chemin, statut, durée — jamais le corps ni les paramètres de requête.
    if path != "/api/health":  # le HEALTHCHECK Docker l'appelle toutes les 30 s : on évite le bruit
        log.info("%s %s -> %s (%.0f ms)", request.method, journaux.masquer_jetons(path), response.status_code,
                 (time.perf_counter() - start) * 1000)
    return response


@app.exception_handler(ErreurApi)
async def erreur_api(request: Request, exc: ErreurApi):
    """Message traduit (`detail`) + code stable (`code`, la clé du dictionnaire) : l'interface reconnaît une erreur
    précise (ex. code de double authentification requis) quelle que soit la langue."""
    return JSONResponse({"detail": exc.detail, "code": exc.code}, status_code=exc.status_code, headers=exc.headers)


@app.get("/api/health", tags=["ops"])
def health():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse({"status": "degraded"}, status_code=503)
    return {"status": "ok"}


@app.get("/api/config", tags=["ops"])
def public_config():
    s = get_settings()
    cfg = {"demo": s.demo_mode, "allow_registration": s.allow_registration, "llm_backend": s.llm_backend,
           "idle_minutes": s.session_idle_minutes, "code_a_jour": _code_a_jour(), "base_a_jour": base_a_jour(),
           "sms_simulation": s.sms_backend == "simulation",
           "espace_patient": s.espace_patient_actif,  # 17.9 : l'écran du médecin montre l'espace patient ou non
           "consentement": consentement.pour_l_ecran()}  # phrase lue par le patient (étapes 12.11, 13.5c)
    if s.demo_mode:  # démo publique à données fictives : on affiche les identifiants pour faciliter la visite
        from app.demo import DEMO_EMAIL

        cfg.update(demo_email=DEMO_EMAIL, demo_password=s.demo_password)
    return cfg


@app.get("/api/couleurs", tags=["ops"])
def table_des_couleurs():
    """Barre arc-en-ciel des Réglages (étape 12.12c) : les couleurs du site pour chaque teinte, par pas de 5°, pour
    l'aperçu en direct, et celles de l'espace « Archives » (étape 12.13). Rien de personnel (servie sans connexion) ;
    la même pour tous, donc gardée en cache."""
    palettes = [{"teinte": teinte, "vive": couleurs.vive(teinte), **couleurs.palette(teinte)}
                for teinte in range(0, 360, couleurs.PAS)]
    return JSONResponse({"pas": couleurs.PAS, "defaut": couleurs.DEFAUT, "palettes": palettes,
                         "archives": couleurs.palette_archives()},
                        headers={"Cache-Control": "public, max-age=86400"})


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")


# Site installable (étape 18.7a) : à la racine, car un service worker ne contrôle que les pages sous son adresse.
@app.get("/manifest.webmanifest", include_in_schema=False)
def manifeste():
    return FileResponse(STATIC / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    # Toujours revérifié : une nouvelle version du service worker est prise au chargement suivant.
    return FileResponse(STATIC / "sw.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})
