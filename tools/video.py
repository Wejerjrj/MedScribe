"""Vidéo de présentation de MedScribe, en hébreu (étape 20.2, puis 21.1 : voix off au lieu des sous-titres).

Pour des employeurs du hi-tech, des médecins du privé et LinkedIn : vert, fond clair, le docteur ירון גיבלי, l'accent
sur JARVIS et l'enregistrement de la consultation, les PDF. 21.1 (29/10, « en 20 secondes ça t'ennuie déjà ») : ~1 min 45,
une voix de femme qui vend (Microsoft « Hila », gratuite, sans compte), une accroche dès la première seconde, une idée
toutes les quelques secondes, des zooms sur l'action, une musique douce sous la voix (composée ici : aucun droit à payer).

Un vrai Chrome pilote le VRAI site (cabinet de démo israélien, base jetable, horloge à 10 h) et le filme image par image
(Chrome envoie chaque image affichée, encodée ensuite en MP4 H.264 par PyAV). La démo n'appelle aucune IA : ses réponses
sont écrites ici, en hébreu (notes en direct, compte-rendu, réponses de Jarvis), et tout ce qu'elles déclenchent passe
par les vraies routes (médicament ajouté, rendez-vous, PDF). Le produit n'a rien de spécial pour la vidéo ; ne jamais y
écrire ni y dire « conforme à la loi » (rien n'est encore validé par un avocat).

Chaque phrase de la voix est générée AVANT le tournage : sa durée règle la scène filmée (l'action se joue pendant
qu'elle parle), puis la voix est posée à l'instant exact où la scène a commencé.

    python -m tools.video [sortie.mp4]        (≈ 5 minutes : voix, tournage puis encodage ; Internet pour la voix)
"""

import asyncio
import base64
import contextlib
import hashlib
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

import numpy as np

from tools.apercu_ui import HEURE_DEMO, LANCEUR, _navigateur, _port_libre

RACINE = Path(__file__).resolve().parent.parent
T = json.loads((RACINE / "app" / "static" / "langues" / "he.json").read_text(encoding="utf-8"))
LARGEUR, HAUTEUR, IMAGES_PAR_SECONDE = 1600, 900, 30
# Voix : Hila (he-IL), un peu plus vive et plus haute que d'origine (échantillon « Hila plus énergique » du 29/10).
VOIX, DEBIT_VOIX, HAUTEUR_VOIX = "he-IL-HilaNeural", "+8%", "+15Hz"
CACHE_VOIX = Path(tempfile.gettempdir()) / "medscribe_video_voix"  # une phrase inchangée n'est pas redemandée
TAUX_AUDIO = 44100
MUSIQUE_VOLUME, MUSIQUE_SOUS_VOIX = 0.16, 0.35  # la musique tombe à 35 % de son volume quand la voix parle
TRANSITION = 0.6  # secondes pour entrer dans un zoom ou en sortir

# Ce que dit la voix, scène par scène (clé = `with t.voix("clé")` dans le scénario). Hébreu seulement, marques écrites
# en hébreu (Hila lit mal l'alphabet latin), au pluriel pour parler aux médecins hommes et femmes. Que du vrai.
NARRATION = {
    "accroche": "עוד ערב שלם של הקלדת תיקים, אחרי יום ארוך במרפאה?",
    "marque": "מספיק! תכירו את מֶד-סְקְרַייבּ.",  # sans le tiret, Hila dit « מאץ קרייב » ici (vérifié par ivrit.ai)
    "equipe": "צוות של סוכני בינה מלאכותית שעובד בשבילכם: מקשיב לביקור, כותב את הסיכום ואת המרשם, ובודק כל תרופה.",
    "matin": "בבוקר, ג'ארוויס, העוזר האישי שלכם, כבר מכיר את היום: מי מגיע, אילו תוצאות חזרו, ועל מה כדאי לדבר.",
    "dossier": "לחיצה אחת, והתיק של המטופלת פתוח. היא מאשרת את ההקלטה, ומתחילים.",
    "ecoute": "ועכשיו? אתם מסתכלים על המטופלת, לא על המקלדת. סוכן ההאזנה רושם בזמן אמת את כל מה שחשוב, "
              "עם ציטוט מדויק מהשיחה.",
    "redaction": "סיימתם? לחיצה אחת. תוך שניות, סיכום הביקור והמרשם מוכנים, וכל משפט נבדק מול מה שנאמר בחדר.",
    "allergie": "וג'ארוויס שומר עליכם. מבקשים אנטיביוטיקה שהמטופלת אלרגית אליה? הוא עוצר, ומציע חלופה.",
    "action": "מבקשים ממנו כמו מעמית לעבודה, והוא פשוט עושה: מוסיף תרופה למרשם, כותב אישור מחלה, "
              "וקובע תור ביקורת, בלי לפתוח את היומן.",
    "pdf": "אתם קוראים ומאשרים, וכל המסמכים יוצאים כקובץ פִּי-דִי-אֶף מעוצב, עם פרטי המרפאה והחתימה שלכם.",
    "plus": "ועוד: יומן חכם, ודף שבו המטופלים קובעים תור לבד, עשרים וארבע שעות ביממה.",
    "securite": "והכול מוצפן ומאובטח, בכל שכבה.",
    "fin": "מֶד סְקְרַייבּ. פחות הקלדה, יותר רפואה.",
}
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

