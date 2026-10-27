"use strict";
// MedScribe — Réglages : apparence, couleur, langue, archives, données (export, imports), messagerie, rendez-vous en ligne, double authentification.

// Réglages de l'application (étapes 11.6, 11.7) : apparence, langue, archives, sécurité.
async function viewReglages(main) {
  me = await api("/auth/me"); // état à jour (double authentification activée ou non, thème, langue)
  main.append(enTete(tr("reglages.titre")),
    panneauApparence(), panneauCouleur(), panneauLangue(), panneauArchives(), panneauDonnees(), panneauMessagerie(),
    panneauPriseRdv(), panneauNotifications(),
    h("h2", { class: "titre-section" }, tr("reglages.securite")), panneau2FA(), passwordPanel(), panneauFermeture());
}

// Notifications sur cet appareil (étape 18.7g) : rendez-vous pris en ligne, nouvel e-mail, compte-rendu prêt ; jamais
// de nom ni de donnée médicale (texte fixé par le serveur, app/push.py). Sur iPhone, seulement une fois MedScribe
// ajouté à l'écran d'accueil (iOS 16.4 et plus) : le panneau explique comment. Caché si le serveur n'a pas de clé.
function panneauNotifications() {
  const msg = h("p", { class: "msg", role: "status" });
  const bouton = h("button", { class: "btn", type: "button", hidden: true });
  const panel = h("section", { class: "panel panneau-notifications", hidden: true },
    h("h3", {}, tr("notifs.titre")), h("div", { class: "row" }, bouton), msg);
  const iphone = /iPhone|iPad|iPod/.test(navigator.userAgent)
    || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1); // iPad se présente comme un Mac
  const enOctets = (cle) => Uint8Array.from(atob(cle.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
  const abonnementActuel = async () => (await navigator.serviceWorker.ready).pushManager.getSubscription();
  const montrer = (actif) => {
    bouton.hidden = false;
    bouton.textContent = actif ? tr("notifs.desactiver") : tr("notifs.activer");
    bouton.className = actif ? "btn ghost" : "btn";
    bouton.dataset.actif = actif ? "1" : "";
  };
  (async () => {
    let cle;
    try { cle = (await api("/push/cle")).cle; } catch { return; }
    if (!cle) return; // serveur sans notifications : rien à proposer
    panel.hidden = false;
    if (!("serviceWorker" in navigator) || !("PushManager" in window) || !window.Notification) {
      msg.textContent = iphone ? tr("notifs.iphone") : tr("notifs.impossible"); // iPhone : pas encore sur l'écran d'accueil
      return;
    }
    if (Notification.permission === "denied") { msg.textContent = tr("notifs.refusees"); return; }
    let actuel = null;
    try { actuel = await abonnementActuel(); } catch { actuel = null; }
    if (actuel) {
      try { await api("/push/abonnements", { method: "POST", json: actuel.toJSON() }); } catch { /* réessayé au clic */ }
      msg.textContent = tr("notifs.actives");
    }
    montrer(Boolean(actuel));
    bouton.onclick = async () => {
      bouton.disabled = true;
      try {
        if (bouton.dataset.actif) {
          const s = await abonnementActuel();
          if (s) {
            await api("/push/abonnements", { method: "DELETE", json: { endpoint: s.endpoint } });
            await s.unsubscribe();
          }
          montrer(false); flash(msg, tr("notifs.desactivees"), "ok");
        } else {
          // Demandé dans le clic : Safari d'iPhone n'affiche la question d'autorisation qu'après un geste du médecin.
          const s = await (await navigator.serviceWorker.ready).pushManager.subscribe({
            userVisibleOnly: true, applicationServerKey: enOctets(cle) });
          await api("/push/abonnements", { method: "POST", json: s.toJSON() });
          montrer(true); flash(msg, tr("notifs.actives"), "ok");
        }
      } catch (e) {
        flash(msg, Notification.permission === "denied" ? tr("notifs.refusees") : e.message, "err");
      } finally { bouton.disabled = false; }
    };
  })();
  return panel;
}

// Boîte MedScribe (étape 16.5c) : le médecin choisit son adresse ; l'ancienne ne reçoit plus rien (elle lui reste,
// jamais redonnée à un autre médecin). Adresse écrite de gauche à droite, même en hébreu / arabe.
function panneauMessagerie() {
  const msg = h("p", { class: "msg", role: "status" });
  const actuelle = h("p", { class: "who" });
  const champ = h("input", { type: "text", id: "alias-messagerie", maxLength: 40, dir: "ltr", autocomplete: "off",
    spellcheck: false, placeholder: "dr.cohen" });
  const domaine = h("span", { class: "alias-domaine" });
  const montrer = (r) => {
    champ.value = r.alias || "";
    domaine.textContent = "@" + r.domaine;
    actuelle.textContent = r.adresse ? tr("messagerie.actuelle", { adresse: r.adresse }) : tr("messagerie.aucune");
  };
  const form = h("form", { onsubmit: async (e) => {
    e.preventDefault();
    try {
      montrer(await api("/messagerie/adresse", { method: "PUT", json: { alias: champ.value } }));
      flash(msg, tr("messagerie.enregistree"), "ok");
    } catch (err) { flash(msg, err.message, "err"); }
  } },
  h("label", { for: "alias-messagerie" }, tr("messagerie.alias")),
  h("div", { class: "alias-ligne", dir: "ltr" }, champ, domaine),
  h("button", { class: "btn", type: "submit" }, tr("messagerie.enregistrer")));
  api("/messagerie/adresse").then(montrer).catch((err) => flash(msg, err.message, "err"));
  return h("section", { class: "panel panneau-messagerie" }, h("h3", {}, tr("messagerie.titre")),
    actuelle, form, msg);
}

// Prise de rendez-vous en ligne (étape 16.7a) : page publique éteinte par défaut, à un lien tiré au hasard (changeable),
// heures d'ouverture par jour (semaine israélienne d'abord : dimanche en tête), durée, horizon, délai, message.
const JOURS_PRISE_RDV = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]; // index = jour JS - 1
const PLAGES_MAX_PRISE_RDV = 4;

