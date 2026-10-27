"""Vidéo de présentation de MedScribe, en hébreu (étape 20.2, demande du propriétaire du 28/10/2026).

Pour des employeurs du hi-tech, des médecins du privé et LinkedIn : vert, fond clair, le docteur ירון גיבלי, toutes les
fonctions, l'accent sur JARVIS et l'enregistrement de la consultation, tous les PDF.

Un vrai Chrome pilote le VRAI site (cabinet de démo israélien, base jetable, horloge à 10 h) et le filme image par image
(Chrome envoie chaque image affichée, encodée ensuite en MP4 H.264 par PyAV). La démo n'appelle aucune IA : ses réponses
sont écrites ici, en hébreu (notes en direct, compte-rendu, réponses de Jarvis), et tout ce qu'elles déclenchent passe
par les vraies routes (médicament ajouté, rendez-vous, PDF). Le produit n'a rien de spécial pour la vidéo ; ne jamais y
écrire « conforme à la loi » (rien n'est encore validé par un avocat).

    python -m tools.video [sortie.mp4]        (≈ 10 minutes : tournage puis encodage)
"""

import base64
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from tools.apercu_ui import HEURE_DEMO, LANCEUR, _navigateur, _port_libre

RACINE = Path(__file__).resolve().parent.parent
T = json.loads((RACINE / "app" / "static" / "langues" / "he.json").read_text(encoding="utf-8"))
LARGEUR, HAUTEUR, IMAGES_PAR_SECONDE = 1600, 900, 30
MEDECIN = "ירון גיבלי"
BOITE = "dr.gibli"  # adresse de la messagerie MedScribe du médecin (la démo riche la crée sous un autre nom)
VERT = 140  # teinte de app/couleurs.py (« Vert »)
PATIENTE = ("מרים", "כהן")  # rendez-vous « en cours » à 10 h dans le cabinet de démo (demo_cabinet_il.AGENDA)

# Démo remplie comme `python -m tools.demo --riche`, à la même horloge que le serveur, puis le médecin de la vidéo.
SEMER = """
import sys
from datetime import datetime, timedelta

from app.routers import agenda

decalage = timedelta(seconds=float(sys.argv[1]))
agenda.maintenant = lambda fuseau: datetime.now(fuseau) + decalage

from app import demo_cabinet, demo_volume
from app.database import SessionLocal
from app.demo import DEMO_EMAIL
from app.models import AdresseMessagerie, Doctor

with SessionLocal() as db:
    demo_cabinet.remplir(db)
    demo_volume.remplir_volume(db)
    medecin = db.query(Doctor).filter_by(email=DEMO_EMAIL).one()
    medecin.full_name, medecin.couleur, medecin.theme, medecin.langue = sys.argv[2], int(sys.argv[3]), "clair", "he"
    db.query(AdresseMessagerie).filter_by(alias=demo_volume.ALIAS).one().alias = sys.argv[4]  # boîte à son nom
    db.commit()
"""
# Ce que « l'IA » a entendu et rédigé pour la consultation filmée (écrit dans la base : le brouillon est un vrai
# brouillon, que le médecin valide pour de vrai).
ENRICHIR = """
import json
import sys

from app.database import SessionLocal
from app.models import Consultation

contenu = json.loads(sys.stdin.read())
with SessionLocal() as db:
    c = db.get(Consultation, int(sys.argv[1]))
    c.transcription, c.langue_source = contenu["transcription"], "he"
    c.compte_rendu, c.ordonnance, c.warnings = contenu["compte_rendu"], contenu["ordonnance"], []
    db.commit()
"""

NOTES = [
    {"categorie": "motif", "texte": "מעקב תוצאות בדיקות דם, וכאב גרון מזה שלושה ימים",
     "citation": "באתי בשביל התוצאות של בדיקות הדם, ויש לי גם כאב גרון כבר שלושה ימים"},
    {"categorie": "symptome", "texte": "שיעול יבש וחום עד 38.2 בערבים",
     "citation": "אני משתעלת, ובערב היה לי חום של 38.2"},
    {"categorie": "allergie", "texte": "אלרגיה לפניצילין — להימנע מאמוקסיצילין",
     "citation": "את זוכרת שאני אלרגית לפניצילין"},
    {"categorie": "examen", "texte": "גרון אדום ללא משקעים, ריאות נקיות",
     "citation": "הגרון אדום, אבל אין משקעים, והריאות נקיות"},
    {"categorie": "decision", "texte": "טיפול סימפטומטי; HbA1c 7.8% — לחזק את האיזון",
     "citation": "ה-HbA1c עלה ל-7.8, אז נחזק את האיזון"},
]
TRANSCRIPTION = (
    "— שלום מרים, מה מביא אותך היום?\n"
    "— באתי בשביל התוצאות של בדיקות הדם, ויש לי גם כאב גרון כבר שלושה ימים.\n"
    "— ספרי לי על הגרון.\n"
    "— אני משתעלת, ובערב היה לי חום של 38.2. את זוכרת שאני אלרגית לפניצילין.\n"
    "— כן, זה כתוב אצלי. נעשה בדיקה... הגרון אדום, אבל אין משקעים, והריאות נקיות. זה נראה ויראלי.\n"
    "— ומה עם הבדיקות?\n"
    "— ה-HbA1c עלה ל-7.8, אז נחזק את האיזון: אותו Glucophage, הליכה של חצי שעה ביום ופחות סוכרים פשוטים.\n"
    "  לגרון: Acamol עד ארבע פעמים ביום, ונחזור על הבדיקות בעוד שלושה חודשים.")