# Superpositions de la vidéo : bandeau de démo caché, curseur visible, cartes de titre (vert, fond clair).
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
    #v-carte { position: fixed; inset: 0; z-index: 2147483644; display: grid; place-items: center; direction: rtl;
      background: radial-gradient(circle at 30% 20%, #e9fbef, #c9f0d6 45%, #9fe0b6); color: #0d3d24;
      opacity: 0; transition: opacity .35s; pointer-events: none; text-align: center; font-family: "Segoe UI", system-ui; }
    #v-carte.visible { opacity: 1; }
    #v-carte > div { animation: v-entree .5s cubic-bezier(.2, .9, .3, 1.2); }
    @keyframes v-entree { from { opacity: 0; transform: scale(.92); } to { opacity: 1; transform: none; } }
    #v-carte .choc { font: 800 76px/1.25 "Segoe UI", system-ui; color: #0f5132; max-width: 1250px; }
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
    #v-carte .agent:nth-child(2) { animation-delay: .25s; } #v-carte .agent:nth-child(3) { animation-delay: .5s; }
    #v-carte .agent:nth-child(4) { animation-delay: .75s; } #v-carte .agent:nth-child(5) { animation-delay: 1s; }
    #v-carte .agent:nth-child(6) { animation-delay: 1.3s; }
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
    for (const id of ["v-curseur", "v-carte", "v-pdf"]) {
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
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", poser); else poser();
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

# ---------- Voix off et musique ----------

def _parler(texte: str, chemin: Path) -> None:
    import edge_tts

    asyncio.run(edge_tts.Communicate(texte, VOIX, rate=DEBIT_VOIX, pitch=HAUTEUR_VOIX).save(str(chemin)))


def synthetiser(lignes: dict[str, str], cache: Path = CACHE_VOIX) -> dict[str, Path]:
    """Chaque phrase en MP3 ; le nom du fichier vient du texte et de la voix : une phrase inchangée n'est pas redemandée."""
    cache.mkdir(parents=True, exist_ok=True)
    fichiers = {}
    for cle, texte in lignes.items():
        empreinte = hashlib.sha256(f"{VOIX}|{DEBIT_VOIX}|{HAUTEUR_VOIX}|{texte}".encode()).hexdigest()[:20]
        chemin = cache / f"{cle}-{empreinte}.mp3"
        if not chemin.exists():
            _parler(texte, chemin)
        fichiers[cle] = chemin
    return fichiers


def lire_audio(chemin: Path) -> np.ndarray:
    """Le MP3 en échantillons mono flottants à TAUX_AUDIO."""
    import av

    morceaux = []
    with av.open(str(chemin)) as conteneur:
        reechantillonneur = av.AudioResampler(format="flt", layout="mono", rate=TAUX_AUDIO)
        for trame in conteneur.decode(audio=0):
            morceaux += [t.to_ndarray().reshape(-1) for t in reechantillonneur.resample(trame)]
        morceaux += [t.to_ndarray().reshape(-1) for t in reechantillonneur.resample(None)]
    return np.concatenate(morceaux).astype(np.float32)


def musique(duree: float) -> np.ndarray:
    """Fond musical doux et entraînant, composé ici (aucun droit) : nappe d'accords Do-Sol-Lam-Fa, arpège en croches,
    battement léger, 100 battements par minute ; entrée et sortie en fondu."""
    n, taux = int(duree * TAUX_AUDIO), TAUX_AUDIO
    son = np.zeros(n, dtype=np.float64)
    temps = 60 / 100
    accords = [(48, 52, 55, 60, 64), (43, 50, 55, 59, 62), (45, 52, 57, 60, 64), (41, 48, 53, 57, 60)]  # notes MIDI

    def note(midi: float) -> float:
        return 440 * 2 ** ((midi - 69) / 12)

    def poser(debut: float, onde: np.ndarray) -> None:
        i = int(debut * taux)
        if i < n:
            son[i:i + len(onde)] += onde[:n - i]

    mesure, t0 = 4 * temps, 0.0
    while t0 < duree:
        accord = accords[round(t0 / mesure) % len(accords)]
        # Nappe : chaque note de l'accord, attaque et relâche lentes.
        x = np.arange(int((mesure + 0.4) * taux)) / taux
        enveloppe = np.minimum(1, x / 0.35) * np.minimum(1, np.maximum(0, (mesure + 0.4 - x) / 0.5))
        for m in accord[1:]:
            f = note(m)
            poser(t0, 0.05 * enveloppe * (np.sin(2 * np.pi * f * x) + 0.25 * np.sin(4 * np.pi * f * x + 0.3)))
        basse = note(accord[0] - 12)
        poser(t0, 0.12 * enveloppe * np.sin(2 * np.pi * basse * x))
        # Arpège : croches pincées, une octave au-dessus.
        x = np.arange(int(0.45 * taux)) / taux
        for k in range(8):
            f = note(accord[1:][[0, 1, 2, 3, 2, 1, 2, 3][k]] + 12)
            pince = np.exp(-x * 9) * np.minimum(1, x / 0.004)
            poser(t0 + k * temps / 2, 0.075 * pince * (np.sin(2 * np.pi * f * x) + 0.3 * np.sin(6 * np.pi * f * x)))
        # Battement : grosse caisse douce sur 1 et 3, souffle léger entre les temps.
        x = np.arange(int(0.25 * taux)) / taux
        for k in (0, 2):
            phase = 2 * np.pi * np.cumsum(50 + 90 * np.exp(-x * 30)) / taux
            poser(t0 + k * temps, 0.22 * np.exp(-x * 14) * np.sin(phase))
        alea = np.random.default_rng(int(t0 * 10))
        x = np.arange(int(0.05 * taux)) / taux
        for k in range(4):
            bruit = np.diff(alea.uniform(-1, 1, len(x) + 1))  # aigus seulement
            poser(t0 + (k + 0.5) * temps, 0.025 * np.exp(-x * 80) * bruit)
        t0 += mesure
    son /= max(1e-9, np.abs(son).max())
    x = np.arange(n) / taux
    son *= np.minimum(1, x / 1.0) * np.minimum(1, (duree - x) / 2.0)  # fondus
    return son.astype(np.float32)


def mixer(duree: float, voix: list[tuple[float, np.ndarray]], fond: np.ndarray) -> np.ndarray:
    """La piste finale : chaque phrase à son instant, la musique baisse sous la voix (avec un glissé de 0,3 s)."""
    n = int(duree * TAUX_AUDIO)
    parole, gain = np.zeros(n, dtype=np.float64), np.ones(n, dtype=np.float64)
    for debut, son in voix:
        i = max(0, round(debut * TAUX_AUDIO))
        if i >= n:
            continue
        morceau = son[:n - i]
        parole[i:i + len(morceau)] += morceau
        gain[i:i + len(morceau)] = MUSIQUE_SOUS_VOIX
    glisse = int(0.3 * TAUX_AUDIO)
    noyau = np.ones(glisse) / glisse
    lisse = np.convolve(np.pad(gain, glisse, mode="edge"), noyau, mode="same")[glisse:glisse + n]
    gain = np.minimum(gain, lisse)  # baisse juste avant la voix, remonte juste après
    piste = parole + np.pad(fond, (0, max(0, n - len(fond))))[:n] * gain
    crete = np.abs(piste).max() if n else 0
    if crete > 0.98:
        piste *= 0.98 / crete
    return piste.astype(np.float32)


def placer(repliques: list[tuple[float, str]], decalage: float, debut: float) -> list[tuple[float, str]]:
    """Heure murale de début de chaque phrase → seconde de la vidéo (horloge des images de Chrome, `decalage` près)."""
    return [(round(mur - decalage - debut, 6), cle) for mur, cle in repliques]


def cadrage(t: float, zooms: list[tuple[float, float, tuple[float, float, float, float], float]]) -> tuple:
    """Partie de l'écran montée à l'instant `t` : (x0, y0, x1, y1). Un zoom (début, fin, cible x/y/l/h, facteur) se
    resserre sur sa cible en TRANSITION secondes à partir du début, et s'en écarte pendant TRANSITION après la fin."""
    plein = (0, 0, LARGEUR, HAUTEUR)
    for debut, fin, (x, y, w, h), facteur in zooms:
        if not debut <= t < fin + TRANSITION:
            continue
        p = min(1.0, (t - debut) / TRANSITION) if t < fin else max(0.0, 1 - (t - fin) / TRANSITION)
        p = p * p * (3 - 2 * p)  # départ et arrivée en douceur
        lw, lh = LARGEUR / facteur, HAUTEUR / facteur
        cx = min(max(x + w / 2, lw / 2), LARGEUR - lw / 2)
        cy = min(max(y + h / 2, lh / 2), HAUTEUR - lh / 2)
        cible = (cx - lw / 2, cy - lh / 2, cx + lw / 2, cy + lh / 2)
        return tuple(round(a + (b - a) * p) for a, b in zip(plein, cible, strict=True))
    return plein


class Camera:
    def __init__(self, page, dossier: Path):
        self.dossier, self.images, self.ecarts = dossier, [], []
        self.cdp = page.context.new_cdp_session(page)
        self.cdp.on("Page.screencastFrame", self._image)
        self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 93, "maxWidth": LARGEUR,
                                               "maxHeight": HAUTEUR, "everyNthFrame": 1})

    def _image(self, ev):
        chemin = self.dossier / f"{len(self.images):06d}.jpg"
        chemin.write_bytes(base64.b64decode(ev["data"]))
        self.images.append((ev["metadata"]["timestamp"], chemin))
        self.ecarts.append(time.time() - ev["metadata"]["timestamp"])  # reçue après sa date, jamais avant
        with contextlib.suppress(Exception):  # page fermée pendant l'accusé de réception
            self.cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})

    def arreter(self) -> None:
        self.cdp.send("Page.stopScreencast")

    def decalage(self) -> float:
        """Écart entre l'horloge de Python et celle des images : le plus petit retard de réception observé."""
        return min(self.ecarts) if self.ecarts else 0.0