function panneauPriseRdv() {
  const msg = h("p", { class: "msg", role: "status" });
  const active = h("input", { type: "checkbox", id: "prise-rdv-active" });
  const etat = h("p", { class: "who" });
  const url = h("input", { type: "text", id: "prise-rdv-url", readOnly: true, dir: "ltr" });
  const duree = choix([10, 15, 20, 30, 45, 60].map((m) => [String(m), tr("commun.minutes", { n: m })]), "20");
  duree.id = "prise-rdv-duree";
  const horizon = h("input", { type: "number", id: "prise-rdv-horizon", min: 1, max: 90, required: true });
  const delai = h("input", { type: "number", id: "prise-rdv-delai", min: 0, max: 72, required: true });
  const message = h("textarea", { id: "prise-rdv-message", rows: 2, maxLength: 300, dir: "auto",
    placeholder: tr("prise_rdv.message_exemple") });
  const jours = h("div", { class: "prise-rdv-jours" });
  const noms = tr("date.jours").split(","); // lundi … dimanche, dans la langue de l'interface
  let horaires = {};

  const dessinerJours = () => {
    // Dimanche d'abord : la semaine de travail israélienne commence le dimanche.
    jours.replaceChildren(...[6, 0, 1, 2, 3, 4, 5].map((i) => {
      const jour = JOURS_PRISE_RDV[i];
      const plages = horaires[jour] || [];
      return h("div", { class: "prise-rdv-jour" },
        h("span", { class: "prise-rdv-nom" }, noms[i]),
        h("div", { class: "prise-rdv-plages" },
          plages.length ? plages.map((plage, n) => h("span", { class: "prise-rdv-plage", dir: "ltr" },
            h("input", { type: "time", step: 300, value: plage[0], "aria-label": tr("prise_rdv.debut") + " · " + noms[i],
              onchange: (e) => { plage[0] = e.target.value; } }), "–",
            h("input", { type: "time", step: 300, value: plage[1], "aria-label": tr("prise_rdv.fin") + " · " + noms[i],
              onchange: (e) => { plage[1] = e.target.value; } }),
            h("button", { type: "button", class: "btn ghost small", "aria-label": tr("prise_rdv.retirer_plage"),
              onclick: () => { plages.splice(n, 1); dessinerJours(); } }, "✕")))
            : h("span", { class: "who" }, tr("prise_rdv.ferme")),
          plages.length < PLAGES_MAX_PRISE_RDV ? h("button", { type: "button", class: "btn ghost small", onclick: () => {
            const derniere = plages[plages.length - 1];
            horaires[jour] = [...plages, derniere ? [derniere[1], derniere[1] < "19:00" ? "19:00" : "23:00"] : ["08:00", "13:00"]];
            dessinerJours();
          } }, tr("prise_rdv.ajouter_plage")) : null));
    }));
  };
  const montrer = (r) => {
    active.checked = r.active;
    etat.textContent = r.active ? tr("prise_rdv.active_info") : tr("prise_rdv.inactive_info");
    url.value = r.url;
    duree.value = String(r.duree_minutes);
    horizon.value = r.horizon_jours;
    delai.value = r.delai_heures;
    message.value = r.message;
    horaires = JSON.parse(JSON.stringify(r.horaires));
    dessinerJours();
  };
  const form = h("form", { onsubmit: async (e) => {
    e.preventDefault();
    try {
      montrer(await api("/prise-rdv", { method: "PUT", json: { active: active.checked, horaires,
        duree_minutes: Number(duree.value), horizon_jours: Number(horizon.value), delai_heures: Number(delai.value),
        message: message.value } }));
      flash(msg, tr("prise_rdv.enregistre"), "ok");
    } catch (err) { flash(msg, err.message, "err"); }
  } },
  h("div", { class: "row" }, active, h("label", { for: "prise-rdv-active", style: "margin:0" }, tr("prise_rdv.activer"))),
  etat,
  h("label", { for: "prise-rdv-url" }, tr("prise_rdv.lien")),
  h("div", { class: "row prise-rdv-lien" }, url,
    h("button", { type: "button", class: "btn ghost small", onclick: async () => {
      try { await navigator.clipboard.writeText(url.value); flash(msg, tr("prise_rdv.copie"), "ok"); }
      catch (_e) { url.select(); }
    } }, tr("prise_rdv.copier")),
    h("button", { type: "button", class: "btn ghost small", id: "prise-rdv-nouveau-lien", onclick: async () => {
      if (!confirm(tr("prise_rdv.changer_confirmation"))) return;
      try { montrer(await api("/prise-rdv/nouveau-lien", { method: "POST" })); flash(msg, tr("prise_rdv.lien_change"), "ok"); }
      catch (err) { flash(msg, err.message, "err"); }
    } }, tr("prise_rdv.changer_lien"))),
  h("h4", {}, tr("prise_rdv.horaires")), jours,
  h("div", { class: "grid3" }, field(tr("prise_rdv.duree"), duree, "prise-rdv-duree"),
    field(tr("prise_rdv.horizon"), horizon, "prise-rdv-horizon"), field(tr("prise_rdv.delai"), delai, "prise-rdv-delai")),
  field(tr("prise_rdv.message"), message, "prise-rdv-message"),
  h("button", { class: "btn", type: "submit" }, tr("commun.enregistrer")));
  api("/prise-rdv").then(montrer).catch((err) => flash(msg, err.message, "err"));
  return h("section", { class: "panel panneau-prise-rdv" }, h("h3", {}, tr("prise_rdv.titre")),
    form, msg);
}

