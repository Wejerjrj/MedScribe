"""Aperçu de l'ESPACE PATIENT (étapes 17.9d et 17.9e) : captures de chaque écran de la page du patient et de l'écran du
médecin à plusieurs largeurs, avec les
mêmes contrôles que `tools.apercu_ui` (texte cassé, clé de traduction affichée, débordement horizontal, erreurs JavaScript).

Même principe : une démo JETABLE (base temporaire, mode démo, IA simulée : aucune donnée réelle, aucun appel payant). Le
médecin de la démo ouvre l'espace d'un patient fictif (dossier, consultation validée, rendez-vous) par l'API ; la page est
ensuite pilotée comme le fait le patient : lien → code (affiché à l'écran en démo) → ת״ז → ses onglets → un message au
médecin → une question à Jarvis → l'hébreu (droite à gauche). Une passe dure ~2 minutes (l'aperçu complet : ~35).

    python -m tools.apercu_espace [dossier_de_sortie]        # par défaut : ./apercu_ui (ignoré par git)
    python -m tools.apercu_espace --largeurs 390,1440         # seulement ces largeurs
Code de sortie 1 s'il y a des anomalies."""

import re
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from tools import apercu_ui as ui

NOM, PRENOM, TZ = "Cohen", "Dana", "039337423"
PATIENT = {"nom": NOM, "prenom": PRENOM, "sexe": "F", "date_naissance": "1985-06-14", "numero_identite": TZ,
           "caisse_maladie": "maccabi", "telephone": "054-412-3456", "telephone_pays": "IL", "sms_accepte": True,
           "langue_messages": "fr", "adresse": "12 rue Rothschild, Tel Aviv", "allergies": "Pénicilline (urticaire en 2019)",
           "antecedents": "Asthme léger", "traitements_fond": "Ventoline à la demande", "poids_kg": 63,
           "taille_cm": 167, "groupe_sanguin": "A+", "medecin_traitant": "Dr Lévy"}


def _preparer(url: str) -> tuple[str, int]:
    """Le médecin de la démo ouvre l'espace d'une patiente fictive ; renvoie l'adresse de sa page et son dossier."""
    from app.config import get_settings
    from app.demo import DEMO_EMAIL

    with httpx.Client(base_url=url, timeout=60) as c:
        connexion = c.post("/api/auth/login", data={"username": DEMO_EMAIL, "password": get_settings().demo_password})
        jeton = connexion.json()["access_token"]
        entetes = {"Authorization": f"Bearer {jeton}"}
        pid = c.post("/api/patients", json=PATIENT, headers=entetes).raise_for_status().json()["id"]
        cid = c.post(f"/api/patients/{pid}/consultations/text", headers=entetes,
                     json={"transcription": "Bonjour docteur, je tousse depuis trois jours avec un peu de fièvre.",
                           "consentement": f"{PRENOM} {NOM}"}).raise_for_status().json()["id"]
        c.post(f"/api/consultations/{cid}/validate", headers=entetes).raise_for_status()
        debut = (datetime.now(UTC) + timedelta(days=5)).replace(hour=8, minute=30, second=0, microsecond=0)
        c.post("/api/rdv", json={"debut": debut.isoformat(), "patient_id": pid, "motif": "Suivi"},
               headers=entetes).raise_for_status()
        invitation = c.post(f"/api/patients/{pid}/espace/invitation", json={"canal": "sms"}, headers=entetes)
        invitation.raise_for_status()
        return url.rstrip("/") + "/patient/" + invitation.json()["lien"].rstrip("/").rsplit("/", 1)[-1], pid