def encoder(images: list[tuple[float, Path]], sortie: Path, fin: float | None = None, zooms=(), audio=None) -> float:
    """MP4 H.264 à images par seconde fixes : chaque instant montre la dernière image reçue de Chrome, recadrée selon
    les zooms (secondes de la vidéo), jusqu'à `fin` (horloge des images ; Chrome n'envoie rien sur un écran immobile) ;
    `audio` : fonction (durée) → piste mono à TAUX_AUDIO, encodée en AAC."""
    import av
    from PIL import Image

    debut = images[0][0]
    fin = max(fin or 0, images[-1][0] + 0.5)
    duree = fin - debut
    conteneur = av.open(str(sortie), "w", options={"movflags": "+faststart"})
    flux = conteneur.add_stream("libx264", rate=IMAGES_PAR_SECONDE)
    flux.width, flux.height, flux.pix_fmt = LARGEUR, HAUTEUR, "yuv420p"
    flux.options = {"crf": "18", "preset": "medium"}
    son = conteneur.add_stream("aac", rate=TAUX_AUDIO, layout="mono") if audio else None
    if son:
        son.bit_rate = 160_000
    i, courante, image = 0, None, None
    for n in range(int(duree * IMAGES_PAR_SECONDE)):
        t = debut + n / IMAGES_PAR_SECONDE
        while i + 1 < len(images) and images[i + 1][0] <= t:
            i += 1
        boite = cadrage(n / IMAGES_PAR_SECONDE, list(zooms))
        if courante != (i, boite):
            image = Image.open(images[i][1]).convert("RGB")
            if image.size != (LARGEUR, HAUTEUR):
                image = image.resize((LARGEUR, HAUTEUR), Image.LANCZOS)
            if boite != (0, 0, LARGEUR, HAUTEUR):
                image = image.resize((LARGEUR, HAUTEUR), Image.LANCZOS, box=boite)
            courante = (i, boite)
        for paquet in flux.encode(av.VideoFrame.from_image(image)):
            conteneur.mux(paquet)
    for paquet in flux.encode():
        conteneur.mux(paquet)
    if son:
        piste, pas = audio(duree), 1024
        for k in range(0, len(piste), pas):
            trame = av.AudioFrame.from_ndarray(piste[k:k + pas].reshape(1, -1), format="flt", layout="mono")
            trame.sample_rate, trame.pts = TAUX_AUDIO, k
            for paquet in son.encode(trame):
                conteneur.mux(paquet)
        for paquet in son.encode():
            conteneur.mux(paquet)
    conteneur.close()
    return duree