// Porte de l'espace « Archives » (étape 12.13, demande du propriétaire : « un bloc Archives dans les Réglages qui fait
// entrer dans les archives »).
function panneauArchives() {
  return h("section", { class: "panel panneau-archives" }, h("h3", {}, tr("archives.titre")),
    h("button", { class: "btn ghost", type: "button", id: "entrer-archives",
      onclick: () => { location.hash = "#/archives"; } }, "🗄️ " + tr("archives.entrer")));
}

// « Mes données » (étape 16.2a) : copie de tout le cabinet en ZIP (données, CSV pour Excel, PDF des consultations).
function panneauDonnees() {
  const msg = h("p", { class: "msg", role: "status" });
  const bouton = h("button", { class: "btn ghost", type: "button", id: "export-cabinet" }, "📦 " + tr("donnees.exporter"));
  // Étape 19.7 : le worker fabrique le ZIP (long pour un grand cabinet) ; l'écran suit la progression toutes les 2 s,
  // même après être revenu sur la page, puis propose le téléchargement tant que l'export est gardé (24 h).
  const barre = h("progress", { id: "export-progression", max: 1, value: 0, hidden: true });
  const etat = h("p", { class: "who", id: "export-etat", "aria-live": "polite" });
  const telecharger = h("button", { class: "btn", type: "button", id: "export-telecharger", hidden: true });
  const afficher = (e) => {
    barre.hidden = !e || e.statut !== "en_cours";
    telecharger.hidden = !e || e.statut !== "pret";
    bouton.disabled = Boolean(e && e.statut === "en_cours");
    etat.textContent = "";
    if (!e) return;
    if (e.statut === "en_cours") {
      barre.max = Math.max(e.total, 1);
      barre.value = e.fait;
      etat.textContent = tr("donnees.export_progression", { fait: e.fait, total: e.total });
      setTimeout(() => {
        if (!etat.isConnected) return; // page quittée : le suivi s'arrête (il reprendra au retour)
        api(`/export/cabinet/${e.id}`).then(afficher).catch((err) => flash(msg, err.message, "err"));
      }, 2000);
    } else if (e.statut === "pret") {
      telecharger.textContent = "⬇️ " + tr("donnees.export_telecharger", { date: fmtDate(e.expire_le) });
      telecharger.onclick = async () => {
        telecharger.disabled = true;
        try {
          download(await api(`/export/cabinet/${e.id}/zip`, { blob: true }), `medscribe_cabinet_${e.created_at.slice(0, 10)}.zip`);
          flash(msg, tr("donnees.export_fait"), "ok");
        } catch (err) { flash(msg, err.message, "err"); }
        telecharger.disabled = false;
      };
    } else if (e.statut === "erreur") flash(msg, tr("donnees.export_echec"), "err");
  };
  bouton.addEventListener("click", async () => {
    bouton.disabled = true;
    flash(msg, tr("donnees.export_en_cours"), "ok");
    try { afficher(await api("/export/cabinet", { method: "POST" })); msg.textContent = ""; }
    catch (e) { flash(msg, e.message, "err"); bouton.disabled = false; }
  });
  api("/export/cabinet").then(afficher).catch(() => {}); // un export en cours ou prêt, retrouvé en revenant
  return h("div", {}, h("section", { class: "panel" }, h("h3", {}, tr("donnees.titre")),
    h("div", { class: "row" }, bouton, telecharger), barre, etat, msg),
    panneauImport(), panneauImportCabinet());
}

