"""PDF de présentation et de vente (étapes 12.3 et 12.15) : captures prises dans le cabinet de démo, puis mise en page A4,
en français, hébreu et anglais.

    python -m tools.presentation         # → docs/presentation/MedScribe_presentation_{fr,he,en}.pdf
    python -m tools.presentation he      # une seule langue (+ captures/he/*.png)

Démo JETABLE (base temporaire, cabinet de `app/demo_cabinet.py`, IA simulée, horloge à 10 h comme l'aperçu de
l'interface), pilotée par Chrome ou Edge déjà installés (Playwright). Gratuit : aucun appel à la vraie IA. Les captures
montrent l'interface dans la langue du PDF (langue du compte changée comme dans les Réglages) ; les données du cabinet
de démo restent celles d'un cabinet français. La réponse de Jarvis sur sa capture est une illustration (le chat est
simulé dans la démo). Un PDF dont une page déborde n'est pas construit (`debordements`).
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
LANGUES = ("fr", "he", "en")
CAPTURES = DOSSIER / "captures"  # captures/<langue>/*.png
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
# Question et réponse de Jarvis montrées sur la capture, dans la langue du médecin : ce que fait réellement l'outil
# « résumé avant consultation » sur ce dossier de démo (allergie, maladies, traitements, dernier bilan, suivi). Les
# valeurs sont citées telles qu'écrites dans le bilan (français), comme Jarvis le fait.
JARVIS = {
    "fr": ("Briefe-moi sur Mme Martin avant la consultation",
           "**Élise Martin, 68 ans**\n"
           "- **Allergie : pénicilline** (urticaire en 2015).\n"
           "- Diabète de type 2 et hypertension : metformine 1000 mg matin et soir, amlodipine 10 mg.\n"
           "- Dernier bilan (il y a 8 jours) : HbA1c **7,8 %** (normes du laboratoire 4,0 - 6,0), glycémie à jeun "
           "1,32 g/L.\n"
           "- Radio du genou droit : gonarthrose. Résultats déjà annoncés par SMS, elle vient pour en parler."),
    "he": ("תדריך אותי על גב' מרטן לפני הביקור",
           "**Élise Martin, בת 68**\n"
           "- **אלרגיה: פניצילין** (סרפדת ב-2015).\n"
           "- סוכרת סוג 2 ויתר לחץ דם: מטפורמין 1000 מ\"ג בוקר וערב, אמלודיפין 10 מ\"ג.\n"
           "- בדיקות דם אחרונות (לפני 8 ימים): HbA1c **7,8 %** (טווח המעבדה 4,0 - 6,0), סוכר בצום 1,32 g/L.\n"
           "- צילום ברך ימין: שחיקת סחוס בברך. התוצאות כבר נמסרו לה ב-SMS, והיא מגיעה לדבר עליהן."),
    "en": ("Brief me on Mrs Martin before the consultation",
           "**Élise Martin, 68**\n"
           "- **Allergy: penicillin** (hives in 2015).\n"
           "- Type 2 diabetes and hypertension: metformin 1000 mg morning and evening, amlodipine 10 mg.\n"
           "- Last blood test (8 days ago): HbA1c **7,8 %** (lab range 4,0 - 6,0), fasting glucose 1,32 g/L.\n"
           "- Right knee X-ray: knee osteoarthritis. Results already sent by SMS; she is coming to discuss them."),
}
# Étape 12.15 : une page dont le contenu sort de la feuille, ou passe sous un élément posé en position absolue (le pied
# de page, la capture de la couverture), est refusée. Vu en 12.10d : une ligne de plus poussait la capture sur le pied
# de page, et rien ne le signalait. Seuls les éléments les plus profonds en faute sont nommés.
MESURE = """() => {
  const fautes = [];
  document.querySelectorAll("section.page").forEach((feuille, n) => {
    const cadre = feuille.getBoundingClientRect();
    const poses = [...feuille.children].filter((e) => getComputedStyle(e).position === "absolute");
    const obstacles = poses.map((e) => e.getBoundingClientRect());
    for (const e of feuille.querySelectorAll("*")) {
      const r = e.getBoundingClientRect();
      let faute = null;
      if (e.tagName === "IMG" && !e.naturalWidth) faute = "introuvable";  // sans hauteur, elle cacherait un débordement
      else if (!r.width || !r.height) continue;
      else if (r.bottom > cadre.bottom + 0.5 || r.top < cadre.top - 0.5 || r.right > cadre.right + 0.5
          || r.left < cadre.left - 0.5) faute = "sort de la feuille";
      else if (!poses.some((p) => p.contains(e)) && obstacles.some((o) => r.bottom > o.top + 0.5
          && r.top < o.bottom - 0.5 && r.right > o.left + 0.5 && r.left < o.right - 0.5))
        faute = "passe sous le pied de page ou la capture";
      if (faute) fautes.push({ e, texte: `page ${n + 1} (#${feuille.id}) : <${e.tagName.toLowerCase()}> « `
        + (e.getAttribute("src") || e.textContent).trim().replace(/\\s+/g, " ").slice(0, 50) + ` » ${faute}` });
    }
  });
  return fautes.filter((a) => !fautes.some((b) => b !== a && a.e.contains(b.e))).map((f) => f.texte);
}"""


def source(langue: str) -> Path:
    return DOSSIER / f"presentation_{langue}.html"


def sortie(langue: str) -> Path:
    return DOSSIER / f"MedScribe_presentation_{langue}.pdf"


def debordements(page) -> list[str]:
    """Pages de la source ouverte dans `page` qui débordent, mesurées comme à l'impression (liste vide = tout tient)."""
    page.emulate_media(media="print")
    return page.evaluate(MESURE)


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