def _pdf_en_image(pdf: bytes) -> str:
    import pypdfium2 as pdfium

    page = pdfium.PdfDocument(pdf)[0]
    image = page.render(scale=2.2).to_pil()
    tampon = io.BytesIO()
    image.save(tampon, format="PNG")
    return "data:image/png;base64," + base64.b64encode(tampon.getvalue()).decode()


# ---------- Tournage ----------

class Tournage:
    def __init__(self, page, url: str, api: Api, env: dict, durees: dict[str, float] | None = None):
        self.page, self.url, self.api, self.env = page, url, api, env
        self.jarvis_route, self.consultation, self.paquets, self.enrichies = None, None, 0, set()
        self.durees = durees or {}  # secondes de chaque phrase de la voix
        self.repliques, self.zooms, self.retards = [], [], []  # (heure, clé) ; (début, fin, cible, facteur) ; (clé, s)
        self._zoom = None

    # Voix : la scène dure au moins le temps de sa phrase (l'action se joue pendant qu'elle parle).
    @contextlib.contextmanager
    def voix(self, cle: str, respiration: float = 0.25):
        debut = time.time()
        self.repliques.append((debut, cle))
        yield
        reste = debut + self.durees.get(cle, 0) + respiration - time.time()
        if reste > 0:
            self.pause(int(reste * 1000))
        elif reste < -1.5:  # l'action a duré bien plus longtemps que la phrase : un blanc dans la voix
            self.retards.append((cle, round(-reste, 1)))

    # Zoom de montage (fait à l'encodage) : se resserre sur `cible` jusqu'au zoom suivant ou à `zoom(None)`.
    def zoom(self, cible, facteur: float = 1.6) -> None:
        maintenant = time.time()
        if self._zoom:
            self.zooms.append((self._zoom[0], maintenant, self._zoom[1], self._zoom[2]))
            self._zoom = None
        if cible is not None:
            b = cible.bounding_box()
            self._zoom = (maintenant, (b["x"], b["y"], b["width"], b["height"]), facteur)

    # Gestes visibles : le curseur se déplace, clique, tape comme une personne (vite : pas de temps mort).
    def pause(self, ms: int) -> None:
        self.page.wait_for_timeout(ms)

    def viser(self, cible) -> tuple[float, float]:
        cible.scroll_into_view_if_needed()
        b = cible.bounding_box()
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        self.page.mouse.move(x, y, steps=12)
        return x, y

    def cliquer(self, cible, apres: int = 400) -> None:
        x, y = self.viser(cible)
        self.pause(120)
        self.page.mouse.click(x, y)
        self.pause(apres)

    def taper(self, cible, texte: str, delai: int = 22) -> None:
        self.cliquer(cible, 120)
        cible.press_sequentially(texte, delay=delai)
        self.pause(250)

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
        # Un paquet de son toutes les 4 s au lieu de 30 s : les notes arrivent pendant la courte scène filmée.
        r = route.fetch()
        route.fulfill(response=r, body=r.text().replace("const PAQUET_MS = 30000;", "const PAQUET_MS = 4000;"))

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
        donnees = {**r.json(), "notes": NOTES[:min(len(NOTES), 2 * self.paquets + 1)]}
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
        self.taper(self.page.locator(champ), question, 18)
        self.jarvis_route = None
        self.cliquer(self.page.locator(envoyer), 80)
        for _ in range(100):
            if self.jarvis_route is not None:
                break
            self.pause(50)
        self.pause(reflexion)
        self.jarvis_route.fulfill(json=reponse() if callable(reponse) else reponse)
        self.pause(lecture)

    def jarvis(self, question: str, reponse, reflexion: int = 700, lecture: int = 1500) -> None:
        self.agent(".jarvis-input input[type=text]", ".jarvis-send", question, reponse, reflexion, lecture)

    def montrer_pdfs(self, pdfs: list[tuple[bytes, str]], ms: int) -> None:
        self.page.evaluate("i => window.vPdf(i)", [[_pdf_en_image(b), legende] for b, legende in pdfs])
        self.pause(ms)
        self.page.evaluate("window.vPdf(null)")
        self.pause(300)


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


