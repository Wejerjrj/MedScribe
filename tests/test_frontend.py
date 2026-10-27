"""L'interface (app/static/js/*.js, chargés dans l'ordre de index.html) doit au moins être du JavaScript valide : une
erreur de syntaxe = page blanche."""

import json
import re
from pathlib import Path

import esprima

from tests.interface import source_js

STATIC = Path(__file__).parent.parent / "app" / "static"
# Textes français de l'interface (dictionnaire, étape 11.7).
FR_TEXTES = json.loads((STATIC / "langues" / "fr.json").read_text(encoding="utf-8"))


def test_app_js_is_valid_javascript():
    source = source_js()
    # esprima 4 s'arrête à ES2017 : « catch { » sans variable (ES2019, accepté par tous les navigateurs actuels)
    # est réécrit pour l'analyse uniquement.
    esprima.parseScript(re.sub(r"catch\s*\{", "catch (_e) {", source))


def test_no_html_injection_sinks_in_frontend():
    """Règle du projet : jamais d'insertion de HTML brut (risque d'injection de code via les données des patients).
    Tout passe par h() / textContent. On cherche les usages dans le code, pas les mentions dans les commentaires."""
    source = source_js()
    for dangereux in (".innerHTML", ".outerHTML", "insertAdjacentHTML", "document.write"):
        assert dangereux not in source, dangereux