// Parcours commun des deux imports (16.2b, 16.2c ; mis en commun en 18.5d) : fichier → aperçu (rien n'est écrit) →
// confirmation du médecin → import. Le fichier est renvoyé à la confirmation (le serveur ne le garde pas).
function parcoursImport({ champ, resume, confirmer, msg, apercu, importer, lignes, pret, fait }) {
  confirmer.hidden = true;
  const envoi = (chemin) => {
    const fd = new FormData(); fd.append("fichier", champ.files[0], champ.files[0].name);
    return api(chemin, { method: "POST", form: fd });
  };
  const vider = () => { resume.replaceChildren(); confirmer.hidden = true; confirmer.disabled = true; };
  champ.addEventListener("change", async () => {
    vider();
    if (!champ.files.length) return;
    try {
      const a = await envoi(apercu);
      resume.replaceChildren(...lignes(a).filter(Boolean)); // replaceChildren écrirait « null » pour une valeur vide
      if (pret(a)) { confirmer.hidden = false; confirmer.disabled = false; }
      else flash(msg, tr("donnees.import_rien"), "err");
    } catch (e) { flash(msg, e.message, "err"); }
  });
  confirmer.addEventListener("click", async () => {
    confirmer.disabled = true;
    try {
      const r = await envoi(importer);
      flash(msg, fait(r), "ok");
      vider(); champ.value = "";
      loadPatients(); // les nouveaux dossiers apparaissent dans le menu
    } catch (e) { flash(msg, e.message, "err"); confirmer.disabled = false; }
  });
}