ACCROCHE = "<div><div class='choc'>עוד ערב שלם של הקלדת תיקים?</div></div>"


def connexion(t: Tournage) -> None:
    """Hors caméra : la vidéo s'ouvre directement sur l'accroche, puis sur le produit déjà connecté."""
    p = t.page
    p.goto(t.url)
    p.wait_for_selector("input[type=password]")
    p.locator("input[type=password]").fill("demo-medscribe")
    p.locator("form.auth button[type=submit]").click()
    p.wait_for_selector(".frise-item")
    t.api.jeton = p.evaluate("sessionStorage.getItem('ms_token')")


def scenario(t: Tournage) -> None:
    p, api = t.page, t.api
    aujourd_hui = datetime.now().astimezone().date()
    fab = p.locator(".jarvis-fab")

    # 1. Accroche : la question qui fait mal, la marque, l'équipe d'agents (ceux qui existent vraiment : app/notes.py,
    # app/llm/*, app/zikaron.py), JARVIS en dernier.
    with t.voix("accroche"):
        t.carte(ACCROCHE)
    with t.voix("marque", 0.1):
        t.carte("<div><div class='marque'>MedScribe</div><div class='titre'>פחות הקלדה. יותר רפואה.</div></div>")
    with t.voix("equipe"):
        t.carte("<div><div class='titre'>הכירו את הצוות שלכם</div><div class='agents'>"
                + "".join(f"<div class='agent{classe}'><div class='icone'>{icone}</div><b>{nom}</b><span>{role}</span>"
                          "</div>" for icone, nom, role, classe in AGENTS) + "</div></div>")
    t.carte(None, 350)

    # 2. Le matin : JARVIS connaît déjà la journée
    jour = aujourd_hui.isoformat()
    nb_rdv = len(api.appel("GET", f"/rdv?debut={jour}&fin={jour}"))
    restants = len(api.appel("GET", "/rdv/prochains")["rendez_vous"])  # le nombre affiché par l'accueil
    en_ligne = api.appel("GET", "/rdv/nouveaux")["nombre"]
    with t.voix("matin"):
        t.cliquer(fab, 500)
        t.zoom(p.locator(".jarvis-panel"), 1.45)
        t.jarvis("בוקר טוב ג׳רביס! מה מחכה לי היום?", {
            "status": "chat", "action": None,
            "reply": f"בוקר טוב ירון! יש לך היום {nb_rdv} תורים, עוד {restants} לפניך.\n"
                     "- ב-10:00 מרים כהן: תוצאות בדיקות הדם שלה הגיעו, וה-HbA1c עלה ל-7.8%. כדאי לדבר איתה על האיזון.\n"
                     f"- {en_ligne} מטופלים קבעו תור אונליין מאז אתמול, כבר ביומן.\n"
                     "אני כאן כל היום. רק תגיד מה צריך 🙂"}, lecture=2500)
    t.zoom(None)
    t.cliquer(fab, 350)

    # 3. La patiente du rendez-vous en cours : son dossier, son accord, l'enregistrement démarre
    with t.voix("dossier"):
        t.cliquer(p.locator(".frise-item.actif button", has_text=T["accueil.demarrer"]).first, 900)
        p.wait_for_selector("#consent")
        t.taper(p.locator("#consent"), "מרים כהן", 35)
        t.cliquer(p.get_by_role("button", name=T["enreg.demarrer"], exact=True), 300)

    # 4. L'écoute en direct (le cœur du produit) : les notes arrivent, chacune avec sa citation
    with t.voix("ecoute"):
        notes = p.locator("section.notes-direct")
        notes.scroll_into_view_if_needed()
        # Attentes par sélecteur : `wait_for_function` évalue du texte, ce que la CSP du site interdit (pas d'eval).
        p.wait_for_selector("section.notes-direct li", timeout=60000)
        t.zoom(notes, 1.4)
        p.locator("section.notes-direct li").nth(len(NOTES) - 1).wait_for(timeout=30000)
        t.cliquer(p.locator("section.notes-direct summary").nth(2), 900)
    t.zoom(None)

    # 5. Fin de la visite : compte-rendu et ordonnance rédigés
    with t.voix("redaction"):
        terminer = p.get_by_role("button", name=T["enreg.terminer"], exact=True, disabled=False)
        terminer.wait_for(timeout=30000)
        t.cliquer(terminer, 200)
        p.wait_for_selector("#c-consentement", timeout=90000)
        t.pause(500)
        t.defiler(420)

    # 6. JARVIS protège : l'allergie à la pénicilline
    patiente = next(x for x in api.appel("GET", "/patients?q=" + urllib.request.quote(PATIENTE[1]) + "&limit=50")
                    if x["prenom"] == PATIENTE[0])
    pid, cid = patiente["id"], t.consultation
    with t.voix("allergie"):
        t.cliquer(fab, 500)
        t.zoom(p.locator(".jarvis-panel"), 1.45)
        t.jarvis("תרשום לה Augmentin 875", {
            "status": "chat", "action": None,
            "reply": "לא הוספתי Augmentin: למרים כהן יש אלרגיה לפניצילין (סרפדת ב-2015), ו-Augmentin מכיל אמוקסיצילין. "
                     "אם יידרש אנטיביוטיקה, אפשר לשקול Azenil (אזיתרומיצין)."}, lecture=2200)
    t.zoom(None)

    # 7. JARVIS agit : médicament ajouté, certificat rédigé, rendez-vous fixé (par les vraies routes)
    def ajouter_strepsils():
        c = api.appel("GET", f"/consultations/{cid}")
        medicament = {"nom": "Strepsils", "posologie": "טבלית מציצה כל 3 שעות לפי הצורך"}
        api.appel("PATCH", f"/consultations/{cid}", {"compte_rendu": c["compte_rendu"], "ordonnance": {
            **c["ordonnance"], "medicaments": [*c["ordonnance"]["medicaments"], medicament]}})
        return {"status": "action", "reply": "הוספתי Strepsils למרשם: טבלית מציצה כל 3 שעות לפי הצורך.",
                "action": "ajouter_medicament", "payload": {"patient_id": pid, **medicament},
                "actions": [{"action": "ajouter_medicament", "payload": {"patient_id": pid, **medicament}}]}
    du, au = aujourd_hui, aujourd_hui + timedelta(days=2)
    certificat = CERTIFICAT.format(du=du.strftime("%d/%m/%Y"), au=au.strftime("%d/%m/%Y"))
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
    quand = "בעוד שבוע" if rdv_debut.date() == aujourd_hui + timedelta(days=7) else f"ב-{rdv_debut:%d/%m}"
    with t.voix("action"):
        t.jarvis("תוסיף לה Strepsils לכאב הגרון", ajouter_strepsils, reflexion=400, lecture=200)
        p.locator("#meds-container").scroll_into_view_if_needed()
        t.pause(250)
        t.jarvis("תכין לה אישור מחלה לשלושה ימים", {
            "status": "document", "reply": T["serveur.jarvis_document"].format(titre="אישור מחלה"),
            "action": "rediger_document",
            "payload": {"titre_document": "אישור מחלה", "contenu_redige": certificat, "patient_id": pid}},
            reflexion=350, lecture=600)
        t.jarvis(f"תקבע לה ביקורת {quand} {HEURES_DITES[rdv_debut.hour]} בבוקר", fixer_rdv, reflexion=350,
                 lecture=700)

    # 8. Validation par le médecin, puis les PDF
    with t.voix("pdf"):
        t.cliquer(fab, 250)
        t.cliquer(p.get_by_role("button", name=T["consult.valider"]), 900)
        p.wait_for_selector("#c-modifier", timeout=20000)
        t.montrer_pdfs([(api.appel("GET", f"/consultations/{cid}/pdf?kind=cr", brut=True), "סיכום ביקור"),
                        (api.appel("GET", f"/consultations/{cid}/pdf?kind=ordonnance", brut=True), "מרשם"),
                        (api.appel("POST", "/copilot/document/pdf", {"titre": "אישור מחלה", "contenu": certificat,
                                                                      "patient_id": pid}, brut=True), "אישור מחלה")],
                       3800)

    # 9. Et aussi : l'agenda, la page de rendez-vous en ligne
    lien = api.appel("GET", "/prise-rdv")
    reglages = {k: v for k, v in lien.items() if k not in ("lien", "url")}
    lien = api.appel("PUT", "/prise-rdv", {**reglages, "active": True, "horizon_jours": 30})["lien"]
    with t.voix("plus"):
        p.evaluate("location.hash = '#/agenda'")
        t.pause(2300)
        p.goto(t.url.rstrip("/") + "/rdv/" + lien)
        p.wait_for_selector("button.creneau", timeout=20000)
        t.cliquer(p.locator("button.cal-jour.libre").nth(1), 700)  # le jour suivant : plus de créneaux
        t.cliquer(p.locator("button.creneau").nth(1), 600)

    # 10. Sécurité puis fin. Seulement ce qui est vrai (rien n'est encore validé par un avocat).
    with t.voix("securite"):
        t.carte("<div><div class='titre'>אבטחת מידע בכל שכבה</div><div class='points'>"
                "<span>הצפנה של כל נתוני הבריאות</span><span>אימות דו-שלבי</span>"
                "<span>יומן גישה חתום — כל שינוי מתגלה</span><span>הפרדה מלאה בין רופאים</span>"
                "<span>תמלול על השרת — ההקלטה לא נשלחת לאף גורם</span><span>גיבוי מוצפן כל לילה</span></div></div>")
    with t.voix("fin", 2.5):
        t.carte("<div><div class='marque'>MedScribe</div><div class='titre'>פחות הקלדה. יותר רפואה.</div>"
                "<div class='texte'>צוות של סוכני AI עובד בשבילכם<br>JARVIS — העוזר האישי שלכם — תמיד לצידכם</div></div>")