def test_no_hardcoded_colors_in_javascript():
    """Les couleurs vivent dans style.css (variables, mode sombre) : une couleur écrite en dur dans app.js casse le
    mode sombre (c'était le cas du chat de Jarvis et du bandeau des allergies)."""
    source = source_js()
    assert re.findall(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?\b", source) == []


def test_logout_removes_jarvis_conversation():
    """Poste partagé au cabinet : le médecin suivant ne doit pas lire la conversation (et les patients) du précédent."""
    source = source_js()
    debut = source.index("function logout(")
    corps = source[debut:source.index("\n}\n", debut)]
    assert 'getElementById("jarvis-widget")' in corps and ".remove()" in corps
    # Étape 11.8a : une fenêtre de rendez-vous ouverte (nom du patient, motif) disparaît aussi (outil de captures :
    # parcours fenetre_rdv_hebreu puis connexion_arabe).
    assert 'querySelectorAll("dialog.fenetre").forEach((d) => d.remove())' in corps


def test_consent_is_the_patient_typing_their_full_name():
    """Étape 7.8 : plus de case à cocher ; le patient écrit son nom complet, identique au dossier, et cela conditionne
    l'enregistrement ET la génération du compte-rendu."""
    source = source_js()
    debut = source.index("async function viewPatient(")
    corps = source[debut:source.index("\n}\n", debut)]
    assert 'type: "checkbox"' not in corps
    assert "consentementValide(consent.value, p)" in corps
    assert "recorderPane(" in corps and "consentOk" in corps  # l'enregistrement ne démarre pas sans consentement
    # Étape 7.9 : le nom saisi part avec la demande (texte et audio), le serveur le vérifie et le journalise.
    assert "consentement: consent.value" in corps and 'fd.append("consentement", consent.value)' in corps
    debut = source.index("function consentementValide(")
    regle = source[debut:source.index("\n}\n", debut)]
    assert "p.prenom" in regle and "p.nom" in regle


def test_recorder_listens_live_when_the_browser_records_webm():
    """Étape 13.1b2 : en WebM (Chrome, Edge, Firefox), un paquet part toutes les 30 s à 32 kbit/s, numéroté, et
    « Terminer » envoie la fin avec le nombre de paquets ; sinon, un seul fichier comme avant. 18.7b : en MP4
    (Safari d'iPhone avant 18.4) aussi, les paquets portant le type du navigateur, jamais « webm » écrit en dur."""
    source = source_js()
    debut = source.index("function recorderPane(")
    enregistreur = source[debut:source.index("\n}\n", debut)]
    assert "const PAQUET_MS = 30000;" in source and "const DEBIT_AUDIO = 32000;" in source
    assert 'const enDirect = mime === "audio/webm" || mime === "audio/mp4";' in enregistreur
    assert '"audio/webm" })' not in source  # paquets en MP4 sur iPhone : le Blob prend le type de l'enregistreur
    assert '"paquet.webm"' not in enregistreur
    assert "audioBitsPerSecond: DEBIT_AUDIO" in enregistreur
    assert "/direct/paquets" in enregistreur and 'fd.append("numero"' in enregistreur
    assert "/direct/fin" in enregistreur and "paquets: e.numero" in enregistreur
    assert "onAudio(blob" in enregistreur  # l'ancien chemin reste pour les navigateurs sans WebM
    # Micro ouvert avant de créer la consultation : un micro refusé ne laisse pas de consultation « en cours ».
    assert enregistreur.index("getUserMedia") < enregistreur.index("direct.demarrer()")


def test_live_recording_survives_a_cut():
    """Étape 13.1c2 : chaque seconde enregistrée est gardée sur le poste (IndexedDB) jusqu'à l'accord du serveur ;
    micro coupé, réseau perdu, veille → alerte ; la fiche propose « Reprendre » (paquets gardés renvoyés AVANT ceux du
    nouvel enregistreur), « Terminer » ou « Relancer » ; un seul onglet par consultation ; écran allumé ; 1 h au plus."""
    source = source_js()
    debut = source.index("function recorderPane(")
    enregistreur = source[debut:source.index("\n}\n", debut)]
    assert 'indexedDB.open("medscribe-direct"' in source
    assert "paquetsGardes.garder(" in enregistreur and "paquetsGardes.oublier(" in enregistreur
    assert 'fd.append("segment", String(p.segment))' in enregistreur and 'fd.append("duree_ms"' in enregistreur
    assert "/direct/reprise" in enregistreur
    # Les paquets gardés passent en tête de la file, avant ceux du nouvel enregistreur.
    assert enregistreur.index("paquetsGardes.lister(") < enregistreur.index("await reprendre(e)")
    assert "navigator.locks" in source and "navigator.wakeLock" in source
    assert "const DUREE_MAX_S = 3600;" in source
    for cle in ("enreg.coupure_micro", "enreg.coupure_reseau", "enreg.coupure_veille", "enreg.limite_proche"):
        assert f'tr("{cle}"' in enregistreur, cle
    assert "bip()" in enregistreur  # alerte sonore aussi
    assert '"beforeunload"' in source  # onglet fermé pendant l'enregistrement : le navigateur demande confirmation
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
    """Étape 14.3b : l'audio gardé sur le poste (IndexedDB, chiffré depuis 14.3b2) n'y reste pas plus que nécessaire. Déconnexion
    voulue : s'il reste de l'audio pas encore envoyé, le médecin confirme, puis tout est effacé de ce poste ;
    déconnexion automatique (inactivité, session expirée) : gardé pour « Reprendre » après la reconnexion ; dans tous
    les cas, effacé au bout de 48 h (choix recommandé, fait pendant la nuit du 20 au 21/10, à confirmer)."""
    source = source_js()
    assert 'onclick: () => deconnexionVoulue()' in source and 'onclick: () => logout()' not in source
    debut = source.index("async function deconnexionVoulue(")
    voulue = source[debut:source.index("\n}\n", debut)]
    assert voulue.index("paquetsGardes.consultations()") < voulue.index('confirm(tr("direct.deconnexion_audio"))')
    assert voulue.index('confirm(tr("direct.deconnexion_audio"))') < voulue.index("paquetsGardes.toutEffacer()")
    assert voulue.index("paquetsGardes.toutEffacer()") < voulue.index("logout()")
    debut = source.index("function logout(")
    assert "toutEffacer" not in source[debut:source.index("\n}\n", debut)]  # inactivité : gardé pour la reprise
    assert "le: Date.now()" in source and "const AUDIO_GARDE_MAX_MS = 48 * 3600 * 1000;" in source
    assert "paquetsGardes.purgerAnciens();" in source  # au chargement de la page


def test_interrupted_banner_counts_the_audio_kept_on_this_computer():
    """Étape 14.3b3 (défaut vu en 14.3b2) : réseau coupé puis plantage, rien n'est arrivé au serveur ; le bandeau disait
    « interrompue après 0:00 d'enregistrement » alors que des secondes étaient gardées sur ce poste. La durée affichée
    = reçue par le serveur + gardée ici (durée de chaque morceau, lisible sans la clé)."""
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
    """Étape 14.3b2 : chaque seconde gardée sur le poste est chiffrée (AES-GCM, WebCrypto) avec la clé du médecin,
    donnée par le serveur au médecin connecté (`/auth/cle-audio`), gardée en mémoire seulement (non exportable) et
    oubliée à la déconnexion. Jamais d'audio en clair dans IndexedDB : sans clé, rien n'est écrit (l'audio reste en
    mémoire et part au serveur comme avant) ; un morceau en clair d'avant 14.3b2 est effacé au chargement."""
    source = source_js()
    debut = source.index("const paquetsGardes = (() => {")
    gardes = source[debut:source.index("\n})();\n", debut)]
    assert "s.put({ segment, numero, blob" not in gardes  # l'ancien morceau en clair
    assert "crypto.subtle.encrypt(" in gardes and "crypto.subtle.decrypt(" in gardes and '"AES-GCM"' in gardes
    assert "crypto.getRandomValues(new Uint8Array(12))" in gardes  # un vecteur neuf par morceau
    assert "additionalData" in gardes  # un morceau chiffré ne peut pas être déplacé à la place d'un autre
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
    """Étape 13.1d2 : les notes de l'IA arrivent avec la réponse de chaque paquet (et de la reprise) et s'affichent
    sous l'enregistreur, les dernières en haut ; chaque point se déplie pour montrer la phrase entendue ; le bandeau
    « interrompue » les résume ; elles disparaissent quand le compte-rendu est prêt."""
    source = source_js()
    debut = source.index("function recorderPane(")
    enregistreur = source[debut:source.index("\n}\n", debut)]
    assert "afficheurNotes.afficher(r.notes)" in enregistreur  # réponse du paquet : rien d'autre à demander
    assert "afficherNotes(c.direct.notes" in enregistreur  # reprise : les notes déjà prises reviennent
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
    """Étape 11.2 : le consentement n'est plus un gros bloc en tête de « Nouvelle consultation » mais une phrase
    juridique (provisoire, à valider par un avocat) sous « Démarrer l'enregistrement », avec le nom du patient dessous.
    Étape 12.4 : seul l'enregistrement en a besoin (le mode « Manuel » n'enregistre rien et cache ce bloc)."""
    source = source_js()
    debut = source.index("async function viewPatient(")
    corps = source[debut:source.index("\n}\n", debut)]
    panneau = corps[corps.index('tr("patient.nouvelle_consultation")'):corps.index("documentsPatient(p, docs)")]
    assert panneau.index("panes.manuel") < panneau.index("consentBloc") < panneau.index("ligneGo")
    assert 'consentBloc.hidden = key === "manuel"' in corps
    assert 'ligneGo.hidden = key === "manuel" || panes.rec.direct' in corps  # écoute en direct : pas de « Générer »
    assert "phraseConsentement()" in corps  # texte du pays du cabinet, donné par le serveur (étape 12.11)
    debut = source.index("function recorderPane(")
    enregistreur = source[debut:source.index("\n}\n", debut)]
    # Textes dans les dictionnaires depuis l'étape 11.8c : le message renvoie au nom écrit SOUS l'enregistreur.
    assert 'tr("enreg.consent_avant")' in enregistreur
    assert "ci-dessous" in FR_TEXTES["enreg.consent_avant"] and "ci-dessus" not in FR_TEXTES["enreg.consent_avant"]
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    regle = re.search(r"\.consent\s*\{([^}]*)\}", css).group(1)
    assert "background" not in regle  # plus de bloc coloré


def test_consent_pdf_is_created_before_the_microphone_starts():
    """Étape 11.4 : au clic « Démarrer », le PDF de consentement est créé par le serveur AVANT d'ouvrir le micro (échec
    = pas d'enregistrement), son identifiant part avec l'audio, et la consultation affiche une icône pour l'ouvrir."""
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
    """Étape 11.5 : le pays (indicatif) est choisi à côté du numéro, pour le patient comme pour le cabinet, et part
    avec le numéro ; la fiche affiche la forme lisible et signale un ancien numéro sans indicatif."""
    source = source_js()
    for fonction in ("function champsProfil(", "function formulairePatient("):
        debut = source.index(fonction)
        corps = source[debut:source.index("\n}\n", debut)]
        assert "champTelephone(" in corps and "tel.valeurs()" in corps, fonction
    debut = source.index("function champTelephone(")
    champ = source[debut:source.index("\n}\n", debut)]
    # Noms des pays dans la langue de l'interface, fournis par le navigateur depuis l'étape 11.7 (test_langues).
    assert "telephone_pays" in champ and '["IL", 972]' in source and '["FR", 33]' in source
    assert source.count('type: "tel"') == 1 and 'type: "tel"' in champ  # aucun numéro saisi sans son pays
    debut = source.index("function identitePatient(")  # en-tête de la fiche (17.3)
    fiche = source[debut:source.index("\n}\n", debut)]
    assert "telephone_infos" in fiche and 'tr("patient.tel_a_verifier"' in fiche
    assert "pays à vérifier" in FR_TEXTES["patient.tel_a_verifier"]


def test_ai_preferences_live_in_jarvis_settings():
    """Étape 7.6 : les préférences de l'IA se règlent depuis le chat de Jarvis (bouton ⚙️), plus dans « Mon compte »."""
    source = source_js()
    debut = source.index("async function viewSecurity(")
    assert "preferencesPanel()" not in source[debut:source.index("\n}\n", debut)]
    debut = source.index("function initJarvis(")
    jarvis = source[debut:source.index("\n}\n", debut)]
    assert "⚙️" in jarvis and "preferencesPanel()" in jarvis


def test_patient_form_has_the_permanent_record():
    """Étape 7.2 : un seul formulaire (création et modification) avec le dossier permanent ; la consultation n'a plus
    de champ « antécédents » (sauf ancien compte-rendu qui en contient un)."""
    source = source_js()
    debut = source.index("function formulairePatient(")
    formulaire = source[debut:source.index("\n}\n", debut)]
    for champ in ("sexe", "numero_identite", "allergies", "antecedents", "traitements_fond", "poids_kg", "taille_cm",
                  "groupe_sanguin", "medecin_traitant"):
        assert f"{champ}:" in formulaire, champ
    assert "numero_secu" not in source and "dossier.nir" not in source  # NIR retiré (13.5c)
    assert 'textField("Antécédents", cr' not in source
    assert "cr.historique_medical && textField(" in source


def test_brand_leads_back_home():
    """Étape 8.3 : « MedScribe » (en haut à gauche) est un lien vers l'accueil."""
    source = source_js()
    debut = source.index("const marque = ")
    assert 'h("a", { class: "brand", href: "#/"' in source[debut:source.index("\n\n", debut)]



def test_jarvis_navigation_only_opens_app_pages():
    """Étape 10.5 : une adresse reçue de Jarvis est revérifiée (liste blanche), même construite par le serveur."""
    source = source_js()
    assert "const pageAutorisee = " in source and "pageAutorisee(a.payload.hash)" in source


def test_dictation_defaults_are_safe():
    """Étape 10.6 : la dictée remplit le champ sans l'envoyer (sauf réglage), lecture à voix haute désactivée."""
    source = source_js()
    assert '"/copilot/transcrire"' in source and "if (reglagesVoix.envoiAuto) send();" in source
    assert 'lireReglage("ms_jarvis_envoi_auto")' in source and 'localStorage.getItem(cle) === "1"' in source


def _fonction(source: str, debut: str) -> str:
    i = source.index(debut)
    return source[i:source.index("\n}\n", i)]


def test_archives_home_welcomes_and_hides_the_list_until_a_search():
    """Étape 16.3 : l'accueil des Archives n'a plus le bloc Zikaron ni la liste : un message de bienvenue, une recherche
    manuelle d'un patient, et la liste n'apparaît qu'une fois quelque chose tapé."""
    source = source_js()
    corps = _fonction(source, "async function viewArchives(")
    assert 'tr("archives.bienvenue")' in corps
    assert "panneauZikaron()" not in corps.split("main.append(enTete(")[1].split("panneauExport")[0]
    assert "robotZikaron(" in corps  # le robot flotte sur toutes les pages des archives
    assert "resultats.hidden = !mots.length" in corps  # rien d'affiché tant que la recherche est vide
    assert "archives.bienvenue" in FR_TEXTES and "zikaron.robot_ouvrir" in FR_TEXTES


def test_zikaron_robot_is_floating_bottom_right_with_its_own_head():
    """Étape 16.3 : robot flottant en bas à droite, tête différente de Jarvis (🤖), sans lien avec lui (autre classe CSS
    que `jarvis-*`, autre nœud que `#jarvis-widget`)."""
    source = source_js()
    corps = _fonction(source, "function robotZikaron(")
    assert "zikaron-fab" in corps and "jarvis" not in corps.lower()
    assert "🤖" not in corps
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    regle = css[css.index(".zikaron-fab {"):]
    regle = regle[:regle.index("}")]
    assert "position: fixed" in regle and "bottom:" in regle and "inset-inline-end" in regle


def test_live_notes_never_go_backwards():
    """16.8 : après « Reprendre », la réponse de la reprise (photo prise avant la première note) arrivait après celle du
    paquet qui apportait la note, et l'effaçait : l'aperçu ne voyait jamais les notes revenir (depuis 16.2). Pendant
    une écoute, les notes ne font que s'ajouter ; seuls le début d'une écoute et la fin les remettent à zéro."""
    source = source_js()
    debut = source.index("const afficherNotes = (notes, remettre = false) => {")
    assert "notes.length <= nbNotes" in source[debut:debut + 200]
    assert source.count("afficherNotes([], true)") == 2 and source.count("afficherNotes([])") == 0
    # Et ce qu'avait vu l'aperçu : fiche quittée pendant l'écoute puis « Reprendre » : les derniers paquets de l'ancien
    # enregistreur (détaché) portaient la note ; elle allait à son panneau invisible. Elle va au panneau affiché.
    assert "afficheurNotes.cid === e.cid" in source and "enr === e && !e.fin && r && r.notes" not in source


def test_patient_page_is_tidy():
    """Étape 17.3 (« fiche en désordre », « plein de lignes qui ne servent à rien ») : plus de bloc « rendez-vous »
    (l'agenda suffit) ; historique et messages sur leur propre page ; photo dans l'en-tête ; une case vide ne
    s'affiche pas (plus aucun « non renseigné ») ; une allergie, elle, reste en grand."""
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
    # Sauf sur les PDF (« pdf.* ») : une ordonnance dit clairement qu'une date de naissance manque.
    assert not [k for k, v in fr.items() if isinstance(v, str) and "non renseign" in v and not k.startswith("pdf.")]


def test_home_date_is_a_big_calendar_tile():
    """Étape 17.6 : la date de l'accueil n'est plus une petite ligne grise sous « Bonjour » mais une vignette de
    calendrier à droite du titre (jour de la semaine, grand chiffre du jour, mois et année), lue en entier par un
    lecteur d'écran."""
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
    """Étape 17.7b (le propriétaire : « fais tes recommandations » sur docs/petites_lignes_fr.md) : 12 lignes d'aide
    enlevées, 26 raccourcies ; les lignes de sécurité ou de droit restent (raccourcies au besoin)."""
    source = source_js()
    fr = json.loads((STATIC / "langues" / "fr.json").read_text(encoding="utf-8"))
    for cle in ("accueil.aucun_rdv_aide", "rdv.ou_decocher", "enreg.pret", "docs.tels_quels", "messagerie.choisir",
                "compte.photo_aide", "compte.ailleurs", "reglages.ailleurs", "apparence.aide", "langue.aide",
                "langue.en_cours"):
        assert cle not in fr and f'tr("{cle}")' not in source, cle
    assert 'lectureSeule ? [h("p", { class: "who" }, tr("compl.aucun"))] : []' in source  # aux archives seulement
    assert fr["consult.genere_par"] == "Brouillon rédigé par l'IA : vous restez responsable du contenu."
    assert fr["docs.consigne_relecture"] == "Comparez avec le PDF : l'IA peut se tromper."
    for cle in ("envoi.aide", "resultats.aide", "messagerie.reponse_note", "dossier.sms_aide", "patient.allergies_a_ranger"):
        assert fr[cle], cle  # 🔒 gardées


def test_patient_name_of_a_task_is_never_cut_in_two():
    """18.3 : dans les tâches de l'accueil, « סמאר ביטון » s'affichait « סמאר » en fin de ligne et « ביטון » dessous
    (lien en ligne dans une colonne étroite qui coupe n'importe où) : le lien du patient passe à la ligne d'un bloc."""
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    regle = re.search(r"\.tache-txt \.who a\s*\{([^}]*)\}", css)
    assert regle and "inline-block" in regle.group(1)


def test_the_interface_is_split_into_scripts_all_loaded_by_the_page():
    """18.5b : app.js (4 444 lignes) est découpé par écran dans app/static/js. Chaque fichier est chargé par index.html
    (aucun oublié, aucun en double), se lit seul, commence par "use strict" et reste de taille raisonnable ; démarrage
    en dernier (il lance la page quand tout le reste est défini)."""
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
    """18.7 (vu sur iPhone, 28/10) : toucher un patient dans une liste défilée ouvrait sa fiche déjà défilée en bas.
    On remonte quand l'adresse change ; pas quand `route()` se rappelle sur la même page (rafraîchissement toutes les
    2,5 s d'une consultation, après une action) : le médecin perdrait sa place."""
    source = source_js()
    debut = source.index("async function route(")
    routeur = source[debut:source.index("\n}\n", debut)]
    assert "if (location.hash !== dernierEcran) window.scrollTo(0, 0);" in routeur
    assert "dernierEcran = location.hash;" in routeur
    assert routeur.index("main.replaceChildren(") < routeur.index("window.scrollTo(0, 0)")
