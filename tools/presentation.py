"""PDF de présentation et de vente (étape 12.3) : captures prises dans le cabinet de démo, puis mise en page A4.

    python -m tools.presentation     # → docs/presentation/MedScribe_presentation_fr.pdf (+ captures/*.png)

Démo JETABLE (base temporaire, cabinet de `app/demo_cabinet.py`, IA simulée, horloge à 10 h comme l'aperçu de
l'interface), pilotée par Chrome ou Edge déjà installés (Playwright). Gratuit : aucun appel à la vraie IA. La réponse
de Jarvis sur sa capture est une illustration (le chat est simulé dans la démo).
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from tools.apercu_ui import HEURE_DEMO, LANCEUR, _port_libre

RACINE = Path(__file__).resolve().parent.parent
DOSSIER = RACINE / "docs" / "presentation"
SOURCE = DOSSIER / "presentation_fr.html"
SORTIE = DOSSIER / "MedScribe_presentation_fr.pdf"
CAPTURES = DOSSIER / "captures"
REMPLISSAGE = """
import sys
from datetime import datetime, timedelta

from app.routers import agenda

decalage = timedelta(seconds=float(sys.argv[1]))
agenda.maintenant = lambda fuseau: datetime.now(fuseau) + decalage

from app import demo_cabinet
from app.database import SessionLocal

with SessionLocal() as db:
    demo_cabinet.remplir(db)
"""
# Réponse de Jarvis montrée sur la capture : ce que fait réellement l'outil « résumé avant consultation » sur ce
# dossier de démo (allergie, maladies, traitements, dernier bilan, suivi).
REPONSE_JARVIS = (
    "**Élise Martin, 68 ans**\n"
    "- **Allergie : pénicilline** (urticaire en 2015).\n"
    "- Diabète de type 2 et hypertension : metformine 1000 mg matin et soir, amlodipine 10 mg.\n"
    "- Dernier bilan (il y a 8 jours) : HbA1c **7,8 %** (normes du laboratoire 4,0 - 6,0), glycémie à jeun 1,32 g/L.\n"
    "- Radio du genou droit : gonarthrose. Résultats déjà annoncés par SMS, elle vient pour en parler.")


def _demarrer(dossier: Path, decalage: timedelta) -> tuple[subprocess.Popen, str]:
    from tools.demo import environnement

    env = {**os.environ, **environnement(), "DATABASE_URL": f"sqlite:///{(dossier / 'presentation.db').as_posix()}"}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=RACINE, env=env, check=True,
                   capture_output=True)
    subprocess.run([sys.executable, "-c", REMPLISSAGE, str(decalage.total_seconds())], cwd=RACINE, env=env, check=True,
                   capture_output=True)
    port = _port_libre()
    serveur = subprocess.Popen([sys.executable, "-c", LANCEUR, str(port), str(decalage.total_seconds())], cwd=RACINE,
                               env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}/"
    for _ in range(60):
        try:
            urllib.request.urlopen(url + "api/config", timeout=1)
            return serveur, url
        except OSError:
            time.sleep(0.5)
    serveur.kill()
    raise RuntimeError("Le serveur de démo n'a pas démarré.")


def masquer_demo(page) -> None:
    """Sans le bandeau « Mode démo » (les légendes du PDF disent que les données sont fictives)."""
    # Par script : la politique de sécurité (CSP) de l'application interdit d'injecter du style, et c'est voulu.
    page.evaluate("""() => { const b = document.getElementById("banner"); if (b) b.hidden = true;
      document.documentElement.style.setProperty("--bandeau", "0px");
      document.querySelectorAll(".panel p.who").forEach((p) => {  // mention propre à la démo (SMS simulés)
        if (p.textContent.includes("simulation")) p.hidden = true; }); }""")
    page.wait_for_timeout(600)


def _captures(page, url: str) -> None:
    CAPTURES.mkdir(parents=True, exist_ok=True)

    def propre():
        masquer_demo(page)

    def capture(nom, cadre=None):
        propre()
        page.screenshot(path=str(CAPTURES / f"{nom}.png"), clip=cadre)

    page.goto(url)
    page.wait_for_selector("form.auth")
    page.click("form.auth button[type=submit]")
    page.wait_for_selector("#plist li button")
    capture("accueil")

    page.locator("#plist li button", has_text="MARTIN").first.click()
    page.wait_for_selector("text=Historique des consultations")
    page.locator(".clist button", has_text="Contrôle du diabète").first.click()
    page.wait_for_selector(".paper")
    capture("consultation", {"x": 270, "y": 60, "width": 1170, "height": 840})  # sans le menu des patients

    page.locator("#plist li button", has_text="MARTIN").first.click()
    page.wait_for_selector("text=Documents et résultats")
    page.locator(".clist button", has_text="Bilan sanguin").first.click()
    page.wait_for_selector("dialog.large >> text=Validé le")
    propre()
    page.locator("dialog.large").screenshot(path=str(CAPTURES / "document.png"))  # la fenêtre du document
    page.keyboard.press("Escape")

    page.route("**/api/copilot/chat", lambda route: route.fulfill(status=200, content_type="application/json",
                                                                  body=json.dumps({"status": "chat", "reply": REPONSE_JARVIS,
                                                                                   "action": None})))
    page.locator("#plist li button", has_text="MARTIN").first.click()
    page.wait_for_selector("text=Historique des consultations")
    page.locator(".jarvis-fab").click()
    page.fill(".jarvis-input input[type=text]", "Briefe-moi sur Mme Martin avant la consultation")
    page.keyboard.press("Enter")
    page.wait_for_selector(".jarvis-msgs >> text=Élise Martin, 68 ans")
    propre()
    page.locator(".jarvis-msgs").screenshot(path=str(CAPTURES / "jarvis.png"))  # la conversation seule


def construire() -> Path:
    from playwright.sync_api import sync_playwright

    reel = datetime.now()
    decalage = reel.replace(hour=HEURE_DEMO, minute=0, second=0, microsecond=0) - reel
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        serveur, url = _demarrer(Path(tmp), decalage)
        try:
            with sync_playwright() as p:
                navigateur = None
                for canal in ("msedge", "chrome"):
                    try:
                        navigateur = p.chromium.launch(channel=canal)
                        break
                    except Exception:  # navigateur absent : on essaie le suivant
                        continue
                navigateur = navigateur or p.chromium.launch()
                page = navigateur.new_page(viewport={"width": 1440, "height": 900}, locale="fr-FR",
                                           device_scale_factor=2)  # captures nettes une fois imprimées
                page.clock.install(time=datetime.now() + decalage)
                _captures(page, url)
                document = navigateur.new_page()
                document.goto(SOURCE.as_uri())
                document.wait_for_load_state("networkidle")
                document.pdf(path=str(SORTIE), format="A4", print_background=True, prefer_css_page_size=True)
                navigateur.close()
        finally:
            serveur.terminate()
            serveur.wait(timeout=10)
    return SORTIE


if __name__ == "__main__":
    print(f"PDF : {construire()}")