def main(args: list[str]) -> int:
    from playwright.sync_api import sync_playwright

    sortie = Path(args[0]) if args else RACINE / "docs" / "video" / "medscribe_presentation_he.mp4"
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sons = {cle: lire_audio(chemin) for cle, chemin in synthetiser(NARRATION).items()}  # la voix d'abord
    durees = {cle: len(son) / TAUX_AUDIO for cle, son in sons.items()}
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
                t = Tournage(page, url, Api(url), env, durees)
                t.brancher()
                connexion(t)
                t.carte(ACCROCHE, 700)  # la première image de la vidéo est déjà l'accroche
                camera = Camera(page, images)
                try:
                    scenario(t)
                    fin = time.time()
                except Exception:  # l'écran au moment de l'échec, pour corriger le sélecteur sans tout refaire
                    page.screenshot(path=str(sortie.with_suffix(".echec.png")))
                    raise
                finally:
                    camera.arreter()
                    navigateur.close()
            ecart, debut = camera.decalage(), camera.images[0][0]
            repliques = placer(t.repliques, ecart, debut)
            zooms = [(a - ecart - debut, b - ecart - debut, cible, f) for a, b, cible, f in t.zooms]
            duree = encoder(camera.images, sortie, fin=fin - ecart, zooms=zooms, audio=lambda d: mixer(
                d, [(s, sons[cle]) for s, cle in repliques], musique(d) * MUSIQUE_VOLUME))
        finally:
            serveur.kill()
    print(f"Vidéo : {sortie} ({duree:.0f} s, {LARGEUR}x{HAUTEUR}, {sortie.stat().st_size / 1e6:.1f} Mo)")
    for cle, retard in t.retards:  # blanc dans la voix : l'action de cette scène est à raccourcir
        print(f"  scène « {cle} » : l'action a duré {retard} s de plus que la phrase")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