// Import de patients depuis un CSV (étape 16.2b) : l'aperçu montre colonnes ignorées, valeurs refusées et doublons.
function panneauImport() {
  const msg = h("p", { class: "msg", role: "status" });
  const champ = h("input", { type: "file", id: "import-fichier", accept: ".csv,.txt,text/csv",
    "aria-label": tr("donnees.import_choisir") });
  const resume = h("div", { class: "import-apercu" });
  const confirmer = h("button", { class: "btn", type: "button", id: "import-confirmer" }, tr("donnees.import_confirmer"));
  const libelleChamp = (c) => ({ nom: tr("dossier.nom"), prenom: tr("dossier.prenom"), date_naissance: tr("dossier.naissance"),
    sexe: tr("dossier.sexe"), telephone: tr("dossier.telephone"), adresse: tr("dossier.adresse"),
    numero_identite: tr("dossier.tz"), caisse_maladie: tr("dossier.caisse"), allergies: tr("dossier.allergies"),
    antecedents: tr("dossier.antecedents"), traitements_fond: tr("dossier.traitements"), poids_kg: tr("dossier.poids"),
    taille_cm: tr("dossier.taille"), groupe_sanguin: tr("dossier.groupe"), medecin_traitant: tr("dossier.medecin_traitant") }[c] || c);
  const raison = (r) => ({ nom_manquant: tr("donnees.import_raison_nom_manquant"),
    prenom_manquant: tr("donnees.import_raison_prenom_manquant"), nom_invalide: tr("donnees.import_raison_nom_invalide"),
    ligne_invalide: tr("donnees.import_raison_ligne_invalide") }[r] || r);
  const motif = (m) => (m === "existant" ? tr("donnees.import_motif_existant") : tr("donnees.import_motif_fichier"));
  const liste = (lignes) => lignes.length ? h("ul", { class: "who" }, lignes.map((t) => h("li", {}, t))) : null;
  parcoursImport({ champ, resume, confirmer, msg, apercu: "/import/patients/apercu", importer: "/import/patients",
    pret: (a) => a.importables, fait: (r) => tr("donnees.import_fait", r),
    lignes: (a) => [
      h("p", {}, h("strong", {}, tr("donnees.import_prets", { n: a.importables }))),
      a.doublons ? h("p", { class: "who" }, tr("donnees.import_doublons", { n: a.doublons })) : null,
      liste(a.doublons_liste.map((d) => tr("donnees.import_ligne_doublon", { ligne: d.ligne, nom: isoler(d.nom), motif: motif(d.motif) }))),
      a.invalides ? h("p", { class: "who" }, tr("donnees.import_invalides", { n: a.invalides })) : null,
      liste(a.lignes_invalides.map((l) => tr("donnees.import_ligne_invalide", { ligne: l.ligne, raison: raison(l.raison) }))),
      a.colonnes_ignorees.length ? h("p", { class: "msg err", role: "note" },
        tr("donnees.import_ignorees", { liste: a.colonnes_ignorees.map(isoler).join(", ") })) : null,
      a.nb_valeurs_non_reprises ? h("p", { class: "who" }, tr("donnees.import_non_reprises", { n: a.nb_valeurs_non_reprises })) : null,
      liste(a.valeurs_non_reprises.map((v) => tr("donnees.import_ligne_valeur", { ligne: v.ligne, champ: libelleChamp(v.champ), valeur: isoler(v.valeur) })))] });
  const exemple = h("button", { class: "btn ghost small", type: "button" }, tr("donnees.import_exemple"));
  exemple.addEventListener("click", async () => {
    try { download(await api("/import/patients/exemple.csv", { blob: true }), "medscribe_exemple_patients.csv"); }
    catch (e) { flash(msg, e.message, "err"); }
  });
  return h("section", { class: "panel" }, h("h3", {}, tr("donnees.import_titre")),
    exemple, h("div", { class: "row" }, champ), resume, confirmer, msg);
}

