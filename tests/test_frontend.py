"""The interface (app/static/js/*.js, loaded in the order of index.html) must at least be valid JavaScript: a syntax error
= blank page."""

import json
import re
from pathlib import Path

import esprima

from tests.interface import source_js

STATIC = Path(__file__).parent.parent / "app" / "static"
# French texts of the interface (dictionary, step 11.7).
FR_TEXTES = json.loads((STATIC / "langues" / "fr.json").read_text(encoding="utf-8"))


def test_app_js_is_valid_javascript():
    source = source_js()
    # esprima 4 stops at ES2017: "catch {" without a variable (ES2019, accepted by all current browsers) is rewritten for the
    # analysis only.
    esprima.parseScript(re.sub(r"catch\s*\{", "catch (_e) {", source))


def test_no_html_injection_sinks_in_frontend():
    """Project rule: never insert raw HTML (risk of code injection through patient data).
    Everything goes through h() / textContent. We look for uses in the code, not mentions in comments."""
    source = source_js()
    for dangereux in (".innerHTML", ".outerHTML", "insertAdjacentHTML", "document.write"):
        assert dangereux not in source, dangereux


def test_no_hardcoded_colors_in_javascript():
    """Colours live in style.css (variables, dark mode): a colour hard-coded in app.js breaks dark mode (this was the case
    for Jarvis's chat and the allergy banner)."""
    source = source_js()
    assert re.findall(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?\b", source) == []


def test_logout_removes_jarvis_conversation():
    """Shared computer at the practice: the next doctor must not read the previous one's conversation (and patients)."""
    source = source_js()
    debut = source.index("function logout(")
    corps = source[debut:source.index("\n}\n", debut)]
    assert 'getElementById("jarvis-widget")' in corps and ".remove()" in corps
    # Step 11.8a: an open appointment window (patient's name, reason) disappears too (screenshot tool: run fenetre_rdv_hebreu
    # then connexion_arabe).
    assert 'querySelectorAll("dialog.fenetre").forEach((d) => d.remove())' in corps


def test_consent_is_the_patient_typing_their_full_name():
    """Step 7.8: no more checkbox; the patient writes their full name, identical to the record, and that conditions the
    recording AND the generation of the report."""
    source = source_js()
    debut = source.index("async function viewPatient(")
    corps = source[debut:source.index("\n}\n", debut)]
    assert 'type: "checkbox"' not in corps
    assert "consentementValide(consent.value, p)" in corps
    assert "recorderPane(" in corps and "consentOk" in corps  # the recording does not start without consent
    # Step 7.9: the typed name goes with the request (text and audio), the server checks it and logs it.
    assert "consentement: consent.value" in corps and 'fd.append("consentement", consent.value)' in corps
    debut = source.index("function consentementValide(")
    regle = source[debut:source.index("\n}\n", debut)]
    assert "p.prenom" in regle and "p.nom" in regle


def test_recorder_listens_live_when_the_browser_records_webm():
    """Step 13.1b2: in WebM (Chrome, Edge, Firefox), a chunk goes out every 30 s at 32 kbit/s, numbered, and "Finish"
    sends the end with the number of chunks; otherwise, a single file as before. 18.7b: in MP4 (iPhone Safari before
    18.4) too, the chunks carrying the browser's type, never a hard-coded "webm"."""
    source = source_js()
    debut = source.index("function recorderPane(")
    enregistreur = source[debut:source.index("\n}\n", debut)]
    assert "const PAQUET_MS = 30000;" in source and "const DEBIT_AUDIO = 32000;" in source
    assert 'const enDirect = mime === "audio/webm" || mime === "audio/mp4";' in enregistreur
    assert '"audio/webm" })' not in source  # chunks in MP4 on iPhone: the Blob takes the recorder's type
    assert '"paquet.webm"' not in enregistreur
    assert "audioBitsPerSecond: DEBIT_AUDIO" in enregistreur
    assert "/direct/paquets" in enregistreur and 'fd.append("numero"' in enregistreur
    assert "/direct/fin" in enregistreur and "paquets: e.numero" in enregistreur
    assert "onAudio(blob" in enregistreur  # the old path stays for browsers without WebM
    # Microphone opened before creating the consultation: a refused microphone leaves no consultation "in progress".
    assert enregistreur.index("getUserMedia") < enregistreur.index("direct.demarrer()")


def test_live_recording_survives_a_cut():
    """Step 13.1c2: every recorded second is kept on the computer (IndexedDB) until the server acknowledges it; microphone
    cut, network lost, sleep → warning; the file offers "Resume" (kept chunks sent again BEFORE those of the new
    recorder), "Finish" or "Retry"; a single tab per consultation; screen kept on; 1 h at most."""
    source = source_js()
    debut = source.index("function recorderPane(")
    enregistreur = source[debut:source.index("\n}\n", debut)]
    assert 'indexedDB.open("medscribe-direct"' in source
    assert "paquetsGardes.garder(" in enregistreur and "paquetsGardes.oublier(" in enregistreur
    assert 'fd.append("segment", String(p.segment))' in enregistreur and 'fd.append("duree_ms"' in enregistreur
    assert "/direct/reprise" in enregistreur
    # The kept chunks go to the front of the queue, before those of the new recorder.
    assert enregistreur.index("paquetsGardes.lister(") < enregistreur.index("await reprendre(e)")
    assert "navigator.locks" in source and "navigator.wakeLock" in source
    assert "const DUREE_MAX_S = 3600;" in source
    for cle in ("enreg.coupure_micro", "enreg.coupure_reseau", "enreg.coupure_veille", "enreg.limite_proche"):
        assert f'tr("{cle}"' in enregistreur, cle
    assert "bip()" in enregistreur  # alerte sonore aussi
    assert '"beforeunload"' in source  # tab closed during the recording: the browser asks for confirmation
    debut = source.index("async function viewPatient(")
    fiche = source[debut:source.index("\n}\n", debut)]
    assert "bandeauxDirect(" in fiche
    debut = source.index("async function bandeauxDirect(")
    bandeaux = source[debut:source.index("\n}\n", debut)]
    assert "en_direct" in bandeaux and "a_relancer" in bandeaux and "/direct/fin" in bandeaux
    debut = source.index("async function viewConsultation(")
    consultation = source[debut:source.index("\n}\n", debut)]
    assert "c.direct" in consultation


def test_audio_kept_in_the_browser_does_not_outlive_its_use():
    """Step 14.3b: the audio kept on the computer (IndexedDB, encrypted since 14.3b2) does not stay there longer than
    needed. Deliberate logout: if there is audio not sent yet, the doctor confirms, then everything is erased from this
    computer; automatic logout (inactivity, expired session): kept for "Resume" after logging in again; in every case,
    erased after 48 h (recommended choice, made during the night of 20 to 21/10, to confirm)."""
    source = source_js()
    assert 'onclick: () => deconnexionVoulue()' in source and 'onclick: () => logout()' not in source
    debut = source.index("async function deconnexionVoulue(")
    voulue = source[debut:source.index("\n}\n", debut)]
    assert voulue.index("paquetsGardes.consultations()") < voulue.index('confirm(tr("direct.deconnexion_audio"))')
    assert voulue.index('confirm(tr("direct.deconnexion_audio"))') < voulue.index("paquetsGardes.toutEffacer()")
    assert voulue.index("paquetsGardes.toutEffacer()") < voulue.index("logout()")
    debut = source.index("function logout(")
    assert "toutEffacer" not in source[debut:source.index("\n}\n", debut)]  # inactivity: kept for the resume
    assert "le: Date.now()" in source and "const AUDIO_GARDE_MAX_MS = 48 * 3600 * 1000;" in source
    assert "paquetsGardes.purgerAnciens();" in source  # when the page loads


def test_interrupted_banner_counts_the_audio_kept_on_this_computer():
    """Step 14.3b3 (defect seen in 14.3b2): network cut then crash, nothing reached the server; the banner said
    "interrupted after 0:00 of recording" while seconds were kept on this computer. The duration shown = received by
    the server + kept here (duration of each piece, readable without the key)."""
    source = source_js()
    debut = source.index("const paquetsGardes = (() => {")
    gardes = source[debut:source.index("\n})();\n", debut)]
    debut = gardes.index("async secondes(cid)")
    secondes = gardes[debut:gardes.index("\n    },", debut)]
    assert "m.duree" in secondes and "/ 1000" in secondes and "decrypt" not in secondes
    debut = source.index("async function bandeauxDirect(")
    bandeaux = source[debut:source.index("\n}\n", debut)]
    assert "await paquetsGardes.secondes(s.id)" in bandeaux
    assert bandeaux.index("await paquetsGardes.secondes(s.id)") < bandeaux.index('tr("direct.interrompue"')


def test_audio_kept_in_the_browser_is_encrypted():
    """Step 14.3b2: every second kept on the computer is encrypted (AES-GCM, WebCrypto) with the doctor's key, given by
    the server to the logged-in doctor (`/auth/cle-audio`), kept in memory only (not exportable) and forgotten at
    logout. Never clear audio in IndexedDB: without a key, nothing is written (the audio stays in memory and goes to
    the server as before); a clear piece from before 14.3b2 is erased on loading."""
    source = source_js()
    debut = source.index("const paquetsGardes = (() => {")
    gardes = source[debut:source.index("\n})();\n", debut)]
    assert "s.put({ segment, numero, blob" not in gardes  # l'ancien morceau en clair
    assert "crypto.subtle.encrypt(" in gardes and "crypto.subtle.decrypt(" in gardes and '"AES-GCM"' in gardes
    assert "crypto.getRandomValues(new Uint8Array(12))" in gardes  # un vecteur neuf par morceau
    assert "additionalData" in gardes  # an encrypted piece cannot be moved in place of another
    debut = gardes.index("garder:")
    garder = gardes[debut:gardes.index("oublier:", debut)]
    assert garder.index("if (!cle) return;") < garder.index("s.put(")
    debut = source.index("function cleAudioPoste(")
    cle = source[debut:source.index("\n}\n", debut)]
    assert 'api("/auth/cle-audio")' in cle and '"raw"' in cle and "false" in cle  # non exportable
    assert "indexedDB" not in cle and "localStorage" not in cle and "sessionStorage" not in cle
    debut = source.index("function logout(")
    assert "cleAudio = null;" in source[debut:source.index("\n}\n", debut)]
    debut = gardes.index("async purgerAnciens(")
    assert "!m.chiffre" in gardes[debut:gardes.index("\n    },", debut)]


def test_live_notes_are_shown_while_recording_and_on_the_interrupted_banner():
    """Step 13.1d2: the AI's notes arrive with the answer to each chunk (and to the resume) and are shown under the
    recorder, the latest at the top; each point unfolds to show the sentence heard; the "interrupted" banner summarises
    them; they disappear when the report is ready."""
    source = source_js()
    debut = source.index("function recorderPane(")
    enregistreur = source[debut:source.index("\n}\n", debut)]
    assert "afficheurNotes.afficher(r.notes)" in enregistreur  # answer to the chunk: nothing else to ask for
    assert "afficherNotes(c.direct.notes" in enregistreur  # resume: the notes already taken come back
    assert enregistreur.index("e.liberer(); paquetsGardes.effacer(e.cid);") < enregistreur.index("afficherNotes([], true)")
    debut = source.index("function listeNotes(")
    liste = source[debut:source.index("\n}\n", debut)]
    assert "reverse()" in liste and '"details"' in liste and "n.citation" in liste and 'dir: "auto"' in liste
    for cle in ("notes.motif", "notes.symptome", "notes.antecedent", "notes.medicament", "notes.allergie",
                "notes.examen", "notes.decision"):
        assert f'tr("{cle}")' in source, cle
    debut = source.index("async function bandeauxDirect(")
    bandeaux = source[debut:source.index("\n}\n", debut)]
    assert "listeNotes(" in bandeaux and 'tr("notes.resume"' in bandeaux


def test_consent_is_a_short_sentence_below_the_recorder():
    """Step 11.2: the consent is no longer a big block at the top of "New consultation" but a legal sentence (provisional, to
    be approved by a lawyer) under "Start recording", with the patient's name below it.
    Step 12.4: only the recording needs it (the "Manual" mode records nothing and hides this block)."""
    source = source_js()
    debut = source.index("async function viewPatient(")
    corps = source[debut:source.index("\n}\n", debut)]
    panneau = corps[corps.index('tr("patient.nouvelle_consultation")'):corps.index("documentsPatient(p, docs)")]
    assert panneau.index("panes.manuel") < panneau.index("consentBloc") < panneau.index("ligneGo")
    assert 'consentBloc.hidden = key === "manuel"' in corps
    assert 'ligneGo.hidden = key === "manuel" || panes.rec.direct' in corps  # live listening: no "Generate"
    assert "phraseConsentement()" in corps  # text of the practice's country, given by the server (step 12.11)
    debut = source.index("function recorderPane(")
    enregistreur = source[debut:source.index("\n}\n", debut)]
    # Texts in the dictionaries since step 11.8c: the message points to the name written UNDER the recorder.
    assert 'tr("enreg.consent_avant")' in enregistreur
    assert "ci-dessous" in FR_TEXTES["enreg.consent_avant"] and "ci-dessus" not in FR_TEXTES["enreg.consent_avant"]
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    regle = re.search(r"\.consent\s*\{([^}]*)\}", css).group(1)
    assert "background" not in regle  # no more coloured block


def test_consent_pdf_is_created_before_the_microphone_starts():
    """Step 11.4: on the "Start" click, the consent PDF is created by the server BEFORE the microphone opens (failure = no
    recording), its id goes with the audio, and the consultation shows an icon to open it."""
    source = source_js()
    debut = source.index("function recorderPane(")
    enregistreur = source[debut:source.index("\n}\n", debut)]
    assert enregistreur.index("await liens.avantEnregistrement()") < enregistreur.index("getUserMedia")  # 17.5 : liens
    debut = source.index("async function viewPatient(")
    fiche = source[debut:source.index("\n}\n", debut)]
    assert "/consentements" in fiche and 'fd.append("consentement_id"' in fiche
    debut = source.index("async function viewConsultation(")
    consultation = source[debut:source.index("\n}\n", debut)]
    assert "c.consentement_id" in consultation and "ouvrirPdf(" in consultation


def test_phone_fields_ask_for_the_country():
    """Step 11.5: the country (country code) is chosen next to the number, for the patient as for the practice, and goes
    with the number; the file shows the readable form and flags an old number without a country code."""
    source = source_js()
    for fonction in ("function champsProfil(", "function formulairePatient("):
        debut = source.index(fonction)
        corps = source[debut:source.index("\n}\n", debut)]
        assert "champTelephone(" in corps and "tel.valeurs()" in corps, fonction
    debut = source.index("function champTelephone(")
    champ = source[debut:source.index("\n}\n", debut)]
    # Country names in the interface's language, provided by the browser since step 11.7 (test_langues).
    assert "telephone_pays" in champ and '["IL", 972]' in source and '["FR", 33]' in source
    assert source.count('type: "tel"') == 1 and 'type: "tel"' in champ  # no number entered without its country
    debut = source.index("function identitePatient(")  # header of the file (17.3)
    fiche = source[debut:source.index("\n}\n", debut)]
    assert "telephone_infos" in fiche and 'tr("patient.tel_a_verifier"' in fiche
    assert "pays à vérifier" in FR_TEXTES["patient.tel_a_verifier"]


def test_ai_preferences_live_in_jarvis_settings():
    """Step 7.6: the AI preferences are set from Jarvis's chat (⚙️ button), no longer in "My account"."""
    source = source_js()
    debut = source.index("async function viewSecurity(")
    assert "preferencesPanel()" not in source[debut:source.index("\n}\n", debut)]
    debut = source.index("function initJarvis(")
    jarvis = source[debut:source.index("\n}\n", debut)]
    assert "⚙️" in jarvis and "preferencesPanel()" in jarvis


def test_patient_form_has_the_permanent_record():
    """Step 7.2: a single form (creation and editing) with the permanent record; the consultation no longer has a
    "history" field (except an old report that contains one)."""
    source = source_js()
    debut = source.index("function formulairePatient(")
    formulaire = source[debut:source.index("\n}\n", debut)]
    for champ in ("sexe", "numero_identite", "allergies", "antecedents", "traitements_fond", "poids_kg", "taille_cm",
                  "groupe_sanguin", "medecin_traitant"):
        assert f"{champ}:" in formulaire, champ
    assert "numero_secu" not in source and "dossier.nir" not in source  # NIR removed (13.5c)
    assert 'textField("Antécédents", cr' not in source
    assert "cr.historique_medical && textField(" in source


def test_brand_leads_back_home():
    """Step 8.3: "MedScribe" (at the top left) is a link to the home screen."""
    source = source_js()
    debut = source.index("const marque = ")
    assert 'h("a", { class: "brand", href: "#/"' in source[debut:source.index("\n\n", debut)]



def test_jarvis_navigation_only_opens_app_pages():
    """Step 10.5: an address received from Jarvis is checked again (allow-list), even when built by the server."""
    source = source_js()
    assert "const pageAutorisee = " in source and "pageAutorisee(a.payload.hash)" in source


def test_dictation_defaults_are_safe():
    """Step 10.6: dictation fills the field without sending it (unless set otherwise), reading aloud turned off."""
    source = source_js()
    assert '"/copilot/transcrire"' in source and "if (reglagesVoix.envoiAuto) send();" in source
    assert 'lireReglage("ms_jarvis_envoi_auto")' in source and 'localStorage.getItem(cle) === "1"' in source


def _fonction(source: str, debut: str) -> str:
    i = source.index(debut)
    return source[i:source.index("\n}\n", i)]


def test_archives_home_welcomes_and_hides_the_list_until_a_search():
    """Step 16.3: the Archives home no longer has the Zikaron block or the list: a welcome message, a manual search for a
    patient, and the list appears only once something is typed."""
    source = source_js()
    corps = _fonction(source, "async function viewArchives(")
    assert 'tr("archives.bienvenue")' in corps
    assert "panneauZikaron()" not in corps.split("main.append(enTete(")[1].split("panneauExport")[0]
    assert "robotZikaron(" in corps  # the robot floats on every page of the archives
    assert "resultats.hidden = !mots.length" in corps  # nothing shown as long as the search is empty
    assert "archives.bienvenue" in FR_TEXTES and "zikaron.robot_ouvrir" in FR_TEXTES


def test_zikaron_robot_is_floating_bottom_right_with_its_own_head():
    """Step 16.3: floating robot at the bottom right, a different head from Jarvis (🤖), unrelated to it (a CSS class other
    than `jarvis-*`, a node other than `#jarvis-widget`)."""
    source = source_js()
    corps = _fonction(source, "function robotZikaron(")
    assert "zikaron-fab" in corps and "jarvis" not in corps.lower()
    assert "🤖" not in corps
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    regle = css[css.index(".zikaron-fab {"):]
    regle = regle[:regle.index("}")]
    assert "position: fixed" in regle and "bottom:" in regle and "inset-inline-end" in regle


def test_live_notes_never_go_backwards():
    """16.8: after "Resume", the answer to the resume (snapshot taken before the first note) arrived after that of the
    chunk that brought the note, and erased it: the preview never saw the notes come back (since 16.2). During a
    listening, notes are only added; only the start and the end of a listening reset them."""
    source = source_js()
    debut = source.index("const afficherNotes = (notes, remettre = false) => {")
    assert "notes.length <= nbNotes" in source[debut:debut + 200]
    assert source.count("afficherNotes([], true)") == 2 and source.count("afficherNotes([])") == 0
    # And what the preview had seen: file left during the listening then "Resume": the last chunks of the old (detached)
    # recorder carried the note; it went to its invisible panel. It goes to the panel shown.
    assert "afficheurNotes.cid === e.cid" in source and "enr === e && !e.fin && r && r.notes" not in source


def test_patient_page_is_tidy():
    """Step 17.3 ("messy file", "lots of lines that are useless"): no more "appointments" block (the calendar is enough);
    history and messages on their own page; photo in the header; an empty field is not shown (no more "not filled in");
    an allergy stays shown large."""
    source = source_js()

    def corps(signature):
        debut = source.index(signature)
        return source[debut:source.index("\n}\n", debut)]

    fiche = corps("async function viewPatient(")
    assert "/rdv/patient/" not in fiche and "rdvPatient" not in source
    assert "listeConsultations(" not in fiche and "messagesPatient(" not in fiche
    assert "liensFiche(p, messages, espace)" in fiche and "photoPatient(p, msg)" in fiche and "identitePatient(p)" in fiche
    liens = corps("function liensFiche(")
    assert '"historique"' in liens and '"messages"' in liens
    routeur = corps("async function route(")
    assert "viewHistoriquePatient(stage, +id)" in routeur and "viewMessagesPatient(stage, +id)" in routeur
    assert "if (!cases.length) return null;" in corps("function resumeDossier(")
    allergies = corps("function bandeauAllergies(")
    assert "return null;" in allergies and 'class: "allergies"' in allergies
    fr = json.loads((STATIC / "langues" / "fr.json").read_text(encoding="utf-8"))
    # Except on the PDFs ("pdf.*"): a prescription says clearly that a date of birth is missing.
    assert not [k for k, v in fr.items() if isinstance(v, str) and "non renseign" in v and not k.startswith("pdf.")]


def test_home_date_is_a_big_calendar_tile():
    """Step 17.6: the home screen date is no longer a small grey line under "Hello" but a calendar tile to the right of
    the title (weekday, large day number, month and year), read in full by a screen reader."""
    source = source_js()
    debut = source.index("async function viewAccueil(")
    accueil = source[debut:source.index("\n}\n", debut)]
    assert "majuscule(jour)" not in accueil and "vignetteDate()" in accueil
    debut = source.index("function vignetteDate(")
    vignette = source[debut:source.index("\n}\n", debut)]
    assert 'weekday: "long"' in vignette and 'day: "numeric"' in vignette and 'month: "long"' in vignette
    assert '"aria-label"' in vignette and 'role: "img"' in vignette
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    assert ".date-du-jour" in css and ".dj-num" in css


def test_useless_small_lines_are_gone_and_long_ones_shortened():
    """Step 17.7b (the owner: "make your recommendations" on docs/fine_print.md): 12 help lines removed, 26 shortened; the
    security or legal lines stay (shortened if needed)."""
    source = source_js()
    fr = json.loads((STATIC / "langues" / "fr.json").read_text(encoding="utf-8"))
    for cle in ("accueil.aucun_rdv_aide", "rdv.ou_decocher", "enreg.pret", "docs.tels_quels", "messagerie.choisir",
                "compte.photo_aide", "compte.ailleurs", "reglages.ailleurs", "apparence.aide", "langue.aide",
                "langue.en_cours"):
        assert cle not in fr and f'tr("{cle}")' not in source, cle
    assert 'lectureSeule ? [h("p", { class: "who" }, tr("compl.aucun"))] : []' in source  # in the archives only
    assert fr["consult.genere_par"] == "Brouillon rédigé par l'IA : vous restez responsable du contenu."
    assert fr["docs.consigne_relecture"] == "Comparez avec le PDF : l'IA peut se tromper."
    for cle in ("envoi.aide", "resultats.aide", "messagerie.reponse_note", "dossier.sms_aide", "patient.allergies_a_ranger"):
        assert fr[cle], cle  # 🔒 kept


def test_patient_name_of_a_task_is_never_cut_in_two():
    """18.3: in the home screen tasks, "סמאר ביטון" was shown as "סמאר" at the end of a line and "ביטון" below (inline
    link in a narrow column that breaks anywhere): the patient's link wraps as one block."""
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    regle = re.search(r"\.tache-txt \.who a\s*\{([^}]*)\}", css)
    assert regle and "inline-block" in regle.group(1)


def test_the_interface_is_split_into_scripts_all_loaded_by_the_page():
    """18.5b: app.js (4,444 lines) is split by screen into app/static/js. Each file is loaded by index.html (none
    forgotten, none twice), reads on its own, starts with "use strict" and stays a reasonable size; start-up last (it
    launches the page once everything else is defined)."""
    from tests.interface import scripts

    charges = scripts()
    assert sorted(charges) == sorted((STATIC / "js").glob("*.js")) and len(set(charges)) == len(charges)
    assert charges[0].name == "noyau.js" and charges[-1].name == "demarrage.js"
    assert not (STATIC / "app.js").exists()
    for chemin in charges:
        texte = chemin.read_text(encoding="utf-8")
        assert texte.startswith('"use strict";\n'), chemin.name
        esprima.parseScript(re.sub(r"catch\s*\{", "catch (_e) {", texte))
        assert texte.count("\n") <= 650, f"{chemin.name} : {texte.count(chr(10))} lignes, à découper"


def test_page_scrolls_back_to_the_top_when_the_screen_changes_but_not_on_a_refresh():
    """18.7 (seen on iPhone, 28/10): tapping a patient in a scrolled list opened their file already scrolled to the
    bottom. We scroll back up when the address changes; not when `route()` calls itself again on the same page (refresh
    every 2.5 s of a consultation, after an action): the doctor would lose their place."""
    source = source_js()
    debut = source.index("async function route(")
    routeur = source[debut:source.index("\n}\n", debut)]
    assert "if (location.hash !== dernierEcran) window.scrollTo(0, 0);" in routeur
    assert "dernierEcran = location.hash;" in routeur
    assert routeur.index("main.replaceChildren(") < routeur.index("window.scrollTo(0, 0)")
