"""Trois styles à comparer (étape 12.12, remarque R11 : « le design devient ennuyant quand on reste longtemps »).

    python -m tools.styles_design     # → design_styles/comparaison.html (+ captures/), à ouvrir d'un double-clic

Captures du cabinet de démo (celui du PDF de vente : base JETABLE, IA simulée, horloge à 10 h, gratuit) dans le style
actuel puis dans chacune des propositions de `docs/design/styles/`. Le navigateur reçoit, à la place de
`/static/style.css`, la feuille du site suivie de celle du style : l'application n'est pas modifiée et sa politique de
sécurité (CSP) reste entière. Le propriétaire choisit ensuite ; le style retenu entre dans `style.css` à l'étape 12.12b.
"""

import html
import json
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
BASE = RACINE / "app" / "static" / "style.css"
STYLES_CSS = RACINE / "docs" / "design" / "styles"
SORTIE = RACINE / "design_styles"


@dataclass(frozen=True)
class Style:
    nom: str
    titre: str
    idee: str


@dataclass(frozen=True)
class Ecran:
    nom: str
    titre: str
    largeur: int
    sombre: bool = False


STYLES = (
    Style("actuel", "Actuel", "Le site tel qu'il est aujourd'hui, pour comparer."),
    Style("lumiere", "Lumière", "Clair et aéré : menu blanc, cartes sans bord qui flottent sur un fond bleuté, coins "
          "très arrondis, bleu médical vif. Moderne, comme les applications de santé récentes."),
    Style("indigo", "Indigo", "Élégant et profond : menu indigo en dégradé, un trait de couleur en haut de chaque bloc, "
          "onglets en pastille, Jarvis en rond violet lumineux qui « respire » : l'argument de vente se voit."),
    Style("sauge", "Sauge", "Calme et chaleureux : vert sauge, touche corail pour ce qui se passe maintenant (rendez-vous "
          "en cours, aujourd'hui), titres à empattements comme dans un carnet, boutons ronds."),
)
ECRANS = (
    Ecran("accueil", "Accueil", 1440), Ecran("fiche", "Fiche patient", 1440),
    Ecran("consultation", "Consultation", 1440), Ecran("jarvis", "Jarvis", 1440),
    Ecran("telephone", "Téléphone", 390), Ecran("sombre", "Mode sombre", 1440, sombre=True),
)


def feuille(nom: str) -> str:
    """Ce que le navigateur reçoit à la place de style.css : la feuille du site, puis celle du style par-dessus."""
    base = BASE.read_text(encoding="utf-8")
    return base if nom == "actuel" else base + (STYLES_CSS / f"{nom}.css").read_text(encoding="utf-8")


