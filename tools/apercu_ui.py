"""Aperçu de l'interface : captures d'écran de chaque page à plusieurs largeurs + détection d'anomalies.

Lance une démo JETABLE (base SQLite temporaire, mode démo, IA simulée : aucune donnée réelle, aucun appel payant),
la pilote avec Chrome (ou Edge) déjà installé, enregistre les captures (4 largeurs + mode sombre) et signale :
  - du texte cassé (« [object ... », « undefined », « NaN ») ;
  - un débordement horizontal (la page est plus large que la fenêtre) ;
  - les erreurs JavaScript de la page.

Usage (Playwright à installer une fois : pip install playwright ; pas besoin de télécharger de navigateur) :
    python -m tools.apercu_ui [dossier_de_sortie]     # par défaut : ./apercu_ui (ignoré par git)
    python -m tools.apercu_ui --largeurs 1440,390     # seulement ces largeurs (plus rapide ; « sombre » = 1440 sombre)
Code de sortie 1 s'il y a des anomalies.
"""

import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
# Grand écran, portable zoomé, petite fenêtre, téléphone ; puis grand écran en mode sombre.
AFFICHAGES = ((1440, "light"), (1024, "light"), (800, "light"), (390, "light"), (1440, "dark"))
PATIENTS = [("Bernard", "Louise", "F"), ("Moreau", "Hugo", "M"), ("Laurent", "Chloé", "F"), ("Garcia", "Nathan", "M"),
            ("Roux", "Emma", "F"), ("Fournier", "Léo", "M"), ("Girard", "Manon", "F")]
TEXTE_CASSE = ("[object ", "undefined", "NaN")
# Horloge de la démo : 10 h du matin, quelle que soit l'heure réelle (étape 11.8d). Les rendez-vous de démonstration
# sont placés autour de « maintenant » et l'accueil ne montre que ceux du jour : le soir, une partie tombait sur le
# lendemain et les parcours échouaient. Le serveur jetable (horloge de l'agenda, `agenda.maintenant`) et le navigateur
# (horloge de Playwright) reçoivent le même décalage ; l'heure continue d'avancer normalement.
HEURE_DEMO = 10
# Lance le serveur de démo avec l'horloge de l'agenda décalée (le code de l'application n'est pas modifié).
LANCEUR = """
import sys
from datetime import datetime, timedelta

import uvicorn

from app.routers import agenda

decalage = timedelta(seconds=float(sys.argv[2]))
agenda.maintenant = lambda fuseau: datetime.now(fuseau) + decalage
uvicorn.run("app.main:app", port=int(sys.argv[1]), log_level="warning")
"""
# Passage des rappels SMS (étape 11.12) dans la base de la démo, avec la même horloge que le serveur de démo.
RAPPELS = """
import sys
from datetime import datetime, timedelta

from app.routers import agenda

decalage = timedelta(seconds=float(sys.argv[1]))
agenda.maintenant = lambda fuseau: datetime.now(fuseau) + decalage

from app import rappels

rappels.main()
"""
# E-mails reçus dans la boîte de la démo (étape 16.5d) : un patient reconnu à son adresse (avec un PDF), un inconnu, un
# expéditeur non vérifié, un pourriel, un message en hébreu. Identifiants fixes : un second passage ne duplique rien.
COURRIELS = """
import sys

from app import courriels
from app.config import get_settings
from app.database import SessionLocal
from app.models import AdresseMessagerie, Doctor, Patient

pdf_base64 = sys.stdin.read()  # sur l'entrée standard : trop long pour la ligne de commande de Windows
with SessionLocal() as db:
    medecin = db.query(Doctor).order_by(Doctor.id).first()
    alias = db.query(AdresseMessagerie).filter_by(doctor_id=medecin.id, active=True).first().alias
    patient = db.query(Patient).filter_by(doctor_id=medecin.id).order_by(Patient.id).first()
    if not patient.email:
        patient.email = "famille.demo@example.com"
        db.flush()
    a = alias + "@" + get_settings().messagerie_domaine
    ok = {"spf": "PASS", "dkim": "PASS", "dmarc": "PASS", "spam": "PASS", "virus": "PASS"}
    pieces = [{"nom": "bilan.pdf", "type_mime": "application/pdf", "contenu_base64": pdf_base64}]
    for i, (de, nom, sujet, texte, verdicts, pj) in enumerate([
        (patient.email, "Famille Demo", "Question sur mon traitement",
         "Bonjour docteur,\\n\\nJe voudrais savoir si je peux continuer à prendre mon traitement le soir.\\n"
         "Je joins mon dernier bilan.\\n\\nMerci d'avance.", ok, pieces),
        ("marc.levy@example.org", "Marc Lévy", "Demande de rendez-vous",
         "Bonjour, je voudrais un rendez-vous la semaine prochaine, plutôt le matin.", ok, []),
        ("resultats@laboratoire-example.net", "Laboratoire", "Résultats à télécharger",
         "Cliquez sur le lien pour télécharger vos résultats.", {**ok, "dmarc": "FAIL", "dkim": "FAIL"}, []),
        ("promo@example.net", "Promo", "Gagnez un voyage !", "Offre exceptionnelle.", {**ok, "spam": "FAIL"}, []),
        ("shira@example.co.il", "שירה כהן", "שאלה לגבי תור",
         "שלום דוקטור,\\nאפשר להקדים את התור שלי ליום ראשון?\\nתודה.", ok, []),
    ]):
        courriels.recevoir(db, courriels.CourrielEntrant.model_validate({
            "message_id": f"<demo-{i}@example.org>", "destinataires": [a], "expediteur": de, "expediteur_nom": nom,
            "sujet": sujet, "texte": texte, "verdicts": verdicts, "pieces_jointes": pj}))
    # Étape 16.5e3 : une consultation validée d'un patient d'accord pour les e-mails, avec son ת״ז, et un lien au jeton
    # connu pour voir la page publique (un vrai jeton n'est jamais lisible : seule son empreinte est gardée).
    from datetime import UTC, datetime, timedelta
    from app.security import empreinte_jeton
    from app.models import Consultation, LienDocument
    c = (db.query(Consultation).filter_by(patient_id=patient.id, status="validated").order_by(Consultation.id.desc()).first()
         or db.query(Consultation).join(Patient).filter(Patient.doctor_id == medecin.id, Consultation.status == "validated",
                                                        Patient.archived_at.is_(None)).order_by(Consultation.id.desc()).first())
    p = c.patient
    p.email = p.email or "famille.demo@example.com"
    p.email_accepte, p.email_accepte_le = True, p.email_accepte_le or datetime.now(UTC)
    p.numero_identite = p.numero_identite or "039337423"
    if not db.query(LienDocument).filter_by(jeton_empreinte=empreinte_jeton(sys.argv[1])).first():
        db.add(LienDocument(doctor_id=medecin.id, patient_id=p.id, consultation_id=c.id, genre="ordonnance",
                            jeton_empreinte=empreinte_jeton(sys.argv[1]), expire_le=datetime.now(UTC) + timedelta(days=14)))
    db.commit()
    print(c.id)
"""
DEMO = {}  # environnement et décalage d'horloge du serveur de démo (remplis par main)
JETON_APERCU = "Apercu-du-lien-securise-vers-un-document-01"  # 43 caractères, comme un vrai jeton (16.5e3)
# Clés des dictionnaires (étape 11.7) : une clé affichée telle quelle (« menu.reglages ») = traduction introuvable.
CLES = list(json.loads((RACINE / "app" / "static" / "langues" / "fr.json").read_text(encoding="utf-8")))
FR = json.loads((RACINE / "app" / "static" / "langues" / "fr.json").read_text(encoding="utf-8"))
# Document reçu (étape 11.10) : le mode démo n'appelle pas l'IA ; la réponse du dépôt est complétée comme le ferait une
# vraie lecture (valeurs telles qu'écrites, une alerte), pour voir la fenêtre de relecture remplie.
LIGNES_BILAN = ["LABORATOIRE DU PARC - Biologie médicale", "Patient : דוגמה שירה", "Prélèvement du 12/10/2026",
                "Hémoglobine 12,9 g/dL (12,0 - 16,0)", "Leucocytes 6,4 G/L (4,0 - 10,0)",
                "Glycémie à jeun 1,18 g/L (0,70 - 1,10)", "Cholestérol LDL 1,62 g/L (< 1,60)"]
ANALYSE_DEMO = {
    "type_document": "biologie", "titre": "Bilan sanguin", "date_document": "2026-10-12",
    "emetteur": "Laboratoire du Parc", "patient_nom": "דוגמה שירה", "conclusion": "",
    "resume": "Bilan sanguin du 12 octobre 2026 : numération, glycémie à jeun et cholestérol LDL.",
    "langue_document": "fr",
    "resultats": [{"nom": n, "valeur": v, "unite": u, "normes": r, "ligne": f"{n} {v} {u} ({r})"} for n, v, u, r in (
        ("Hémoglobine", "12,9", "g/dL", "12,0 - 16,0"), ("Leucocytes", "6,4", "G/L", "4,0 - 10,0"),
        ("Glycémie à jeun", "1,18", "g/L", "0,70 - 1,10"), ("Cholestérol LDL", "1,62", "g/L", "< 1,60"))],
}
ALERTES_DEMO = [FR["serveur.document_ligne_introuvable"].format(nom="Cholestérol LDL", valeur="1,62")]


def _pdf_demo() -> bytes:
    from io import BytesIO

    from bidi import get_display
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    # Police qui a l'hébreu (nom de la patiente de la démo israélienne, reconnu par le serveur sur le document),
    # écrit dans l'ordre visuel comme beaucoup de PDF : en ordre logique, pypdf le relit à l'envers (défaut noté 13.6).
    pdfmetrics.registerFont(TTFont("DejaVu", str(RACINE / "app" / "polices" / "DejaVuSans.ttf")))
    tampon = BytesIO()
    page = canvas.Canvas(tampon)
    page.setFont("DejaVu", 11)
    for i, ligne in enumerate(LIGNES_BILAN):
        page.drawString(60, 760 - 18 * i, get_display(ligne))
    page.save()
    return tampon.getvalue()


def _photo_test() -> str:
    """Portrait fictif (dessiné) pour voir l'affichage de la photo du médecin, en base64."""
    import base64
    from io import BytesIO

    from PIL import Image, ImageDraw

    img = Image.new("RGB", (400, 400), (31, 111, 120))
    dessin = ImageDraw.Draw(img)
    dessin.ellipse((130, 70, 270, 210), fill=(240, 200, 170))  # visage
    dessin.ellipse((70, 230, 330, 470), fill=(245, 245, 245))  # blouse
    buf = BytesIO()
    img.save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


def _port_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _demarrer_demo(dossier: Path, decalage: timedelta) -> tuple[subprocess.Popen, str]:
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{(dossier / 'demo.db').as_posix()}", "DEMO_MODE": "true",
           "LLM_BACKEND": "stub", "REDIS_URL": "redis://127.0.0.1:1/0",  # Redis injoignable : limiteur en fail-open
           "AUDIO_TRAITEMENT_LOCAL": "true"}  # sans worker : l'audio enregistré est analysé dans la requête
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=RACINE, env=env, check=True,
                   capture_output=True)
    DEMO.update(env=env, decalage=decalage)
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


def _son_de_test(dossier: Path) -> Path:
    """Faux micro (étape 10.6) : 0,5 s de silence, 1,5 s de son, puis 4 s de silence (fin de dictée détectée)."""
    import math
    import struct
    import wave

    chemin = dossier / "dictee.wav"
    taux = 16000
    bip = [0.5 * math.sin(2 * math.pi * 440 * i / taux) for i in range(int(taux * 1.5))]
    son = [0.0] * (taux // 2) + bip + [0.0] * (taux * 4)
    with wave.open(str(chemin), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taux)
        w.writeframes(b"".join(struct.pack("<h", int(x * 32767)) for x in son))
    return chemin


def _photo_de_test(dossier: Path) -> Path:
    """Photo du patient de l'aperçu (17.3e) : un visage stylisé dessiné ici (aucune vraie personne)."""
    from PIL import Image, ImageDraw

    chemin = dossier / "photo_patient.png"
    img = Image.new("RGB", (480, 360), "#9cc3d5")
    d = ImageDraw.Draw(img)
    d.ellipse((165, 60, 315, 230), fill="#e8b996")  # visage
    d.ellipse((120, 230, 360, 460), fill="#3d5a80")  # épaules
    d.ellipse((200, 120, 215, 135), fill="#333333")
    d.ellipse((265, 120, 280, 135), fill="#333333")
    d.arc((205, 150, 275, 195), 20, 160, fill="#8a4b3a", width=4)
    img.save(chemin)
    return chemin


def _navigateur(p, son: Path):
    # Faux micro de Chrome : lit le fichier au lieu du vrai micro, et accepte l'autorisation tout seul.
    args = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
            f"--use-file-for-fake-audio-capture={son.as_posix()}%noloop"]
    for canal in ("chrome", "msedge"):
        try:
            return p.chromium.launch(channel=canal, args=args)
        except Exception:  # navigateur absent : on essaie le suivant
            continue
    return p.chromium.launch(args=args)  # navigateur téléchargé par « playwright install chromium »