// Import d'un export MedScribe (étape 16.2c) : même parcours (aperçu sans rien écrire, puis confirmation).
function panneauImportCabinet() {
  const msg = h("p", { class: "msg", role: "status" });
  const champ = h("input", { type: "file", id: "import-cabinet-fichier", accept: ".zip,.json,application/zip,application/json",
    "aria-label": tr("donnees.cabinet_choisir") });
  const resume = h("div", { class: "import-apercu" });
  const confirmer = h("button", { class: "btn", type: "button", id: "import-cabinet-confirmer" }, tr("donnees.cabinet_confirmer"));
  const raison = (r) => ({ patient_invalide: tr("donnees.cabinet_raison_patient_invalide"),
    consultation_invalide: tr("donnees.cabinet_raison_consultation_invalide"),
    agenda_invalide: tr("donnees.cabinet_raison_agenda_invalide"),
    fichier_invalide: tr("donnees.cabinet_raison_fichier_invalide"),
    photo_invalide: tr("donnees.cabinet_raison_photo_invalide") }[r] || r);
  parcoursImport({ champ, resume, confirmer, msg, apercu: "/import/cabinet/apercu", importer: "/import/cabinet",
    pret: (a) => a.patients, fait: (r) => tr("donnees.cabinet_fait", r),
    lignes: (a) => [
      h("p", {}, h("strong", {}, tr("donnees.cabinet_prets", a))),
      a.doublons ? h("p", { class: "who" }, tr("donnees.cabinet_doublons", { n: a.doublons })) : null,
      a.nb_invalides ? h("p", { class: "msg err", role: "note" }, tr("donnees.cabinet_invalides", { n: a.nb_invalides })) : null,
      a.invalides.length ? h("ul", { class: "who" }, a.invalides.map((i) => h("li", {},
        tr("donnees.cabinet_invalide_ligne", { nom: isoler(i.nom || "?"), raison: raison(i.raison) })))) : null,
      a.messages_ignores ? h("p", { class: "msg err", role: "note" }, tr("donnees.cabinet_messages", { n: a.messages_ignores })) : null,
    ] });
  return h("section", { class: "panel" }, h("h3", {}, tr("donnees.cabinet_titre")),
    h("div", { class: "row" }, champ), resume, confirmer, msg);
}

function panneauApparence() {
  const msg = h("p", { class: "msg", role: "status" });
  const CHOIX = [["auto", tr("apparence.auto"), tr("apparence.auto_precision")], ["clair", tr("apparence.clair"), ""],
    ["sombre", tr("apparence.sombre"), ""]];
  const marquer = () => boutons.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.choix === themeChoisi)));
  const boutons = CHOIX.map(([valeur, libelle, precision]) => h("button", { type: "button", class: "choix-theme",
    "data-choix": valeur, onclick: async () => {
      const avant = themeChoisi;
      appliquerTheme(valeur); marquer(); // appliqué tout de suite, retenu sur le compte ensuite
      try { await api("/auth/reglages", { method: "PUT", json: { theme: valeur } }); me.theme = valeur; flash(msg, tr("apparence.enregistree"), "ok"); }
      catch (e) { appliquerTheme(avant); marquer(); flash(msg, e.message, "err"); }
    } }, libelle, precision && h("span", { class: "who" }, ` (${precision})`)));
  marquer();
  return h("section", { class: "panel" }, h("h3", {}, tr("apparence.titre")),
    h("div", { class: "row choix-groupe", role: "group", "aria-label": tr("apparence.groupe") }, boutons), msg);
}

// Couleur du site (étape 12.12c, demande du propriétaire : « un arc-en-ciel, bien présenté, pas une liste de 30
// couleurs ») : une barre arc-en-ciel et son curseur ; tout le site change en direct pendant qu'il glisse. Étape 20.1
// (demande du 28/10) : retenue toute seule dès que le curseur s'arrête, comme le thème clair / sombre ; plus de bouton
// « Enregistrer » ni de bloc d'aperçu.
function panneauCouleur() {
  const msg = h("p", { class: "msg", role: "status" });
  const ligneNom = h("p", { class: "couleur-nom", "aria-hidden": "true" });
  let table = null, attente = null;
  const retenue = () => (me.couleur == null ? table.defaut : (Math.round(me.couleur / table.pas) * table.pas) % 360);
  const curseur = h("input", { type: "range", class: "arc-en-ciel", id: "r-couleur", min: 0, max: 355, step: 5,
    disabled: true, "aria-label": tr("couleur.titre"),
    oninput: () => { montrer(); clearTimeout(attente); attente = setTimeout(enregistrer, 500); } });
  async function enregistrer() {
    if (Number(curseur.value) === retenue()) return;
    try {
      me = await api("/auth/reglages", { method: "PUT", json: { couleur: Number(curseur.value) } });
      appliquerCouleurs(me.palette); flash(msg, tr("couleur.enregistree"), "ok");
    } catch (e) { flash(msg, e.message, "err"); curseur.value = retenue(); montrer(); }
  }
  const origine = h("button", { class: "btn ghost", type: "button", disabled: true,
    onclick: () => { curseur.value = table.defaut; montrer(); enregistrer(); } }, tr("couleur.origine"));
  function montrer() {
    const teinte = Number(curseur.value), p = table.palettes.find((x) => x.teinte === teinte);
    appliquerCouleurs({ clair: p.clair, sombre: p.sombre }, false); // tout le site change pendant qu'il glisse
    ligneNom.textContent = tr("couleur.nom", { nom: nomCouleur(teinte) });
    curseur.setAttribute("aria-valuetext", nomCouleur(teinte));
    curseur.style.setProperty("--pouce", p.vive);
    origine.disabled = teinte === table.defaut;
  }
  api("/couleurs").then((t) => {
    table = t;
    curseur.style.setProperty("--arc", `linear-gradient(90deg, ${t.palettes.map((x) => x.vive).join(", ")})`);
    curseur.value = retenue(); curseur.disabled = false; montrer();
  }).catch((e) => flash(msg, e.message, "err"));
  return h("section", { class: "panel" }, h("h3", {}, tr("couleur.titre")),
    ligneNom, curseur, h("div", { class: "row" }, origine), msg);
}