def page_comparaison() -> str:
    """Page statique (sans script) : l'accueil des quatre styles côte à côte, puis tous les écrans de chacun."""
    def e(texte: str) -> str:  # titres et idées sans guillemets doubles : les apostrophes restent lisibles
        return html.escape(texte, quote=False)

    def figure(style: Style, ecran: Ecran, legende: str) -> str:
        image = f"captures/{style.nom}_{ecran.nom}.png"
        classe = ' class="etroit"' if ecran.largeur < 500 else ""
        return (f'<figure{classe}><a href="{image}"><img src="{image}" alt="{e(style.titre)} : {e(ecran.titre)}" '
                f'loading="lazy"></a><figcaption>{e(legende)}</figcaption></figure>')

    apercu = "".join(figure(s, ECRANS[0], s.titre) for s in STYLES)
    sections = "".join(
        f'<section id="{s.nom}"><h2>{e(s.titre)}</h2><p class="idee">{e(s.idee)}</p><div class="grille">'
        + "".join(figure(s, ecran, ecran.titre) for ecran in ECRANS) + "</div></section>" for s in STYLES)
    sommaire = " · ".join(f'<a href="#{s.nom}">{e(s.titre)}</a>' for s in STYLES)
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>MedScribe : trois styles</title>
<style>
  :root {{ --fond: #f4f5f7; --texte: #17202b; --doux: #5b6573; --carte: #ffffff; --trait: #dde1e6; }}
  @media (prefers-color-scheme: dark) {{ :root {{ --fond: #111418; --texte: #e8ebef; --doux: #a3acb8;
    --carte: #1a1f26; --trait: #2c333d; }} }}
  body {{ margin: 0; background: var(--fond); color: var(--texte); font: 16px/1.55 system-ui, "Segoe UI", sans-serif; }}
  main {{ max-width: 1500px; margin: 0 auto; padding: 2rem 1rem 4rem; }}
  h1 {{ margin: 0 0 .4rem; font-size: 1.9rem; }} h2 {{ margin: 2.5rem 0 .3rem; font-size: 1.5rem; }}
  p {{ max-width: 75ch; }} .doux, .idee {{ color: var(--doux); }}
  nav {{ margin: 1rem 0 0; font-weight: 600; }} nav a, a {{ color: inherit; }}
  .grille {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 1rem; align-items: start; }}
  .apercu {{ grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); }}
  figure {{ margin: 0; background: var(--carte); border: 1px solid var(--trait); border-radius: 12px; overflow: hidden; }}
  figure.etroit img {{ max-height: 520px; width: auto; margin: 0 auto; }}
  img {{ display: block; width: 100%; height: auto; }}
  figcaption {{ padding: .5rem .8rem; font-weight: 600; font-size: .95rem; border-top: 1px solid var(--trait); }}
</style></head>
<body><main>
<h1>Trois styles pour MedScribe</h1>
<p class="doux">Remarque R11 : « le design devient ennuyant quand on reste longtemps ». Mêmes écrans, même cabinet de
démo (données fictives), quatre habillages : l'actuel et trois propositions. Cliquez sur une capture pour la voir en
grand. Ensuite, dites simplement lequel vous préférez, ou un mélange (par exemple « Lumière, avec le Jarvis
d'Indigo ») : le style choisi sera appliqué à tout le site, en clair et en sombre, dans les six langues.</p>
<p class="doux">Dans les trois propositions : patients en couleurs variées dans le menu et la frise du jour, page qui
apparaît en douceur, cartes qui se soulèvent au survol (mouvements coupés si l'appareil demande moins
d'animations). Tous les textes restent lisibles (contrastes vérifiés).</p>
<nav>{sommaire}</nav>
<h2>En un coup d'œil : l'accueil</h2>
<div class="grille apercu">{apercu}</div>
{sections}
</main></body></html>
"""


def _connexion(page, url: str) -> None:
    page.goto(url)
    page.wait_for_selector("form.auth")
    page.click("form.auth button[type=submit]")  # identifiants de démo pré-remplis
    page.wait_for_selector("#plist li button", state="attached")


def _photographier(page, chemin: Path) -> None:
    from tools.presentation import masquer_demo

    masquer_demo(page)  # attend aussi la fin de l'animation d'apparition
    page.evaluate("window.scrollTo(0, 0)")
    page.screenshot(path=str(chemin))


def _captures_du_style(navigateur, url: str, style: Style, decalage, dossier: Path) -> list[str]:
    from tools.apercu_ui import _anomalies
    from tools.presentation import REPONSE_JARVIS

    css = feuille(style.nom)
    problemes = []
    for (largeur, sombre) in dict.fromkeys((ecran.largeur, ecran.sombre) for ecran in ECRANS):
        contexte = navigateur.new_context(viewport={"width": largeur, "height": 900 if largeur > 500 else 844},
                                          color_scheme="dark" if sombre else "light", locale="fr-FR")
        contexte.route("**/static/style.css", lambda route: route.fulfill(
            status=200, content_type="text/css; charset=utf-8", body=css))
        contexte.route("**/api/copilot/chat", lambda route: route.fulfill(
            status=200, content_type="application/json",
            body=json.dumps({"status": "chat", "reply": REPONSE_JARVIS, "action": None})))
        page = contexte.new_page()
        page.clock.install(time=datetime.now() + decalage)  # même heure que le serveur de démo
        erreurs = []
        page.on("pageerror", lambda err, erreurs=erreurs: erreurs.append(str(err)))
        _connexion(page, url)
        ecrans = [ecran for ecran in ECRANS if (ecran.largeur, ecran.sombre) == (largeur, sombre)]
        for ecran in ecrans:
            if ecran.nom in ("fiche", "jarvis"):
                page.locator("#plist li button", has_text="MARTIN").first.click()
                page.wait_for_selector("text=Historique des consultations")
            if ecran.nom == "consultation":
                page.locator(".clist button", has_text="Contrôle du diabète").first.click()
                page.wait_for_selector(".paper")
            if ecran.nom == "jarvis":
                page.locator(".jarvis-fab").click()
                page.fill(".jarvis-input input[type=text]", "Briefe-moi sur Mme Martin avant la consultation")
                page.keyboard.press("Enter")
                page.wait_for_selector(".jarvis-msgs >> text=Élise Martin, 68 ans")
            _photographier(page, dossier / f"{style.nom}_{ecran.nom}.png")
            problemes += [f"{style.titre} · {ecran.titre} : {a}" for a in _anomalies(page, erreurs)]
        contexte.close()
    return problemes


def construire() -> tuple[Path, list[str]]:
    from playwright.sync_api import sync_playwright

    from tools.apercu_ui import HEURE_DEMO
    from tools.presentation import _demarrer

    captures = SORTIE / "captures"
    captures.mkdir(parents=True, exist_ok=True)
    reel = datetime.now()
    decalage = reel.replace(hour=HEURE_DEMO, minute=0, second=0, microsecond=0) - reel
    problemes = []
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
                for style in STYLES:
                    problemes += _captures_du_style(navigateur, url, style, decalage, captures)
                navigateur.close()
        finally:
            serveur.terminate()
            serveur.wait(timeout=10)
    page = SORTIE / "comparaison.html"
    page.write_text(page_comparaison(), encoding="utf-8")
    return page, problemes


if __name__ == "__main__":
    chemin, anomalies = construire()
    print(f"Page de comparaison : {chemin}")
    print("\n".join(anomalies) if anomalies else "Aucune anomalie détectée.")
    sys.exit(1 if anomalies else 0)
