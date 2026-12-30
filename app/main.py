"""FastAPI application: routers, security headers (CSP, HSTS, COOP / CORP), request log without data, translated errors,
health status (`/api/health`), public settings (`/api/config`, including "code and database up to date") and the
interface's pages."""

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
    """Fingerprint of the application's Python code as it is on disk. The interface (static/) is read again at each
    request, the Python only at launch: a server started without --reload before an update serves an up-to-date
    interface with an outdated API (bug of step 11.1). Only .py files count (not __pycache__)."""
    h = hashlib.sha256()
    for f in sorted(p for p in racine.rglob("*.py") if "__pycache__" not in p.parts):
        h.update(f.relative_to(racine).as_posix().encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()


EMPREINTE_AU_DEMARRAGE = empreinte_code()


def _code_a_jour() -> bool:
    try:
        return empreinte_code() == EMPREINTE_AU_DEMARRAGE
    except OSError:  # file locked for a moment (OneDrive): no false alarm
        return True


MIGRATIONS = Path(__file__).parent.parent / "migrations"


def derniere_migration() -> str:
    return ScriptDirectory(str(MIGRATIONS)).get_current_head()


def base_a_jour(moteur: Engine = engine) -> bool:
    """Is the database at the latest migration? (Step 11.3: the local database had stayed before the tasks table, the home
    screen would have crashed.) A database without an `alembic_version` table was created in one go with all the tables
    (tests): up to date. When in doubt (migrations folder missing...), no false alarm."""
    try:
        with moteur.connect() as conn:
            if not inspect(conn).has_table("alembic_version"):
                return True
            return MigrationContext.configure(conn).get_current_revision() == derniere_migration()
    except Exception:
        log.exception("Version de la base impossible à vérifier.")
        return True


def _expirer_analyses_bloquees() -> None:
    """Audio analyses run in the Celery worker, not in the API: restarting the API does not interrupt them.
    So only those "in progress" for too long (worker stopped, task lost) are marked as failed."""
    try:
        with SessionLocal() as db:
            en_cours = db.query(Consultation).filter(Consultation.status == "processing").all()
            expirees = [c for c in en_cours if expirer_si_bloquee(c)]
            if expirees:
                db.commit()
                log.warning("%d analyse(s) audio bloquée(s) passée(s) en erreur.", len(expirees))
    except Exception:
        # Database not migrated yet, etc.: never prevent the API from starting for that.
        log.exception("Nettoyage des consultations en cours impossible.")


@asynccontextmanager
async def lifespan(_: FastAPI):
    _expirer_analyses_bloquees()
    if get_settings().demo_mode:
        from app.demo import seed_demo

        with SessionLocal() as db:
            seed_demo(db)
    yield


_DOCS = get_settings().docs_api  # step 14.3e: API documentation closed in production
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
# The interactive documentation (/docs, /redoc) loads its scripts from a CDN: a relaxed CSP on these pages only.
DOCS_CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; img-src 'self' data: https://fastapi.tiangolo.com; "
    "worker-src blob:; frame-ancestors 'none'; base-uri 'none'"
)
DOCS_PATHS = {"/docs", "/redoc"}
# The only API answers that are cached: the same for everyone, with nothing personal (colours, step 12.12c).
API_EN_CACHE = {"/api/couleurs"}


@app.middleware("http")
async def security_and_logging(request: Request, call_next):
    start = time.perf_counter()
    # Language of the returned messages (step 11.8g): the one the interface shows (Accept-Language header).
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
        # Step 14.3e: no other window keeps a link to ours, no other site loads our answers.
        "Cross-Origin-Opener-Policy": "same-origin",
        "Cross-Origin-Resource-Policy": "same-origin",
    })
    if request.url.scheme == "https":  # visible behind a proxy thanks to --proxy-headers
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if path.startswith("/api") and path not in API_EN_CACHE:
        response.headers["Cache-Control"] = "no-store"  # never any medical data in a cache
    elif "cache-control" not in response.headers:
        # Pages and files of the site (18.7a, seen on the iPhone on 28/10): always checked again (304 if unchanged). Without
        # an instruction, the browser brought back an old page offline instead of the "offline" page, and could mix old and
        # new scripts after an update.
        response.headers["Cache-Control"] = "no-cache"
    # We log method, path, status, duration — never the body or the request parameters.
    if path != "/api/health":  # the Docker HEALTHCHECK calls it every 30 s: we avoid the noise
        log.info("%s %s -> %s (%.0f ms)", request.method, journaux.masquer_jetons(path), response.status_code,
                 (time.perf_counter() - start) * 1000)
    return response


@app.exception_handler(ErreurApi)
async def erreur_api(request: Request, exc: ErreurApi):
    """Translated message (`detail`) + stable code (`code`, the dictionary key): the interface recognises a specific error
    (e.g. two-factor authentication code required) whatever the language."""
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
           "espace_patient": s.espace_patient_actif,  # 17.9: the doctor's screen shows the patient space or not
           "consentement": consentement.pour_l_ecran()}  # sentence read by the patient (steps 12.11, 13.5c)
    if s.demo_mode:  # public demo with fictitious data: the login details are shown to make the visit easier
        from app.demo import DEMO_EMAIL

        cfg.update(demo_email=DEMO_EMAIL, demo_password=s.demo_password)
    return cfg


@app.get("/api/couleurs", tags=["ops"])
def table_des_couleurs():
    """Rainbow bar of the Settings (step 12.12c): the site's colours for each hue, in steps of 5°, for the live preview,
    and those of the "Archives" space (step 12.13). Nothing personal (served without login); the same for everyone, so
    cached."""
    palettes = [{"teinte": teinte, "vive": couleurs.vive(teinte), **couleurs.palette(teinte)}
                for teinte in range(0, 360, couleurs.PAS)]
    return JSONResponse({"pas": couleurs.PAS, "defaut": couleurs.DEFAUT, "palettes": palettes,
                         "archives": couleurs.palette_archives()},
                        headers={"Cache-Control": "public, max-age=86400"})


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")


# Installable site (step 18.7a): at the root, because a service worker only controls the pages under its address.
@app.get("/manifest.webmanifest", include_in_schema=False)
def manifeste():
    return FileResponse(STATIC / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    # Always checked again: a new version of the service worker is picked up at the next load.
    return FileResponse(STATIC / "sw.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})