def masquer_demo(page, mention: str = "simulation") -> None:
    """Sans le bandeau « Mode démo » (les légendes du PDF disent que les données sont fictives)."""
    # Par script : la politique de sécurité (CSP) de l'application interdit d'injecter du style, et c'est voulu.
    page.evaluate("""(mention) => { const b = document.getElementById("banner"); if (b) b.hidden = true;
      document.documentElement.style.setProperty("--bandeau", "0px");
      document.querySelectorAll(".panel p.who").forEach((p) => {  // mention propre à la démo (SMS simulés)
        if (p.textContent.includes(mention)) p.hidden = true; }); }""", mention)
    page.wait_for_timeout(600)


def _textes(langue: str) -> dict:
    """Textes de l'interface dans cette langue (le français sert de base, comme dans l'application)."""
    dossier = RACINE / "app" / "static" / "langues"
    base = json.loads((dossier / "fr.json").read_text(encoding="utf-8"))
    return {**base, **json.loads((dossier / f"{langue}.json").read_text(encoding="utf-8"))}


def _captures(page, url: str, langue: str) -> None:
    dossier = CAPTURES / langue
    dossier.mkdir(parents=True, exist_ok=True)
    textes = _textes(langue)
    historique, documents = f"text={textes['patient.historique']}", f"text={textes['docs.titre']}"
    question, reponse = JARVIS[langue]

    def capture(nom, cadre=None):
        masquer_demo(page, textes["messages.simulation"])
        page.screenshot(path=str(dossier / f"{nom}.png"), clip=cadre)

    page.goto(url)
    page.wait_for_selector("form.auth")
    page.click("form.auth button[type=submit]")
    page.wait_for_selector("#plist li button")
    # La langue du compte, comme le médecin la choisit dans les Réglages (elle l'emporte sur celle du navigateur).
    page.evaluate("""(langue) => api("/auth/reglages", { method: "PUT", json: { langue } })""", langue)
    page.reload()
    page.wait_for_selector(f"html[lang={langue}] #plist li button")
    capture("accueil")

    page.locator("#plist li button", has_text="MARTIN").first.click()
    page.wait_for_selector(historique)
    page.locator(".clist button", has_text="Contrôle du diabète").first.click()
    page.wait_for_selector(".paper")
    # Sans le menu des patients : à gauche en français et en anglais, à droite en hébreu.
    capture("consultation", {"x": 0 if langue == "he" else 270, "y": 60, "width": 1170, "height": 840})

    page.locator("#plist li button", has_text="MARTIN").first.click()
    page.wait_for_selector(documents)
    page.locator(".clist button", has_text="Bilan sanguin").first.click()
    page.wait_for_selector(f"dialog.large >> text={textes['docs.valide_le'].split('{date}')[0].strip()}")
    masquer_demo(page, textes["messages.simulation"])
    page.locator("dialog.large").screenshot(path=str(dossier / "document.png"))  # la fenêtre du document
    page.keyboard.press("Escape")

    page.route("**/api/copilot/chat", lambda route: route.fulfill(status=200, content_type="application/json",
                                                                  body=json.dumps({"status": "chat", "reply": reponse,
                                                                                   "action": None})))
    page.locator("#plist li button", has_text="MARTIN").first.click()
    page.wait_for_selector(historique)
    page.locator(".jarvis-fab").click()
    page.fill(".jarvis-input input[type=text]", question)
    page.keyboard.press("Enter")
    page.wait_for_selector(".jarvis-msgs >> text=Élise Martin")
    masquer_demo(page, textes["messages.simulation"])
    page.locator(".jarvis-msgs").screenshot(path=str(dossier / "jarvis.png"))  # la conversation seule


def construire(langues: tuple[str, ...] = LANGUES) -> list[Path]:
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
                for langue in langues:
                    contexte = navigateur.new_context(viewport={"width": 1440, "height": 900},
                                                      locale={"fr": "fr-FR", "he": "he-IL", "en": "en-GB"}[langue],
                                                      device_scale_factor=2)  # captures nettes une fois imprimées
                    page = contexte.new_page()
                    page.clock.install(time=datetime.now() + decalage)
                    _captures(page, url, langue)
                    document = contexte.new_page()
                    document.goto(source(langue).as_uri())
                    document.wait_for_load_state("networkidle")
                    if fautes := debordements(document):
                        raise RuntimeError(f"PDF {langue} refusé, une page déborde :\n" + "\n".join(fautes))
                    document.pdf(path=str(sortie(langue)), format="A4", print_background=True,
                                 prefer_css_page_size=True)
                    contexte.close()
                navigateur.close()
        finally:
            serveur.terminate()
            serveur.wait(timeout=10)
    return [sortie(langue) for langue in langues]


if __name__ == "__main__":
    demandees = tuple(sys.argv[1:]) or LANGUES
    if inconnues := [langue for langue in demandees if langue not in LANGUES]:
        sys.exit(f"Langue inconnue : {', '.join(inconnues)} (au choix : {', '.join(LANGUES)})")
    for pdf in construire(demandees):
        print(f"PDF : {pdf}")
