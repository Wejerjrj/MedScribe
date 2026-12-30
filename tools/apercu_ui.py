"""Interface preview: screenshots of every page at several widths + detection of anomalies.

Starts a THROWAWAY demo (temporary SQLite database, demo mode, simulated AI: no real data, no paid call), drives it with the
Chrome (or Edge) already installed, saves the screenshots (4 widths + dark mode) and reports:
  - broken text ("[object ...", "undefined", "NaN");
  - horizontal overflow (the page is wider than the window);
  - the page's JavaScript errors.

Usage (Playwright to install once: pip install playwright; no need to download a browser):
    python -m tools.apercu_ui [output_folder]         # default: ./apercu_ui (ignored by git)
    python -m tools.apercu_ui --largeurs 1440,390     # only these widths (faster; "sombre" = 1440 dark)
Exit code 1 if there are anomalies.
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
# Large screen, zoomed laptop, small window, phone; then large screen in dark mode.
AFFICHAGES = ((1440, "light"), (1024, "light"), (800, "light"), (390, "light"), (1440, "dark"))
PATIENTS = [("Bernard", "Louise", "F"), ("Moreau", "Hugo", "M"), ("Laurent", "Chloé", "F"), ("Garcia", "Nathan", "M"),
            ("Roux", "Emma", "F"), ("Fournier", "Léo", "M"), ("Girard", "Manon", "F")]
TEXTE_CASSE = ("[object ", "undefined", "NaN")
# Demo clock: 10 am, whatever the real time (step 11.8d). The demo appointments are placed around "now" and the home screen
# only shows those of the day: in the evening, some fell on the next day and the runs failed. The throwaway server (calendar
# clock, `agenda.maintenant`) and the browser (Playwright's clock) get the same offset; time keeps moving normally.
HEURE_DEMO = 10
# Starts the demo server with the calendar clock shifted (the application code is not changed).
LANCEUR = """
import sys
from datetime import datetime, timedelta

import uvicorn

from app.routers import agenda

decalage = timedelta(seconds=float(sys.argv[2]))
agenda.maintenant = lambda fuseau: datetime.now(fuseau) + decalage
uvicorn.run("app.main:app", port=int(sys.argv[1]), log_level="warning")
"""
# Run of the text message reminders (step 11.12) in the demo database, with the same clock as the demo server.
RAPPELS = """
import sys
from datetime import datetime, timedelta

from app.routers import agenda

decalage = timedelta(seconds=float(sys.argv[1]))
agenda.maintenant = lambda fuseau: datetime.now(fuseau) + decalage

from app import rappels

rappels.main()
"""
# E-mails received in the demo mailbox (step 16.5d): a patient recognised by their address (with a PDF), a stranger, an
# unverified sender, a spam message, a message in Hebrew. Fixed ids: a second run duplicates nothing.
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
DEMO = {}  # environment and clock offset of the demo server (filled in by main)
JETON_APERCU = "Apercu-du-lien-securise-vers-un-document-01"  # 43 characters, like a real token (16.5e3)
# Dictionary keys (step 11.7): a key shown as it is ("menu.reglages") = translation not found.
CLES = list(json.loads((RACINE / "app" / "static" / "langues" / "fr.json").read_text(encoding="utf-8")))
FR = json.loads((RACINE / "app" / "static" / "langues" / "fr.json").read_text(encoding="utf-8"))
# Received document (step 11.10): demo mode does not call the AI; the upload's answer is completed as a real reading would do
# (values as written, a warning), to see the review window filled in.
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

    # Font that has Hebrew (name of the Israeli demo patient, recognised by the server on the document), written in visual
    # order like many PDFs: in logical order, pypdf reads it back reversed (defect noted in 13.6).
    pdfmetrics.registerFont(TTFont("DejaVu", str(RACINE / "app" / "polices" / "DejaVuSans.ttf")))
    tampon = BytesIO()
    page = canvas.Canvas(tampon)
    page.setFont("DejaVu", 11)
    for i, ligne in enumerate(LIGNES_BILAN):
        page.drawString(60, 760 - 18 * i, get_display(ligne))
    page.save()
    return tampon.getvalue()


def _photo_test() -> str:
    """Fictitious (drawn) portrait to see how the doctor's photo is shown, in base64."""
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
           "AUDIO_TRAITEMENT_LOCAL": "true"}  # without a worker: the recorded audio is analysed in the request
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
    """Fake microphone (step 10.6): 0.5 s of silence, 1.5 s of sound, then 4 s of silence (end of dictation detected)."""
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
    """Photo of the preview's patient (17.3e): a stylised face drawn here (no real person)."""
    from PIL import Image, ImageDraw

    chemin = dossier / "photo_patient.png"
    img = Image.new("RGB", (480, 360), "#9cc3d5")
    d = ImageDraw.Draw(img)
    d.ellipse((165, 60, 315, 230), fill="#e8b996")  # visage
    d.ellipse((120, 230, 360, 460), fill="#3d5a80")  # shoulders
    d.ellipse((200, 120, 215, 135), fill="#333333")
    d.ellipse((265, 120, 280, 135), fill="#333333")
    d.arc((205, 150, 275, 195), 20, 160, fill="#8a4b3a", width=4)
    img.save(chemin)
    return chemin


def _navigateur(p, son: Path):
    # Chrome's fake microphone: reads the file instead of the real microphone, and grants the permission on its own.
    args = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
            f"--use-file-for-fake-audio-capture={son.as_posix()}%noloop"]
    for canal in ("chrome", "msedge"):
        try:
            return p.chromium.launch(channel=canal, args=args)
        except Exception:  # navigateur absent : on essaie le suivant
            continue
    return p.chromium.launch(args=args)  # browser downloaded by "playwright install chromium"