BROUILLON = {
    "compte_rendu": {
        "motif_consultation": "מעקב תוצאות בדיקות דם; כאב גרון ושיעול מזה שלושה ימים",
        "symptomes": ["כאב גרון", "שיעול יבש", "חום עד 38.2 בערבים"],
        "examen_clinique": ["גרון אדום ללא משקעים", "ריאות נקיות בהאזנה"],
        "diagnostic_presume": "דלקת גרון ויראלית; סוכרת סוג 2 שאינה מאוזנת דיה (HbA1c 7.8%)",
        "mesures": {"poids_kg": None, "taille_cm": None}},
    "ordonnance": {
        "medicaments": [{"nom": "Acamol 500 mg", "posologie": "2 טבליות עד 4 פעמים ביום בעת חום או כאב, 5 ימים"},
                        {"nom": "Glucophage 850 mg", "posologie": "טבליה בוקר וערב, ל-3 חודשים"}],
        "examens_a_realiser": ["HbA1c בעוד 3 חודשים", "פרופיל שומנים"],
        "recommandations_generales": "מנוחה ושתייה מרובה. הליכה של 30 דקות ביום והפחתת סוכרים פשוטים. "
                                     "לחזור אם החום נמשך מעבר לשלושה ימים או מופיע קוצר נשימה."},
}
CERTIFICAT = ("אישור מחלה\n\nהריני לאשר כי הגב' מרים כהן, ת״ז 208660241, נבדקה במרפאתי היום ונמצאה זקוקה למנוחה "
              "בביתה למשך שלושה ימים, מ-{du} עד {au} (כולל), עקב מחלה חריפה.\n\nבברכה,\nד״ר ירון גיבלי\n"
              "רפואת המשפחה")

# Superpositions de la vidéo : bandeau de démo caché, curseur visible, sous-titres et cartes de titre (vert, fond clair).
HABILLAGE = """
(() => {
  const css = `
    #banner { display: none !important; }
    :root { --bandeau: 0px !important; }
    #v-curseur { position: fixed; z-index: 2147483647; width: 22px; height: 22px; margin: -3px 0 0 -3px;
      pointer-events: none; transition: transform .08s; background: no-repeat center/contain url("data:image/svg+xml;utf8,\
<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'><path d='M3 2l7 19 2.5-7.5L20 11z' fill='%23111' \
stroke='white' stroke-width='1.6' stroke-linejoin='round'/></svg>"); }
    #v-curseur.clic { transform: scale(.82); }
    .v-onde { position: fixed; z-index: 2147483646; width: 44px; height: 44px; margin: -22px 0 0 -22px; border-radius: 50%;
      border: 3px solid #16a34a; pointer-events: none; animation: v-onde .5s ease-out forwards; }
    @keyframes v-onde { from { transform: scale(.3); opacity: 1; } to { transform: scale(1.5); opacity: 0; } }
    #v-sous-titre { position: fixed; z-index: 2147483645; bottom: 16px; left: 50%; transform: translate(-50%, 8px);
      width: max-content; max-width: 78vw; padding: 11px 26px; border-radius: 999px; direction: rtl; text-align: center;
      font: 600 24px/1.35 "Segoe UI", system-ui, sans-serif; color: #fff; background: rgba(13, 84, 50, .94);
      box-shadow: 0 10px 30px rgba(0, 0, 0, .2); opacity: 0; transition: opacity .35s, transform .35s, bottom .35s;
      pointer-events: none; }
    #v-sous-titre.visible { opacity: 1; transform: translate(-50%, 0); }
    #v-sous-titre.visible.cache { opacity: 0; }
    #v-carte { position: fixed; inset: 0; z-index: 2147483644; display: grid; place-items: center; direction: rtl;
      background: radial-gradient(circle at 30% 20%, #e9fbef, #c9f0d6 45%, #9fe0b6); color: #0d3d24;
      opacity: 0; transition: opacity .6s; pointer-events: none; text-align: center; font-family: "Segoe UI", system-ui; }
    #v-carte.visible { opacity: 1; }
    #v-carte .marque { font: 800 92px/1 "Segoe UI", system-ui; letter-spacing: -2px; color: #0f5132; }
    #v-carte .titre { font: 700 44px/1.3 "Segoe UI", system-ui; margin-top: 18px; }
    #v-carte .texte { font: 400 30px/1.6 "Segoe UI", system-ui; margin-top: 18px; color: #1f5f3b; max-width: 1100px; }
    #v-carte .points { display: grid; grid-template-columns: repeat(2, minmax(0, 420px)); gap: 18px 40px; margin-top: 34px;
      font: 600 27px/1.4 "Segoe UI", system-ui; text-align: start; }
    #v-carte .points span::before { content: "✓  "; color: #16a34a; }
    #v-carte .agents { display: grid; grid-template-columns: repeat(3, 330px); gap: 22px; margin-top: 36px; }
    #v-carte .agent { padding: 22px 20px; border-radius: 20px; background: rgba(255, 255, 255, .78); text-align: center;
      box-shadow: 0 12px 30px rgba(13, 84, 50, .12); opacity: 0; animation: v-agent .5s ease-out forwards; }
    #v-carte .agent.jarvis { background: #0f5132; color: #fff; }
    #v-carte .agent .icone { font-size: 44px; line-height: 1; }
    #v-carte .agent b { display: block; margin-top: 10px; font: 700 26px/1.3 "Segoe UI", system-ui; }
    #v-carte .agent span { display: block; margin-top: 6px; font: 400 20px/1.4 "Segoe UI", system-ui; }
    @keyframes v-agent { from { opacity: 0; transform: translateY(18px); } to { opacity: 1; transform: none; } }
    #v-carte .agent:nth-child(2) { animation-delay: .35s; } #v-carte .agent:nth-child(3) { animation-delay: .7s; }
    #v-carte .agent:nth-child(4) { animation-delay: 1.05s; } #v-carte .agent:nth-child(5) { animation-delay: 1.4s; }
    #v-carte .agent:nth-child(6) { animation-delay: 1.9s; }
    #v-pdf { position: fixed; inset: 0; z-index: 2147483643; display: flex; align-items: center; justify-content: center;
      gap: 28px; padding-bottom: 92px; background: rgba(233, 246, 238, .97); opacity: 0; transition: opacity .45s;
      pointer-events: none; }
    #v-pdf.visible { opacity: 1; }
    #v-pdf figure { margin: 0; text-align: center; font: 600 22px "Segoe UI", system-ui; color: #0d3d24; direction: rtl; }
    #v-pdf img { height: 640px; border-radius: 6px; box-shadow: 0 18px 50px rgba(0, 0, 0, .22); background: white;
      animation: v-pdf .6s ease-out; }
    @keyframes v-pdf { from { transform: translateY(24px) scale(.96); opacity: 0; } to { transform: none; opacity: 1; } }
  `;
  const poser = () => {
    if (document.getElementById("v-curseur")) return;
    // Feuille construite en JS : la CSP du site (filmé tel quel) refuse une balise <style> ajoutée, pas celle-ci.
    const feuille = new CSSStyleSheet(); feuille.replaceSync(css);
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, feuille];
    for (const id of ["v-curseur", "v-sous-titre", "v-carte", "v-pdf"]) {
      const el = document.createElement("div"); el.id = id; document.body.append(el);
    }
    document.addEventListener("mousemove", (e) => {
      const c = document.getElementById("v-curseur"); c.style.left = e.clientX + "px"; c.style.top = e.clientY + "px";
    }, true);
    document.addEventListener("mousedown", (e) => {
      document.getElementById("v-curseur").classList.add("clic");
      const o = document.createElement("div"); o.className = "v-onde"; o.style.left = e.clientX + "px";
      o.style.top = e.clientY + "px"; document.body.append(o); setTimeout(() => o.remove(), 600);
    }, true);
    document.addEventListener("mouseup", () => document.getElementById("v-curseur").classList.remove("clic"), true);
    // La barre de boutons collée en bas de la consultation (« אישור », PDF) reste visible : le sous-titre se pose
    // juste au-dessus d'elle quand elle est à l'écran.
    setInterval(() => {
      const barre = [...document.querySelectorAll(".barre-actions")].find((b) => b.getClientRects().length);
      const haut = barre ? barre.getBoundingClientRect().top : innerHeight;
      const bas = haut < innerHeight - 4 ? innerHeight - haut + 12 : 16;
      document.getElementById("v-sous-titre").style.bottom = bas + "px";
    }, 250);
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", poser); else poser();
  window.vSousTitre = (texte) => {
    const s = document.getElementById("v-sous-titre");
    if (!texte) { s.classList.remove("visible"); return; }
    s.textContent = texte; s.classList.add("visible");
  };
  // Un clic tout en bas (bouton « אישור », champ de Jarvis) : le sous-titre s'efface un instant pour ne rien cacher.
  window.vSousTitreCache = (cache) => document.getElementById("v-sous-titre").classList.toggle("cache", cache);
  window.vCarte = (html) => {
    const c = document.getElementById("v-carte");
    if (html) { c.innerHTML = html; c.classList.add("visible"); } else c.classList.remove("visible");
  };
  window.vPdf = (images) => {
    const p = document.getElementById("v-pdf");
    if (!images) { p.classList.remove("visible"); return; }
    p.replaceChildren(...images.map(([src, legende]) => {
      const f = document.createElement("figure"), img = document.createElement("img");
      const l = document.createElement("figcaption");
      img.src = src; l.textContent = legende; f.append(img, l); return f;
    }));
    p.classList.add("visible");
  };
})();
"""