def _parcours(page, url: str):
    """(nom, action) de chaque écran à capturer, dans l'ordre."""
    def connexion():
        page.goto(url)
        page.wait_for_selector("form.auth")

    def accueil():
        page.click("form.auth button[type=submit]")  # identifiants de démo pré-remplis
        page.wait_for_selector("#plist li button")
        # Compte resté dans une autre langue (affichage précédent arrêté en plein parcours en hébreu) : sinon tous les
        # écrans suivants, qui attendent des textes français, échoueraient en cascade.
        if page.evaluate("document.documentElement.lang") != "fr":
            page.evaluate("""() => api("/auth/reglages", { method: "PUT", json: { langue: "fr" } })""")
            page.reload()
            page.wait_for_selector("#plist li button")
        page.evaluate("""async ([patients, photo]) => {
          const t = sessionStorage.getItem("ms_token"), auth = { Authorization: "Bearer " + t };
          if (!(await (await fetch("/api/auth/me", { headers: auth })).json()).a_photo) {
            const octets = Uint8Array.from(atob(photo), (c) => c.charCodeAt(0)), fd = new FormData();
            fd.append("photo", new Blob([octets], { type: "image/png" }), "photo.png");
            await fetch("/api/auth/photo", { method: "PUT", headers: auth, body: fd });
          }
          const json = { ...auth, "Content-Type": "application/json" };
          if ((await (await fetch("/api/patients", { headers: auth })).json()).length <= 3)
            for (const [nom, prenom, sexe] of patients) await fetch("/api/patients", { method: "POST", headers: json,
              body: JSON.stringify({ nom, prenom, sexe, date_naissance: "1980-05-12", telephone: "054-765-4321",
                                     telephone_pays: "IL" }) });
          // Rendez-vous autour de l'heure actuelle : un en cours, un « nouveau patient », d'autres plus tard.
          if ((await (await fetch("/api/rdv/prochains", { headers: auth })).json()).rendez_vous.length) return;
          const liste = await (await fetch("/api/patients", { headers: auth })).json();
          const id = (nom) => liste.find((x) => x.nom === nom).id;
          const local = (min) => {  // instant exact, arrondi à 5 min (comme le formulaire du médecin)
            const d = new Date(Date.now() + min * 60000); d.setMinutes(Math.floor(d.getMinutes() / 5) * 5, 0, 0);
            return d.toISOString();
          };
          // Resserrés sur 1 h 30, autour de l'heure de la démo (HEURE_DEMO) : tous dans la journée.
          const rdvs = [[-10, { patient_id: id("דוגמה") }, "Contrôle tension artérielle"],
            [30, { nom_libre: "M. Leroy (nouveau patient)" }, "Première consultation"],
            [60, { patient_id: id("Bernard") }, "Résultats de prise de sang"],
            [90, { patient_id: id("Moreau") }, null]];
          for (const [min, qui, motif] of rdvs) await fetch("/api/rdv", { method: "POST", headers: json,
            body: JSON.stringify({ debut: local(min), duree_minutes: 20, motif, ...qui }) });
        }""", [PATIENTS, _photo_test()])
        page.goto(url + "#/")
        page.reload()
        page.wait_for_selector("#plist li button")

    def aller(hash_, attendu):
        def action():
            page.evaluate(f"location.hash = {hash_!r}")
            page.wait_for_selector(attendu)
        return action

    def patient():
        page.evaluate("location.hash = '#/'")
        # L'accueil d'abord : sinon « Nouvelle consultation » peut être trouvé sur l'ANCIENNE fiche, encore affichée
        # pendant que la nouvelle se charge, et le clic suivant se perd quand elle la remplace (vu à l'étape 12.4).
        page.wait_for_selector("text=Prochains rendez-vous")
        page.locator("#plist li button", has_text="דוגמה").first.evaluate("b => b.click()")
        page.wait_for_selector("text=Nouvelle consultation")

    def historique():
        """Étape 17.3d : l'historique des consultations a sa propre page (bouton sur la fiche)."""
        page.locator("#voir-historique").click()
        page.wait_for_selector(".page-head >> text=Historique des consultations")

    def patient_historique():
        historique()
        page.wait_for_selector(".clist button")

    def patient_photo():
        """Étape 17.3e : photo du patient ajoutée depuis la pastille de l'en-tête (recadrée, chiffrée par le serveur)."""
        page.go_back()
        page.wait_for_selector("text=Nouvelle consultation")
        page.locator("#photo-patient + input[type=file]").set_input_files(str(DEMO["photo"]))
        page.wait_for_selector(".fiche-tete img.avatar.photo")

    def patient_photo_fenetre():
        page.locator("#photo-patient").click()
        page.wait_for_selector("dialog.fenetre-photo img.photo-grande")

    def patient_photo_fermee():
        page.keyboard.press("Escape")
        page.wait_for_selector("dialog.fenetre-photo", state="detached")
        return "ignorer"

    def consentement():
        """Étape 11.2 : la phrase de consentement est sous « Démarrer l'enregistrement », le patient écrit son nom."""
        haut = page.locator("button", has_text="Démarrer l'enregistrement").first.bounding_box()
        champ = page.locator("#consent").bounding_box()
        if not (haut and champ and champ["y"] > haut["y"]):
            raise RuntimeError("le consentement n'est pas sous « Démarrer l'enregistrement »")
        # Étape 12.11 : cabinet israélien, interface en français : la phrase lue par le patient est le texte hébreu
        # du pays, de droite à gauche.
        page.wait_for_selector('#consent-texte[dir="rtl"][lang="he"] >> text=אני מסכים/ה')
        page.fill("#consent", "שירה דוגמה")
        page.wait_for_selector("text=✓ Consentement recueilli.")
        page.locator("#consent").scroll_into_view_if_needed()

    def modifier():
        page.locator("button", has_text="Modifier le dossier").first.evaluate("b => b.click()")
        page.wait_for_selector("text=Enregistrer le dossier")

    def consultation():
        page.go_back()
        page.wait_for_selector("text=Nouvelle consultation")
        historique()
        page.locator(".clist button").first.evaluate("b => b.click()")
        page.wait_for_selector(".paper")

    def ancien_serveur():
        """Étape 11.1 : serveur lancé avant une mise à jour du code (uvicorn sans --reload resté ouvert). Son API ne
        renvoie ni les compléments (champ d'après 7.1) ni `code_a_jour` : la consultation validée doit s'ouvrir depuis
        l'historique sans planter, et un bandeau demande de redémarrer le serveur."""
        import json
        import re

        def sans_champ(champ):
            def gerer(route):
                reponse = route.fetch()
                donnees = reponse.json()
                donnees.pop(champ, None)
                route.fulfill(response=reponse, body=json.dumps(donnees))
            return gerer

        consultation_api = re.compile(r".*/api/consultations/\d+$")
        page.route("**/api/config", sans_champ("code_a_jour"))
        page.route(consultation_api, sans_champ("complements"))
        try:
            page.reload()
            patient()
            historique()
            page.locator(".clist button:has(.tag.validated)").first.evaluate("b => b.click()")
            try:
                page.wait_for_selector("#c-complements", timeout=10000)
            except Exception:
                erreur = page.locator("#main .msg.err").all_text_contents()
                raise RuntimeError(f"consultation non affichée, message à l'écran : {erreur}") from None
            page.wait_for_selector("#banner:has-text('redémarr')", timeout=10000)
        finally:
            page.unroute("**/api/config")
            page.unroute(consultation_api)

    def apres_ancien_serveur():
        """Retour à un serveur à jour : plus de bandeau d'alerte (sinon il resterait sur toutes les captures suivantes)."""
        page.reload()
        page.wait_for_selector("#plist li button")
        if "redémarr" in (page.text_content("#banner") or ""):
            raise RuntimeError("bandeau « redémarrez le serveur » affiché alors que le serveur est à jour")
        return "ignorer"

    def telephone_pays():
        """Étape 11.5 : pays choisi à côté du numéro ; numéro impossible pour ce pays → message clair ; bon numéro →
        enregistré et affiché au format international sur la fiche."""
        patient()
        modifier()
        page.locator(".tel select").select_option("IL")
        page.fill("#p-tel", "0692 12 34 56")
        page.locator("button", has_text="Enregistrer le dossier").click()
        page.wait_for_selector("text=Numéro de téléphone invalide pour le pays choisi")
        page.fill("#p-tel", "054-412-3456")
        page.locator("button", has_text="Enregistrer le dossier").click()
        page.wait_for_selector("text=+972 54-412-3456")

    def sms_accord():
        """Étape 11.11 : « Le patient accepte de recevoir des SMS » + langue de ses messages dans le dossier → la fiche
        affiche l'accord daté et la section « Messages envoyés » (mode simulation : rien ne part)."""
        patient()
        modifier()
        # Étape 12.8 : les SMS ne partent que vers un numéro du pays du cabinet (Israël) : celui du parcours précédent.
        if not page.is_checked("#p-sms"):
            page.check("#p-sms")
        page.select_option("#p-langue-messages", "he")
        # Étape 16.5b : adresse e-mail (mise en minuscules par le serveur) et accord daté du patient aux e-mails.
        page.fill("#p-email", "  Patient.Exemple@Example.COM ")
        if not page.is_checked("#p-email-accord"):
            page.check("#p-email-accord")
        page.locator("button", has_text="Enregistrer le dossier").click()
        page.wait_for_selector("text=patient.exemple@example.com")
        # 17.3b : les accords sont une petite marque « ✓ » dans l'en-tête (date dans l'infobulle).
        if page.locator(".fiche-tete .accord-ok").count() < 2:
            raise RuntimeError("accord du patient aux SMS ou aux e-mails absent de la fiche")

    def rappel_sms():
        """Étape 11.12 : rendez-vous demain pour שירה דוגמה (SMS acceptés en hébreu à l'étape précédente) → passage
        des rappels (comme Celery beat chaque heure) → le rappel part, mais n'apparaît PAS sur la fiche (12.2)."""
        page.evaluate("""async () => {
          const t = sessionStorage.getItem("ms_token");
          const liste = await (await fetch("/api/patients", { headers: { Authorization: "Bearer " + t } })).json();
          const id = liste.find((x) => x.nom === "דוגמה").id;
          const demain = new Date(Date.now() + 22 * 3600000); demain.setMinutes(0, 0, 0);
          await fetch("/api/rdv", { method: "POST", headers: { Authorization: "Bearer " + t,
            "Content-Type": "application/json" }, body: JSON.stringify({ debut: demain.toISOString(),
            duree_minutes: 20, motif: "Contrôle", patient_id: id }) });  // déjà créé (autre largeur) : refusé, sans gêne
        }""")
        subprocess.run([sys.executable, "-c", RAPPELS, str(DEMO["decalage"].total_seconds())], cwd=RACINE,
                       env=DEMO["env"], check=True, capture_output=True)
        page.reload()
        page.locator("#voir-messages").click()  # 17.3d : les messages ont leur propre page
        page.wait_for_selector("text=Mode simulation : aucun SMS")  # liste vide possible : le rappel n'y est pas
        # Étape 12.2 : le rappel est parti en arrière-plan, mais n'est pas montré au médecin.
        if page.locator(".messages >> text=שלום שירה, תזכורת").count():
            raise RuntimeError("rappel de rendez-vous affiché sur la fiche")

    def message_resultats():
        """Étape 11.13 : « Prévenir de résultats » sur la fiche → examen, « À revoir », conseil → « Préparer le
        message » : aperçu du modèle rassurant (patiente en hébreu : la fenêtre le signale), modifiable."""
        patient()
        page.locator("#voir-messages").click()  # 17.3d : sur la page des messages envoyés
        page.locator("button", has_text="Prévenir de résultats").click()
        page.fill("#res-examen", "בדיקת דם")
        page.check("#res-revoir")
        page.fill("#res-conseil", "לראות אותך שוב השבוע")
        page.locator("dialog.large button", has_text="Préparer le message").click()
        page.wait_for_selector("#res-texte:visible")
        page.wait_for_selector("dialog.large >> text=la langue du patient")
        if "נשמח לראות אותך שוב השבוע" not in page.input_value("#res-texte"):
            raise RuntimeError("le conseil du médecin n'est pas dans le message préparé")

    def message_resultats_envoye():
        """« Envoyer au patient » → la fenêtre se ferme, le message (simulé) est dans « Messages envoyés »."""
        page.locator("dialog.large button", has_text="Envoyer au patient").click()
        page.wait_for_selector("dialog.large", state="detached")
        page.wait_for_selector(".messages >> text=קיבלנו את התוצאות שלך")  # la fiche est redessinée après l'envoi

    def manuel():
        """Étape 12.4 : onglet « Manuel » (le consentement et « Générer » disparaissent). 17.4 : plus de question
        « pourquoi sans enregistrement ? », juste « Commencer la consultation »."""
        patient()
        page.locator(".tabs button", has_text="Manuel").click()
        page.wait_for_selector("button:has-text('Commencer la consultation')")
        if page.is_visible("#consent") or page.locator("text=Pourquoi sans enregistrement").count():
            raise RuntimeError("consentement ou question « pourquoi » encore affichés en mode Manuel")

    def manuel_consultation():
        """« Commencer la consultation » → brouillon vide, mêmes cases qu'une consultation enregistrée, « Notes de la
        consultation », sans colonne « contrôles de l'IA » ni mention « sans enregistrement » (17.4)."""
        page.locator("button", has_text="Commencer la consultation").click()
        page.wait_for_selector("#c-notes")
        page.wait_for_selector("#c-examen-clinique", state="attached")
        if page.locator("aside.margin").count() or page.locator("text=sans enregistrement").count():
            raise RuntimeError("mention inutile sur la consultation manuelle")
        page.fill("#c-notes", "Patient venu pour une toux ; réseau coupé dans le cabinet.")

    def modifier_consultation():
        """Étape 12.5 : consultation validée → « Modifier » → raison + diagnostic corrigé → « Enregistrer la
        modification » → « Modifiée le … » et l'historique (l'ancienne version reste lisible)."""
        patient()
        historique()
        page.locator(".clist button:has(.tag.validated)").first.evaluate("b => b.click()")
        page.wait_for_selector("#c-modifier")
        page.locator("#c-modifier").click()
        page.wait_for_selector("#c-raison")
        page.fill("#c-raison", "L'IA a mal entendu le diagnostic")
        page.fill("#c-diag", "Bronchite aiguë")
        page.locator("button", has_text="Enregistrer la modification").click()
        page.wait_for_selector("text=Modifiée le")
        page.locator(".historique-versions summary").click()
        page.wait_for_selector(".historique-versions >> text=L'IA a mal entendu le diagnostic")

    def documents():
        """Étape 11.10 : « Ajouter un PDF » sur la fiche → lecture (IA simulée) → fenêtre de relecture : alerte,
        valeurs telles qu'écrites, PDF ouvrable, « Valider et ranger au dossier »."""
        import re

        def lu_par_ia(route):
            if route.request.method != "POST":
                return route.fallback()
            reponse = route.fetch()
            route.fulfill(response=reponse, body=json.dumps({**reponse.json(), "analyse": ANALYSE_DEMO,
                                                             "alertes": ALERTES_DEMO}))
            return None

        depot = re.compile(r".*/api/patients/\d+/documents$")
        page.route(depot, lu_par_ia)
        try:
            patient()
            page.wait_for_selector("text=Documents et résultats")
            page.locator("input[type=file][accept='application/pdf,.pdf']").set_input_files(
                files=[{"name": "bilan_sanguin.pdf", "mimeType": "application/pdf", "buffer": _pdf_demo()}])
            page.wait_for_selector("dialog.large >> text=Relire le document", timeout=15000)
            page.wait_for_selector("dialog.large >> text=Cholestérol LDL : la valeur")
        finally:
            page.unroute(depot)

    def document_valide():
        """Validation (confirmation acceptée) → « Validé » dans la liste → fenêtre en lecture seule."""
        page.once("dialog", lambda boite: boite.accept())
        page.locator("dialog.large button", has_text="Valider et ranger au dossier").click()
        page.wait_for_selector("dialog.large", state="detached")
        valide = page.locator(".clist button:has-text('Bilan sanguin'):has(.tag.validated)").first
        valide.wait_for()
        valide.click()
        page.wait_for_selector("dialog.large >> text=Validé le")
        if page.locator("dialog.large td", has_text="1,62 g/L").count() != 1:
            raise RuntimeError("valeur validée absente du tableau des résultats")

    def document_ferme():
        page.keyboard.press("Escape")
        page.wait_for_selector("dialog.large", state="detached")
        return "ignorer"

    def reglages():
        """Étape 11.6 : ⚙️ en haut à gauche → Réglages ; « Sombre » s'applique tout de suite, reste après un rechargement
        (retenu sur le compte), puis « Automatique » revient au réglage de l'appareil (clair ou sombre selon la capture)."""
        page.keyboard.press("Escape")
        page.evaluate("location.hash = '#/'")
        page.wait_for_selector("#plist li button")
        page.locator("details.compte summary:visible").first.click()  # Réglages : menu du compte (étape 12.2)
        page.locator(".compte[open] .compte-menu button", has_text="Réglages").click()
        page.wait_for_selector("text=Apparence")
        appareil = (page.evaluate("matchMedia('(prefers-color-scheme: dark)').matches") and "dark") or "light"
        page.locator(".choix-theme", has_text="Sombre").click()
        page.wait_for_selector("text=Apparence enregistrée.")
        page.reload()
        page.wait_for_selector("text=Apparence")
        if page.evaluate("document.documentElement.dataset.theme") != "dark":
            raise RuntimeError("le thème sombre choisi n'est pas resté après un rechargement")
        page.locator(".choix-theme", has_text="Automatique").click()
        page.wait_for_selector("text=Apparence enregistrée.")
        if page.evaluate("document.documentElement.dataset.theme") != appareil:
            raise RuntimeError("« Automatique » ne suit pas le réglage de l'appareil")
        if page.locator("text=Double authentification").count() == 0:
            raise RuntimeError("la double authentification n'est pas dans les Réglages")

    def accent():
        return page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()")

    def couleur_site():
        """Étape 12.12c : barre arc-en-ciel des Réglages : le site prend la couleur en direct, « Annuler » remet
        l'indigo, « Enregistrer » la garde après un rechargement (capture : le site en vert)."""
        page.evaluate("location.hash = '#/reglages'")
        page.wait_for_selector("#r-couleur:not([disabled])")
        origine = accent()
        page.locator("#r-couleur").fill("140")
        page.wait_for_selector("text=Couleur : Vert")
        if accent() == origine:
            raise RuntimeError("le site ne change pas de couleur pendant que le curseur glisse")
        page.locator("button", has_text="Annuler").click()
        if accent() != origine:
            raise RuntimeError("« Annuler » ne remet pas la couleur d'avant")
        page.locator("#r-couleur").fill("140")
        page.locator("button", has_text="Enregistrer").first.click()
        page.wait_for_selector("text=Couleur enregistrée.")
        vert = accent()
        page.reload()
        page.wait_for_selector("#r-couleur:not([disabled])")
        if accent() != vert or page.locator("#r-couleur").input_value() != "140":
            raise RuntimeError("la couleur choisie n'est pas restée après un rechargement")
        DEMO["accent_origine"] = origine

    def couleur_retour():
        """« Couleur d'origine » puis « Enregistrer » : l'indigo revient (les écrans suivants sont dans leur couleur)."""
        page.locator("button", has_text="Couleur d'origine").click()
        page.locator("button", has_text="Enregistrer").first.click()
        page.wait_for_selector("text=Couleur enregistrée.")
        if accent() != DEMO.pop("accent_origine"):
            raise RuntimeError("« Couleur d'origine » ne remet pas l'indigo")
        return "ignorer"

    def messagerie_adresse():
        """Étape 16.5c : Réglages → « Ma boîte MedScribe » : adresse choisie (mise en minuscules), affichée avec le
        domaine ; mode simulation annoncé. Le même médecin reprend la même adresse à chaque largeur."""
        page.evaluate("location.hash = '#/reglages'")
        page.wait_for_selector("#alias-messagerie")
        page.fill("#alias-messagerie", "Dr.Demo")
        page.locator(".panneau-messagerie button", has_text="Enregistrer l'adresse").click()
        page.wait_for_selector("text=Adresse actuelle : dr.demo@messagerie.medscribe.local")
        page.wait_for_selector("text=Mode simulation : aucun e-mail")
        page.locator(".panneau-messagerie").scroll_into_view_if_needed()

    def semer_courriels():
        import base64
        r = subprocess.run([sys.executable, "-c", COURRIELS, JETON_APERCU], input=base64.b64encode(_pdf_demo()).decode(),
                           text=True, cwd=RACINE, env=DEMO["env"], check=True, capture_output=True)
        DEMO["consultation_envoi"] = int(r.stdout.split()[-1])

    def messagerie_boite():
        """Étape 16.5d : la boîte (dossiers, non lus en gras, patient reconnu, pièce jointe) ; pastille du menu."""
        semer_courriels()
        # Les e-mails des largeurs précédentes ont été lus : on les remet « non lus » (même départ à chaque largeur).
        page.evaluate("""async () => {
          for (const c of (await api("/messagerie?dossier=recus&limite=50")).courriels)
            await api(`/messagerie/${c.id}/non-lu`, { method: "POST" });
        }""")
        page.evaluate("location.hash = '#/messagerie'")
        page.wait_for_selector(".courriel-liste li")
        if page.locator(".courriel-ligne", has_text="Gagnez un voyage").count():
            raise RuntimeError("un pourriel est dans la réception")
        if page.locator(".courriel-ligne.non-lu").count() < 3:
            raise RuntimeError("les e-mails reçus ne sont pas marqués non lus")
        page.wait_for_selector("#pastille-messagerie:not([hidden])")

    def messagerie_lecture():
        """Étape 16.5d : lecture d'un e-mail d'un patient reconnu : rattachement, pièce jointe, formulaire de réponse."""
        page.locator(".courriel-ligne", has_text="Question sur mon traitement").click()
        page.wait_for_selector(".courriel-titre")
        page.wait_for_selector(".courriel-patient button:has-text('Ouvrir le dossier')")
        page.wait_for_selector(".courriel-pieces button:has-text('Ajouter aux documents reçus')")
        page.fill("#texte-reponse", "Bonjour, oui, vous pouvez le prendre le soir. Bonne journée.")

    def messagerie_reponse():
        """Étape 16.5d : la réponse est enregistrée (simulation) et reste visible sous le message."""
        page.locator(".courriel-reponse button[type=submit]").click()
        page.wait_for_selector(".courriel-envoye")
        page.wait_for_selector("text=Enregistré dans « Envoyés ». Mode simulation")

    def envoi_patient():
        """Étape 16.5e3 : consultation validée → « Envoyer au patient par e-mail » : lien sécurisé (simulé), puis la
        liste des liens envoyés (état, ouvertures, « Révoquer »)."""
        page.evaluate(f"location.hash = '#/c/{DEMO['consultation_envoi']}'")
        page.wait_for_selector("#c-envoyer-patient")
        page.locator("#c-envoyer-patient").click()
        page.wait_for_selector(".envoi-patient >> text=Mode simulation")
        page.wait_for_selector(".liens-envoyes button:has-text('Révoquer')")

    def messagerie_non_verifie():
        """Étape 16.5d : expéditeur non vérifié : bandeau, aucune réponse possible, rattachement laissé au médecin."""
        page.evaluate("location.hash = '#/messagerie/recus'")
        page.wait_for_selector(".courriel-liste li")
        page.locator(".courriel-ligne", has_text="Résultats à télécharger").click()
        page.wait_for_selector(".alerte-courriel")
        if page.locator(".courriel-reponse").count():
            raise RuntimeError("réponse proposée à un expéditeur non vérifié")

    def messagerie_hebreu():
        """Étape 16.5d : la boîte en hébreu : liste à droite, texte de l'e-mail de droite à gauche, adresses de gauche
        à droite."""
        page.evaluate("location.hash = '#/messagerie/recus'")
        page.wait_for_selector(".courriel-liste li")
        page.locator(".courriel-ligne", has_text="שאלה לגבי תור").click()
        page.wait_for_selector(".courriel-titre")
        if page.locator(r"text=/^messagerie\.[a-z_]+$/").count():  # une clé affichée telle quelle
            raise RuntimeError("texte non traduit dans la messagerie en hébreu")

    def import_patients():
        """Étape 16.2b : Réglages → « Importer des patients » : le fichier exemple donne un aperçu (rien de créé), puis
        « Importer » crée les dossiers."""
        page.evaluate("location.hash = '#/reglages'")
        page.wait_for_selector("#import-fichier")
        exemple = page.evaluate("fetch('/api/import/patients/exemple.csv', {headers: {Authorization: 'Bearer ' + token}})"
                                ".then(r => r.text())")
        DEMO["import_nom"] = f"Essai{int(time.time()) % 100000}"  # un nom neuf par largeur : la démo garde ses patients
        exemple = exemple.replace("Exemple", DEMO["import_nom"])
        page.set_input_files("#import-fichier", files=[{"name": "exemple.csv", "mimeType": "text/csv",
                                                        "buffer": exemple.encode("utf-8")}])
        page.wait_for_selector("text=Patients prêts à importer")
        page.locator("#import-confirmer").scroll_into_view_if_needed()
        if page.evaluate("api('/patients?q=" + DEMO["import_nom"] + "').then(l => l.length)"):
            raise RuntimeError("l'aperçu a déjà créé un patient")

    def import_patients_fait():
        page.locator("#import-confirmer").click()
        page.wait_for_selector("text=Import terminé")
        if not page.evaluate("api('/patients?q=" + DEMO["import_nom"] + "').then(l => l.length)"):
            raise RuntimeError("l'import n'a créé aucun patient")
        return "ignorer"

    def import_cabinet():
        """Étape 16.2c : le ZIP exporté du même cabinet est proposé à l'import : tous les patients sont déjà là, l'aperçu
        les montre comme doublons ignorés et ne propose rien à créer."""
        page.evaluate("location.hash = '#/reglages'")
        page.wait_for_selector("#import-cabinet-fichier")
        # 19.7 : l'export est fabriqué en arrière-plan (ici aussitôt : pas de worker dans la démo), puis téléchargé.
        zip64 = page.evaluate("""api('/export/cabinet', { method: 'POST' })
            .then(e => fetch('/api/export/cabinet/' + e.id + '/zip', {headers: {Authorization: 'Bearer ' + token}}))
            .then(r => r.arrayBuffer()).then(b => { let s = ''; const u = new Uint8Array(b);
              for (let i = 0; i < u.length; i += 8192) s += String.fromCharCode(...u.subarray(i, i + 8192));
              return btoa(s); })""")
        import base64
        page.set_input_files("#import-cabinet-fichier", files=[{"name": "cabinet.zip", "mimeType": "application/zip",
                                                                "buffer": base64.b64decode(zip64)}])
        page.wait_for_selector("text=Patients déjà présents, ignorés")
        page.locator("#import-cabinet-fichier").scroll_into_view_if_needed()
        # Les patients d'essai de l'import CSV sont retirés : les étapes suivantes retrouvent la démo d'origine.
        page.evaluate("""nom => api('/patients?q=' + nom + '&limit=20').then(l => Promise.all(
            l.map(p => api('/patients/' + p.id, { method: 'DELETE' }))))""", DEMO["import_nom"])

    def archives():
        """Étape 12.13 : une consultation validée archivée depuis sa page → Réglages → « Entrer dans les archives » :
        espace marron clair, lecture seule, Jarvis caché, la consultation archivée listée."""
        patient()
        historique()
        page.locator(".clist button:has(.tag.validated)").first.evaluate("b => b.click()")
        page.wait_for_selector("#c-modifier")
        origine = accent()
        page.once("dialog", lambda boite: boite.accept())
        page.locator(".barre-actions button", has_text="Archiver").click()
        page.wait_for_selector("text=Nouvelle consultation")
        page.evaluate("location.hash = '#/reglages'")
        page.locator("#entrer-archives").click()
        page.wait_for_selector(".bandeau-archives >> text=lecture seule")
        page.wait_for_selector("text=Bienvenue dans les archives")
        if page.locator(".clist button").count() and page.locator(".clist button").first.is_visible():
            raise RuntimeError("la liste des archives s'affiche avant toute recherche")
        page.fill("#archives-filtre", "a")  # la liste n'apparaît qu'une fois quelque chose tapé
        page.wait_for_selector(".clist button >> text=Archivée le")
        if accent() == origine:
            raise RuntimeError("l'espace « Archives » n'a pas sa couleur marron clair")
        if page.is_visible(".jarvis-fab"):
            raise RuntimeError("Jarvis est proposé dans les archives, où il n'a pas accès")
        DEMO["accent_origine"] = origine

    def zikaron_simule(reponse: dict, question: str, attendu: str) -> None:
        if not page.is_visible("#zikaron-question"):
            page.locator(".zikaron-fab").click()  # le robot flottant s'ouvre d'un clic (étape 16.3)
        page.route("**/api/archives/zikaron", lambda route: route.fulfill(
            status=200, content_type="application/json", body=json.dumps(reponse)))
        page.fill("#zikaron-question", question)
        page.locator(".zikaron-form button[type=submit]").click()
        page.wait_for_selector(attendu)
        page.unroute("**/api/archives/zikaron")

    def archives_zikaron():
        """Étape 12.14 : Zikaron en haut des archives ; sa réponse (simulée) et les cartes cliquables de ce qu'il a
        trouvé (tirées des archives réelles de la démo)."""
        a = page.evaluate("api('/archives')")
        c = a["consultations"][0]
        cartes = [{"type": "consultation", "id": c["id"], "patient": c["patient"], "patient_id": c["patient_id"],
                   "date": c["created_at"], "motif": c["motif"], "a_part": True}]
        cartes += [{"type": "patient", "id": p["id"], "nom": f"{p['prenom']} {p['nom']}",
                    "archived_at": p["archived_at"], "consultations": p["consultations"]} for p in a["patients"][:1]]
        zikaron_simule({"status": "chat", "action": None, "resultats": cartes,
                        "reply": f"Voici ce que j'ai trouvé aux archives : la consultation de **{c['patient']}**, "
                                 "archivée à part."},
                       "Qu'y a-t-il dans les archives ?", ".zikaron-cartes li button")

    def archives_zikaron_confirmation():
        """Restauration proposée par Zikaron : carte « Annuler / Restaurer », rien ne change sans le clic (la démo
        jetable n'a qu'une consultation archivée à part, aucun patient parti)."""
        c = page.evaluate("api('/archives')")["consultations"][0]
        libelle = f"{c['patient']} — {c['created_at'][8:10]}/{c['created_at'][5:7]}/{c['created_at'][:4]}"
        zikaron_simule({"status": "confirmation", "action": "proposer_restauration", "resultats": [],
                        "reply": f"Restaurer cette consultation : {libelle} ? Elle revient dans le dossier du patient.",
                        "payload": {"type": "consultation", "id": c["id"], "libelle": libelle}},
                       "Restaure cette consultation", ".zikaron-confirm button")

    def archives_zikaron_annule():
        page.locator(".zikaron-confirm button", has_text="Annuler").click()
        page.wait_for_selector("text=Restauration annulée")
        return "ignorer"

    def archives_consultation():
        """La consultation archivée s'ouvre en lecture seule (rien de modifiable), avec « Restaurer cette consultation »."""
        if page.is_visible("#zikaron-question"):
            page.locator(".zikaron-fab").click()  # sur petit écran, la fenêtre de Zikaron couvrirait la liste
        page.fill("#archives-filtre", "a")  # la liste n'apparaît qu'une fois quelque chose tapé (16.3)
        page.locator(".clist button", has_text="Archivée le").first.click()
        page.wait_for_selector("#c-restaurer")
        modifiable = ":not([readonly]):not([disabled])"
        if page.locator(f".paper input{modifiable}, .paper textarea{modifiable}").count():
            raise RuntimeError("une consultation des archives est modifiable")
        if page.locator("#c-modifier").count():
            raise RuntimeError("« Modifier » est proposé dans les archives")

    def archives_restauree():
        """« Restaurer cette consultation » : elle revient sur la fiche, le site reprend sa couleur, Jarvis revient."""
        page.once("dialog", lambda boite: boite.accept())
        page.locator("#c-restaurer").click()
        page.wait_for_selector("#c-modifier")
        if accent() != DEMO.pop("accent_origine") or not page.is_visible(".jarvis-fab"):
            raise RuntimeError("après la restauration, le site ne reprend pas sa couleur ou Jarvis ne revient pas")
        return "ignorer"

    def langue_hebreu():
        """Étape 11.7 : Réglages → עברית : toute la page passe en hébreu, de droite à gauche, et le reste après un
        rechargement (langue retenue sur le compte)."""
        page.evaluate("location.hash = '#/reglages'")
        page.wait_for_selector("#r-langue")
        page.select_option("#r-langue", "he")
        page.wait_for_selector("text=שפת האפליקציה")
        page.reload()
        page.wait_for_selector("text=שפת האפליקציה")
        if page.evaluate("[document.documentElement.lang, document.documentElement.dir]") != ["he", "rtl"]:
            raise RuntimeError("l'hébreu choisi n'est pas resté (ou la page n'est pas de droite à gauche)")

    def langue_hebreu_menu():
        """Menu à droite en hébreu : à droite de l'écran sur grand écran, tiroir qui sort par la droite sur téléphone."""
        page.evaluate("location.hash = '#/'")
        page.wait_for_selector("#plist li button")
        if page.is_visible(".menu-btn"):
            page.click(".menu-btn")
            page.wait_for_timeout(300)
        boite, largeur = page.locator(".side").bounding_box(), page.evaluate("window.innerWidth")
        if abs(boite["x"] + boite["width"] - largeur) > 2:
            raise RuntimeError(f"menu pas collé à droite en hébreu ({boite}, fenêtre de {largeur} px)")

    def accueil_hebreu():
        """Étape 11.8a : accueil en hébreu (rendez-vous, « היום », tâches) ; sur téléphone, le menu est refermé."""
        page.evaluate("document.querySelector('.shell').classList.remove('menu-ouvert')")
        page.wait_for_selector("text=התורים הקרובים")
        if page.locator("text=Aujourd'hui").count() or page.locator("text=Demain").count():
            raise RuntimeError("date restée en français sur l'accueil en hébreu")

    def agenda_hebreu():
        """Étape 11.8b : agenda du mois en hébreu, semaine commençant le dimanche (usage en Israël)."""
        page.evaluate("location.hash = '#/agenda'")
        page.wait_for_selector(".cal-grille .jour")
        premiere = page.locator(".cal-entete").first.text_content()
        dimanche = page.evaluate("new Date(2026, 9, 18).toLocaleDateString('he-IL', { weekday: 'short' })")  # un dimanche
        if premiere != dimanche:
            raise RuntimeError(f"la semaine ne commence pas le dimanche en hébreu ({premiere!r} au lieu de {dimanche!r})")
        titre = page.locator(".cal-tete h2").text_content()
        if any("a" <= c.lower() <= "z" for c in titre):
            raise RuntimeError(f"mois pas écrit en hébreu : {titre!r}")

    def patient_hebreu():
        """Étape 11.8c : fiche patient en hébreu (identité, consultation, historique, dossier médical)."""
        page.locator("#plist li button", has_text="דוגמה").first.evaluate("b => b.click()")
        page.wait_for_selector("text=ביקור חדש")
        page.wait_for_selector("#voir-historique >> text=היסטוריית ביקורים")
        if page.locator("text=Démarrer l'enregistrement").count():
            raise RuntimeError("enregistreur resté en français sur la fiche en hébreu")

    def dossier_hebreu():
        """Formulaire du dossier en hébreu (« עריכת התיק »)."""
        page.locator(".fiche-actions .btn", has_text="עריכת התיק").click()
        page.wait_for_selector("text=פרטים אישיים")

    def dossier_israel():
        """Étape 12.9 : nouveau dossier dans le cabinet israélien de l'aperçu → ת״ז et caisse maladie à la place du
        n° de sécurité sociale."""
        page.evaluate("location.hash = '#/new'")
        page.wait_for_selector("#p-tz")
        page.wait_for_selector("#p-caisse >> text=כללית", state="attached")
        if page.locator("#p-nir").count():
            raise RuntimeError("n° de sécurité sociale français proposé dans un cabinet israélien")

    def consultation_hebreu():
        """Étape 11.8d : écran de consultation en hébreu (compte-rendu, ordonnance, contrôles de l'IA)."""
        page.locator("#plist li button", has_text="דוגמה").first.evaluate("b => b.click()")
        page.locator("#voir-historique").click()
        page.wait_for_selector(".page-head >> text=היסטוריית ביקורים")
        # Une consultation validée (rédigée par l'IA) : la plus récente peut être la consultation manuelle de l'écran
        # « manuel_consultation », sans colonne « contrôles de l'IA » depuis 17.4.
        page.locator(".clist button:has(.tag.validated)").first.click()
        page.wait_for_selector("text=בדיקות הבינה המלאכותית")
        page.wait_for_selector("h3.section >> text=מרשם")

    def consultation_langue_parlee():
        """Étape 11.9 : langue parlée affichée sous le titre (ici une consultation en arabe, interface en hébreu). Le
        mode démo n'appelle pas l'IA : la réponse de l'API est complétée comme le ferait une vraie analyse."""
        import json
        import re

        def en_arabe(route):
            reponse = route.fetch()
            route.fulfill(response=reponse, body=json.dumps({**reponse.json(), "langue_source": "ar"}))

        consultation_api = re.compile(r".*/api/consultations/\d+$")
        page.route(consultation_api, en_arabe)
        try:
            page.reload()
            page.wait_for_selector("text=השפה שדוברה בביקור: ערבית")
        finally:
            page.unroute(consultation_api)

    def document_hebreu():
        """Étape 11.10 : documents de la fiche en hébreu ; le bilan validé (écrit en français) s'affiche de droite à
        gauche sans que ses valeurs soient mélangées."""
        page.locator("#plist li button", has_text="דוגמה").first.evaluate("b => b.click()")
        page.wait_for_selector("text=מסמכים ותוצאות")
        page.locator(".clist button:has-text('Bilan sanguin'):has(.tag.validated)").first.click()
        page.wait_for_selector("dialog.large >> text=אושר ב-")

    def document_hebreu_ferme():
        page.keyboard.press("Escape")
        page.wait_for_selector("dialog.large", state="detached")
        return "ignorer"

    def signature_page():
        """Étape 12.7 : la page qui suit l'inscription, vide (la signature d'un affichage précédent est retirée)."""
        page.evaluate("() => api('/auth/signature', { method: 'DELETE' })")
        page.evaluate("location.hash = '#/signature'")
        page.wait_for_selector("text=Aucune signature pour l'instant")

    def signature_dessinee():
        """Signature dessinée à la souris dans le cadre, enregistrée, affichée ; « Continuer » remplace « Plus tard »."""
        cadre = page.locator(".signature-toile").bounding_box()
        x, y, larg, haut = cadre["x"], cadre["y"], cadre["width"], cadre["height"]
        page.mouse.move(x + larg * .1, y + haut * .7)
        page.mouse.down()
        for i, (px, py) in enumerate([(.15, .25), (.22, .75), (.3, .3), (.4, .7), (.5, .35), (.62, .65), (.85, .5)]):
            page.mouse.move(x + larg * px, y + haut * py, steps=8 + i)
        page.mouse.up()
        page.mouse.move(x + larg * .2, y + haut * .82)
        page.mouse.down()
        page.mouse.move(x + larg * .8, y + haut * .8, steps=12)
        page.mouse.up()
        page.get_by_role("button", name="Enregistrer cette signature").click()
        page.wait_for_selector("img.signature-image")
        page.wait_for_selector("button:has-text('Continuer')")
        page.wait_for_selector(".signature-toile", state="hidden")  # cadre rangé : seule la signature est montrée

    def signature_changer():
        """« Mon compte » : la signature enregistrée, puis « Changer ma signature » rouvre le cadre de dessin."""
        page.evaluate("location.hash = '#/securite'")
        page.wait_for_selector("img.signature-image")
        page.get_by_role("button", name="Changer ma signature").click()
        page.wait_for_selector(".signature-toile", state="visible")

    def compte_hebreu():
        """Étape 11.8e : « Mon compte » en hébreu (photo, profil professionnel, signature ; les archives sont passées
        dans les Réglages en 12.13)."""
        page.evaluate("location.hash = '#/securite'")
        page.wait_for_selector("text=הפרופיל המקצועי שלי")

    def jarvis_hebreu():
        """Étape 11.8f : chat de Jarvis en hébreu (titre, accueil, champ, boutons), puis ses réglages."""
        if not page.is_visible(".jarvis-panel"):
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        page.wait_for_selector(".jarvis-panel >> text=Jarvis AI")
        page.wait_for_selector(".jarvis-bubble >> text=במה אפשר לעזור")
        # Étape 12.15b : réponse (simulée) en hébreu qui commence par un nom latin : la bulle reste de droite à gauche.
        reponse = {"status": "chat", "action": None,
                   "reply": "**Élise Martin, בת 68**\n- **אלרגיה: פניצילין** (סרפדת ב-2015)."}
        page.route("**/api/copilot/chat", lambda route: route.fulfill(status=200, content_type="application/json",
                                                                      body=json.dumps(reponse)))
        page.fill(".jarvis-input input[type=text]", "תדריך אותי על גב' מרטן")
        page.locator(".jarvis-send").click()
        page.wait_for_selector(".jarvis-bubble.ai >> text=Élise Martin")
        page.unroute("**/api/copilot/chat")
        sens = page.locator(".jarvis-bubble.ai").last.evaluate("b => getComputedStyle(b).direction")
        if sens != "rtl":
            raise RuntimeError(f"réponse de Jarvis en hébreu affichée en {sens} (nom latin en tête)")
        page.locator(".jarvis-panel button", has_text="⚙️").click()
        page.wait_for_selector("text=העדפות ניסוח")

    def jarvis_hebreu_ferme():
        """Referme le chat (sinon il couvre l'accueil sur téléphone pour la suite du parcours)."""
        page.locator(".jarvis-panel button", has_text="✖").click()
        return "ignorer"

    def fenetre_rdv_hebreu():
        """Fenêtre « + תור » en hébreu ; elle reste ouverte pour vérifier que la déconnexion suivante la ferme."""
        page.evaluate("location.hash = '#/'")
        page.wait_for_selector("text=התורים הקרובים")
        page.locator(".rdv-tete .btn", has_text="+ תור").click()
        page.wait_for_selector("dialog.fenetre[open] >> text=תור חדש")

    def connexion_arabe():
        """Écran de connexion : la langue se choisit en bas du formulaire (ici l'arabe), sans être connecté. La
        fenêtre de rendez-vous restée ouverte (nom du patient) disparaît avec la session."""
        page.evaluate("logout()")
        page.wait_for_selector("#f-langue")
        if page.locator("dialog.fenetre").count():
            raise RuntimeError("fenêtre de rendez-vous restée affichée après la déconnexion")
        page.select_option("#f-langue", "ar")
        page.wait_for_selector("button:has-text('تسجيل الدخول')")
        if page.evaluate("document.documentElement.dir") != "rtl":
            raise RuntimeError("écran de connexion en arabe pas de droite à gauche")

    def connexion_arabe_erreur():
        """Étape 11.8g-1 : message d'erreur du SERVEUR dans la langue de l'écran (mot de passe faux, en arabe)."""
        page.fill("#f-pass", "mauvais-mot-de-passe")
        page.click("form.auth button[type=submit]")
        page.wait_for_selector("text=البريد الإلكتروني أو كلمة المرور غير صحيحة")

    def inscription_pays():
        """Étape 13.5b : inscription (en arabe) sans pays à choisir : code postal à 7 chiffres, téléphone en Israël,
        licence seule (plus de RPPS ni de n° AM)."""
        page.evaluate("renderAuth('register')")
        page.wait_for_selector("#pf-cp")
        etat = page.evaluate("[!!document.querySelector('#pf-pays'), document.querySelector('#pf-cp').pattern,"
                             " document.querySelector('form.auth .tel-pays').value,"
                             " !!document.querySelector('#pf-licence'), !!document.querySelector('#pf-rpps')]")
        if etat != [False, "[0-9]{7}", "IL", True, False]:
            raise RuntimeError(f"inscription : formulaire pas israélien ({etat})")

    def inscription_retour():
        """Retour à l'écran de connexion (identifiants de démo pré-remplis)."""
        page.evaluate("renderAuth('login')")
        page.wait_for_selector("#f-pass")
        return "ignorer"

    def retour_francais_preparer():
        """Remet le mot de passe de démo (le parcours suivant se connecte avec)."""
        page.fill("#f-pass", page.evaluate("config.demo_password"))
        return "ignorer"

    def retour_francais():
        """Connexion : la langue du compte (hébreu) l'emporte sur celle de l'écran ; retour au français dans les Réglages."""
        page.click("form.auth button[type=submit]")  # identifiants de démo pré-remplis
        page.wait_for_selector("#plist li button")
        if page.evaluate("document.documentElement.lang") != "he":
            raise RuntimeError("après connexion, la langue du compte (hébreu) ne s'applique pas")
        page.evaluate("location.hash = '#/reglages'")
        page.wait_for_selector("#r-langue")
        page.select_option("#r-langue", "fr")
        page.wait_for_selector("text=Langue de l'application")
        if page.evaluate("[document.documentElement.lang, document.documentElement.dir]") != ["fr", "ltr"]:
            raise RuntimeError("retour au français incomplet")
        return "ignorer"

    def menu_compte():
        page.evaluate("location.hash = '#/'")
        page.wait_for_selector("#plist li button")
        page.locator("details.compte summary:visible").first.click()
        page.wait_for_selector(".compte[open] .compte-menu")

    def retour_accueil():
        """« MedScribe » (en haut à gauche) ramène à l'accueil depuis n'importe quelle page."""
        page.locator(".brand:visible").first.click()
        page.wait_for_selector("text=Bonjour")

    def menu():
        """Petit écran : le menu s'ouvre en tiroir (bouton ☰). Rien à capturer si le menu est déjà affiché à gauche."""
        page.evaluate("location.hash = '#/'")
        page.wait_for_selector("#plist li button")
        if not page.is_visible(".menu-btn"):
            return "ignorer"
        page.click(".menu-btn")
        page.wait_for_timeout(300)
        return None

    def fenetre_rdv():
        page.evaluate("location.hash = '#/'")
        page.locator("button", has_text="+ Rendez-vous").first.click()
        page.wait_for_selector("dialog[open]")
        page.fill("#rdv-patient", "mor")
        page.wait_for_selector(".suggestions li")

    def accueil_propre():
        # Fenêtre restée ouverte : le 1er Échap vide le champ de recherche (comportement du navigateur), le 2e ferme.
        page.keyboard.press("Escape")
        page.keyboard.press("Escape")
        page.evaluate("location.hash = '#/'")
        page.wait_for_selector(".rdv-panel")

    def chevauchement():
        """Un rendez-vous sur le créneau d'un autre : la fenêtre doit afficher l'erreur du serveur."""
        accueil_propre()
        carte = page.locator(".frise-item", has_text="Louise BERNARD")
        heure = carte.locator(".frise-heure strong").inner_text()
        page.locator("button", has_text="+ Rendez-vous").first.click()
        page.fill("#rdv-patient", "בדוי")
        page.locator(".suggestions button").first.click()
        page.fill("#rdv-heure", heure)
        date_carte = page.evaluate("document.querySelector('#rdv-date').value")  # le jour affiché sur l'accueil
        page.fill("#rdv-date", date_carte)
        page.locator("dialog button[type=submit]").click()
        page.wait_for_selector("dialog .msg.err:has-text('chevauche')")

    def modifier_rdv():
        """Modifier un rendez-vous par la fenêtre : le nouveau motif apparaît sur l'accueil."""
        accueil_propre()
        page.locator(".frise-item", has_text="Hugo MOREAU").locator("button", has_text="Modifier").click()
        page.fill("#rdv-motif", "Renouvellement d'ordonnance")
        page.locator("dialog button[type=submit]").click()
        page.wait_for_selector(".frise-item:has-text('Renouvellement d') >> nth=0")

    def agenda():
        page.keyboard.press("Escape")
        page.keyboard.press("Escape")
        page.evaluate("location.hash = '#/agenda'")
        page.wait_for_selector(".cal-grille .jour.aujourdhui")

    def agenda_ajout():
        """Depuis le calendrier : choisir un jour de la semaine prochaine et y ajouter un rendez-vous."""
        cle = page.evaluate("cleJour(new Date(Date.now() + 7 * 86400000))")
        page.evaluate(f"location.hash = '#/agenda/{cle[:7]}/{cle}'")
        page.wait_for_selector(f".jour.choisi .jour-num:text-is('{int(cle[8:])}')")  # le bon jour est affiché
        if not page.locator(".jour-liste li", has_text="Emma ROUX").count():  # déjà ajouté à une largeur précédente
            page.locator("button", has_text="+ Rendez-vous ce jour").click()
            page.fill("#rdv-patient", "rou")
            page.locator(".suggestions button", has_text="ROUX").first.click()
            page.fill("#rdv-heure", "10:00")
            page.fill("#rdv-motif", "Vaccin grippe")
            page.locator("dialog button[type=submit]").click()
        page.wait_for_selector(".jour-liste li:has-text('Emma ROUX')")

    def agenda_mois_suivant():
        titre = page.locator(".cal-tete h2").inner_text()
        page.locator("button[aria-label='Mois suivant']").click()
        for _ in range(50):  # pas de wait_for_function : la CSP de l'application interdit l'évaluation de code
            if page.locator(".cal-tete h2").inner_text() != titre:
                return
            page.wait_for_timeout(100)
        raise RuntimeError("le mois affiché n'a pas changé")

    def fenetre_modifier():
        accueil_propre()
        page.locator(".frise-item", has_text="Louise BERNARD").locator("button", has_text="Modifier").click()
        page.wait_for_selector("dialog[open] .fenetre-liens")

    def demarrer():
        """« Démarrer » sur le rendez-vous en cours : fiche du patient, curseur dans le consentement."""
        accueil_propre()
        page.locator(".frise-item button", has_text="Démarrer").first.click()
        page.wait_for_selector("text=Nouvelle consultation")
        for _ in range(30):
            if page.evaluate("document.activeElement && document.activeElement.id") == "consent":
                break
            page.wait_for_timeout(100)
        else:
            raise RuntimeError("le champ de consentement n'a pas le focus")
        if page.evaluate("location.hash").endswith("/consultation"):
            raise RuntimeError("l'adresse aurait dû redevenir celle de la fiche")

    def rattacher():
        """« Nouveau patient » → « Créer son dossier » : le rendez-vous suit le dossier créé."""
        accueil_propre()
        carte = page.locator(".frise-item", has_text="Nouveau patient")
        if carte.count():  # sinon, déjà rattaché à une largeur précédente
            carte.first.locator("button", has_text="Modifier").click()
            page.locator("dialog button", has_text="Créer son dossier").click()
            page.wait_for_selector(".note-rdv")
            page.fill("#p-nom", "Leroy")
            page.fill("#p-prenom", "Marc")
            page.locator("form button[type=submit]", has_text="Créer le patient").click()
        else:
            page.locator("#plist button", has_text="LEROY").first.evaluate("b => b.click()")
        page.wait_for_selector(".fiche-id h1:has-text('LEROY')")  # 17.3a : le rendez-vous est dans l'agenda seulement

    etat = {}

    def jarvis_confirmation():
        """Réponse de Jarvis simulée (aucun appel à l'IA) : retrait d'une allergie à confirmer, avant / après."""
        import json

        accueil_propre()
        pid = page.evaluate("""async () => {
          const auth = { Authorization: "Bearer " + sessionStorage.getItem("ms_token") };
          const q = encodeURIComponent("דוגמה");
          return (await (await fetch("/api/patients?q=" + q, { headers: auth })).json())[0].id; }""")
        page.evaluate(f"location.hash = '#/p/{pid}'")
        page.wait_for_selector(".allergies")
        reponse = {"status": "confirmation", "action": "modifier_dossier",
                   "reply": "Confirmez-vous la modification de « Allergies » dans le dossier de שירה דוגמה ?",
                   "payload": {"patient_id": pid, "patient": "שירה דוגמה", "champ": "allergies",
                               "libelle": "Allergies", "avant": "פניצילין (פריחה בעור)", "apres": None}}
        page.route("**/api/copilot/chat", lambda route: route.fulfill(status=200, content_type="application/json",
                                                                      body=json.dumps(reponse)))
        if not page.is_visible(".jarvis-panel"):
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        page.fill(".jarvis-input input[type=text]", "Retire son allergie à la pénicilline, c'était une erreur")
        page.locator(".jarvis-send").click()
        page.wait_for_selector(".jarvis-confirm .avant-apres")
        page.unroute("**/api/copilot/chat")
        etat["patient_confirmation"] = pid

    def jarvis_confirme():
        """Clic sur « Confirmer » : la fiche affichée montre l'allergie retirée (vraie route PATCH)."""
        pid = etat["patient_confirmation"]
        page.locator(".jarvis-confirm button", has_text="Confirmer").last.click()
        page.wait_for_selector(".allergies", state="detached")  # 17.3f : plus aucune ligne « non renseignées »
        page.evaluate(f"""async () => fetch("/api/patients/{pid}/dossier", {{ method: "PATCH",
          headers: {{ Authorization: "Bearer " + sessionStorage.getItem("ms_token"), "Content-Type": "application/json" }},
          body: JSON.stringify({{ champ: "allergies", valeur: "פניצילין (פריחה בעור)" }}) }})""")  # remise en état

    def jarvis_ordonnance():
        """Brouillon ouvert + réponse de Jarvis simulée (examens ajoutés, recommandations écrites) : les champs de
        l'ordonnance se mettent à jour et clignotent, sans recharger la page (étape 10.3)."""
        import json

        accueil_propre()
        ids = page.evaluate("""async () => {
          const t = sessionStorage.getItem("ms_token"), auth = { Authorization: "Bearer " + t };
          const p = (await (await fetch("/api/patients?q=" + encodeURIComponent("בדוי"), { headers: auth })).json())[0];
          const c = await (await fetch(`/api/patients/${p.id}/consultations/text`, { method: "POST",
            headers: { ...auth, "Content-Type": "application/json" },
            body: JSON.stringify({ transcription: "Toux depuis deux jours, pas de fièvre. Repos conseillé.",
                                   consentement: "יונתן בדוי" }) })).json();
          return [p.id, c.id]; }""")
        page.evaluate(f"location.hash = '#/c/{ids[1]}'")
        page.wait_for_selector("#c-exam")
        actions = [{"action": "modifier_examens",
                    "payload": {"patient_id": ids[0], "ajoutes": ["NFS", "CRP"], "retires": []}},
                   {"action": "ecrire_recommandations",
                    "payload": {"patient_id": ids[0], "texte": "Repos 3 jours.\nBien s'hydrater."}}]
        reponse = {"status": "action", "reply": "J'ai ajouté NFS et CRP et écrit les recommandations.",
                   "action": actions[-1]["action"], "payload": actions[-1]["payload"], "actions": actions}
        page.route("**/api/copilot/chat", lambda route: route.fulfill(status=200, content_type="application/json",
                                                                      body=json.dumps(reponse)))
        if not page.is_visible(".jarvis-panel"):
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        page.fill(".jarvis-input input[type=text]", "Demande une NFS et une CRP, et conseille repos et hydratation")
        page.locator(".jarvis-send").click()
        for _ in range(50):  # les champs sont remplis par propriété (pas d'attribut value) : on lit les valeurs
            if page.evaluate("[...document.querySelectorAll('input')].some((i) => i.value === 'CRP')"):
                break
            page.wait_for_timeout(100)
        else:
            raise RuntimeError("les examens ajoutés par Jarvis ne sont pas apparus à l'écran")
        page.unroute("**/api/copilot/chat")
        if "Bien s'hydrater" not in page.locator("#c-reco").input_value():
            raise RuntimeError("les recommandations n'ont pas été mises à jour à l'écran")

    def jarvis_complement():
        """Consultation validée affichée : le complément ajouté par Jarvis (côté serveur) apparaît sans recharger à la
        main (étape 10.4). L'effet serveur est reproduit par l'API, la réponse de Jarvis est simulée."""
        import json

        accueil_propre()
        ids = page.evaluate("""async () => {
          const t = sessionStorage.getItem("ms_token"), auth = { Authorization: "Bearer " + t };
          const p = (await (await fetch("/api/patients?q=" + encodeURIComponent("דוגמה"), { headers: auth })).json())[0];
          const c = (await (await fetch(`/api/patients/${p.id}`, { headers: auth })).json()).consultations
            .find((x) => x.status === "validated");
          return [p.id, c.id]; }""")
        page.evaluate(f"location.hash = '#/c/{ids[1]}'")
        page.wait_for_selector("#c-complements")
        texte = f"Radio du thorax normale ({page.evaluate('Date.now()')})."  # unique à chaque largeur
        page.evaluate(f"""async () => fetch("/api/consultations/{ids[1]}/complements", {{ method: "POST",
          headers: {{ Authorization: "Bearer " + sessionStorage.getItem("ms_token"), "Content-Type": "application/json" }},
          body: JSON.stringify({{ texte: {json.dumps(texte)} }}) }})""")
        payload = {"patient_id": ids[0], "consultation_id": ids[1], "texte": texte}
        reponse = {"status": "action", "reply": "Complément ajouté à la consultation.", "action": "ajouter_complement",
                   "payload": payload, "actions": [{"action": "ajouter_complement", "payload": payload}]}
        page.route("**/api/copilot/chat", lambda route: route.fulfill(status=200, content_type="application/json",
                                                                      body=json.dumps(reponse)))
        if not page.is_visible(".jarvis-panel"):
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        page.fill(".jarvis-input input[type=text]", "Ajoute que la radio du thorax est normale")
        page.locator(".jarvis-send").click()
        page.wait_for_selector(f".complement:has-text({json.dumps(texte)})")
        page.unroute("**/api/copilot/chat")

    def jarvis_simule(hash_):
        """Réponse de Jarvis simulée : « ouvrir_page » vers `hash_`."""
        import json

        reponse = {"status": "action", "reply": "Page affichée.", "action": "ouvrir_page", "payload": {"hash": hash_},
                   "actions": [{"action": "ouvrir_page", "payload": {"hash": hash_}}]}
        page.route("**/api/copilot/chat", lambda route: route.fulfill(status=200, content_type="application/json",
                                                                      body=json.dumps(reponse)))
        if not page.is_visible(".jarvis-panel"):
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        page.fill(".jarvis-input input[type=text]", "Ouvre l'agenda au 21 octobre")
        page.locator(".jarvis-send").click()
        page.wait_for_timeout(800)
        page.unroute("**/api/copilot/chat")

    def jarvis_navigation():
        """Étape 10.5 : Jarvis ouvre l'agenda au jour demandé (sur téléphone, le chat se referme)."""
        accueil_propre()
        jarvis_simule("#/agenda/2026-10/2026-10-21")
        page.wait_for_selector(".jour.choisi .jour-num:text-is('21')")

    def jarvis_navigation_refusee():
        """Une adresse hors de l'application (lien extérieur) n'est jamais suivie, même venant du serveur."""
        accueil_propre()
        jarvis_simule("https://site-pirate.example/")
        if page.evaluate("location.hostname") != "127.0.0.1" or page.evaluate("location.hash") not in ("", "#/"):
            raise RuntimeError("une adresse extérieure a été suivie")

    def jarvis_patientele():
        """Étape 10.8 : patients trouvés dans la patientèle → un bouton par patient, qui ouvre son dossier."""
        import json

        accueil_propre()
        patients = page.evaluate("""async () => (await (await fetch("/api/patients", { headers: {
          Authorization: "Bearer " + sessionStorage.getItem("ms_token") } })).json()).slice(0, 3)""")
        payload = {"total": len(patients),
                   "patients": [{"id": p["id"], "nom": f"{p['prenom']} {p['nom'].upper()}"} for p in patients]}
        reponse = {"status": "action", "reply": f"{len(patients)} patients sont sous metformine.",
                   "action": "resultats_patients", "payload": payload,
                   "actions": [{"action": "resultats_patients", "payload": payload}]}
        page.route("**/api/copilot/chat", lambda route: route.fulfill(status=200, content_type="application/json",
                                                                      body=json.dumps(reponse)))
        if not page.is_visible(".jarvis-panel"):
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        page.fill(".jarvis-input input[type=text]", "Quels patients sont sous metformine ?")
        page.locator(".jarvis-send").click()
        page.wait_for_selector(".jarvis-resultats .jarvis-patient")
        page.unroute("**/api/copilot/chat")
        page.locator(".jarvis-resultats .jarvis-patient").last.click()
        for _ in range(30):
            if page.evaluate("location.hash") == f"#/p/{patients[-1]['id']}":
                break
            page.wait_for_timeout(100)
        else:
            raise RuntimeError("le bouton du patient trouvé n'ouvre pas son dossier")
        if not page.is_visible(".jarvis-panel"):  # téléphone : le chat s'est refermé, on le rouvre pour la capture
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        page.wait_for_selector(".jarvis-resultats")

    def taches():
        """Étape 10.9 : ajouter une tâche depuis l'accueil, puis la cocher (elle reste barrée jusqu'au lendemain)."""
        accueil_propre()
        texte = f"Rappeler M. Dupont pour ses résultats ({page.evaluate('Date.now()')})"  # unique à chaque largeur
        page.fill("#tache-texte", texte)
        page.locator(".tache-ajout button[type=submit]").click()
        ligne = page.locator(".tache", has_text=texte)
        ligne.wait_for()
        ligne.locator("input[type=checkbox]").check()
        page.locator(".tache.faite", has_text=texte).wait_for()

    def jarvis_tache():
        """Tâche créée par Jarvis alors que l'accueil est affiché : elle y apparaît sans recharger la page."""
        import json

        accueil_propre()
        texte = f"Commander des abaisse-langues ({page.evaluate('Date.now()')})"
        tid = page.evaluate(f"""async () => (await (await fetch("/api/taches", {{ method: "POST",
          headers: {{ Authorization: "Bearer " + sessionStorage.getItem("ms_token"), "Content-Type": "application/json" }},
          body: JSON.stringify({{ texte: {json.dumps(texte)}, echeance: new Date().toLocaleDateString("sv-SE") }})
        }})).json()).id""")
        reponse = {"status": "action", "reply": "C'est noté pour aujourd'hui.", "action": "creer_tache",
                   "payload": {"tache_id": tid}, "actions": [{"action": "creer_tache", "payload": {"tache_id": tid}}]}
        page.route("**/api/copilot/chat", lambda route: route.fulfill(status=200, content_type="application/json",
                                                                      body=json.dumps(reponse)))
        if not page.is_visible(".jarvis-panel"):
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        page.fill(".jarvis-input input[type=text]", "Rappelle-moi de commander des abaisse-langues")
        page.locator(".jarvis-send").click()
        page.locator(".tache", has_text=texte).wait_for()
        page.unroute("**/api/copilot/chat")

    def jarvis_annulation():
        """Étape 10.10 : annulation d'un rendez-vous proposée par Jarvis → confirmée par le clic du médecin (vraie
        route DELETE) ; le rendez-vous disparaît."""
        import json

        accueil_propre()
        rid = page.evaluate("""async () => {
          const debut = new Date(Date.now() + 20 * 86400000); debut.setHours(7, 0, 0, 0);
          return (await (await fetch("/api/rdv", { method: "POST", headers: {
            Authorization: "Bearer " + sessionStorage.getItem("ms_token"), "Content-Type": "application/json" },
            body: JSON.stringify({ debut: debut.toISOString(), nom_libre: "M. Annulé", motif: "Test" }) })).json()).id; }""")
        quand = "lundi 3 novembre 2026 à 07:00 (20 min) — M. Annulé — Test"
        reponse = {"status": "confirmation", "action": "annuler_rdv",
                   "reply": f"Voulez-vous vraiment annuler le rendez-vous du {quand} ?",
                   "payload": {"rdv_id": rid, "rdv": quand}}
        page.route("**/api/copilot/chat", lambda route: route.fulfill(status=200, content_type="application/json",
                                                                      body=json.dumps(reponse)))
        if not page.is_visible(".jarvis-panel"):
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        page.fill(".jarvis-input input[type=text]", "Annule le rendez-vous de M. Annulé")
        page.locator(".jarvis-send").click()
        page.locator(".jarvis-confirm button", has_text="Annuler le rendez-vous").last.click()
        page.locator(".jarvis-bubble", has_text="Rendez-vous annulé").last.wait_for()
        page.unroute("**/api/copilot/chat")
        statut = page.evaluate(f"""async () => (await fetch("/api/rdv/{rid}", {{ method: "DELETE", headers: {{
          Authorization: "Bearer " + sessionStorage.getItem("ms_token") }} }})).status""")
        if statut != 404:
            raise RuntimeError("le rendez-vous n'a pas été annulé")

    def jarvis_dictee():
        """Étape 10.6 : 🎤 → faux micro (1,5 s de son puis silence) → arrêt automatique → transcription (démo) →
        le texte arrive dans le champ, sans être envoyé (le médecin relit d'abord)."""
        accueil_propre()
        if not page.is_visible(".jarvis-panel"):
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        page.fill(".jarvis-input input[type=text]", "")
        page.locator(".jarvis-micro").click()
        page.wait_for_selector(".jarvis-micro.ecoute")
        for _ in range(150):  # arrêt au silence puis transcription : quelques secondes
            if "Ouvre l'agenda" in page.locator(".jarvis-input input[type=text]").input_value():
                break
            page.wait_for_timeout(100)
        else:
            raise RuntimeError("la dictée n'a pas rempli le champ de Jarvis")
        if page.is_visible(".jarvis-micro.ecoute"):
            raise RuntimeError("le micro écoute encore après la dictée")

    def jarvis_pdf():
        """Étape 11.10b : PDF joint dans le chat depuis l'accueil → le serveur reconnaît le patient écrit sur le
        document → Jarvis propose son dossier (rien n'est encore rangé)."""
        accueil_propre()
        if not page.is_visible(".jarvis-panel"):
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        page.locator("#jarvis-widget input[type=file]").set_input_files(
            files=[{"name": "bilan_sanguin.pdf", "mimeType": "application/pdf", "buffer": _pdf_demo()}])
        page.wait_for_selector(".jarvis-confirm >> text=semble concerner")

    def jarvis_pdf_range():
        """Clic sur le dossier proposé → lecture (IA simulée) → fenêtre de relecture, comme depuis la fiche."""
        import re

        def lu_par_ia(route):
            if route.request.method != "POST":
                return route.fallback()
            reponse = route.fetch()
            route.fulfill(response=reponse, body=json.dumps({**reponse.json(), "analyse": ANALYSE_DEMO,
                                                             "alertes": ALERTES_DEMO}))
            return None

        depot = re.compile(r".*/api/patients/\d+/documents$")
        page.route(depot, lu_par_ia)
        try:
            page.locator(".jarvis-confirm button", has_text="דוגמה").last.click()
            page.wait_for_selector("dialog.large >> text=Relire le document", timeout=15000)
            page.wait_for_selector(".jarvis-msgs >> text=Document rangé dans le dossier")
        finally:
            page.unroute(depot)

    def jarvis_pdf_ferme():
        page.keyboard.press("Escape")
        page.wait_for_selector("dialog.large", state="detached")
        return "ignorer"

    def consentement_pdf():
        """Étape 11.4 : « Démarrer l'enregistrement » (faux micro) range le PDF de consentement au dossier avant
        d'enregistrer ; la consultation générée le porte et « 📄 Consentement » l'ouvre dans un nouvel onglet."""
        def cliquer(bouton):
            """Vrai clic (l'ouverture d'un onglet l'exige), bouton centré : sinon le bandeau collant le recouvre."""
            bouton.evaluate("b => b.scrollIntoView({ block: 'center' })")
            bouton.click()

        page.keyboard.press("Escape")
        if page.is_visible(".jarvis-panel"):  # ouvert par l'étape précédente : il couvre l'écran sur téléphone
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        patient()
        page.fill("#consent", "שירה דוגמה")
        cliquer(page.locator("button", has_text="Démarrer l'enregistrement"))
        page.wait_for_selector("button:has-text('Terminer'):not([disabled])", timeout=10000)
        page.wait_for_timeout(2500)
        # Écoute en direct (étape 13.1b2) : « Terminer » envoie la fin et la consultation s'ouvre seule.
        if page.is_visible("button:has-text('Générer le compte-rendu')"):
            raise RuntimeError("« Générer le compte-rendu » encore affiché en écoute en direct")
        cliquer(page.locator("button", has_text="Terminer"))
        page.wait_for_selector("#c-consentement", timeout=60000)
        with page.expect_popup() as attente:
            cliquer(page.locator("#c-consentement"))
        onglet = attente.value
        onglet.wait_for_url("blob:**", timeout=10000)
        onglet.close()

    def enregistrement_ailleurs():
        """Étape 17.5 : l'enregistrement continue quand le médecin ouvre une autre page (ici l'agenda) ; une barre en
        haut le dit (patient, durée qui avance) avec « Revenir à la fiche » et « Terminer »."""
        patient()
        page.fill("#consent", "שירה דוגמה")
        page.locator("button", has_text="Démarrer l'enregistrement").evaluate("b => b.click()")
        page.wait_for_selector("button:has-text('Terminer'):not([disabled])", timeout=10000)
        page.wait_for_timeout(1500)
        page.evaluate("location.hash = '#/agenda'")
        page.wait_for_selector("#barre-enregistrement.enregistre:not([hidden]) >> text=שירה דוגמה", timeout=10000)
        avant = page.inner_text("#barre-enregistrement .barre-texte")
        page.wait_for_timeout(2500)
        if page.inner_text("#barre-enregistrement .barre-texte") == avant:
            raise RuntimeError("la durée de la barre n'avance plus : l'enregistrement s'est arrêté hors de la fiche")

    def enregistrement_retour():
        """« Revenir à la fiche » : le MÊME enregistrement tourne toujours (pas de bandeau « interrompue »)."""
        page.locator("#barre-enregistrement button", has_text="Revenir à la fiche").click()
        page.wait_for_selector("text=Nouvelle consultation")
        page.wait_for_selector("#barre-enregistrement", state="hidden")
        page.wait_for_selector("button:has-text('Terminer'):not([disabled])", timeout=10000)
        if page.locator("div.alerte-direct").count():
            raise RuntimeError("bandeau « interrompue » affiché alors que l'enregistrement continue")

    def ecoute_coupee():
        """Étape 13.1c2 : l'onglet fermé (ici rechargé) pendant l'enregistrement = une coupure ; de retour, la fiche
        propose « Reprendre l'enregistrement » (la MÊME consultation) ou « Terminer et rédiger le compte-rendu »."""
        page.once("dialog", lambda boite: boite.accept())  # « quitter la page ? » pendant un enregistrement
        page.reload()
        page.wait_for_selector("div.alerte-direct >> text=Rien n'est perdu", timeout=15000)
        page.locator("div.alerte-direct").first.evaluate("b => b.scrollIntoView({ block: 'center' })")

    def ecoute_notes():
        """« Reprendre » : le micro se rouvre sur la même consultation ; les notes déjà prises par l'IA (étape 13.1d2,
        notes de démonstration en IA simulée) reviennent sous l'enregistreur, un point déplié sur la phrase entendue."""
        page.locator("div.alerte-direct button", has_text="Reprendre l'enregistrement").evaluate("b => b.click()")
        page.wait_for_selector("div.alerte-direct", state="detached", timeout=10000)
        page.wait_for_selector("section.notes-direct:not([hidden]) li", timeout=10000)
        page.locator("section.notes-direct summary").first.evaluate("s => s.click()")
        page.locator("section.notes-direct").evaluate("b => b.scrollIntoView({ block: 'center' })")

    def ecoute_reprise():
        """Puis « Terminer » ouvre le brouillon ; les notes disparaissent (le compte-rendu prend le relais)."""
        terminer = page.get_by_role("button", name="Terminer", exact=True)
        terminer.wait_for(timeout=10000)
        page.wait_for_function("() => [...document.querySelectorAll('button')].some((b) => "
                               "b.textContent === 'Terminer' && !b.disabled)", timeout=10000)
        page.wait_for_timeout(2500)
        terminer.evaluate("b => b.click()")
        page.wait_for_selector("#c-consentement", timeout=60000)
        if page.is_visible("section.notes-direct"):
            raise RuntimeError("notes en direct encore affichées une fois le compte-rendu rédigé")
        return "ignorer"

    def enregistrement_termine_ailleurs():
        """17.5 : « Terminer » dans la barre, depuis une autre page → « rédaction… » puis « prêt » avec « Ouvrir »."""
        patient()
        page.fill("#consent", "שירה דוגמה")
        page.locator("button", has_text="Démarrer l'enregistrement").evaluate("b => b.click()")
        page.wait_for_selector("button:has-text('Terminer'):not([disabled])", timeout=10000)
        page.wait_for_timeout(2500)
        page.evaluate("location.hash = '#/'")
        page.locator("#barre-terminer").click()
        page.wait_for_selector("#barre-enregistrement.pret:not([hidden])", timeout=60000)

    def enregistrement_ouvert():
        page.locator("#barre-enregistrement button", has_text="Ouvrir").click()
        page.wait_for_selector("#c-consentement", timeout=15000)
        page.wait_for_selector("#barre-enregistrement", state="hidden")

    def jarvis_reglages():
        """⚙️ : options de voix (envoi automatique, lecture à voix haute) au-dessus des préférences de rédaction."""
        if not page.is_visible(".jarvis-panel"):
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        page.locator("button[aria-label=\"Réglages de l'IA\"]").click()
        page.wait_for_selector("#voix-lire")

    def rdv_public():
        """Étape 17.2 : la page publique de rendez-vous en calendrier (page allumée ici, 30 jours : deux mois)."""
        lien = page.evaluate("""async () => {
          const json = { Authorization: "Bearer " + sessionStorage.getItem("ms_token"), "Content-Type": "application/json" };
          const reglages = await (await fetch("/api/prise-rdv", { headers: json })).json();
          const corps = { ...reglages, active: true, horizon_jours: 30 };
          delete corps.lien; delete corps.url;
          const r = await fetch("/api/prise-rdv", { method: "PUT", headers: json, body: JSON.stringify(corps) });
          return (await r.json()).lien;
        }""")
        page.goto(url.rstrip("/") + "/rdv/" + lien)
        page.wait_for_selector(".cal-jour.libre[aria-pressed=true]")
        page.wait_for_selector("button.creneau")

    def rdv_public_jour():
        """Un clic sur un autre jour libre : ses heures remplacent celles du premier jour."""
        page.locator(".cal-jour.libre[aria-pressed=false]").nth(1).click()
        page.wait_for_selector(".cal-jour.libre[aria-pressed=true]")
        if page.locator(".cal-jour.libre[aria-pressed=true]").count() != 1:
            raise RuntimeError("plusieurs jours choisis à la fois dans le calendrier")

    def rdv_public_mois_suivant():
        """La flèche du mois suivant : ses jours libres, le premier choisi d'office."""
        page.locator("button.cal-fleche").last.click()
        page.wait_for_selector(".cal-jour.libre[aria-pressed=true]")

    def rdv_public_hebreu():
        """En hébreu : de droite à gauche, semaine du dimanche (א׳) à droite, flèches inversées."""
        page.select_option(".choix-langue", "he")
        page.wait_for_selector("html[dir=rtl] .calendrier")

    def document_public():
        """Étape 16.5e3 : la page publique du patient (sans compte) : nom du médecin, son ת״ז demandé, dans la langue
        de ses messages (hébreu pour la patiente de la démo). En dernier : elle quitte l'application."""
        page.goto(url.rstrip("/") + "/document/" + JETON_APERCU)
        page.wait_for_selector("#numero")
        if page.locator("text=Famille").count() or page.locator(r"text=/^lien\.[a-z_]+$/").count():
            raise RuntimeError("la page publique montre le nom du patient ou une clé non traduite")

    def document_public_faux():
        """Étape 16.5e3 : un numéro faux : message et essais restants (5 essais en tout, puis le lien est bloqué)."""
        page.fill("#numero", "000000018")
        page.locator("button[type=submit]").click()
        page.wait_for_selector(".message.erreur")  # dans la langue des messages du patient (hébreu dans la démo)

    def jarvis():
        page.keyboard.press("Escape")  # ferme la fenêtre de rendez-vous de l'étape précédente
        page.evaluate("location.hash = '#/'")
        if not page.is_visible(".jarvis-panel"):  # déjà ouvert par l'étape précédente : ne pas le refermer
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        page.wait_for_selector(".jarvis-panel:not([hidden])")

    return [("connexion", connexion), ("accueil", accueil), ("menu_compte", menu_compte), ("menu", menu),
            ("patient", patient), ("patient_historique", patient_historique), ("patient_photo", patient_photo),
            ("patient_photo_fenetre", patient_photo_fenetre), ("patient_photo_fermee", patient_photo_fermee),
            ("consentement", consentement), ("modifier", modifier),
            ("consultation", consultation), ("ancien_serveur", ancien_serveur),
            ("apres_ancien_serveur", apres_ancien_serveur), ("telephone_pays", telephone_pays), ("sms_accord", sms_accord),
            ("rappel_sms", rappel_sms), ("manuel", manuel), ("manuel_consultation", manuel_consultation),
            ("modifier_consultation", modifier_consultation),
            ("message_resultats", message_resultats),
            ("message_resultats_envoye", message_resultats_envoye),
            ("documents", documents),
            ("document_valide", document_valide), ("document_ferme", document_ferme),
            ("retour_accueil", retour_accueil), ("taches", taches),
            ("nouveau_patient", aller("#/new", "text=Créer le patient")),
            ("signature_page", signature_page), ("signature_dessinee", signature_dessinee),
            ("compte", aller("#/securite", "text=Mon profil professionnel")), ("signature_changer", signature_changer),
            ("reglages", reglages),
            ("messagerie_adresse", messagerie_adresse),
            ("messagerie_boite", messagerie_boite), ("messagerie_lecture", messagerie_lecture),
            ("messagerie_reponse", messagerie_reponse), ("envoi_patient", envoi_patient),
            ("messagerie_non_verifie", messagerie_non_verifie),
            ("import_patients", import_patients), ("import_patients_fait", import_patients_fait),
            ("import_cabinet", import_cabinet),
            ("couleur_site", couleur_site), ("couleur_retour", couleur_retour),
            ("archives", archives), ("archives_zikaron", archives_zikaron),
            ("archives_zikaron_confirmation", archives_zikaron_confirmation),
            ("archives_zikaron_annule", archives_zikaron_annule), ("archives_consultation", archives_consultation),
            ("archives_restauree", archives_restauree),
            ("langue_hebreu", langue_hebreu), ("langue_hebreu_menu", langue_hebreu_menu),
            ("accueil_hebreu", accueil_hebreu), ("agenda_hebreu", agenda_hebreu),
            ("messagerie_hebreu", messagerie_hebreu),
            ("patient_hebreu", patient_hebreu), ("dossier_hebreu", dossier_hebreu),
            ("dossier_israel", dossier_israel),
            ("consultation_hebreu", consultation_hebreu), ("consultation_langue_parlee", consultation_langue_parlee),
            ("document_hebreu", document_hebreu),
            ("document_hebreu_ferme", document_hebreu_ferme),
            ("compte_hebreu", compte_hebreu),
            ("jarvis_hebreu", jarvis_hebreu), ("jarvis_hebreu_ferme", jarvis_hebreu_ferme),
            ("fenetre_rdv_hebreu", fenetre_rdv_hebreu),
            ("connexion_arabe", connexion_arabe), ("connexion_arabe_erreur", connexion_arabe_erreur),
            ("inscription_pays", inscription_pays), ("inscription_retour", inscription_retour),
            ("retour_francais_preparer", retour_francais_preparer), ("retour_francais", retour_francais),
            ("fenetre_rdv", fenetre_rdv),
            ("chevauchement", chevauchement), ("modifier_rdv", modifier_rdv), ("agenda", agenda),
            ("agenda_ajout", agenda_ajout), ("agenda_mois_suivant", agenda_mois_suivant),
            ("fenetre_modifier", fenetre_modifier), ("demarrer", demarrer),
            ("rattacher", rattacher), ("jarvis_confirmation", jarvis_confirmation),
            ("jarvis_confirme", jarvis_confirme), ("jarvis_ordonnance", jarvis_ordonnance),
            ("jarvis_complement", jarvis_complement), ("jarvis_navigation", jarvis_navigation),
            ("jarvis_navigation_refusee", jarvis_navigation_refusee), ("jarvis_patientele", jarvis_patientele),
            ("jarvis_tache", jarvis_tache), ("jarvis_annulation", jarvis_annulation),
            ("jarvis_dictee", jarvis_dictee),
            ("jarvis_pdf", jarvis_pdf), ("jarvis_pdf_range", jarvis_pdf_range), ("jarvis_pdf_ferme", jarvis_pdf_ferme),
            ("jarvis_reglages", jarvis_reglages), ("consentement_pdf", consentement_pdf),
            ("enregistrement_ailleurs", enregistrement_ailleurs), ("enregistrement_retour", enregistrement_retour),
            ("ecoute_coupee", ecoute_coupee), ("ecoute_notes", ecoute_notes), ("ecoute_reprise", ecoute_reprise),
            ("enregistrement_termine_ailleurs", enregistrement_termine_ailleurs),
            ("enregistrement_ouvert", enregistrement_ouvert),
            ("jarvis", jarvis), ("rdv_public", rdv_public), ("rdv_public_jour", rdv_public_jour),
            ("rdv_public_mois_suivant", rdv_public_mois_suivant), ("rdv_public_hebreu", rdv_public_hebreu),
            ("document_public", document_public), ("document_public_faux", document_public_faux)]


