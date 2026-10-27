"""Site installable sur iPhone, Android et ordinateur (étape 18.7a) : « Ajouter à l'écran d'accueil » ouvre MedScribe
comme une application (plein écran, sa propre icône), sans App Store. Le service worker ne garde JAMAIS de donnée :
il ne sert qu'à montrer une page « hors ligne » quand le réseau manque."""

import io
import re

import esprima
from PIL import Image

from tests.interface import STATIC, source_js


def test_manifest_describes_an_installable_app_with_its_icons(client):
    r = client.get("/manifest.webmanifest")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/manifest+json")
    m = r.json()
    assert m["name"] == "MedScribe" and m["short_name"] == "MedScribe"
    assert m["start_url"] == "/" and m["scope"] == "/" and m["display"] == "standalone"
    assert re.fullmatch(r"#[0-9a-f]{6}", m["theme_color"]) and re.fullmatch(r"#[0-9a-f]{6}", m["background_color"])
    tailles = {(i["sizes"], i.get("purpose", "any")) for i in m["icons"]}
    assert {("192x192", "any"), ("512x512", "any"), ("512x512", "maskable")} <= tailles
    for icone in m["icons"]:
        image = client.get(icone["src"])
        assert image.status_code == 200, icone["src"]
        largeur = int(icone["sizes"].split("x")[0])
        assert Image.open(io.BytesIO(image.content)).size == (largeur, largeur)


def test_page_tells_iphone_how_to_install_it():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert '<link rel="manifest" href="/manifest.webmanifest">' in html
    assert '<link rel="apple-touch-icon" href="/static/icones/icone-180.png">' in html
    assert '<meta name="apple-mobile-web-app-title" content="MedScribe">' in html
    assert '<meta name="mobile-web-app-capable" content="yes">' in html
    assert '<meta name="apple-mobile-web-app-capable" content="yes">' in html  # iOS avant 17
    # Barre d'état normale : le haut de l'application n'est jamais caché sous l'heure et la batterie.
    assert '<meta name="apple-mobile-web-app-status-bar-style" content="default">' in html
    assert "viewport-fit=cover" in html and 'href="data:,"' not in html  # une vraie petite icône d'onglet
    assert Image.open(STATIC / "icones" / "icone-180.png").size == (180, 180)


def test_iphone_never_zooms_into_a_field_and_buttons_avoid_the_notch_and_home_bar():
    """Safari d'iPhone agrandit la page quand on touche un champ écrit en moins de 16 px ; avec `viewport-fit=cover`,
    les boutons flottants et la barre d'actions s'écartent de la barre d'accueil, le contenu de l'encoche."""
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    bloc = css[css.index("@media (pointer: coarse)"):]
    assert "font-size: 16px !important" in bloc[:bloc.index("}\n}")]
    assert "env(safe-area-inset-left)" in css and "env(safe-area-inset-right)" in css
    for classe in (".jarvis-fab", ".zikaron-fab", ".barre-actions"):
        regle = css[css.index(classe + " {"):]
        assert "env(safe-area-inset-bottom" in regle[:regle.index("}")], classe


def test_service_worker_keeps_no_medical_data(client):
    r = client.get("/sw.js")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]
    assert r.headers["cache-control"] == "no-cache"  # une nouvelle version est vue au prochain chargement
    assert "default-src 'self'" in r.headers["content-security-policy"]
    sw = r.text
    esprima.parseScript(re.sub(r"catch\s*\{", "catch (_e) {", sw))
    # Seules les pages (navigation) passent par lui ; l'API, l'audio, les PDF : jamais (aucun respondWith pour eux).
    assert 'requete.mode !== "navigate"' in sw
    # Rien n'est jamais rangé dans le cache sauf la page hors ligne, préparée à l'installation.
    assert ".put(" not in sw and "/api" not in sw
    assert re.findall(r'"(/static/[^"]+)"', sw) == ["/static/hors-ligne.html", "/static/hors-ligne.css",
                                                     "/static/icones/icone-192.png"]
    # Une nouvelle version efface les anciens caches.
    assert "caches.delete" in sw and "skipWaiting" in sw and "clients.claim" in sw


def test_offline_page_works_alone_in_every_language_without_inline_code(client):
    page = client.get("/static/hors-ligne.html")
    assert page.status_code == 200 and client.get("/static/hors-ligne.css").status_code == 200
    html = page.text
    assert "<script" not in html and "style=" not in html  # CSP stricte : rien en ligne
    assert '<link rel="stylesheet" href="/static/hors-ligne.css">' in html and 'href="/"' in html
    for langue in ("he", "en", "fr", "ru", "ar", "es"):
        assert f'lang="{langue}"' in html, langue


def test_page_registers_the_service_worker_without_ever_blocking():
    source = source_js()
    assert 'if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});' in source


def test_site_files_are_always_revalidated_so_offline_shows_the_offline_page(client):
    """Vu le 28/10 (essai iPhone) : sans consigne de cache, le navigateur gardait la page d'accueil et la ressortait hors
    ligne (page de connexion qui échoue) au lieu de la page « hors ligne » ; après une mise à jour, il pouvait mêler
    anciens et nouveaux scripts. `no-cache` : toujours revérifié (réponse 304 légère), jamais servi sans le serveur.
    L'API garde `no-store` (rien de médical en cache), /api/couleurs son cache d'un jour."""
    for adresse in ("/", "/static/style.css", "/static/js/noyau.js", "/static/icones/icone-180.png",
                    "/manifest.webmanifest", "/sw.js"):
        assert client.get(adresse).headers.get("cache-control") == "no-cache", adresse
    assert client.get("/api/health").headers["cache-control"] == "no-store"
    assert client.get("/api/couleurs").headers["cache-control"] == "public, max-age=86400"


def test_on_a_phone_the_action_bar_takes_two_columns_and_jarvis_fits_in_its_empty_cell():
    """Vu sur iPhone le 28/10 : la barre collante de la consultation empilait ses boutons un par ligne (220 px, un quart
    de l'écran) et le rond de Jarvis mordait sur un bouton ; son réglage « téléphone » oubliait aussi la barre
    d'accueil de l'iPhone. Deux colonnes ; rond plus petit dans la case vide (nombre impair de boutons)."""
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    assert ".barre-actions .row { display: grid; grid-template-columns: 1fr 1fr;" in css
    assert ".barre-actions:has(.row > :nth-child(even):last-child) { padding-inline-end: 84px; }" in css
    assert "body:has(.barre-actions) .jarvis-fab" in css
    assert ".jarvis-fab { bottom: 16px;" not in css  # le réglage téléphone garde la marge de la barre d'accueil