def _parcours(page, url: str):
    """(name, action) of each screen to capture, in order."""
    def connexion():
        page.goto(url)
        page.wait_for_selector("form.auth")

    def accueil():
        page.click("form.auth button[type=submit]")  # demo credentials pre-filled
        page.wait_for_selector("#plist li button")
        # Account left in another language (earlier run stopped in the middle of a Hebrew pass): otherwise all the following
        # screens, which expect French texts, would fail one after another.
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
        # The home screen first: otherwise "New consultation" can be found on the OLD file, still shown while the new one
        # loads, and the next click is lost when it replaces it (seen in step 12.4).
        page.wait_for_selector("text=Prochains rendez-vous")
        page.locator("#plist li button", has_text="דוגמה").first.evaluate("b => b.click()")
        page.wait_for_selector("text=Nouvelle consultation")

    def historique():
        """Step 17.3d: the consultation history has its own page (button on the file)."""
        page.locator("#voir-historique").click()
        page.wait_for_selector(".page-head >> text=Historique des consultations")

    def patient_historique():
        historique()
        page.wait_for_selector(".clist button")

    def patient_photo():
        """Step 17.3e: patient photo added from the badge of the header (cropped, encrypted by the server)."""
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
        """Step 11.2: the consent sentence is under "Start recording", the patient writes their name."""
        haut = page.locator("button", has_text="Démarrer l'enregistrement").first.bounding_box()
        champ = page.locator("#consent").bounding_box()
        if not (haut and champ and champ["y"] > haut["y"]):
            raise RuntimeError("le consentement n'est pas sous « Démarrer l'enregistrement »")
        # Step 12.11: Israeli practice, interface in French: the sentence read by the patient is the country's Hebrew text,
        # right to left.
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
        """Step 11.1: server started before a code update (uvicorn without --reload left open). Its API returns neither
        the additions (field from after 7.1) nor `code_a_jour`: the validated consultation must open from the history
        without crashing, and a banner asks to restart the server."""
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
        """Back to an up-to-date server: no more warning banner (otherwise it would stay on all the following
        screenshots)."""
        page.reload()
        page.wait_for_selector("#plist li button")
        if "redémarr" in (page.text_content("#banner") or ""):
            raise RuntimeError("bandeau « redémarrez le serveur » affiché alors que le serveur est à jour")
        return "ignorer"

    def telephone_pays():
        """Step 11.5: country chosen next to the number; impossible number for this country → clear message; right number
        → saved and shown in international format on the file."""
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
        """Step 11.11: "The patient agrees to receive text messages" + language of their messages in the record → the file
        shows the dated consent and the "Sent messages" section (simulation mode: nothing goes out)."""
        patient()
        modifier()
        # Step 12.8: text messages only go to a number of the practice's country (Israel): the one from the previous run.
        if not page.is_checked("#p-sms"):
            page.check("#p-sms")
        page.select_option("#p-langue-messages", "he")
        # Step 16.5b: e-mail address (put in lower case by the server) and the patient's dated consent to e-mails.
        page.fill("#p-email", "  Patient.Exemple@Example.COM ")
        if not page.is_checked("#p-email-accord"):
            page.check("#p-email-accord")
        page.locator("button", has_text="Enregistrer le dossier").click()
        page.wait_for_selector("text=patient.exemple@example.com")
        # 17.3b: the consents are a small "✓" mark in the header (date in the tooltip).
        if page.locator(".fiche-tete .accord-ok").count() < 2:
            raise RuntimeError("accord du patient aux SMS ou aux e-mails absent de la fiche")

    def rappel_sms():
        """Step 11.12: appointment tomorrow for שירה דוגמה (text messages accepted in Hebrew at the previous step) → run
        of the reminders (like Celery beat every hour) → the reminder goes out, but does NOT appear on the file (12.2)."""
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
        page.wait_for_selector("text=Mode simulation : aucun SMS")  # empty list possible: the reminder is not there
        # Step 12.2: the reminder went out in the background, but is not shown to the doctor.
        if page.locator(".messages >> text=שלום שירה, תזכורת").count():
            raise RuntimeError("rappel de rendez-vous affiché sur la fiche")

    def message_resultats():
        """Step 11.13: "Notify about results" on the file → test, "To review", advice → "Prepare the message": preview of
        the reassuring template (patient in Hebrew: the window says so), editable."""
        patient()
        page.locator("#voir-messages").click()  # 17.3d: on the page of sent messages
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
        """"Send to the patient" → the window closes, the (simulated) message is in "Sent messages"."""
        page.locator("dialog.large button", has_text="Envoyer au patient").click()
        page.wait_for_selector("dialog.large", state="detached")
        page.wait_for_selector(".messages >> text=קיבלנו את התוצאות שלך")  # the file is redrawn after the sending

    def manuel():
        """Step 12.4: "Manual" tab (the consent and "Generate" disappear). 17.4: no more "why without recording?"
        question, just "Start the consultation"."""
        patient()
        page.locator(".tabs button", has_text="Manuel").click()
        page.wait_for_selector("button:has-text('Commencer la consultation')")
        if page.is_visible("#consent") or page.locator("text=Pourquoi sans enregistrement").count():
            raise RuntimeError("consentement ou question « pourquoi » encore affichés en mode Manuel")

    def manuel_consultation():
        """"Start the consultation" → empty draft, same fields as a recorded consultation, "Consultation notes", without
        the "AI checks" column or the "without recording" mention (17.4)."""
        page.locator("button", has_text="Commencer la consultation").click()
        page.wait_for_selector("#c-notes")
        page.wait_for_selector("#c-examen-clinique", state="attached")
        if page.locator("aside.margin").count() or page.locator("text=sans enregistrement").count():
            raise RuntimeError("mention inutile sur la consultation manuelle")
        page.fill("#c-notes", "Patient venu pour une toux ; réseau coupé dans le cabinet.")

    def modifier_consultation():
        """Step 12.5: validated consultation → "Edit" → reason + corrected diagnosis → "Save the change" → "Changed on …"
        and the history (the old version stays readable)."""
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
        """Step 11.10: "Add a PDF" on the file → reading (simulated AI) → review window: warning, values as written, PDF
        that can be opened, "Validate and file in the record"."""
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
        """Validation (confirmation accepted) → "Validated" in the list → read-only window."""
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
        """Step 11.6: ⚙️ at the top left → Settings; "Dark" applies at once, stays after a reload (kept on the account),
        then "Automatic" goes back to the device's setting (light or dark depending on the screenshot)."""
        page.keyboard.press("Escape")
        page.evaluate("location.hash = '#/'")
        page.wait_for_selector("#plist li button")
        page.locator("details.compte summary:visible").first.click()  # Settings: account menu (step 12.2)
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
        """Step 12.12c: rainbow bar of the Settings: the site takes the colour live; 20.1: it is saved on its own as soon
        as the slider stops and stays after a reload (screenshot: the site in green)."""
        page.evaluate("location.hash = '#/reglages'")
        page.wait_for_selector("#r-couleur:not([disabled])")
        origine = accent()
        page.locator("#r-couleur").fill("140")
        page.wait_for_selector("text=Couleur : Vert")
        if accent() == origine:
            raise RuntimeError("le site ne change pas de couleur pendant que le curseur glisse")
        page.wait_for_selector("text=Couleur enregistrée.")
        vert = accent()
        page.reload()
        page.wait_for_selector("#r-couleur:not([disabled])")
        if accent() != vert or page.locator("#r-couleur").input_value() != "140":
            raise RuntimeError("la couleur choisie n'est pas restée après un rechargement")
        DEMO["accent_origine"] = origine

    def couleur_retour():
        """"Original colour": indigo comes back and stays (the following screens are in their colour)."""
        page.locator("button", has_text="Couleur d'origine").click()
        page.wait_for_selector("text=Couleur enregistrée.")
        if accent() != DEMO.pop("accent_origine"):
            raise RuntimeError("« Couleur d'origine » ne remet pas l'indigo")
        return "ignorer"

    def messagerie_adresse():
        """Step 16.5c: Settings → "My MedScribe mailbox": chosen address (put in lower case), shown with the domain. The
        same doctor takes the same address again at each width."""
        page.evaluate("location.hash = '#/reglages'")
        page.wait_for_selector("#alias-messagerie")
        page.fill("#alias-messagerie", "Dr.Demo")
        page.locator(".panneau-messagerie button", has_text="Enregistrer l'adresse").click()
        page.wait_for_selector("text=Adresse actuelle : dr.demo@messagerie.medscribe.local")
        page.locator(".panneau-messagerie").scroll_into_view_if_needed()

    def semer_courriels():
        import base64
        r = subprocess.run([sys.executable, "-c", COURRIELS, JETON_APERCU], input=base64.b64encode(_pdf_demo()).decode(),
                           text=True, cwd=RACINE, env=DEMO["env"], check=True, capture_output=True)
        DEMO["consultation_envoi"] = int(r.stdout.split()[-1])

    def messagerie_boite():
        """Step 16.5d: the mailbox (folders, unread in bold, recognised patient, attachment); menu badge."""
        semer_courriels()
        # The e-mails of the previous widths were read: they are set back to "unread" (same start at each width).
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
        """Step 16.5d: reading an e-mail from a recognised patient: attachment to the record, attached file, reply form."""
        page.locator(".courriel-ligne", has_text="Question sur mon traitement").click()
        page.wait_for_selector(".courriel-titre")
        page.wait_for_selector(".courriel-patient button:has-text('Ouvrir le dossier')")
        page.wait_for_selector(".courriel-pieces button:has-text('Ajouter aux documents reçus')")
        page.fill("#texte-reponse", "Bonjour, oui, vous pouvez le prendre le soir. Bonne journée.")

    def messagerie_reponse():
        """Step 16.5d: the reply is saved (simulation) and stays visible under the message."""
        page.locator(".courriel-reponse button[type=submit]").click()
        page.wait_for_selector(".courriel-envoye")
        page.wait_for_selector("text=Enregistré dans « Envoyés ». Mode simulation")

    def envoi_patient():
        """Step 16.5e3: validated consultation → "Send to the patient by e-mail": secure link (simulated), then the list
        of links sent (state, openings, "Revoke")."""
        page.evaluate(f"location.hash = '#/c/{DEMO['consultation_envoi']}'")
        page.wait_for_selector("#c-envoyer-patient")
        page.locator("#c-envoyer-patient").click()
        page.wait_for_selector(".envoi-patient >> text=Mode simulation")
        page.wait_for_selector(".liens-envoyes button:has-text('Révoquer')")

    def messagerie_non_verifie():
        """Step 16.5d: unverified sender: banner, no reply possible, attachment left to the doctor."""
        page.evaluate("location.hash = '#/messagerie/recus'")
        page.wait_for_selector(".courriel-liste li")
        page.locator(".courriel-ligne", has_text="Résultats à télécharger").click()
        page.wait_for_selector(".alerte-courriel")
        if page.locator(".courriel-reponse").count():
            raise RuntimeError("réponse proposée à un expéditeur non vérifié")

    def messagerie_hebreu():
        """Step 16.5d: the mailbox in Hebrew: list on the right, text of the e-mail right to left, addresses left to
        right."""
        page.evaluate("location.hash = '#/messagerie/recus'")
        page.wait_for_selector(".courriel-liste li")
        page.locator(".courriel-ligne", has_text="שאלה לגבי תור").click()
        page.wait_for_selector(".courriel-titre")
        if page.locator(r"text=/^messagerie\.[a-z_]+$/").count():  # a key shown as it is
            raise RuntimeError("texte non traduit dans la messagerie en hébreu")

    def import_patients():
        """Step 16.2b: Settings → "Import patients": the sample file gives a preview (nothing created), then "Import"
        creates the records."""
        page.evaluate("location.hash = '#/reglages'")
        page.wait_for_selector("#import-fichier")
        exemple = page.evaluate("fetch('/api/import/patients/exemple.csv', {headers: {Authorization: 'Bearer ' + token}})"
                                ".then(r => r.text())")
        DEMO["import_nom"] = f"Essai{int(time.time()) % 100000}"  # a new name per width: the demo keeps its patients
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
        """Step 16.2c: the ZIP exported from the same practice is offered for import: all the patients are already there,
        the preview shows them as ignored duplicates and offers nothing to create."""
        page.evaluate("location.hash = '#/reglages'")
        page.wait_for_selector("#import-cabinet-fichier")
        # 19.7: the export is built in the background (here at once: no worker in the demo), then downloaded.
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
        # The test patients of the CSV import are removed: the following steps find the original demo again.
        page.evaluate("""nom => api('/patients?q=' + nom + '&limit=20').then(l => Promise.all(
            l.map(p => api('/patients/' + p.id, { method: 'DELETE' }))))""", DEMO["import_nom"])

    def archives():
        """Step 12.13: a validated consultation archived from its page → Settings → "Enter the archives": light brown
        space, read-only, Jarvis hidden, the archived consultation listed."""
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
        page.fill("#archives-filtre", "a")  # the list appears only once something is typed
        page.wait_for_selector(".clist button >> text=Archivée le")
        if accent() == origine:
            raise RuntimeError("l'espace « Archives » n'a pas sa couleur marron clair")
        if page.is_visible(".jarvis-fab"):
            raise RuntimeError("Jarvis est proposé dans les archives, où il n'a pas accès")
        DEMO["accent_origine"] = origine

    def zikaron_simule(reponse: dict, question: str, attendu: str) -> None:
        if not page.is_visible("#zikaron-question"):
            page.locator(".zikaron-fab").click()  # the floating robot opens with a click (step 16.3)
        page.route("**/api/archives/zikaron", lambda route: route.fulfill(
            status=200, content_type="application/json", body=json.dumps(reponse)))
        page.fill("#zikaron-question", question)
        page.locator(".zikaron-form button[type=submit]").click()
        page.wait_for_selector(attendu)
        page.unroute("**/api/archives/zikaron")

    def archives_zikaron():
        """Step 12.14: Zikaron at the top of the archives; its (simulated) answer and the clickable cards of what it found
        (taken from the demo's real archives)."""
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
        """Restore suggested by Zikaron: "Cancel / Restore" card, nothing changes without the click (the throwaway demo
        has only one consultation archived on its own, no patient who left)."""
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
        """The archived consultation opens read-only (nothing editable), with "Restore this consultation"."""
        if page.is_visible("#zikaron-question"):
            page.locator(".zikaron-fab").click()  # on a small screen, Zikaron's window would cover the list
        page.fill("#archives-filtre", "a")  # the list appears only once something is typed (16.3)
        page.locator(".clist button", has_text="Archivée le").first.click()
        page.wait_for_selector("#c-restaurer")
        modifiable = ":not([readonly]):not([disabled])"
        if page.locator(f".paper input{modifiable}, .paper textarea{modifiable}").count():
            raise RuntimeError("une consultation des archives est modifiable")
        if page.locator("#c-modifier").count():
            raise RuntimeError("« Modifier » est proposé dans les archives")

    def archives_restauree():
        """"Restore this consultation": it comes back on the file, the site takes its colour back, Jarvis comes back."""
        page.once("dialog", lambda boite: boite.accept())
        page.locator("#c-restaurer").click()
        page.wait_for_selector("#c-modifier")
        if accent() != DEMO.pop("accent_origine") or not page.is_visible(".jarvis-fab"):
            raise RuntimeError("après la restauration, le site ne reprend pas sa couleur ou Jarvis ne revient pas")
        return "ignorer"

    def langue_hebreu():
        """Step 11.7: Settings → עברית: the whole page switches to Hebrew, right to left, and stays so after a reload
        (language kept on the account)."""
        page.evaluate("location.hash = '#/reglages'")
        page.wait_for_selector("#r-langue")
        page.select_option("#r-langue", "he")
        page.wait_for_selector("text=שפת האפליקציה")
        page.reload()
        page.wait_for_selector("text=שפת האפליקציה")
        if page.evaluate("[document.documentElement.lang, document.documentElement.dir]") != ["he", "rtl"]:
            raise RuntimeError("l'hébreu choisi n'est pas resté (ou la page n'est pas de droite à gauche)")

    def langue_hebreu_menu():
        """Menu on the right in Hebrew: on the right of the screen on a large screen, a drawer that comes out from the
        right on a phone."""
        page.evaluate("location.hash = '#/'")
        page.wait_for_selector("#plist li button")
        if page.is_visible(".menu-btn"):
            page.click(".menu-btn")
            page.wait_for_timeout(300)
        boite, largeur = page.locator(".side").bounding_box(), page.evaluate("window.innerWidth")
        if abs(boite["x"] + boite["width"] - largeur) > 2:
            raise RuntimeError(f"menu pas collé à droite en hébreu ({boite}, fenêtre de {largeur} px)")

    def accueil_hebreu():
        """Step 11.8a: home screen in Hebrew (appointments, "היום", tasks); on a phone, the menu is closed."""
        page.evaluate("document.querySelector('.shell').classList.remove('menu-ouvert')")
        page.wait_for_selector("text=התורים הקרובים")
        if page.locator("text=Aujourd'hui").count() or page.locator("text=Demain").count():
            raise RuntimeError("date restée en français sur l'accueil en hébreu")

    def agenda_hebreu():
        """Step 11.8b: month calendar in Hebrew, week starting on Sunday (usage in Israel)."""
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
        """Step 11.8c: patient file in Hebrew (identity, consultation, history, medical record)."""
        page.locator("#plist li button", has_text="דוגמה").first.evaluate("b => b.click()")
        page.wait_for_selector("text=ביקור חדש")
        page.wait_for_selector("#voir-historique >> text=היסטוריית ביקורים")
        if page.locator("text=Démarrer l'enregistrement").count():
            raise RuntimeError("enregistreur resté en français sur la fiche en hébreu")

    def dossier_hebreu():
        """Record form in Hebrew ("עריכת התיק")."""
        page.locator(".fiche-actions .btn", has_text="עריכת התיק").click()
        page.wait_for_selector("text=פרטים אישיים")

    def dossier_israel():
        """Step 12.9: new record in the preview's Israeli practice → ת״ז and health fund instead of the social security
        number."""
        page.evaluate("location.hash = '#/new'")
        page.wait_for_selector("#p-tz")
        page.wait_for_selector("#p-caisse >> text=כללית", state="attached")
        if page.locator("#p-nir").count():
            raise RuntimeError("n° de sécurité sociale français proposé dans un cabinet israélien")

    def consultation_hebreu():
        """Step 11.8d: consultation screen in Hebrew (report, prescription, AI checks)."""
        page.locator("#plist li button", has_text="דוגמה").first.evaluate("b => b.click()")
        page.locator("#voir-historique").click()
        page.wait_for_selector(".page-head >> text=היסטוריית ביקורים")
        # A validated consultation (written by the AI): the most recent may be the manual consultation of the
        # "manuel_consultation" screen, without an "AI checks" column since 17.4.
        page.locator(".clist button:has(.tag.validated)").first.click()
        page.wait_for_selector("text=בדיקות הבינה המלאכותית")
        page.wait_for_selector("h3.section >> text=מרשם")

    def consultation_langue_parlee():
        """Step 11.9: spoken language shown under the title (here a consultation in Arabic, interface in Hebrew). Demo
        mode does not call the AI: the API's answer is completed as a real analysis would do."""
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
        """Step 11.10: documents of the file in Hebrew; the validated test results (written in French) are shown right to
        left without their values being mixed up."""
        page.locator("#plist li button", has_text="דוגמה").first.evaluate("b => b.click()")
        page.wait_for_selector("text=מסמכים ותוצאות")
        page.locator(".clist button:has-text('Bilan sanguin'):has(.tag.validated)").first.click()
        page.wait_for_selector("dialog.large >> text=אושר ב-")

    def document_hebreu_ferme():
        page.keyboard.press("Escape")
        page.wait_for_selector("dialog.large", state="detached")
        return "ignorer"

    def signature_page():
        """Step 12.7: the page that follows sign-up, empty (the signature of an earlier run is removed)."""
        page.evaluate("() => api('/auth/signature', { method: 'DELETE' })")
        page.evaluate("location.hash = '#/signature'")
        page.wait_for_selector("text=Aucune signature pour l'instant")

    def signature_dessinee():
        """Signature drawn with the mouse in the frame, saved, shown; "Continue" replaces "Later"."""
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
        page.wait_for_selector(".signature-toile", state="hidden")  # frame put away: only the signature is shown

    def signature_changer():
        """"My account": the saved signature, then "Change my signature" reopens the drawing frame."""
        page.evaluate("location.hash = '#/securite'")
        page.wait_for_selector("img.signature-image")
        page.get_by_role("button", name="Changer ma signature").click()
        page.wait_for_selector(".signature-toile", state="visible")

    def compte_hebreu():
        """Step 11.8e: "My account" in Hebrew (photo, professional profile, signature; the archives moved to the Settings
        in 12.13)."""
        page.evaluate("location.hash = '#/securite'")
        page.wait_for_selector("text=הפרופיל המקצועי שלי")

    def jarvis_hebreu():
        """Step 11.8f: Jarvis's chat in Hebrew (title, welcome, field, buttons), then its settings."""
        if not page.is_visible(".jarvis-panel"):
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        page.wait_for_selector(".jarvis-panel >> text=Jarvis AI")
        page.wait_for_selector(".jarvis-bubble >> text=במה אפשר לעזור")
        # Step 12.15b: (simulated) answer in Hebrew that starts with a Latin name: the bubble stays right to left.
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
        """Closes the chat again (otherwise it covers the home screen on a phone for the rest of the run)."""
        page.locator(".jarvis-panel button", has_text="✖").click()
        return "ignorer"

    def fenetre_rdv_hebreu():
        """"+ תור" window in Hebrew; it stays open to check that the next logout closes it."""
        page.evaluate("location.hash = '#/'")
        page.wait_for_selector("text=התורים הקרובים")
        page.locator(".rdv-tete .btn", has_text="+ תור").click()
        page.wait_for_selector("dialog.fenetre[open] >> text=תור חדש")

    def connexion_arabe():
        """Login screen: the language is chosen at the bottom of the form (here Arabic), without being logged in. The
        appointment window left open (patient's name) disappears with the session."""
        page.evaluate("logout()")
        page.wait_for_selector("#f-langue")
        if page.locator("dialog.fenetre").count():
            raise RuntimeError("fenêtre de rendez-vous restée affichée après la déconnexion")
        page.select_option("#f-langue", "ar")
        page.wait_for_selector("button:has-text('تسجيل الدخول')")
        if page.evaluate("document.documentElement.dir") != "rtl":
            raise RuntimeError("écran de connexion en arabe pas de droite à gauche")

    def connexion_arabe_erreur():
        """Step 11.8g-1: SERVER error message in the screen's language (wrong password, in Arabic)."""
        page.fill("#f-pass", "mauvais-mot-de-passe")
        page.click("form.auth button[type=submit]")
        page.wait_for_selector("text=البريد الإلكتروني أو كلمة المرور غير صحيحة")

    def inscription_pays():
        """Step 13.5b: sign-up (in Arabic) without a country to choose: 7-digit postcode, phone in Israel, licence only
        (no more French practitioner or health insurance number)."""
        page.evaluate("renderAuth('register')")
        page.wait_for_selector("#pf-cp")
        etat = page.evaluate("[!!document.querySelector('#pf-pays'), document.querySelector('#pf-cp').pattern,"
                             " document.querySelector('form.auth .tel-pays').value,"
                             " !!document.querySelector('#pf-licence'), !!document.querySelector('#pf-rpps')]")
        if etat != [False, "[0-9]{7}", "IL", True, False]:
            raise RuntimeError(f"inscription : formulaire pas israélien ({etat})")

    def inscription_retour():
        """Back to the login screen (demo credentials pre-filled)."""
        page.evaluate("renderAuth('login')")
        page.wait_for_selector("#f-pass")
        return "ignorer"

    def retour_francais_preparer():
        """Puts the demo password back (the next run logs in with it)."""
        page.fill("#f-pass", page.evaluate("config.demo_password"))
        return "ignorer"

    def retour_francais():
        """Login: the account's language (Hebrew) wins over the screen's; back to French in the Settings."""
        page.click("form.auth button[type=submit]")  # demo credentials pre-filled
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
        """"MedScribe" (at the top left) leads back to the home screen from any page."""
        page.locator(".brand:visible").first.click()
        page.wait_for_selector("text=Bonjour")

    def menu():
        """Small screen: the menu opens as a drawer (☰ button). Nothing to capture if the menu is already shown on the
        left."""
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
        # Window left open: the 1st Escape clears the search field (browser behaviour), the 2nd closes it.
        page.keyboard.press("Escape")
        page.keyboard.press("Escape")
        page.evaluate("location.hash = '#/'")
        page.wait_for_selector(".rdv-panel")

    def chevauchement():
        """An appointment on someone else's slot: the window must show the server's error."""
        accueil_propre()
        carte = page.locator(".frise-item", has_text="Louise BERNARD")
        heure = carte.locator(".frise-heure strong").inner_text()
        page.locator("button", has_text="+ Rendez-vous").first.click()
        page.fill("#rdv-patient", "בדוי")
        page.locator(".suggestions button").first.click()
        page.fill("#rdv-heure", heure)
        date_carte = page.evaluate("document.querySelector('#rdv-date').value")  # the day shown on the home screen
        page.fill("#rdv-date", date_carte)
        page.locator("dialog button[type=submit]").click()
        page.wait_for_selector("dialog .msg.err:has-text('chevauche')")

    def modifier_rdv():
        """Changing an appointment through the window: the new reason appears on the home screen."""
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
        """From the calendar: choose a day next week and add an appointment to it."""
        cle = page.evaluate("cleJour(new Date(Date.now() + 7 * 86400000))")
        page.evaluate(f"location.hash = '#/agenda/{cle[:7]}/{cle}'")
        page.wait_for_selector(f".jour.choisi .jour-num:text-is('{int(cle[8:])}')")  # the right day is shown
        if not page.locator(".jour-liste li", has_text="Emma ROUX").count():  # already added at a previous width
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
        for _ in range(50):  # no wait_for_function: the application's CSP forbids evaluating code
            if page.locator(".cal-tete h2").inner_text() != titre:
                return
            page.wait_for_timeout(100)
        raise RuntimeError("le mois affiché n'a pas changé")

    def fenetre_modifier():
        accueil_propre()
        page.locator(".frise-item", has_text="Louise BERNARD").locator("button", has_text="Modifier").click()
        page.wait_for_selector("dialog[open] .fenetre-liens")

    def demarrer():
        """"Start" on the current appointment: patient file, cursor in the consent."""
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
        """"New patient" → "Create their record": the appointment follows the created record."""
        accueil_propre()
        carte = page.locator(".frise-item", has_text="Nouveau patient")
        if carte.count():  # otherwise, already attached at a previous width
            carte.first.locator("button", has_text="Modifier").click()
            page.locator("dialog button", has_text="Créer son dossier").click()
            page.wait_for_selector(".note-rdv")
            page.fill("#p-nom", "Leroy")
            page.fill("#p-prenom", "Marc")
            page.locator("form button[type=submit]", has_text="Créer le patient").click()
        else:
            page.locator("#plist button", has_text="LEROY").first.evaluate("b => b.click()")
        page.wait_for_selector(".fiche-id h1:has-text('LEROY')")  # 17.3a: the appointment is in the calendar only

    etat = {}

    def jarvis_confirmation():
        """Simulated Jarvis answer (no call to the AI): removal of an allergy to confirm, before / after."""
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
        """Click on "Confirm": the file shown displays the removed allergy (real PATCH route)."""
        pid = etat["patient_confirmation"]
        page.locator(".jarvis-confirm button", has_text="Confirmer").last.click()
        page.wait_for_selector(".allergies", state="detached")  # 17.3f: no more "not filled in" line
        page.evaluate(f"""async () => fetch("/api/patients/{pid}/dossier", {{ method: "PATCH",
          headers: {{ Authorization: "Bearer " + sessionStorage.getItem("ms_token"), "Content-Type": "application/json" }},
          body: JSON.stringify({{ champ: "allergies", valeur: "פניצילין (פריחה בעור)" }}) }})""")  # putting things back

    def jarvis_ordonnance():
        """Draft open + simulated Jarvis answer (tests added, recommendations written): the prescription fields update and
        flash, without reloading the page (step 10.3)."""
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
        for _ in range(50):  # the fields are filled through properties (no value attribute): the values are read
            if page.evaluate("[...document.querySelectorAll('input')].some((i) => i.value === 'CRP')"):
                break
            page.wait_for_timeout(100)
        else:
            raise RuntimeError("les examens ajoutés par Jarvis ne sont pas apparus à l'écran")
        page.unroute("**/api/copilot/chat")
        if "Bien s'hydrater" not in page.locator("#c-reco").input_value():
            raise RuntimeError("les recommandations n'ont pas été mises à jour à l'écran")

    def jarvis_complement():
        """Validated consultation shown: the addition made by Jarvis (on the server side) appears without reloading by
        hand (step 10.4). The server effect is reproduced through the API, Jarvis's answer is simulated."""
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
        texte = f"Radio du thorax normale ({page.evaluate('Date.now()')})."  # unique at each width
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
        """Simulated Jarvis answer: "ouvrir_page" to `hash_`."""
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
        """Step 10.5: Jarvis opens the calendar at the requested day (on a phone, the chat closes)."""
        accueil_propre()
        jarvis_simule("#/agenda/2026-10/2026-10-21")
        page.wait_for_selector(".jour.choisi .jour-num:text-is('21')")

    def jarvis_navigation_refusee():
        """An address outside the application (external link) is never followed, even when it comes from the server."""
        accueil_propre()
        jarvis_simule("https://site-pirate.example/")
        if page.evaluate("location.hostname") != "127.0.0.1" or page.evaluate("location.hash") not in ("", "#/"):
            raise RuntimeError("une adresse extérieure a été suivie")

    def jarvis_patientele():
        """Step 10.8: patients found among the practice's patients → one button per patient, which opens their record."""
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
        if not page.is_visible(".jarvis-panel"):  # phone: the chat closed, it is reopened for the screenshot
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        page.wait_for_selector(".jarvis-resultats")

    def taches():
        """Step 10.9: add a task from the home screen, then tick it (it stays crossed out until the next day)."""
        accueil_propre()
        texte = f"Rappeler M. Dupont pour ses résultats ({page.evaluate('Date.now()')})"  # unique at each width
        page.fill("#tache-texte", texte)
        page.locator(".tache-ajout button[type=submit]").click()
        ligne = page.locator(".tache", has_text=texte)
        ligne.wait_for()
        ligne.locator("input[type=checkbox]").check()
        page.locator(".tache.faite", has_text=texte).wait_for()

    def jarvis_tache():
        """Task created by Jarvis while the home screen is shown: it appears there without reloading the page."""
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
        """Step 10.10: cancellation of an appointment suggested by Jarvis → confirmed by the doctor's click (real DELETE
        route); the appointment disappears."""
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
        """Step 10.6: 🎤 → fake microphone (1.5 s of sound then silence) → automatic stop → transcription (demo) → the text
        arrives in the field, without being sent (the doctor rereads first)."""
        accueil_propre()
        if not page.is_visible(".jarvis-panel"):
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        page.fill(".jarvis-input input[type=text]", "")
        page.locator(".jarvis-micro").click()
        page.wait_for_selector(".jarvis-micro.ecoute")
        for _ in range(150):  # stop at silence then transcription: a few seconds
            if "Ouvre l'agenda" in page.locator(".jarvis-input input[type=text]").input_value():
                break
            page.wait_for_timeout(100)
        else:
            raise RuntimeError("la dictée n'a pas rempli le champ de Jarvis")
        if page.is_visible(".jarvis-micro.ecoute"):
            raise RuntimeError("le micro écoute encore après la dictée")

    def jarvis_pdf():
        """Step 11.10b: PDF attached in the chat from the home screen → the server recognises the patient written on the
        document → Jarvis suggests their record (nothing is filed yet)."""
        accueil_propre()
        if not page.is_visible(".jarvis-panel"):
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        page.locator("#jarvis-widget input[type=file]").set_input_files(
            files=[{"name": "bilan_sanguin.pdf", "mimeType": "application/pdf", "buffer": _pdf_demo()}])
        page.wait_for_selector(".jarvis-confirm >> text=semble concerner")

    def jarvis_pdf_range():
        """Click on the suggested record → reading (simulated AI) → review window, as from the file."""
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
        """Step 11.4: "Start recording" (fake microphone) files the consent PDF in the record before recording; the
        generated consultation carries it and "📄 Consent" opens it in a new tab."""
        def cliquer(bouton):
            """Real click (opening a tab requires it), button centred: otherwise the sticky banner covers it."""
            bouton.evaluate("b => b.scrollIntoView({ block: 'center' })")
            bouton.click()

        page.keyboard.press("Escape")
        if page.is_visible(".jarvis-panel"):  # opened by the previous step: it covers the screen on a phone
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        patient()
        page.fill("#consent", "שירה דוגמה")
        cliquer(page.locator("button", has_text="Démarrer l'enregistrement"))
        page.wait_for_selector("button:has-text('Terminer'):not([disabled])", timeout=10000)
        page.wait_for_timeout(2500)
        # Live listening (step 13.1b2): "Finish" sends the end and the consultation opens on its own.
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
        """Step 17.5: the recording continues when the doctor opens another page (here the calendar); a bar at the top
        says so (patient, running duration) with "Back to the file" and "Finish"."""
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
        """"Back to the file": the SAME recording is still running (no "interrupted" banner)."""
        page.locator("#barre-enregistrement button", has_text="Revenir à la fiche").click()
        page.wait_for_selector("text=Nouvelle consultation")
        page.wait_for_selector("#barre-enregistrement", state="hidden")
        page.wait_for_selector("button:has-text('Terminer'):not([disabled])", timeout=10000)
        if page.locator("div.alerte-direct").count():
            raise RuntimeError("bandeau « interrompue » affiché alors que l'enregistrement continue")

    def ecoute_coupee():
        """Step 13.1c2: the tab closed (here reloaded) during the recording = a cut; on return, the file offers "Resume
        recording" (the SAME consultation) or "Finish and write the report"."""
        page.once("dialog", lambda boite: boite.accept())  # « quitter la page ? » pendant un enregistrement
        page.reload()
        page.wait_for_selector("div.alerte-direct >> text=Rien n'est perdu", timeout=15000)
        page.locator("div.alerte-direct").first.evaluate("b => b.scrollIntoView({ block: 'center' })")

    def ecoute_notes():
        """"Resume": the microphone reopens on the same consultation; the notes already taken by the AI (step 13.1d2, demo
        notes with simulated AI) come back under the recorder, one point unfolded on the sentence heard."""
        page.locator("div.alerte-direct button", has_text="Reprendre l'enregistrement").evaluate("b => b.click()")
        page.wait_for_selector("div.alerte-direct", state="detached", timeout=10000)
        page.wait_for_selector("section.notes-direct:not([hidden]) li", timeout=10000)
        page.locator("section.notes-direct summary").first.evaluate("s => s.click()")
        page.locator("section.notes-direct").evaluate("b => b.scrollIntoView({ block: 'center' })")

    def ecoute_reprise():
        """Then "Finish" opens the draft; the notes disappear (the report takes over)."""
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
        """17.5: "Finish" in the bar, from another page → "writing…" then "ready" with "Open"."""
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
        """⚙️: voice options (automatic sending, reading aloud) above the writing preferences."""
        if not page.is_visible(".jarvis-panel"):
            page.locator(".jarvis-fab").evaluate("b => b.click()")
        page.locator("button[aria-label=\"Réglages de l'IA\"]").click()
        page.wait_for_selector("#voix-lire")

    def rdv_public():
        """Step 17.2: the public booking page as a calendar (page turned on here, 30 days: two months)."""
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
        """A click on another free day: its times replace those of the first day."""
        # At the end of the month, the month shown may have only one other free day (seen on 28/10: Thursday 29th, then
        # Friday and Saturday closed): that one is taken then.
        autres = page.locator(".cal-jour.libre[aria-pressed=false]")
        (autres.nth(1) if autres.count() > 1 else autres.first).click()
        page.wait_for_selector(".cal-jour.libre[aria-pressed=true]")
        if page.locator(".cal-jour.libre[aria-pressed=true]").count() != 1:
            raise RuntimeError("plusieurs jours choisis à la fois dans le calendrier")

    def rdv_public_mois_suivant():
        """The next month arrow: its free days, the first one chosen automatically."""
        page.locator("button.cal-fleche").last.click()
        page.wait_for_selector(".cal-jour.libre[aria-pressed=true]")

    def rdv_public_hebreu():
        """In Hebrew: right to left, week from Sunday (א׳) on the right, arrows reversed."""
        page.select_option(".choix-langue", "he")
        page.wait_for_selector("html[dir=rtl] .calendrier")

    def document_public():
        """Step 16.5e3: the patient's public page (no account): doctor's name, their ת״ז asked for, in the language of
        their messages (Hebrew for the demo patient). Last: it leaves the application."""
        page.goto(url.rstrip("/") + "/document/" + JETON_APERCU)
        page.wait_for_selector("#numero")
        if page.locator("text=Famille").count() or page.locator(r"text=/^lien\.[a-z_]+$/").count():
            raise RuntimeError("la page publique montre le nom du patient ou une clé non traduite")

    def document_public_faux():
        """Step 16.5e3: a wrong number: message and attempts left (5 attempts in all, then the link is blocked)."""
        page.fill("#numero", "000000018")
        page.locator("button[type=submit]").click()
        page.wait_for_selector(".message.erreur")  # in the language of the patient's messages (Hebrew in the demo)

    def jarvis():
        page.keyboard.press("Escape")  # closes the appointment window of the previous step
        page.evaluate("location.hash = '#/'")
        if not page.is_visible(".jarvis-panel"):  # already opened by the previous step: do not close it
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
    # "null" alone: missing element passed to the browser's append() (step 11.10), not to h().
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
    if "--largeurs" in args:  # 17.3: a full pass takes ~35 min; to check one screen, 2 widths are enough
        i = args.index("--largeurs")
        voulues = args[i + 1].split(",")
        affichages = tuple(a for a in AFFICHAGES if (f"{a[0]}" if a[1] == "light" else "sombre") in voulues)
        del args[i:i + 2]
    sortie = Path(args[0] if args else RACINE / "apercu_ui")
    sortie.mkdir(parents=True, exist_ok=True)
    reel = datetime.now().astimezone()  # time of the PC, with its time zone
    decalage = reel.replace(hour=HEURE_DEMO, minute=0, second=0, microsecond=0) - reel
    problemes = []
    # ignore_cleanup_errors: on Windows, the database stays locked for a moment after the server stops.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        serveur, url = _demarrer_demo(Path(tmp), decalage)
        try:
            with sync_playwright() as p:
                DEMO["photo"] = _photo_de_test(Path(tmp))
                navigateur = _navigateur(p, _son_de_test(Path(tmp)))
                for largeur, theme in affichages:
                    # Browser in French: the login screen follows the browser's language (step 11.7).
                    page = navigateur.new_page(viewport={"width": largeur, "height": 900 if largeur > 500 else 800},
                                               color_scheme=theme, locale="fr-FR")
                    page.clock.install(time=datetime.now().astimezone() + decalage)  # same time as the demo server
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
                        except Exception as e:  # screen unreachable at this width: that is an anomaly too
                            problemes.append(f"{prefixe} · {nom} : impossible d'afficher l'écran ({e})")
                            continue
                        # At the top of the page: otherwise the sticky elements (banner, ☰ bar) show up in the middle of the
                        # full-page screenshot.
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