def _anomalies(page, erreurs: list[str]) -> list[str]:
    trouve = [f"erreur JavaScript : {e}" for e in erreurs]
    texte = page.evaluate("document.body.innerText")
    trouve += [f"texte cassé : « {t.strip()} »" for t in TEXTE_CASSE if t in texte]
    # « null » seul : élément absent passé à append() du navigateur (étape 11.10), et non à h().
    trouve += ["texte cassé : « null »"] if re.search(r"\bnull\b", texte) else []
    trouve += [f"clé de traduction affichée : « {c} »" for c in CLES if c in texte]
    large, fenetre = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
    if large > fenetre + 1:
        trouve.append(f"débordement horizontal : page de {large} px pour une fenêtre de {fenetre} px")
    return trouve


def main() -> int:
    from playwright.sync_api import sync_playwright

    args = sys.argv[1:]
    affichages = AFFICHAGES
    if "--largeurs" in args:  # 17.3 : une passe complète prend ~35 min ; pour vérifier un écran, 2 largeurs suffisent
        i = args.index("--largeurs")
        voulues = args[i + 1].split(",")
        affichages = tuple(a for a in AFFICHAGES if (f"{a[0]}" if a[1] == "light" else "sombre") in voulues)
        del args[i:i + 2]
    sortie = Path(args[0] if args else RACINE / "apercu_ui")
    sortie.mkdir(parents=True, exist_ok=True)
    reel = datetime.now().astimezone()  # heure du PC, avec son fuseau
    decalage = reel.replace(hour=HEURE_DEMO, minute=0, second=0, microsecond=0) - reel
    problemes = []
    # ignore_cleanup_errors : sous Windows, la base reste verrouillée un instant après l'arrêt du serveur.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        serveur, url = _demarrer_demo(Path(tmp), decalage)
        try:
            with sync_playwright() as p:
                DEMO["photo"] = _photo_de_test(Path(tmp))
                navigateur = _navigateur(p, _son_de_test(Path(tmp)))
                for largeur, theme in affichages:
                    # Navigateur en français : l'écran de connexion suit la langue du navigateur (étape 11.7).
                    page = navigateur.new_page(viewport={"width": largeur, "height": 900 if largeur > 500 else 800},
                                               color_scheme=theme, locale="fr-FR")
                    page.clock.install(time=datetime.now().astimezone() + decalage)  # même heure que le serveur de démo
                    prefixe = f"{largeur}{'_sombre' if theme == 'dark' else ''}"
                    erreurs = []
                    page.on("pageerror", lambda e, erreurs=erreurs: erreurs.append(str(e)))
                    page.on("console", lambda m, erreurs=erreurs: erreurs.append(m.text)
                            if m.type == "error" and m.text.startswith("Texte sans traduction") else None)
                    for nom, action in _parcours(page, url):
                        erreurs.clear()
                        try:
                            if action() == "ignorer":
                                continue
                            page.wait_for_timeout(400)
                        except Exception as e:  # écran inaccessible à cette largeur : c'est aussi une anomalie
                            problemes.append(f"{prefixe} · {nom} : impossible d'afficher l'écran ({e})")
                            continue
                        # En haut de page : sinon les éléments collants (bandeau, barre ☰) apparaissent au milieu de la
                        # capture pleine page.
                        page.evaluate("window.scrollTo(0, 0)")
                        page.screenshot(path=str(sortie / f"{prefixe}_{nom}.png"), full_page=True)
                        problemes += [f"{prefixe} · {nom} : {a}" for a in _anomalies(page, erreurs)]
                    page.close()
                navigateur.close()
        finally:
            serveur.terminate()
            serveur.wait(timeout=10)
    print(f"Captures : {sortie}")
    print("\n".join(problemes) if problemes else "Aucune anomalie détectée.")
    return 1 if problemes else 0


if __name__ == "__main__":
    sys.exit(main())
