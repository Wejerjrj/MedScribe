// Page publique de prise de rendez-vous (étape 16.7c) : le patient choisit un créneau libre, donne ses coordonnées
// (aucun motif), confirme avec le code reçu par SMS ou e-mail ; ou annule par le lien reçu (/rdv/annuler/<jeton>).
// Sans dépendance, jamais d'insertion de HTML (tout passe par h() / textContent), rien de gardé dans le navigateur.
"use strict";

(function () {
  const LANGUES = { he: "עברית", ar: "العربية", ru: "Русский", en: "English", fr: "Français", es: "Español" };
  const DROITE_A_GAUCHE = ["he", "ar"];
  const morceaux = location.pathname.split("/").filter(Boolean).map(decodeURIComponent);
  const annulation = morceaux[1] === "annuler" ? morceaux[2] || "" : null;
  const lien = annulation === null ? morceaux[1] || "" : null;
  const racine = document.getElementById("page");
  let textes = {};
  let langue = "he";
  let page = null; // réponse de l'API (médecin, créneaux, canaux)
  let choisi = null; // { date, heure, debut }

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
    for (const enfant of enfants.flat()) {
      if (enfant != null && enfant !== false) el.append(enfant instanceof Node ? enfant : document.createTextNode(String(enfant)));
    }
    return el;
  }

  async function api(chemin, options = {}) {
    const r = await fetch("/api/public/" + chemin, {
      method: options.methode || "GET", cache: "no-store",
      headers: { "Accept-Language": langue, ...(options.corps ? { "Content-Type": "application/json" } : {}) },
      body: options.corps ? JSON.stringify(options.corps) : undefined,
    });
    let corps = {};
    try { corps = await r.json(); } catch (_e) { /* réponse vide */ }
    return { ok: r.ok, statut: r.status, corps };
  }

  // 20.4 : la couleur du cabinet (choisie par le médecin), moitié claire ou sombre selon le téléphone. Par le CSSOM :
  // la CSP refuse un attribut style.
  function poserCouleurs(couleurs) {
    if (!couleurs) return;
    const theme = matchMedia("(prefers-color-scheme: dark)").matches ? "sombre" : "clair";
    for (const [cle, valeur] of Object.entries(couleurs[theme] || {})) {
      document.documentElement.style.setProperty("--" + cle, valeur);
    }
  }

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
    document.title = tr("rdvpub.titre") + " · MedScribe";
  }

  const dateLongue = (iso) => new Intl.DateTimeFormat(langue, { weekday: "long", day: "numeric", month: "long",
    timeZone: "UTC" }).format(new Date(iso.slice(0, 10) + "T12:00:00Z"));

  function message(texte, genre) {
    return h("p", { class: "message " + genre, role: genre === "erreur" ? "alert" : "status" }, texte);
  }

  function selecteurLangue() {
    const choix = h("select", { "aria-label": tr("rdvpub.langue"), class: "choix-langue",
      onchange: async (e) => { await choisirLangue(e.target.value); dessiner(); } },
    Object.entries(LANGUES).map(([code, nom]) => h("option", { value: code, selected: code === langue }, nom)));
    return choix;
  }

  function entete() {
    const medecin = page ? [h("h1", {}, tr("medecin.titre", { nom: page.medecin })),
      page.specialite ? h("p", { class: "doux" }, page.specialite) : null,
      page.adresse ? h("p", { class: "doux" }, page.adresse) : null,
      page.message ? h("p", { class: "message info" }, page.message) : null] : [];
    return [h("div", { class: "haut" }, h("p", { class: "marque" }, "MedScribe"), selecteurLangue()), ...medecin];
  }

  function afficher(...enfants) {
    // replaceChildren() écrirait « null » pour un élément absent : on ne garde que les vrais.
    racine.replaceChildren(...[...entete(), ...enfants.flat()].filter((e) => e != null && e !== false));
  }

  let etape = "creneaux";
  let demande = null; // { jeton, canal, code_demo }
  let erreur = null;

  function dessiner() {
    if (annulation !== null) return dessinerAnnulation();
    if (!page) return afficher(message(erreur || tr("rdvpub.indisponible"), "erreur"));
    if (etape === "creneaux") return dessinerCreneaux();
    if (etape === "coordonnees") return dessinerCoordonnees();
    if (etape === "code") return dessinerCode();
    return afficher(h("h2", {}, tr("rdvpub.confirme_titre")),
      message(tr("rdvpub.confirme", { date: dateLongue(choisi.debut), heure: choisi.heure }), "reussi"),
      h("p", { class: "doux" }, (demande.canal === "email" ? tr("rdvpub.confirmation_email") : tr("rdvpub.confirmation_sms"))));
  }

  // Calendrier (étape 17.2) : un mois, semaine du dimanche au samedi (Israël), jours libres en couleur ; un clic sur un
  // jour montre ses heures en dessous. Dates en « AAAA-MM-JJ » calculées en UTC : jamais décalées par le fuseau du
  // téléphone (les bornes viennent du serveur, au jour du cabinet).
  let jourChoisi = null; // « AAAA-MM-JJ »
  let moisAffiche = null; // « AAAA-MM »

  const versDate = (iso) => new Date(iso.slice(0, 10) + "T12:00:00Z");
  const versIso = (d) => d.toISOString().slice(0, 10);

  function jourDuCalendrier() {
    // Le jour choisi s'il a encore des heures libres, sinon le premier jour libre (créneau pris entre-temps).
    const libres = page.jours.map((j) => j.date);
    if (!libres.includes(jourChoisi)) { jourChoisi = libres[0]; moisAffiche = jourChoisi.slice(0, 7); }
  }

  function changerDeMois(sens) {
    const d = versDate(moisAffiche + "-01");
    d.setUTCMonth(d.getUTCMonth() + sens);
    moisAffiche = versIso(d).slice(0, 7);
    const premier = page.jours.find((j) => j.date.startsWith(moisAffiche));
    if (premier) jourChoisi = premier.date;
    dessiner();
  }

  function calendrier() {
    const libres = new Set(page.jours.map((j) => j.date));
    const debut = versDate(moisAffiche + "-01");
    const titre = new Intl.DateTimeFormat(langue, { month: "long", year: "numeric", timeZone: "UTC" }).format(debut);
    // Arabe : noms courts trop longs pour 7 colonnes sur téléphone (« الثلاثاء ») → une lettre.
    const nomJour = new Intl.DateTimeFormat(langue, { weekday: langue === "ar" ? "narrow" : "short", timeZone: "UTC" });
    const dimanche = versDate("2026-01-04"); // un dimanche quelconque : en-têtes dim. → sam.
    const entetes = Array.from({ length: 7 }, (_, i) => {
      const d = new Date(dimanche.getTime() + i * 86400000);
      return h("span", { class: "cal-nom", "aria-hidden": "true" }, nomJour.format(d).replace(/^יום /, ""));
    });
    const cases = Array.from({ length: debut.getUTCDay() }, () => h("span", { class: "cal-vide" }));
    for (let d = new Date(debut); d.getUTCMonth() === debut.getUTCMonth(); d.setUTCDate(d.getUTCDate() + 1)) {
      const iso = versIso(d);
      const numero = String(d.getUTCDate());
      if (!libres.has(iso)) {
        const horsPeriode = iso < page.aujourdhui || iso > page.dernier_jour;
        cases.push(h("span", { class: "cal-jour" + (horsPeriode ? " hors" : ""), "aria-hidden": "true" }, numero));
        continue;
      }
      cases.push(h("button", { type: "button", class: "cal-jour libre", "data-date": iso,
        "aria-pressed": iso === jourChoisi ? "true" : "false",
        "aria-label": tr("rdvpub.jour_libre", { date: dateLongue(iso) }),
        onclick: () => {
          jourChoisi = iso; erreur = null; dessiner();
          racine.querySelector(`.cal-jour[data-date="${iso}"]`).focus();
          racine.querySelector(".heures").scrollIntoView({ block: "nearest", behavior: "smooth" });
        } }, numero));
    }
    const fleche = (sens, libelle, actif) => h("button", { type: "button", class: "cal-fleche", "aria-label": libelle,
      disabled: !actif, onclick: () => changerDeMois(sens) }, sens < 0 ? "‹" : "›");
    return h("section", { class: "calendrier" },
      h("div", { class: "cal-tete" },
        fleche(-1, tr("rdvpub.mois_precedent"), moisAffiche > page.aujourdhui.slice(0, 7)),
        h("p", { class: "cal-titre", "aria-live": "polite" }, titre),
        fleche(1, tr("rdvpub.mois_suivant"), moisAffiche < page.dernier_jour.slice(0, 7))),
      h("div", { class: "cal-grille" }, entetes, cases));
  }

  function dessinerCreneaux() {
    if (!page.jours.length) {
      return afficher(h("h2", {}, tr("rdvpub.choisir")), message(page.telephone
        ? tr("rdvpub.aucun_creneau_tel", { telephone: page.telephone }) : tr("rdvpub.aucun_creneau"), "erreur"));
    }
    jourDuCalendrier();
    const jour = jourChoisi.startsWith(moisAffiche) ? page.jours.find((j) => j.date === jourChoisi) : null;
    afficher(h("h2", {}, tr("rdvpub.choisir")), h("p", { class: "doux" }, tr("rdvpub.duree", { n: page.duree_minutes })),
      erreur ? message(erreur, "erreur") : null,
      calendrier(),
      h("section", { class: "heures" }, jour ? [h("h3", {}, dateLongue(jour.date)),
        h("div", { class: "creneaux" }, jour.creneaux.map((c) => h("button", { type: "button", class: "creneau", dir: "ltr",
          onclick: () => { choisi = { date: jour.date, heure: c.heure, debut: c.debut }; erreur = null; etape = "coordonnees"; dessiner(); } },
        c.heure)))] : h("p", { class: "doux" }, tr("rdvpub.aucun_ce_mois"))));
  }

  function champ(id, libelle, attrs) {
    return [h("label", { for: id }, libelle), h("input", { id, name: id, ...attrs })];
  }

  function dessinerCoordonnees() {
    const parEmail = page.canaux.includes("email");
    const canal = h("fieldset", { class: "canal" }, h("legend", {}, tr("rdvpub.canal")),
      h("label", {}, h("input", { type: "radio", name: "canal", value: "sms", checked: true }), " ", tr("rdvpub.canal_sms")),
      parEmail ? h("label", {}, h("input", { type: "radio", name: "canal", value: "email" }), " ", tr("rdvpub.canal_email")) : null);
    const form = h("form", { novalidate: true, onsubmit: (e) => { e.preventDefault(); envoyer(form); } },
      ...champ("prenom", tr("rdvpub.prenom"), { autocomplete: "given-name", maxlength: 100, required: true }),
      ...champ("nom", tr("rdvpub.nom"), { autocomplete: "family-name", maxlength: 100, required: true }),
      ...champ("telephone", tr("rdvpub.telephone"), { type: "tel", autocomplete: "tel", maxlength: 30, required: true,
        dir: "ltr", placeholder: "054-123-4567" }),
      ...champ("email", tr("rdvpub.email"), { type: "email", autocomplete: "email", maxlength: 254, dir: "ltr" }),
      canal,
      // Piège à robots : invisible pour un humain, jamais rempli par lui.
      h("div", { class: "piege", "aria-hidden": "true" }, h("label", { for: "site_web" }, "Website"),
        h("input", { id: "site_web", name: "site_web", tabindex: "-1", autocomplete: "off" })),
      h("label", { class: "accord" }, h("input", { type: "checkbox", name: "accord", required: true }), " ", tr("rdvpub.accord")),
      h("p", { class: "doux" }, tr("rdvpub.pas_medical")),
      erreur ? message(erreur, "erreur") : null,
      h("button", { type: "submit" }, tr("rdvpub.recevoir_code")));
    afficher(h("h2", {}, tr("rdvpub.vos_coordonnees")),
      h("p", { class: "resume" }, tr("rdvpub.creneau_choisi", { date: dateLongue(choisi.debut), heure: choisi.heure }), " ",
        h("button", { type: "button", class: "lien", onclick: () => { etape = "creneaux"; erreur = null; dessiner(); } },
          tr("rdvpub.changer"))),
      form);
    form.querySelector("#prenom").focus();
  }

  async function envoyer(form) {
    const valeurs = Object.fromEntries(new FormData(form));
    if (!valeurs.accord) { erreur = tr("rdvpub.accord_requis"); dessinerCoordonnees(); return; }
    const bouton = form.querySelector("button[type=submit]");
    bouton.disabled = true;
    const r = await api(`rdv/${encodeURIComponent(lien)}/demandes`, { methode: "POST", corps: {
      debut: choisi.debut, prenom: valeurs.prenom || "", nom: valeurs.nom || "", telephone: valeurs.telephone || "",
      email: valeurs.email || "", canal: valeurs.canal || "sms", site_web: valeurs.site_web || "", langue } });
    if (r.ok) { demande = r.corps; erreur = null; etape = "code"; dessiner(); return; }
    erreur = texteErreur(r);
    if (r.statut === 409 && r.corps.code === "serveur.prise_rdv_creneau_pris") { await recharger(); etape = "creneaux"; }
    dessiner();
  }

  function texteErreur(r) {
    if (r.statut === 429 && !r.corps.code) return tr("rdvpub.trop");
    if (Array.isArray(r.corps.detail)) return tr("rdvpub.verifier");
    return r.corps.detail || tr("rdvpub.erreur");
  }

  function dessinerCode() {
    const code = h("input", { id: "code", inputmode: "numeric", autocomplete: "one-time-code", maxlength: 6, dir: "ltr",
      required: true });
    const form = h("form", { novalidate: true, onsubmit: async (e) => {
      e.preventDefault();
      const bouton = form.querySelector("button[type=submit]");
      bouton.disabled = true;
      const r = await api(`rdv/${encodeURIComponent(lien)}/demandes/${encodeURIComponent(demande.jeton)}/confirmer`,
        { methode: "POST", corps: { code: code.value.trim() } });
      if (r.ok) { erreur = null; etape = "fini"; dessiner(); return; }
      if (r.statut === 403) erreur = tr("rdvpub.code_faux", { n: r.corps.essais_restants });
      else erreur = texteErreur(r);
      if (r.statut === 410 || r.statut === 409) { await recharger(); etape = "creneaux"; }
      dessiner();
    } },
    h("label", { for: "code" }, tr("rdvpub.code")), code,
    demande.code_demo ? message(tr("rdvpub.code_demo", { code: demande.code_demo }), "info") : null,
    erreur ? message(erreur, "erreur") : null,
    h("button", { type: "submit" }, tr("rdvpub.confirmer")));
    afficher(h("h2", {}, tr("rdvpub.code_titre")),
      h("p", {}, (demande.canal === "email" ? tr("rdvpub.code_envoye_email") : tr("rdvpub.code_envoye_sms"))),
      h("p", { class: "resume" }, tr("rdvpub.creneau_choisi", { date: dateLongue(choisi.debut), heure: choisi.heure })),
      form);
    code.focus();
  }

  async function recharger() {
    const r = await api(`rdv/${encodeURIComponent(lien)}`);
    page = r.ok ? r.corps : null;
  }

  let infoAnnulation = null;
  let annule = false;

  function dessinerAnnulation() {
    if (annule) return afficher(h("h2", {}, tr("rdvpub.annule_titre")), message(tr("rdvpub.annule"), "reussi"));
    if (!infoAnnulation) return afficher(message(erreur || tr("rdvpub.annulation_inconnue"), "erreur"));
    const quand = { date: dateLongue(infoAnnulation.debut), heure: infoAnnulation.debut.slice(11, 16),
      medecin: tr("medecin.titre", { nom: infoAnnulation.medecin }) };
    if (!infoAnnulation.annulable) {
      return afficher(h("h2", {}, tr("rdvpub.annuler_titre")), h("p", {}, tr("rdvpub.votre_rdv", quand)),
        message(infoAnnulation.telephone ? tr("rdvpub.trop_tard_tel", { telephone: infoAnnulation.telephone })
          : tr("rdvpub.trop_tard"), "erreur"));
    }
    afficher(h("h2", {}, tr("rdvpub.annuler_titre")), h("p", {}, tr("rdvpub.votre_rdv", quand)),
      erreur ? message(erreur, "erreur") : null,
      h("button", { type: "button", class: "danger", onclick: async (e) => {
        if (!confirm(tr("rdvpub.annuler_confirmation"))) return;
        e.currentTarget.disabled = true;
        const r = await api(`rdv-annulation/${encodeURIComponent(annulation)}`, { methode: "POST" });
        if (r.ok) annule = true; else erreur = texteErreur(r);
        dessiner();
      } }, tr("rdvpub.annuler")));
  }

  async function demarrer() {
    const prefere = (navigator.language || "he").slice(0, 2).toLowerCase();
    await choisirLangue(prefere);
    if (annulation !== null) {
      const r = await api(`rdv-annulation/${encodeURIComponent(annulation)}`);
      if (r.ok) {
        infoAnnulation = r.corps;
        poserCouleurs(r.corps.couleurs);
        if (!(prefere in LANGUES)) await choisirLangue(r.corps.langue);
      } else erreur = r.statut === 404 ? tr("rdvpub.annulation_inconnue") : texteErreur(r);
      return dessiner();
    }
    const r = await api(`rdv/${encodeURIComponent(lien)}`);
    if (r.ok) {
      page = r.corps;
      poserCouleurs(page.couleurs);
      if (!(prefere in LANGUES)) await choisirLangue(page.langue);
    } else erreur = r.statut === 404 ? tr("rdvpub.indisponible") : texteErreur(r);
    dessiner();
  }

  demarrer();
})();