# ---------- Serveur de démo ----------

def _demarrer(dossier: Path, decalage: timedelta) -> tuple[subprocess.Popen, str, dict]:
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{(dossier / 'video.db').as_posix()}", "DEMO_MODE": "true",
           "LLM_BACKEND": "stub", "ANTHROPIC_API_KEY": "", "REDIS_URL": "redis://127.0.0.1:1/0",
           "RATE_LIMIT_ENABLED": "false", "AUDIO_TRAITEMENT_LOCAL": "true", "PYTHONIOENCODING": "utf-8"}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=RACINE, env=env, check=True,
                   capture_output=True)
    subprocess.run([sys.executable, "-c", SEMER, str(decalage.total_seconds()), MEDECIN, str(VERT), BOITE], cwd=RACINE,
                   env=env, check=True, capture_output=True)
    port = _port_libre()
    serveur = subprocess.Popen([sys.executable, "-c", LANCEUR, str(port), str(decalage.total_seconds())], cwd=RACINE,
                               env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}/"
    for _ in range(80):
        try:
            urllib.request.urlopen(url + "api/config", timeout=1)
            return serveur, url, env
        except OSError:
            time.sleep(0.5)
    serveur.kill()
    raise RuntimeError("Le serveur de démo n'a pas démarré.")


class Api:
    """Appels à l'API avec le jeton du médecin connecté (ce que ferait l'interface, ou Jarvis côté serveur)."""

    def __init__(self, url: str):
        self.url, self.jeton = url.rstrip("/"), None

    def appel(self, methode: str, chemin: str, corps=None, brut: bool = False):
        donnees = None if corps is None else json.dumps(corps).encode()
        requete = urllib.request.Request(self.url + "/api" + chemin, data=donnees, method=methode, headers={
            "Authorization": f"Bearer {self.jeton}", "Content-Type": "application/json"})
        with urllib.request.urlopen(requete, timeout=60) as r:
            contenu = r.read()
        return contenu if brut else (json.loads(contenu) if contenu else None)


def _son(dossier: Path) -> Path:
    """Faux micro : une voix imitée (bruit modulé comme une parole), pour que le niveau du micro bouge à l'écran."""
    import math
    import random
    import struct
    import wave

    chemin, taux, alea = dossier / "voix.wav", 16000, random.Random(7)
    echantillons = []
    for s in range(240):  # 4 minutes, par syllabes de ~0,25 s
        # Niveau à l'écran ≈ voix normale (0,3 à 0,6), sous VU_FORT même au sommet d'une syllabe (« éloignez le micro »).
        volume = 0.0 if alea.random() < 0.18 else alea.uniform(0.12, 0.24)
        for i in range(taux // 4):
            enveloppe = math.sin(math.pi * i / (taux // 4))
            echantillons.append(volume * enveloppe * (math.sin(2 * math.pi * (180 + 40 * (s % 5)) * i / taux)
                                                      + 0.4 * alea.uniform(-1, 1)))
    with wave.open(str(chemin), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taux)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, x)) * 32000)) for x in echantillons))
    return chemin