// Nom de la teinte (degrés du cercle des couleurs d'app/couleurs.py), lu sous la barre et par le lecteur d'écran.
function nomCouleur(teinte) {
  const NOMS = [[20, tr("couleur.rose")], [40, tr("couleur.rouge")], [75, tr("couleur.orange")], [115, tr("couleur.jaune")],
    [150, tr("couleur.vert")], [200, tr("couleur.turquoise")], [262, tr("couleur.bleu")], [290, tr("couleur.indigo")],
    [320, tr("couleur.violet")], [360, tr("couleur.rose")]];
  return NOMS.find(([fin]) => teinte < fin)[1];
}

// Langue (étape 11.7) : retenue sur le compte. Le dictionnaire est chargé AVANT d'enregistrer (une langue qui ne se
// charge pas n'est pas enregistrée), puis tout l'écran est redessiné dans la nouvelle langue, menu compris.
function panneauLangue() {
  const msg = h("p", { class: "msg", role: "alert" });
  const liste = h("select", { onchange: async () => {
    const choisie = liste.value;
    try {
      await lireDictionnaire(choisie);
      me = await api("/auth/reglages", { method: "PUT", json: { langue: choisie } });
      await appliquerLangue(me.langue);
      // Le chat de Jarvis (hors de l'écran redessiné) est reconstruit dans la nouvelle langue ; sa conversation repart
      // de zéro, comme après un rechargement de la page.
      const jarvis = document.getElementById("jarvis-widget");
      if (jarvis) { jarvis.remove(); document.body.classList.remove("jarvis-ouvert"); }
      renderShell();
    } catch (e) { liste.value = langue; flash(msg, e.message, "err"); }
  } }, optionsLangues());
  liste.value = langue;
  return h("section", { class: "panel" }, h("h3", {}, tr("langue.titre")),
    field(tr("langue.application"), liste, "r-langue"),
    msg);
}