def _parcours(page, adresse: str):
    """(nom, action) de chaque écran, dans l'ordre."""
    def connexion():
        page.goto(adresse)
        page.wait_for_selector("button:has-text('Recevoir mon code')")

    def code():
        page.click("button:has-text('Recevoir mon code')")
        page.wait_for_selector("#code")
        page.wait_for_selector("text=/Démonstration/")

    def faux_code():
        page.fill("#numero", TZ)
        page.fill("#code", "000000")
        page.click("form button[type=submit]")
        page.wait_for_selector(".message.erreur")

    def accueil():
        texte = page.inner_text("body")
        code_demo = re.search(r"Démonstration : votre code est (\d{6})", texte)
        if not code_demo:
            page.click("button:has-text('Recevoir un autre code')")
            page.wait_for_selector("text=/Démonstration/")
            code_demo = re.search(r"Démonstration : votre code est (\d{6})", page.inner_text("body"))
        page.fill("#numero", TZ)
        page.fill("#code", code_demo.group(1))
        page.click("form button[type=submit]")
        page.wait_for_selector("h1:has-text('Bonjour')")

    def onglet(nom, attendu):
        def action():
            page.locator(".onglets button", has_text=nom).click()
            page.wait_for_selector(attendu)
        return action

    def demande():
        page.locator(".onglets button", has_text="Accueil").click()
        page.click("button:has-text('Écrire à mon médecin')")
        page.fill("#texte-demande", "Mon adresse a changé : 5 rue Herzl, Tel Aviv.")
        page.click("form button[type=submit]")
        page.wait_for_selector("text=Message envoyé à votre médecin.")
        page.wait_for_selector("ul.liste li")

    def assistant():
        page.locator(".onglets button", has_text="Assistant").click()
        page.wait_for_selector("#question")
        page.fill("#question", "À quoi sert mon médicament ?")
        page.click("form.discuter button[type=submit]")
        page.wait_for_selector(".bulle.jarvis")

    def hebreu():
        page.select_option(".choix-langue", "he")
        page.wait_for_selector("html[dir=rtl] .bulle.jarvis")

    def hebreu_dossier():
        page.locator(".onglets button").nth(1).click()
        page.wait_for_selector("html[dir=rtl] .bloc")

    def hebreu_consultations():
        page.locator(".onglets button").nth(2).click()
        page.wait_for_selector("html[dir=rtl] details.consultation")

    def deconnexion():
        page.select_option(".choix-langue", "fr")
        page.wait_for_selector("html[lang=fr]")
        page.click("button:has-text('Se déconnecter')")
        page.wait_for_selector("button:has-text('Recevoir mon code')")

    return [("espace_connexion", connexion), ("espace_code", code), ("espace_faux_code", faux_code),
            ("espace_accueil", accueil), ("espace_dossier", onglet("Mon dossier", ".bloc")),
            ("espace_consultations", onglet("Consultations", "details.consultation")),
            ("espace_documents", onglet("Documents", "ul.liste li")), ("espace_demande", demande),
            ("espace_assistant", assistant), ("espace_hebreu", hebreu), ("espace_hebreu_dossier", hebreu_dossier),
            ("espace_hebreu_consultations", hebreu_consultations), ("espace_deconnexion", deconnexion)]


def _parcours_medecin(page, url: str, pid: int):
    """Le médecin, après les gestes du patient (message, question à Jarvis) : l'accueil prévenu, la fiche, la page de
    l'espace du patient, puis le message traité."""
    def connexion():
        page.goto(url)
        page.wait_for_selector("form.auth")
        page.click("form.auth button[type=submit]")  # identifiants de démo pré-remplis
        page.wait_for_selector("#plist li button")
        if page.evaluate("document.documentElement.lang") != "fr":
            page.evaluate("""() => api("/auth/reglages", { method: "PUT", json: { langue: "fr" } })""")
            page.reload()
            page.wait_for_selector("#plist li button")

    def accueil():
        page.evaluate("location.hash = '#/'")
        page.wait_for_selector(".demandes-accueil")

    def fiche():
        page.evaluate(f"location.hash = '#/p/{pid}'")
        page.wait_for_selector("#voir-espace")

    def espace():
        page.click("#voir-espace")
        page.wait_for_selector("#espace-fermer")
        page.wait_for_selector(".espace-demande")
        page.wait_for_selector(".espace-echange")

    def traite():
        page.locator(".espace-demande button", has_text="Marquer comme traité").click()
        page.wait_for_selector(".espace-demande.traitee")

    def hebreu():
        page.evaluate("""() => api("/auth/reglages", { method: "PUT", json: { langue: "he" } })""")
        page.reload()
        page.wait_for_selector("html[dir=rtl] .panel")

    return [("espace_medecin_connexion", connexion), ("espace_medecin_accueil", accueil),
            ("espace_medecin_fiche", fiche), ("espace_medecin_espace", espace),
            ("espace_medecin_traite", traite), ("espace_medecin_hebreu", hebreu)]