# ---------- Caméra : chaque image affichée par Chrome ----------

class Camera:
    def __init__(self, page, dossier: Path):
        self.dossier, self.images = dossier, []
        self.cdp = page.context.new_cdp_session(page)
        self.cdp.on("Page.screencastFrame", self._image)
        self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 93, "maxWidth": LARGEUR,
                                               "maxHeight": HAUTEUR, "everyNthFrame": 1})

    def _image(self, ev):
        chemin = self.dossier / f"{len(self.images):06d}.jpg"
        chemin.write_bytes(base64.b64decode(ev["data"]))
        self.images.append((ev["metadata"]["timestamp"], chemin))
        with contextlib.suppress(Exception):  # page fermée pendant l'accusé de réception
            self.cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})

    def arreter(self) -> None:
        self.cdp.send("Page.stopScreencast")


def encoder(images: list[tuple[float, Path]], sortie: Path, fin_tenue: float = 2.0) -> float:
    """MP4 H.264 à images par seconde fixes : chaque instant montre la dernière image reçue de Chrome."""
    import av
    from PIL import Image

    debut, fin = images[0][0], images[-1][0] + fin_tenue
    conteneur = av.open(str(sortie), "w")
    flux = conteneur.add_stream("libx264", rate=IMAGES_PAR_SECONDE)
    flux.width, flux.height, flux.pix_fmt = LARGEUR, HAUTEUR, "yuv420p"
    flux.options = {"crf": "17", "preset": "medium", "tune": "stillimage", "movflags": "+faststart"}
    i, courante, image = 0, None, None
    for n in range(int((fin - debut) * IMAGES_PAR_SECONDE)):
        t = debut + n / IMAGES_PAR_SECONDE
        while i + 1 < len(images) and images[i + 1][0] <= t:
            i += 1
        if courante != i:
            image = Image.open(images[i][1]).convert("RGB")
            if image.size != (LARGEUR, HAUTEUR):
                image = image.resize((LARGEUR, HAUTEUR), Image.LANCZOS)
            courante = i
        for paquet in flux.encode(av.VideoFrame.from_image(image)):
            conteneur.mux(paquet)
    for paquet in flux.encode():
        conteneur.mux(paquet)
    conteneur.close()
    return fin - debut


def _pdf_en_image(pdf: bytes) -> str:
    import pypdfium2 as pdfium

    page = pdfium.PdfDocument(pdf)[0]
    image = page.render(scale=2.2).to_pil()
    tampon = io.BytesIO()
    image.save(tampon, format="PNG")
    return "data:image/png;base64," + base64.b64encode(tampon.getvalue()).decode()


# ---------- Tournage ----------

class Tournage:
    def __init__(self, page, url: str, api: Api, env: dict):
        self.page, self.url, self.api, self.env = page, url, api, env
        self.jarvis_route, self.consultation, self.paquets, self.enrichies = None, None, 0, set()

    # Gestes visibles : le curseur se déplace, clique, tape comme une personne.
    def pause(self, ms: int) -> None:
        self.page.wait_for_timeout(ms)

    def viser(self, cible) -> tuple[float, float]:
        cible.scroll_into_view_if_needed()
        b = cible.bounding_box()
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        self.page.mouse.move(x, y, steps=22)
        return x, y

    def cliquer(self, cible, apres: int = 600) -> None:
        x, y = self.viser(cible)
        en_bas = y > HAUTEUR - 130  # zone du sous-titre : il s'efface le temps du geste
        if en_bas:
            self.page.evaluate("window.vSousTitreCache(true)")
        self.pause(180)
        self.page.mouse.click(x, y)
        self.pause(apres)
        if en_bas:
            self.page.evaluate("window.vSousTitreCache(false)")

    def taper(self, cible, texte: str, delai: int = 55) -> None:
        self.cliquer(cible, 200)
        cible.press_sequentially(texte, delay=delai)
        self.pause(400)

    def sous_titre(self, texte: str | None, ms: int = 0) -> None:
        self.page.evaluate("t => window.vSousTitre(t)", texte)
        if ms:
            self.pause(ms)

    def carte(self, html: str | None, ms: int = 0) -> None:
        self.page.evaluate("h => window.vCarte(h)", html)
        if ms:
            self.pause(ms)

    def defiler(self, pixels: int, pas: int = 6) -> None:
        for _ in range(pas):
            self.page.mouse.wheel(0, pixels / pas)
            self.pause(90)

    # Réseau : réponses de « l'IA » écrites à l'avance.
    def brancher(self) -> None:
        p = self.page
        p.route("**/static/js/enregistrement.js*", self._paquets_plus_courts)
        p.route("**/api/patients/*/consultations/direct?*", self._nouvelle_consultation)  # ?fuseau=…
        p.route("**/api/consultations/*/direct/paquets", self._notes)
        p.route(lambda u: u.split("?")[0].rstrip("/").split("/")[-2:-1] == ["consultations"]
                and u.split("?")[0].rstrip("/").split("/")[-1].isdigit(), self._brouillon)
        p.route("**/api/copilot/chat", self._jarvis)
        p.route("**/api/archives/zikaron", self._zikaron)
        p.on("dialog", lambda d: d.accept())

    def _paquets_plus_courts(self, route) -> None:
        # Un paquet de son toutes les 8 s au lieu de 30 s : les notes arrivent pendant la courte scène filmée.
        r = route.fetch()
        route.fulfill(response=r, body=r.text().replace("const PAQUET_MS = 30000;", "const PAQUET_MS = 8000;"))

    def _nouvelle_consultation(self, route) -> None:
        r = route.fetch()
        if r.ok:
            self.consultation = r.json()["id"]
        route.fulfill(response=r)

    def _notes(self, route) -> None:
        r = route.fetch()
        if not r.ok:
            route.fulfill(response=r)
            return
        self.paquets += 1
        donnees = {**r.json(), "notes": NOTES[:min(len(NOTES), self.paquets + 1)]}
        route.fulfill(response=r, json=donnees)

    def _brouillon(self, route) -> None:
        cid = int(route.request.url.split("?")[0].rstrip("/").split("/")[-1])
        if route.request.method != "GET" or cid != self.consultation or cid in self.enrichies:
            route.fallback()
            return
        c = self.api.appel("GET", f"/consultations/{cid}")
        if c["status"] == "draft":  # « l'IA » a fini : ce qu'elle a entendu et rédigé entre dans la base
            subprocess.run([sys.executable, "-c", ENRICHIR, str(cid)], cwd=RACINE, env=self.env, check=True,
                           input=json.dumps({"transcription": TRANSCRIPTION, **BROUILLON}), text=True,
                           encoding="utf-8", capture_output=True)
            self.enrichies.add(cid)
            c = self.api.appel("GET", f"/consultations/{cid}")
        route.fulfill(json=c)

    def _jarvis(self, route) -> None:
        self.jarvis_route = route  # la réponse part plus tard (l'agent « réfléchit » un instant à l'écran)

    def _zikaron(self, route) -> None:
        self.jarvis_route = route

    def agent(self, champ: str, envoyer: str, question: str, reponse, reflexion: int, lecture: int) -> None:
        """Question tapée à un agent (Jarvis, Zikaron) ; `reponse` : dict renvoyé tel quel, ou fonction appelée au
        moment de répondre (actions réelles d'abord)."""
        self.taper(self.page.locator(champ), question, 45)
        self.jarvis_route = None
        self.cliquer(self.page.locator(envoyer), 100)
        for _ in range(100):
            if self.jarvis_route is not None:
                break
            self.pause(50)
        self.pause(reflexion)
        self.jarvis_route.fulfill(json=reponse() if callable(reponse) else reponse)
        self.pause(lecture)

    def jarvis(self, question: str, reponse, reflexion: int = 1700, lecture: int = 4500) -> None:
        self.agent(".jarvis-input input[type=text]", ".jarvis-send", question, reponse, reflexion, lecture)

    def montrer_pdfs(self, pdfs: list[tuple[bytes, str]], ms: int) -> None:
        self.page.evaluate("i => window.vPdf(i)", [[_pdf_en_image(b), legende] for b, legende in pdfs])
        self.pause(ms)
        self.page.evaluate("window.vPdf(null)")
        self.pause(500)


