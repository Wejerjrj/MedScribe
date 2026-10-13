import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.config import get_settings
from app.database import SessionLocal, engine
from app.models import Consultation
from app.routers import auth, consultations, patients, medicaments, copilot

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("medscribe")
STATIC = Path(__file__).parent / "static"


def _fail_stale_processing() -> None:
    """Les analyses audio tournent en arrière-plan dans ce processus : si le serveur s'est arrêté pendant
    l'une d'elles, la consultation resterait « en cours » pour toujours. On la passe en erreur."""
    try:
        with SessionLocal() as db:
            stale = db.query(Consultation).filter(Consultation.status == "processing").all()
            for c in stale:
                c.status = "error"
                c.warnings = [
                    "Le serveur a redémarré pendant l'analyse : supprimez cette consultation et recommencez."
                ]
            if stale:
                db.commit()
                log.warning("%d consultation(s) bloquée(s) en traitement passée(s) en erreur.", len(stale))
    except Exception:
        # Base pas encore migrée, etc. : ne jamais empêcher l'API de démarrer pour ça.
        log.exception("Nettoyage des consultations en cours impossible.")


@asynccontextmanager
async def lifespan(_: FastAPI):
    _fail_stale_processing()
    if get_settings().demo_mode:
        from app.demo import seed_demo

        with SessionLocal() as db:
            seed_demo(db)
    yield


app = FastAPI(title="MedScribe API", version="2.0.0", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(patients.router)
app.include_router(consultations.router)
app.include_router(medicaments.router)
app.include_router(copilot.router)

CSP = "default-src 'self'; img-src 'self' data:; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'"
# La documentation interactive (/docs, /redoc) charge ses scripts depuis un CDN : CSP assouplie sur ces seules pages.
DOCS_CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; img-src 'self' data: https://fastapi.tiangolo.com; "
    "worker-src blob:; frame-ancestors 'none'; base-uri 'none'"
)
DOCS_PATHS = {"/docs", "/redoc"}


@app.middleware("http")
async def security_and_logging(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    path = request.url.path
    response.headers.update({
        "Content-Security-Policy": DOCS_CSP if path in DOCS_PATHS else CSP,
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
    })
    if request.url.scheme == "https":  # visible derrière un proxy grâce à --proxy-headers
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"  # jamais de données médicales en cache
    # On journalise méthode, chemin, statut, durée — jamais le corps ni les paramètres de requête.
    if path != "/api/health":  # le HEALTHCHECK Docker l'appelle toutes les 30 s : on évite le bruit
        log.info("%s %s -> %s (%.0f ms)", request.method, path, response.status_code,
                 (time.perf_counter() - start) * 1000)
    return response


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
    cfg = {"demo": s.demo_mode, "allow_registration": s.allow_registration, "llm_backend": s.llm_backend}
    if s.demo_mode:  # démo publique à données fictives : on affiche les identifiants pour faciliter la visite
        from app.demo import DEMO_EMAIL

        cfg.update(demo_email=DEMO_EMAIL, demo_password=s.demo_password)
    return cfg


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")