def main() -> int:
    from playwright.sync_api import sync_playwright

    args = sys.argv[1:]
    affichages = ui.AFFICHAGES
    if "--largeurs" in args:
        i = args.index("--largeurs")
        voulues = args[i + 1].split(",")
        affichages = tuple(a for a in ui.AFFICHAGES if (f"{a[0]}" if a[1] == "light" else "sombre") in voulues)
        del args[i:i + 2]
    sortie = Path(args[0] if args else ui.RACINE / "apercu_ui")
    sortie.mkdir(parents=True, exist_ok=True)
    problemes = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        serveur, url = ui._demarrer_demo(Path(tmp), timedelta(0))
        try:
            adresse, pid = _preparer(url)
            with sync_playwright() as p:
                navigateur = ui._navigateur(p, ui._son_de_test(Path(tmp)))
                for largeur, theme in affichages:
                    page = navigateur.new_page(viewport={"width": largeur, "height": 900 if largeur > 500 else 800},
                                               color_scheme=theme, locale="fr-FR")
                    prefixe = f"{largeur}{'_sombre' if theme == 'dark' else ''}"
                    erreurs = []
                    page.on("pageerror", lambda e, erreurs=erreurs: erreurs.append(str(e)))
                    page.on("console", lambda m, erreurs=erreurs: erreurs.append(m.text) if m.type == "error" else None)
                    etapes = _parcours(page, adresse)
                    for nom, action in etapes:
                        erreurs.clear()
                        try:
                            action()
                            page.wait_for_timeout(300)
                        except Exception as e:  # écran inaccessible à cette largeur : c'est aussi une anomalie
                            problemes.append(f"{prefixe} · {nom} : impossible d'afficher l'écran ({e}) ; "
                                             f"erreurs de la page : {erreurs}")
                            continue
                        page.evaluate("window.scrollTo(0, 0)")
                        page.screenshot(path=str(sortie / f"{prefixe}_{nom}.png"), full_page=True)
                        # Une réponse 4xx attendue (faux code) écrit une erreur de console : seule la capture du faux code.
                        problemes += [f"{prefixe} · {nom} : {a}" for a in ui._anomalies(page, [
                            e for e in erreurs if not (nom == "espace_faux_code" and "status of 403" in e)])]
                    page.close()
                    page = navigateur.new_page(viewport={"width": largeur, "height": 900 if largeur > 500 else 800},
                                               color_scheme=theme, locale="fr-FR")
                    erreurs = []
                    page.on("pageerror", lambda e, erreurs=erreurs: erreurs.append(str(e)))
                    for nom, action in _parcours_medecin(page, url, pid):
                        erreurs.clear()
                        try:
                            action()
                            page.wait_for_timeout(300)
                        except Exception as e:
                            texte = page.inner_text("main") if page.locator("main").count() else ""
                            problemes.append(f"{prefixe} · {nom} : impossible d'afficher l'écran ({e}) ; erreurs : "
                                             f"{erreurs} ; page : {texte[:300]!r}")
                            continue
                        page.evaluate("window.scrollTo(0, 0)")
                        page.screenshot(path=str(sortie / f"{prefixe}_{nom}.png"), full_page=True)
                        problemes += [f"{prefixe} · {nom} : {a}" for a in ui._anomalies(page, erreurs)]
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