HEURES_DITES = {9: "בתשע", 10: "בעשר", 11: "באחת עשרה"}
# Les agents du produit (icône, nom, rôle, classe) ; seulement ce qu'ils font vraiment.
AGENTS = [
    ("🎧", "סוכן ההאזנה", "מקשיב לביקור ורושם בזמן אמת את מה שחשוב", ""),
    ("✍️", "סוכן הכתיבה", "מנסח סיכום ומרשם, ובודק כל משפט מול מה שנאמר", ""),
    ("💊", "סוכן התרופות", "בודק אלרגיות, אינטראקציות מסוכנות וכפילויות מול התיק", ""),
    ("🔬", "סוכן המסמכים", "קורא תוצאות מעבדה ומסמן ערכים חריגים", ""),
    ("👾", "Zikaron", "סוכן הארכיון: מוצא כל תיק ישן, בשנייה", ""),
    ("🤖", "JARVIS", "העוזר האישי שלך: מדבר איתך, זוכר הכול ועושה בשבילך", " jarvis"),
]


def _creneau_libre(api: Api, jour) -> datetime:
    """Premier début (9 h, 10 h ou 11 h) sans rendez-vous qui chevauche ses 20 minutes, à partir de `jour` (ni vendredi
    ni samedi)."""
    for _ in range(14):
        if jour.weekday() not in (4, 5):
            pris = [(datetime.fromisoformat(r["debut"]), datetime.fromisoformat(r["fin"]))
                    for r in api.appel("GET", f"/rdv?debut={jour.isoformat()}&fin={jour.isoformat()}")]
            for heure in HEURES_DITES:
                debut = datetime(jour.year, jour.month, jour.day, heure).astimezone()
                if not any(a < debut + timedelta(minutes=20) and debut < b for a, b in pris):
                    return debut
        jour += timedelta(days=1)
    raise RuntimeError("Aucun créneau libre le matin dans les deux semaines.")


