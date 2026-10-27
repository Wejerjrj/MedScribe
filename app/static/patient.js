// Espace patient (étape 17.9d) : le patient lit SON dossier en lecture seule, écrit à son médecin, interroge Jarvis.
// Sans dépendance, jamais d'insertion de HTML (tout passe par h() / textContent). La session ne vit que dans
// l'onglet (sessionStorage) et se ferme après 10 minutes sans geste ; le jeton est court (30 min) et renouvelé par l'usage.
"use strict";

(function () {
  const LANGUES = { he: "עברית", ar: "العربية", ru: "Русский", en: "English", fr: "Français", es: "Español" };
  const DROITE_A_GAUCHE = ["he", "ar"];
  const lien = decodeURIComponent(location.pathname.split("/").filter(Boolean).pop() || "");
  const CLE_SESSION = "medscribe_espace_" + lien;
  const INACTIVITE_MS = 10 * 60 * 1000;
  const RENOUVELER_SOUS_MS = 15 * 60 * 1000;
  const racine = document.getElementById("page");
  let textes = {};
  let langue = "he";
  let etat = null; // réponse publique du lien (médecin, canaux, couleurs)
  let session = null; // { token, expire }
  let donnees = null; // dossier complet (GET /api/patient/dossier)
  let onglet = "accueil";
  let connexion = { canal: null, envoye: false, codeDemo: null, erreur: null, info: null, attente: false };
  let demande = null; // formulaire « écrire à mon médecin » ouvert : { section } ou null
  let notice = null; // { texte, genre }
  let discussion = null; // échanges avec Jarvis (chargés à l'ouverture de l'onglet)
  let attenteJarvis = false;
  let minuterie = null;
  let renouvellement = false;

  function tr(cle, vars = {}) {
    let texte = textes[cle];
    if (texte == null) return cle;
    if (typeof texte === "object") texte = texte[new Intl.PluralRules(langue).select(vars.n)] || texte.other;
    return texte.replace(/\{(\w+)\}/g, (tout, nom) => (nom in vars ? String(vars[nom]) : tout));
  }

  function h(tag, attrs = {}, ...enfants) {
    const el = document.createElement(tag);
    for (const [nom, valeur] of Object.entries(attrs)) {
      if (nom.startsWith("on")) el.addEventListener(nom.slice(2), valeur);
      else if (valeur !== false && valeur != null) el.setAttribute(nom, valeur === true ? "" : String(valeur));
    }
    for (const enfant of enfants.flat(Infinity)) {
      if (enfant != null && enfant !== false) el.append(enfant instanceof Node ? enfant : document.createTextNode(String(enfant)));
    }
    return el;
  }

  // ---------- Session (dans l'onglet seulement) ----------

  function lireSession() {
    try {
      const s = JSON.parse(sessionStorage.getItem(CLE_SESSION) || "null");
      return s && s.token && s.expire > Date.now() ? s : null;
    } catch (_e) {
      return null;
    }
  }

  function garderSession(s) {
    session = s;
    try {
      if (s) sessionStorage.setItem(CLE_SESSION, JSON.stringify(s));
      else sessionStorage.removeItem(CLE_SESSION);
    } catch (_e) { /* navigation privée : la session vit alors en mémoire */ }
  }

  function surveillerInactivite() {
    clearTimeout(minuterie);
    if (session) minuterie = setTimeout(() => fermerSession(false), INACTIVITE_MS);
  }

  function fermerSession(expiree) {
    garderSession(null);
    clearTimeout(minuterie);
    donnees = null;
    discussion = null;
    demande = null;
    onglet = "accueil";
    connexion = { canal: connexion.canal, envoye: false, codeDemo: null, erreur: expiree ? tr("serveur.espace_session_invalide") : null, info: null, attente: false };
    dessiner();
  }

  async function api(chemin, options = {}) {
    const entetes = { "Accept-Language": langue };
    if (options.corps) entetes["Content-Type"] = "application/json";
    if (options.auth !== false && session) entetes.Authorization = "Bearer " + session.token;
    let r;
    try {
      r = await fetch(chemin, {
        method: options.methode || "GET", headers: entetes, cache: "no-store",
        body: options.corps ? JSON.stringify(options.corps) : undefined,
      });
    } catch (_e) {
      return { ok: false, statut: 0, corps: { detail: tr("espace.erreur") } };
    }
    let corps = {};
    if (options.blob && r.ok) corps = await r.blob();
    else { try { corps = await r.json(); } catch (_e) { /* réponse vide */ } }
    if (r.status === 401 && session && options.auth !== false) fermerSession(true);
    else if (r.ok && session && options.auth !== false) {
      surveillerInactivite();
      if (session.expire - Date.now() < RENOUVELER_SOUS_MS) renouveler();
    }
    return { ok: r.ok, statut: r.status, corps };
  }

  async function renouveler() {
    if (renouvellement) return;
    renouvellement = true;
    const r = await api("/api/patient/session", { methode: "POST" });
    renouvellement = false;
    if (r.ok) garderSession({ token: r.corps.token, expire: Date.now() + r.corps.expire_dans * 1000 });
  }

  // ---------- Langue, couleurs, dates ----------

  async function choisirLangue(code) {
    langue = code in LANGUES ? code : "he";
    try {
      const r = await fetch(`/static/langues/${langue}.json`);
      textes = r.ok ? await r.json() : {};
    } catch (_e) {
      textes = {};
    }
    document.documentElement.lang = langue;
    document.documentElement.dir = DROITE_A_GAUCHE.includes(langue) ? "rtl" : "ltr";
    document.title = tr("espace.titre") + " · MedScribe";
  }

  // La couleur du cabinet, moitié claire ou sombre selon l'appareil. Par le CSSOM : la CSP refuse un attribut style.
  function poserCouleurs(couleurs) {
    if (!couleurs) return;
    const theme = matchMedia("(prefers-color-scheme: dark)").matches ? "sombre" : "clair";
    for (const [cle, valeur] of Object.entries(couleurs[theme] || {})) {
      document.documentElement.style.setProperty("--" + cle, valeur);
    }
  }

  function fuseau() {
    return donnees && donnees.medecin && donnees.medecin.fuseau ? donnees.medecin.fuseau : undefined;
  }

  function dateLisible(iso) {
    if (!iso) return "";
    try {
      return new Intl.DateTimeFormat(langue, { day: "numeric", month: "long", year: "numeric", timeZone: fuseau() }).format(new Date(iso));
    } catch (_e) {
      return String(iso).slice(0, 10);
    }
  }

  function heureLisible(iso) {
    try {
      return new Intl.DateTimeFormat(langue, { hour: "2-digit", minute: "2-digit", timeZone: fuseau() }).format(new Date(iso));
    } catch (_e) {
      return String(iso).slice(11, 16);
    }
  }

  function dateNaissance(valeur) {
    return valeur ? dateLisible(valeur + "T12:00:00") : null;
  }

  // ---------- Éléments communs ----------

  function message(texte, genre) {
    return h("p", { class: "message " + genre, role: genre === "erreur" ? "alert" : "status" }, texte);
  }

  function enTete() {
    const choix = h("select", {
      class: "choix-langue", "aria-label": tr("espace.titre"),
      onchange: async (e) => { await choisirLangue(e.target.value); dessiner(); },
    }, Object.entries(LANGUES).map(([code, nom]) => h("option", { value: code, selected: code === langue }, nom)));
    const actions = [choix];
    if (session) {
      actions.push(h("button", { type: "button", class: "secondaire", onclick: sortir }, tr("espace.deconnexion")));
    }
    return h("div", { class: "haut" }, h("p", { class: "marque" }, "MedScribe"), h("div", { class: "actions" }, actions));
  }

  function afficher(...enfants) {
    // replaceChildren() écrirait « null » pour un élément absent : on ne garde que les vrais.
    racine.replaceChildren(enTete(), ...enfants.flat().filter((e) => e != null && e !== false));
  }

  function fermee(texte) {
    afficher(h("h1", {}, tr("espace.titre")), message(texte, "erreur"));
  }

  function champ(etiquette, valeur) {
    // <bdi> : un numéro, une adresse en lettres latines ou un texte du dossier gardent leur sens dans une page en hébreu,
    // sans changer le côté où le paragraphe est aligné.
    return [h("p", { class: "etiquette" }, etiquette), h("p", { class: "valeur" }, h("bdi", {}, valeur || tr("espace.non_renseigne")))];
  }

  // ---------- Connexion ----------

  function ecranConnexion() {
    const canaux = etat.canaux || [];
    if (!connexion.canal && canaux.length) connexion.canal = canaux[0].canal;
    const intro = [h("h1", {}, tr("espace.titre")), h("p", {}, tr("espace.connexion_intro", { medecin: etat.medecin }))];
    if (!canaux.length) {
      afficher(intro, message(tr("espace.sans_canal"), "erreur"));
      return;
    }
    const numero = h("input", {
      id: "numero", name: "numero", inputmode: "numeric", autocomplete: "off", maxlength: "12", dir: "ltr",
      required: true, class: "libre",
    });
    const code = h("input", {
      id: "code", name: "code", inputmode: "numeric", autocomplete: "one-time-code", maxlength: "6", dir: "ltr",
      required: true, class: "code",
    });
    const libelles = { sms: (masque) => tr("espace.canal_sms", { masque }), email: (masque) => tr("espace.canal_email", { masque }) };
    const choix = canaux.length > 1 ? h("fieldset", { class: "canal" }, h("legend", {}, tr("espace.canal_titre")),
      canaux.map((c) => h("label", {}, h("input", {
        type: "radio", name: "canal", value: c.canal, checked: c.canal === connexion.canal,
        onchange: () => { connexion.canal = c.canal; },
      }), libelles[c.canal](c.masque)))) : h("p", { class: "doux" }, libelles[canaux[0].canal](canaux[0].masque));
    const envoyer = h("button", { type: "button", disabled: connexion.attente, onclick: demanderCode },
      connexion.envoye ? tr("espace.renvoyer") : tr("espace.envoyer_code"));
    const entrer = h("button", { type: "submit", disabled: connexion.attente }, connexion.attente ? tr("espace.connexion_en_cours") : tr("espace.se_connecter"));
    const formulaire = connexion.envoye ? h("form", {
      novalidate: true,
      onsubmit: (e) => { e.preventDefault(); seConnecter(numero, code); },
    }, h("label", { for: "numero" }, tr("espace.numero")), numero, h("label", { for: "code" }, tr("espace.code")), code, entrer) : null;
    afficher(intro, choix, envoyer,
      connexion.info ? message(connexion.info, "reussi") : null,
      connexion.codeDemo ? message(tr("espace.code_demo", { code: connexion.codeDemo }), "info") : null,
      connexion.erreur ? message(connexion.erreur, "erreur") : null,
      formulaire, h("p", { class: "doux" }, tr("espace.confidentiel")));
    if (connexion.envoye) numero.focus();
  }

  async function demanderCode() {
    connexion = { ...connexion, erreur: null, info: null, attente: true };
    dessiner();
    const r = await api(`/api/public/patient/${encodeURIComponent(lien)}/code`, { methode: "POST", corps: { canal: connexion.canal }, auth: false });
    if (r.ok) {
      connexion = { ...connexion, envoye: true, attente: false, codeDemo: r.corps.code_demo || null,
        info: tr("espace.code_envoye", { minutes: r.corps.minutes }) };
    } else {
      connexion = { ...connexion, attente: false, erreur: r.corps.detail || tr("espace.erreur") };
      if (r.statut === 410) etat = { ...etat, etat: r.corps.code === "serveur.espace_bloque" ? "bloque" : "revoque" };
    }
    dessiner();
  }

  async function seConnecter(numero, code) {
    if (!numero.value.trim() || !code.value.trim()) { (numero.value.trim() ? code : numero).focus(); return; }
    connexion = { ...connexion, erreur: null, info: null, attente: true };
    dessiner();
    const r = await api(`/api/public/patient/${encodeURIComponent(lien)}/connexion`, {
      methode: "POST", corps: { numero_identite: numero.value.trim(), code: code.value.trim() }, auth: false,
    });
    if (r.ok) {
      garderSession({ token: r.corps.token, expire: Date.now() + r.corps.expire_dans * 1000 });
      connexion = { canal: connexion.canal, envoye: false, codeDemo: null, erreur: null, info: null, attente: false };
      surveillerInactivite();
      await chargerDossier();
      return;
    }
    connexion = { ...connexion, attente: false, erreur: r.statut === 429 ? tr("espace.trop") : (r.corps.detail || tr("espace.erreur")) };
    if (r.statut === 410) etat = { ...etat, etat: r.corps.code === "serveur.espace_bloque" ? "bloque" : "revoque" };
    else if (r.corps.code === "serveur.espace_code_perdu") connexion.envoye = false;
    dessiner();
  }

  async function sortir() {
    await api("/api/patient/deconnexion", { methode: "POST" });
    garderSession(null);
    clearTimeout(minuterie);
    donnees = null;
    discussion = null;
    connexion = { canal: connexion.canal, envoye: false, codeDemo: null, erreur: null, info: null, attente: false };
    dessiner();
  }

  // ---------- Espace ----------

  async function chargerDossier() {
    const r = await api("/api/patient/dossier");
    if (r.ok) donnees = r.corps;
    else if (session) { notice = { texte: r.corps.detail || tr("espace.erreur"), genre: "erreur" }; }
    dessiner();
  }

  function navigation() {
    const onglets = [
      ["accueil", tr("espace.nav_accueil")], ["dossier", tr("espace.nav_dossier")],
      ["consultations", tr("espace.nav_consultations")], ["documents", tr("espace.nav_documents")],
      ["assistant", tr("espace.nav_assistant")],
    ];
    return h("nav", { class: "onglets" }, onglets.map(([code, nom]) => h("button", {
      type: "button", "aria-pressed": code === onglet ? "true" : "false",
      onclick: () => { onglet = code; demande = null; notice = null; if (code === "assistant" && !discussion) chargerDiscussion(); dessiner(); },
    }, nom)));
  }

  function ecranEspace() {
    if (!donnees) { afficher(h("p", {}, tr("espace.chargement"))); return; }
    const vues = { accueil: vueAccueil, dossier: vueDossier, consultations: vueConsultations, documents: vueDocuments, assistant: vueAssistant };
    afficher(
      h("h1", {}, tr("espace.bonjour", { prenom: donnees.patient.prenom })),
      h("p", { class: "doux" }, tr("espace.votre_medecin", { medecin: donnees.medecin.nom })),
      navigation(), notice ? message(notice.texte, notice.genre) : null,
      h("section", { class: "vue" }, vues[onglet]()),
    );
  }

  function statutDemande(d) {
    const noms = { envoyee: tr("espace.statut_envoyee"), lue: tr("espace.statut_lue"), traitee: tr("espace.statut_traitee") };
    return h("span", { class: "chip " + d.statut }, noms[d.statut] || d.statut);
  }

  function sectionsDemande() {
    return [
      ["identite", tr("espace.section_identite")], ["dossier", tr("espace.section_dossier")],
      ["consultation", tr("espace.section_consultation")], ["ordonnance", tr("espace.section_ordonnance")],
      ["document", tr("espace.section_document")], ["rendez_vous", tr("espace.section_rendez_vous")],
      ["autre", tr("espace.section_autre")],
    ];
  }

  function formulaireDemande() {
    const genre = h("select", { id: "genre" }, [
      ["modification", tr("espace.genre_modification")], ["question", tr("espace.genre_question")], ["autre", tr("espace.genre_autre")],
    ].map(([code, nom]) => h("option", { value: code }, nom)));
    const section = h("select", { id: "section" }, sectionsDemande().map(([code, nom]) =>
      h("option", { value: code, selected: code === demande.section }, nom)));
    const texte = h("textarea", { id: "texte-demande", maxlength: "2000", required: true, dir: "auto" });
    const envoyer = h("button", { type: "submit" }, tr("espace.demande_envoyer"));
    return h("form", {
      class: "bloc", novalidate: true,
      onsubmit: async (e) => {
        e.preventDefault();
        if (!texte.value.trim()) { texte.focus(); return; }
        envoyer.disabled = true;
        const r = await api("/api/patient/demandes", { methode: "POST", corps: { genre: genre.value, section: section.value, texte: texte.value } });
        if (r.ok) { demande = null; notice = { texte: tr("espace.demande_ok"), genre: "reussi" }; await chargerDossier(); return; }
        notice = { texte: r.corps.detail || tr("espace.erreur"), genre: "erreur" };
        envoyer.disabled = false;
        dessiner();
      },
    }, h("h3", {}, tr("espace.demande_titre")),
    h("label", { for: "genre" }, tr("espace.demande_genre")), genre,
    h("label", { for: "section" }, tr("espace.demande_section")), section,
    h("label", { for: "texte-demande" }, tr("espace.demande_texte")), texte,
    h("p", { class: "doux" }, tr("espace.demande_aide")),
    envoyer, h("button", { type: "button", class: "secondaire", onclick: () => { demande = null; dessiner(); } }, tr("espace.annuler")));
  }

  function boutonEcrire(section) {
    return h("button", {
      type: "button", class: section === "autre" ? "" : "secondaire",
      onclick: () => {
        demande = { section };
        notice = null;
        dessiner();
        const zone = document.getElementById("texte-demande");
        if (zone) zone.focus();
      },
    }, section === "autre" ? tr("espace.ecrire") : tr("espace.demander_modification"));
  }

  function vueAccueil() {
    const d = donnees;
    const prochain = d.rendez_vous[0];
    const derniere = d.consultations[0];
    return [
      h("p", { class: "doux" }, tr("espace.lecture_seule")),
      h("div", { class: "cote-a-cote" },
        h("div", { class: "bloc" }, h("h3", {}, tr("espace.prochain_rdv")),
          prochain ? h("p", { class: "valeur" }, tr("espace.rdv_ligne", { date: dateLisible(prochain.debut), heure: heureLisible(prochain.debut) }))
            : h("p", { class: "valeur" }, tr("espace.aucun_rdv"))),
        h("div", { class: "bloc" }, h("h3", {}, tr("espace.derniere_consultation")),
          derniere ? [h("p", { class: "valeur" }, dateLisible(derniere.date), " — ", h("bdi", {}, derniere.motif)),
            h("button", { type: "button", class: "secondaire", onclick: () => { onglet = "consultations"; dessiner(); } }, tr("espace.voir"))]
            : h("p", { class: "valeur" }, tr("espace.aucune_consultation")))),
      demande ? formulaireDemande() : boutonEcrire("autre"),
      h("h2", {}, tr("espace.mes_demandes")),
      d.demandes.length ? h("ul", { class: "liste" }, d.demandes.map((x) => h("li", {},
        h("div", { class: "ligne" }, h("span", { class: "doux" }, dateLisible(x.created_at)), statutDemande(x)),
        h("p", { class: "valeur" }, h("bdi", {}, x.texte))))) : h("p", { class: "doux" }, tr("espace.aucune_demande")),
    ];
  }

  function vueDossier() {
    const p = donnees.patient;
    const m = donnees.medecin;
    const sexes = { F: tr("sexe.femme"), M: tr("sexe.homme") };
    const caisses = { clalit: tr("caisse.clalit"), maccabi: tr("caisse.maccabi"), meuhedet: tr("caisse.meuhedet"), leumit: tr("caisse.leumit") };
    const poids = p.poids_kg != null ? tr("dossier.kg", { n: p.poids_kg }) : null;
    const taille = p.taille_cm != null ? tr("dossier.cm", { n: p.taille_cm }) : null;
    return [
      h("h2", {}, tr("espace.dossier_titre")),
      demande ? formulaireDemande() : null,
      h("div", { class: "bloc" }, h("h3", {}, tr("dossier.identite")), h("div", { class: "grille" },
        champ(tr("dossier.nom"), p.nom), champ(tr("dossier.prenom"), p.prenom), champ(tr("dossier.naissance"), dateNaissance(p.date_naissance)),
        champ(tr("dossier.sexe"), sexes[p.sexe]), champ(tr("dossier.tz"), p.numero_identite), champ(tr("dossier.caisse"), caisses[p.caisse_maladie]),
        champ(tr("dossier.telephone"), p.telephone), champ(tr("dossier.adresse"), p.adresse)),
      boutonEcrire("identite")),
      h("div", { class: "bloc" }, h("h3", {}, tr("dossier.medical")),
        champ(tr("dossier.allergies"), p.allergies), champ(tr("dossier.antecedents"), p.antecedents),
        champ(tr("dossier.traitements"), p.traitements_fond),
        h("div", { class: "grille" }, champ(tr("dossier.poids"), poids), champ(tr("dossier.taille"), taille),
          champ(tr("dossier.groupe"), p.groupe_sanguin), champ(tr("dossier.medecin_traitant"), p.medecin_traitant)),
      boutonEcrire("dossier")),
      h("div", { class: "bloc" }, h("h3", {}, tr("espace.mon_medecin")),
        champ(tr("espace.mon_medecin"), `${m.nom} — ${m.specialite || ""}`), champ(tr("dossier.telephone"), m.telephone),
        champ(tr("dossier.adresse"), m.adresse)),
    ];
  }

  function listeTextes(valeurs) {
    return valeurs && valeurs.length ? h("ul", {}, valeurs.map((v) => h("li", {}, h("bdi", {}, v)))) : null;
  }

  function carteConsultation(c, ouverte) {
    const o = c.ordonnance;
    const medicaments = o.medicaments.map((x) => tr("espace.medicament_ligne", { nom: x.nom, posologie: x.posologie }));
    const mesures = [c.mesures.poids_kg != null ? tr("dossier.kg", { n: c.mesures.poids_kg }) : null,
      c.mesures.taille_cm != null ? tr("dossier.cm", { n: c.mesures.taille_cm }) : null].filter(Boolean);
    return h("details", { class: "consultation", open: ouverte },
      h("summary", {}, tr("espace.consultation_du", { date: dateLisible(c.date) }), " — ", h("bdi", {}, c.motif)),
      h("h4", {}, tr("consult.motif")), h("p", {}, h("bdi", {}, c.motif)),
      c.historique_medical ? [h("h4", {}, tr("consult.ancien_antecedents")), h("p", {}, h("bdi", {}, c.historique_medical))] : null,
      c.symptomes.length ? [h("h4", {}, tr("consult.symptomes")), listeTextes(c.symptomes)] : null,
      c.examen_clinique.length ? [h("h4", {}, tr("consult.examen_clinique")), listeTextes(c.examen_clinique)] : null,
      mesures.length ? [h("h4", {}, tr("consult.mesures")), h("p", {}, mesures.join(" · "))] : null,
      h("h4", {}, tr("consult.diagnostic")), h("p", {}, h("bdi", {}, c.diagnostic)),
      h("h4", {}, tr("consult.ordonnance")), medicaments.length ? listeTextes(medicaments) : h("p", {}, tr("pdf.aucun_traitement")),
      o.examens_a_realiser.length ? [h("h4", {}, tr("consult.examens")), listeTextes(o.examens_a_realiser)] : null,
      o.recommandations_generales ? [h("h4", {}, tr("consult.recommandations")), h("p", {}, h("bdi", {}, o.recommandations_generales))] : null,
      c.complements.length ? [h("h4", {}, tr("pdf.complements")),
        listeTextes(c.complements.map((x) => `${dateLisible(x.date)} : ${x.texte}`))] : null,
      c.modifiee_le ? h("p", { class: "doux" }, tr("consult.modifiee_le", { date: dateLisible(c.modifiee_le) })) : null,
      h("div", { class: "boutons-pdf" },
        h("button", { type: "button", onclick: () => telecharger(`/api/patient/consultations/${c.id}/pdf?kind=cr`, `compte-rendu_${c.id}.pdf`) }, tr("consult.pdf_cr")),
        h("button", { type: "button", class: "secondaire", onclick: () => telecharger(`/api/patient/consultations/${c.id}/pdf?kind=ordonnance`, `ordonnance_${c.id}.pdf`) }, tr("consult.pdf_ordonnance")),
        h("button", { type: "button", class: "secondaire", onclick: () => { demande = { section: "consultation" }; onglet = "accueil"; dessiner(); } }, tr("espace.demander_modification"))));
  }

  function vueConsultations() {
    const liste = donnees.consultations;
    return [h("h2", {}, tr("espace.consultations_titre")),
      liste.length ? liste.map((c, i) => carteConsultation(c, i === 0)) : h("p", { class: "doux" }, tr("espace.aucune_consultation"))];
  }

  function vueDocuments() {
    const liste = donnees.documents;
    const categories = { consentement: tr("espace.cat_consentement"), document: tr("espace.cat_document") };
    return [h("h2", {}, tr("espace.documents_titre")),
      liste.length ? h("ul", { class: "liste" }, liste.map((f) => h("li", { class: "ligne" },
        h("div", {}, h("div", {}, h("bdi", {}, f.nom)), h("span", { class: "doux" }, `${categories[f.categorie] || ""} · ${dateLisible(f.created_at)}`)),
        h("button", { type: "button", class: "secondaire", onclick: () => telecharger(`/api/patient/fichiers/${f.id}`, f.nom) }, tr("espace.telecharger")))))
        : h("p", { class: "doux" }, tr("espace.aucun_document"))];
  }

  async function telecharger(chemin, nom) {
    const r = await api(chemin, { blob: true });
    if (!r.ok) { notice = { texte: r.corps.detail || tr("espace.erreur"), genre: "erreur" }; dessiner(); return; }
    const adresse = URL.createObjectURL(r.corps);
    const a = h("a", { href: adresse, download: nom });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(adresse), 60000);
  }

  // ---------- Jarvis ----------

  async function chargerDiscussion() {
    const r = await api("/api/patient/jarvis");
    discussion = r.ok ? r.corps : [];
    dessiner();
  }

  function vueAssistant() {
    const zone = h("textarea", { id: "question", maxlength: "1000", placeholder: tr("espace.assistant_placeholder"), required: true, dir: "auto" });
    const envoyer = h("button", { type: "submit", disabled: attenteJarvis }, attenteJarvis ? tr("espace.assistant_attente") : tr("espace.assistant_envoyer"));
    const bulles = (discussion || []).flatMap((x) => [
      h("div", { class: "bulle moi", dir: "auto" }, h("span", { class: "qui" }, tr("espace.vous")), x.question),
      h("div", { class: "bulle jarvis", dir: "auto" }, h("span", { class: "qui" }, "Jarvis"), x.reponse),
    ]);
    const vue = h("div", { class: "discussion", "aria-live": "polite" }, bulles.length ? bulles : h("p", { class: "doux" }, tr("espace.assistant_vide")));
    const formulaire = h("form", {
      class: "discuter", novalidate: true,
      onsubmit: async (e) => {
        e.preventDefault();
        const question = zone.value.trim();
        if (!question || attenteJarvis) { zone.focus(); return; }
        attenteJarvis = true;
        notice = null;
        dessiner();
        const r = await api("/api/patient/jarvis", { methode: "POST", corps: { message: question, langue } });
        attenteJarvis = false;
        if (r.ok) discussion = [...(discussion || []), r.corps];
        else notice = { texte: r.corps.detail || tr("espace.erreur"), genre: "erreur" };
        dessiner();
        const fin = document.querySelector(".discussion");
        if (fin) fin.scrollTop = fin.scrollHeight;
      },
    }, zone, envoyer);
    return [h("h2", {}, tr("espace.assistant_titre")), h("p", { class: "doux" }, tr("espace.assistant_intro")),
      h("p", { class: "urgence" }, tr("espace.assistant_urgence")), vue, formulaire,
      demande ? formulaireDemande() : h("p", { class: "doux" }, tr("espace.assistant_ecrire"), " ", boutonEcrire("autre"))];
  }

  // ---------- Démarrage ----------

  function dessiner() {
    if (!etat) return;
    if (etat.etat !== "ok") {
      fermee(etat.etat === "bloque" ? tr("serveur.espace_bloque") : tr("serveur.espace_revoque"));
    } else if (!session) {
      ecranConnexion();
    } else {
      ecranEspace();
    }
  }

  async function demarrer() {
    const prefere = (navigator.language || "he").slice(0, 2).toLowerCase();
    await choisirLangue(prefere);
    let r;
    try {
      r = await fetch(`/api/public/patient/${encodeURIComponent(lien)}`, { cache: "no-store", headers: { "Accept-Language": langue } });
    } catch (_e) {
      fermee(tr("espace.erreur"));
      return;
    }
    if (!r.ok) {
      fermee(r.status === 404 ? tr("espace.inconnu") : r.status === 429 ? tr("espace.trop") : tr("espace.erreur"));
      return;
    }
    etat = await r.json();
    poserCouleurs(etat.couleurs);
    if (!(prefere in LANGUES)) await choisirLangue(etat.langue);
    session = lireSession();
    if (session) { surveillerInactivite(); await chargerDossier(); } else dessiner();
  }

  for (const evenement of ["pointerdown", "keydown", "scroll"]) {
    addEventListener(evenement, () => { if (session) surveillerInactivite(); }, { passive: true });
  }
  demarrer();
})();