// Double authentification (étape 6.3b), dans les Réglages depuis l'étape 11.6.
function panneau2FA() {
  const panel = h("section", { class: "panel" });
  const msg = h("p", { class: "msg", role: "alert" });

  const showCodes = (codes) => {
    // Codes de secours : affichés UNE seule fois (le serveur n'en garde que l'empreinte).
    const texte = tr("double_auth.fichier_titre", { email: me.email }) + "\n" + tr("double_auth.fichier_regle") + "\n\n" +
      codes.join("\n") + "\n";
    panel.replaceChildren(
      h("h3", {}, tr("double_auth.activee_titre")),
      h("p", {}, tr("double_auth.codes_conseil")),
      h("ul", { class: "codes" }, codes.map((c) => h("li", {}, c))),
      h("div", { class: "row" },
        h("button", { class: "btn ghost", type: "button",
          onclick: () => download(new Blob([texte], { type: "text/plain" }), tr("double_auth.fichier_nom")) },
          tr("double_auth.telecharger")),
        h("button", { class: "btn", type: "button", onclick: () => (me.double_auth_requise ? boot() : route()) }, tr("double_auth.conserves"))));
  };

  const showSetup = async () => {
    const s = await api("/auth/2fa/setup", { method: "POST" });
    const code = h("input", { type: "text", inputMode: "numeric", autocomplete: "one-time-code", maxLength: 6, required: true });
    panel.replaceChildren(
      h("h3", {}, tr("double_auth.activer_titre")),
      h("ol", {},
        h("li", {}, tr("double_auth.etape_installer")),
        h("li", {}, tr("double_auth.etape_scanner")),
      ),
      h("img", { class: "qr", src: s.qr_code, alt: tr("double_auth.qr") }),
      h("p", { class: "who" }, tr("double_auth.cle"), h("code", { class: "secret" }, s.secret)),
      h("form", { onsubmit: async (e) => {
        e.preventDefault();
        try {
          const r = await api("/auth/2fa/enable", { method: "POST", json: { code: code.value.trim() } });
          token = r.access_token; sessionStorage.setItem("ms_token", token); // autres sessions révoquées
          showCodes(r.recovery_codes);
        }
        catch (err) { flash(msg, err.message, "err"); }
      } },
        field(tr("double_auth.etape_code"), code, "s-code"),
        msg,
        h("div", { class: "row" },
          h("button", { class: "btn", type: "submit" }, tr("double_auth.activer")),
          h("button", { class: "btn ghost", type: "button", onclick: () => (me.double_auth_requise ? renderDoubleAuthObligatoire() : route()) }, tr("commun.annuler")))));
    code.focus();
  };

  if (!me.totp_enabled) {
    panel.append(
      h("h3", {}, tr("double_auth.etat_desactivee")),
      h("p", {}, tr("double_auth.desactivee_texte")),
      msg,
      h("button", { class: "btn", type: "button", onclick: async () => {
        try { await showSetup(); } catch (err) { flash(msg, err.message, "err"); }
      } }, tr("double_auth.activer_bouton")));
    return panel;
  }

  const password = h("input", { type: "password", autocomplete: "current-password", required: true });
  const code = h("input", { type: "text", autocomplete: "one-time-code", maxLength: 20, required: true });
  panel.append(
    h("h3", {}, tr("double_auth.etat_activee")),
    h("p", {}, tr("double_auth.activee_texte")),
    h("form", { onsubmit: async (e) => {
      e.preventDefault();
      try {
        await api("/auth/2fa/disable", { method: "POST", json: { password: password.value, code: code.value.trim() } });
        route();
      } catch (err) { flash(msg, err.message, "err"); }
    } },
      h("div", { class: "grid2" }, field(tr("commun.mot_de_passe"), password, "s-pass"),
        field(tr("double_auth.code_ou_secours"), code, "s-otp")),
      msg,
      h("button", { class: "btn danger", type: "submit" }, tr("double_auth.desactiver"))));
  return panel;
}

// Fermer son compte (18.7h : règle 5.1.1(v) d'Apple, droit de la personne). Mot de passe + code de double authentification si
// elle est activée. Accès coupé tout de suite ; RIEN n'est effacé avant le délai de grâce (le serveur donne la date).
function panneauFermeture() {
  const msg = h("p", { class: "msg", role: "alert" });
  const mdp = h("input", { type: "password", autocomplete: "current-password", required: true });
  const code = h("input", { type: "text", autocomplete: "one-time-code", inputMode: "numeric", maxLength: 20 });
  const accord = h("input", { type: "checkbox", id: "fermeture-accord" });
  const bouton = h("button", { class: "btn danger", type: "submit", id: "fermeture-bouton", disabled: true }, tr("fermeture.bouton"));
  accord.addEventListener("change", () => { bouton.disabled = !accord.checked; });
  return h("section", { class: "panel" },
    h("h3", {}, tr("fermeture.titre")),
    h("p", { class: "who" }, tr("fermeture.aide", { jours: 30 })),
    h("p", { class: "who" }, tr("fermeture.avertissement")),
    h("form", { onsubmit: async (e) => {
      e.preventDefault();
      try {
        const r = await api("/auth/fermeture", { method: "POST", json: { password: mdp.value, code: code.value.trim() || null } });
        logout(tr("fermeture.fait", { date: fmtDay(r.efface_apres.slice(0, 10)) }), false);
      } catch (err) { flash(msg, err.message, "err"); }
    } },
      field(tr("commun.mot_de_passe"), mdp, "fermeture-mdp"),
      me && me.totp_enabled ? field(tr("fermeture.code"), code, "fermeture-code") : null,
      h("label", { class: "accord", for: "fermeture-accord" }, accord, tr("fermeture.confirmer")),
      msg, bouton));
}