def scenario(t: Tournage) -> None:
    p, api = t.page, t.api
    aujourd_hui = datetime.now().astimezone().date()

    # 1. Ouverture
    p.goto(t.url)
    p.wait_for_selector("input[type=password]")
    t.carte("<div><div class='marque'>MedScribe</div><div class='titre'>צוות של סוכני AI שעובד בשביל הרופא</div>"
            "<div class='texte'>מקשיבים לביקור, כותבים את הסיכום והמרשם, בודקים כל תרופה — בזמן שאתם מטפלים במטופל</div>"
            "<div class='texte'>ד״ר ירון גיבלי · רפואת המשפחה</div></div>", 5200)
    # Les 6 agents qui existent vraiment dans le produit (app/notes.py, app/llm/*, app/zikaron.py), JARVIS en dernier.
    t.carte("<div><div class='titre'>הכירו את הצוות שלכם</div><div class='agents'>"
            + "".join(f"<div class='agent{classe}'><div class='icone'>{icone}</div><b>{nom}</b><span>{role}</span></div>"
                      for icone, nom, role, classe in AGENTS) + "</div></div>", 7600)
    t.carte(None, 700)

    # 2. Connexion et accueil : JARVIS dit bonjour, il connaît déjà la journée
    t.sous_titre("כניסה מאובטחת לחשבון הרופא")
    mot_de_passe = p.locator("input[type=password]")
    mot_de_passe.fill("")
    t.taper(mot_de_passe, "demo-medscribe", 70)
    t.cliquer(p.locator("form.auth button[type=submit]"), 1500)
    p.wait_for_selector(".frise-item")
    api.jeton = p.evaluate("sessionStorage.getItem('ms_token')")
    t.sous_titre("מסך הבית: התורים של היום, המטופלת שבחדר עכשיו, משימות ותזכורות", 3600)
    jour = aujourd_hui.isoformat()
    nb_rdv = len(api.appel("GET", f"/rdv?debut={jour}&fin={jour}"))
    restants = len(api.appel("GET", "/rdv/prochains")["rendez_vous"])  # le nombre affiché par l'accueil
    en_ligne = api.appel("GET", "/rdv/nouveaux")["nombre"]
    t.sous_titre("JARVIS, העוזר האישי שלך, כבר מכיר את היום שלך")
    t.cliquer(p.locator(".jarvis-fab"), 1000)
    t.jarvis("בוקר טוב ג׳רביס! מה מחכה לי היום?", {
        "status": "chat", "action": None,
        "reply": f"בוקר טוב ירון! יש לך היום {nb_rdv} תורים, עוד {restants} לפניך.\n"
                 "- ב-10:00 מרים כהן: תוצאות בדיקות הדם שלה הגיעו, וה-HbA1c עלה ל-7.8%. כדאי לדבר איתה על האיזון.\n"
                 f"- {en_ligne} מטופלים קבעו תור אונליין מאז אתמול, כבר ביומן.\n"
                 "אני כאן כל היום. רק תגיד מה צריך 🙂"}, lecture=6800)
    t.cliquer(p.locator(".jarvis-fab"), 700)

    # 3. La patiente du rendez-vous en cours
    t.sous_titre("לחיצה אחת — ותיק המטופלת נפתח")
    t.cliquer(p.locator(".frise-item.actif button", has_text=T["accueil.demarrer"]).first, 1500)
    p.wait_for_selector("#consent")
    t.sous_titre("אלרגיות, מחלות רקע, טיפול קבוע ותוצאות — הכול במקום אחד", 3800)

    # 4. Enregistrement de la consultation (le cœur du produit)
    t.sous_titre("המטופלת מאשרת את ההקלטה — האישור נשמר כ-PDF בתיק")
    t.taper(p.locator("#consent"), "מרים כהן", 90)
    t.cliquer(p.get_by_role("button", name=T["enreg.demarrer"], exact=True), 900)
    t.sous_titre("ההקלטה רצה. הרופא מסתכל על המטופלת — לא על המקלדת", 5000)
    t.sous_titre("🎧 סוכן ההאזנה רושם תוך כדי שיחה את מה שחשוב — כל נקודה עם ציטוט מדויק")
    p.locator("section.notes-direct").scroll_into_view_if_needed()
    p.wait_for_selector("section.notes-direct li", timeout=60000)
    # Attentes par sélecteur : `wait_for_function` évalue du texte, ce que la CSP du site interdit (pas d'eval).
    for n in range(1, len(NOTES)):
        p.locator("section.notes-direct li").nth(n).wait_for(timeout=30000)
        t.pause(600)
    sommaire = p.locator("section.notes-direct summary").nth(2)
    t.cliquer(sommaire, 2600)
    t.sous_titre("בסוף הביקור — לחיצה אחת")
    terminer = p.get_by_role("button", name=T["enreg.terminer"], exact=True, disabled=False)
    terminer.wait_for(timeout=30000)
    t.cliquer(terminer, 300)
    t.sous_titre("✍️ סוכן הכתיבה מנסח את סיכום הביקור ואת המרשם...")
    p.wait_for_selector("#c-consentement", timeout=90000)
    t.pause(1200)
    t.sous_titre("מוכן תוך שניות — וכל משפט נבדק מול מה שנאמר בחדר", 3600)
    t.defiler(420)
    t.sous_titre("💊 סוכן התרופות בדק כל תרופה מול מאגר משרד הבריאות ומול התיק", 3600)
    t.defiler(-420)

    # 5. JARVIS
    patiente = next(x for x in api.appel("GET", "/patients?q=" + urllib.request.quote(PATIENTE[1]) + "&limit=50")
                    if x["prenom"] == PATIENTE[0])
    pid, cid = patiente["id"], t.consultation
    t.sous_titre("🤖 JARVIS — החבר שלך לעבודה: מכיר כל מטופל, זוכר הכול ועושה בשבילך")
    t.cliquer(p.locator(".jarvis-fab"), 1200)
    il_y_a_8 = (aujourd_hui - timedelta(days=8)).strftime("%d/%m/%Y")
    t.jarvis("מה היו התוצאות של בדיקות הדם שלה?", {
        "status": "chat", "action": None,
        "reply": f"בבדיקות הדם מ-{il_y_a_8} (מעבדת הפארק):\n- HbA1c 7.8% — מעל היעד, ועלה לעומת 7.1% בבדיקה הקודמת\n"
                 "- סוכר בצום 142 mg/dL — גבוה\n- LDL 118 mg/dL — מעל היעד\n- קריאטינין 0.82 mg/dL — תקין"},
        lecture=6200)
    t.sous_titre("JARVIS שומר עליך: בודק אלרגיות לפני כל תרופה")
    t.jarvis("תרשום לה Augmentin 875", {
        "status": "chat", "action": None,
        "reply": "לא הוספתי Augmentin: למרים כהן יש אלרגיה לפניצילין (סרפדת ב-2015), ו-Augmentin מכיל אמוקסיצילין. "
                 "אם יידרש אנטיביוטיקה, אפשר לשקול Azenil (אזיתרומיצין)."}, lecture=6500)

    def ajouter_strepsils():
        c = api.appel("GET", f"/consultations/{cid}")
        medicament = {"nom": "Strepsils", "posologie": "טבלית מציצה כל 3 שעות לפי הצורך"}
        api.appel("PATCH", f"/consultations/{cid}", {"compte_rendu": c["compte_rendu"], "ordonnance": {
            **c["ordonnance"], "medicaments": [*c["ordonnance"]["medicaments"], medicament]}})
        return {"status": "action", "reply": "הוספתי Strepsils למרשם: טבלית מציצה כל 3 שעות לפי הצורך.",
                "action": "ajouter_medicament", "payload": {"patient_id": pid, **medicament},
                "actions": [{"action": "ajouter_medicament", "payload": {"patient_id": pid, **medicament}}]}
    t.sous_titre("מבקשים כמו מחבר — והמרשם מתעדכן מול העיניים")
    t.jarvis("תוסיף לה Strepsils לכאב הגרון", ajouter_strepsils, lecture=1200)
    p.locator("#meds-container").scroll_into_view_if_needed()
    t.pause(3800)
    t.cliquer(p.locator(".jarvis-fab"), 800)

    # 6. Validation
    t.sous_titre("הרופא קורא ומאשר. רק אחרי האישור המסמך ננעל")
    t.cliquer(p.get_by_role("button", name=T["consult.valider"]), 2200)
    p.wait_for_selector("#c-modifier", timeout=20000)
    t.pause(1500)

    # 7. JARVIS rédige et agit
    t.cliquer(p.locator(".jarvis-fab"), 1000)
    du, au = aujourd_hui, aujourd_hui + timedelta(days=2)
    certificat = CERTIFICAT.format(du=du.strftime("%d/%m/%Y"), au=au.strftime("%d/%m/%Y"))
    t.sous_titre("אישור מחלה נכתב בשנייה — לבדיקה, ואז PDF")
    t.jarvis("תכין לה אישור מחלה לשלושה ימים", {
        "status": "document", "reply": T["serveur.jarvis_document"].format(titre="אישור מחלה"), "action": "rediger_document",
        "payload": {"titre_document": "אישור מחלה", "contenu_redige": certificat, "patient_id": pid}}, lecture=3800)
    # L'agenda de la démo est plein : le premier créneau libre de 20 min (dans une semaine, le matin), choisi avant la
    # question pour que la demande et la réponse de Jarvis disent la même heure. Heure du PC (Israël) CE jour-là : le
    # décalage suit l'heure d'été ou d'hiver du rendez-vous.
    rdv_debut = _creneau_libre(api, aujourd_hui + timedelta(days=7))

    def fixer_rdv():
        r = api.appel("POST", "/rdv", {"debut": rdv_debut.isoformat(),
                                       "duree_minutes": 20, "patient_id": pid, "motif": "ביקורת גרון וסוכרת"})
        return {"status": "action", "action": "creer_rdv", "payload": {"patient_id": pid, "rdv_id": r["id"]},
                "actions": [{"action": "creer_rdv", "payload": {"patient_id": pid, "rdv_id": r["id"]}}],
                "reply": f"קבעתי למרים כהן ביקורת ב-{rdv_debut:%d/%m/%Y} בשעה {rdv_debut:%H:%M} (20 דקות): "
                         "ביקורת גרון וסוכרת."}
    t.sous_titre("קביעת תור ביקורת — בלי לפתוח את היומן")
    quand = "בעוד שבוע" if rdv_debut.date() == aujourd_hui + timedelta(days=7) else f"ב-{rdv_debut:%d/%m}"
    t.jarvis(f"תקבע לה ביקורת {quand} {HEURES_DITES[rdv_debut.hour]} בבוקר", fixer_rdv, lecture=4200)

    # La liste ne donne que le nom (minimisation des données) : les antécédents se lisent fiche par fiche.
    diabetiques = []
    for x in api.appel("GET", "/patients?limit=200"):
        if len(diabetiques) < 4 and "סוכרת" in (api.appel("GET", f"/patients/{x['id']}").get("antecedents") or ""):
            diabetiques.append(x)
    t.sous_titre("חיפוש חכם בכל המטופלים — בשפה רגילה")
    t.jarvis("אילו מהמטופלים שלי חולי סוכרת?", {
        "status": "action", "action": "resultats_patients",
        "payload": {"patients": [{"id": x["id"], "nom": f"{x['prenom']} {x['nom']}"} for x in diabetiques]},
        "actions": [{"action": "resultats_patients", "payload": {
            "patients": [{"id": x["id"], "nom": f"{x['prenom']} {x['nom']}"} for x in diabetiques]}}],
        "reply": f"מצאתי {len(diabetiques)} מטופלים עם סוכרת בתיק. לחצו על שם כדי לפתוח את התיק."}, lecture=4500)
    t.cliquer(p.locator(".jarvis-fab"), 600)

    # 8. Tous les PDF
    c = api.appel("GET", f"/consultations/{cid}")
    t.sous_titre("כל המסמכים יוצאים כ-PDF מעוצב, עם פרטי המרפאה וחתימת הרופא")
    t.montrer_pdfs([(api.appel("GET", f"/consultations/{cid}/pdf?kind=cr", brut=True), "סיכום ביקור"),
                    (api.appel("GET", f"/consultations/{cid}/pdf?kind=ordonnance", brut=True), "מרשם")], 6500)
    t.montrer_pdfs([(api.appel("POST", "/copilot/document/pdf", {"titre": "אישור מחלה", "contenu": certificat,
                                                                  "patient_id": pid}, brut=True), "אישור מחלה"),
                    (api.appel("GET", f"/patients/{pid}/resume-medical", brut=True), "סיכום רפואי למטופל"),
                    (api.appel("GET", f"/fichiers/{c['consentement_id']}", brut=True), "אישור הקלטה")], 7000)

    # 9. Résultats d'analyse lus par l'IA
    t.sous_titre("🔬 סוכן המסמכים קרא את תוצאות המעבדה וסימן את הערכים החריגים")
    p.evaluate(f"location.hash = '#/p/{pid}'")
    p.wait_for_selector(".fiche-id h1")
    t.pause(900)
    t.cliquer(p.locator("section button", has_text="בדיקות דם").first, 3800)
    p.keyboard.press("Escape")
    t.pause(600)

    # 10. Zikaron, l'agent des archives : un vrai patient parti de la démo
    parti = api.appel("GET", "/archives")["patients"][0]
    nom_parti = f"{parti['prenom']} {parti['nom']}"
    p.evaluate("location.hash = '#/archives'")
    p.wait_for_selector(".zikaron-fab")
    t.sous_titre("👾 Zikaron, סוכן הארכיון, מוצא כל תיק ישן — גם של מטופלים שעזבו")
    t.cliquer(p.locator(".zikaron-fab"), 900)
    t.agent("#zikaron-question", ".zikaron-fenetre button[type=submit]", f"תמצא לי את התיק של {nom_parti}", {
        "status": "chat", "action": None,
        "reply": f"מצאתי את התיק של {nom_parti}: הועבר לארכיון ב-{parti['archived_at'][8:10]}/{parti['archived_at'][5:7]}"
                 f"/{parti['archived_at'][:4]}, עם {parti['consultations']} ביקורים. לחצו על הכרטיס כדי לפתוח אותו.",
        "resultats": [{"type": "patient", "id": parti["id"], "nom": nom_parti, "consultations": parti["consultations"]}]},
        reflexion=1500, lecture=2600)
    t.cliquer(p.locator(".zikaron-cartes button").first, 3200)

    # 11. Agenda, page de rendez-vous en ligne, messagerie
    t.sous_titre("יומן חכם — כולל תורים שהמטופלים קבעו לבד, אונליין")
    p.evaluate("location.hash = '#/agenda'")
    t.pause(4200)
    lien = api.appel("GET", "/prise-rdv")
    reglages = {k: v for k, v in lien.items() if k not in ("lien", "url")}
    lien = api.appel("PUT", "/prise-rdv", {**reglages, "active": True, "horizon_jours": 30})["lien"]
    p.goto(t.url.rstrip("/") + "/rdv/" + lien)
    p.wait_for_selector("button.creneau", timeout=20000)
    t.sous_titre("דף קביעת תורים אישי למרפאה — המטופלים קובעים בעצמם, 24/7", 1200)  # après le chargement
    t.cliquer(p.locator("button.cal-jour.libre").nth(1), 1400)  # le jour suivant : plus de créneaux qu'en fin de journée
    t.cliquer(p.locator("button.creneau").nth(1), 2600)
    p.goto(t.url.rstrip("/") + "/#/messagerie")
    p.wait_for_selector(".courriel-liste li", timeout=20000)
    t.sous_titre("תיבת דואר מאובטחת: הודעות המטופלים משויכות לתיק אוטומטית", 1500)
    # Un message de patient (badge du dossier), pas celui d'un confrère « rattaché à aucun patient ».
    t.cliquer(p.locator(".courriel-ligne").filter(has=p.locator("span.badge")).first, 3800)

    # 12. Fin de journée : on remercie JARVIS comme un collègue
    t.sous_titre("בסוף היום")
    t.cliquer(p.locator(".jarvis-fab"), 1000)
    t.jarvis("תודה ג׳רביס, חסכת לי היום המון זמן", {
        "status": "chat", "action": None,
        "reply": "בכיף, ירון! בשביל זה אני כאן. מחר בבוקר אכין לך את התורים והתוצאות שהגיעו. נתראה 👋"},
        lecture=4600)

    # 13. Sécurité puis fin
    t.sous_titre(None)
    # Seulement ce qui est vrai (rien n'est encore validé par un avocat) : le journal est scellé, une retouche s'y voit.
    t.carte("<div><div class='titre'>אבטחת מידע בכל שכבה</div><div class='points'>"
            "<span>הצפנה של כל נתוני הבריאות</span><span>אימות דו-שלבי</span>"
            "<span>יומן גישה חתום — כל שינוי מתגלה</span><span>הפרדה מלאה בין רופאים</span>"
            "<span>תמלול על השרת — ההקלטה לא נשלחת לאף גורם</span><span>גיבוי מוצפן כל לילה</span></div></div>", 6500)
    t.carte("<div><div class='marque'>MedScribe</div><div class='titre'>פחות הקלדה. יותר רפואה.</div>"
            "<div class='texte'>צוות של סוכני AI עובד בשבילך<br>JARVIS — העוזר האישי שלך — תמיד לצידך</div>"
            "</div>", 6500)


def main(args: list[str]) -> int:
    from playwright.sync_api import sync_playwright

    sortie = Path(args[0]) if args else RACINE / "docs" / "video" / "medscribe_presentation_he.mp4"
    sortie.parent.mkdir(parents=True, exist_ok=True)
    reel = datetime.now().astimezone()
    decalage = reel.replace(hour=HEURE_DEMO, minute=0, second=0, microsecond=0) - reel
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        dossier = Path(tmp)
        serveur, url, env = _demarrer(dossier, decalage)
        images = dossier / "images"
        images.mkdir()
        try:
            with sync_playwright() as pw:
                navigateur = _navigateur(pw, _son(dossier))
                page = navigateur.new_page(viewport={"width": LARGEUR, "height": HAUTEUR}, locale="he-IL",
                                           color_scheme="light")
                page.clock.install(time=datetime.now().astimezone() + decalage)
                page.add_init_script(HABILLAGE)
                t = Tournage(page, url, Api(url), env)
                t.brancher()
                camera = Camera(page, images)
                try:
                    scenario(t)
                except Exception:  # l'écran au moment de l'échec, pour corriger le sélecteur sans tout refaire
                    page.screenshot(path=str(sortie.with_suffix(".echec.png")))
                    raise
                finally:
                    camera.arreter()
                    navigateur.close()
            duree = encoder(camera.images, sortie)
        finally:
            serveur.kill()
    print(f"Vidéo : {sortie} ({duree:.0f} s, {LARGEUR}x{HAUTEUR}, {sortie.stat().st_size / 1e6:.1f} Mo)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
