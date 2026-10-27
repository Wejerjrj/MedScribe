"use strict";
// MedScribe — Coque : 2FA obligatoire, menu, patients du menu, routeur, barre d'enregistrement, bandeau d'alertes.

// ---------- Coque de l'application ----------
// Étape 14.3e2 : double authentification exigée et pas encore activée → ce seul écran (le serveur refuse tout le reste).
function renderDoubleAuthObligatoire() {
  $app.replaceChildren(h("main", { class: "main", style: "max-width:640px;margin:2rem auto;padding:0 16px" },
    h("h1", {}, tr("double_auth.obligatoire_titre")), h("p", {}, tr("double_auth.obligatoire_texte")),
    panneau2FA(),
    h("button", { class: "btn ghost", type: "button", onclick: () => deconnexionVoulue() }, tr("menu.deconnexion"))));
}

function renderShell() {
  if (me.double_auth_requise) { renderDoubleAuthObligatoire(); return; }
  const search = h("input", { type: "search", placeholder: tr("menu.rechercher"), "aria-label": tr("menu.rechercher"),
    oninput: () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => loadPatients(search.value), 250); } });

  // Menu de gauche (étape 8.1) : toujours à gauche (à droite en hébreu et en arabe) ; sur petit écran, il devient un
  // tiroir ouvert par ☰.
  const menu = (ouvert) => document.querySelector(".shell").classList.toggle("menu-ouvert", ouvert);
  $app.replaceChildren(h("div", { class: "shell" },
    h("header", { class: "topbar" },
      h("button", { class: "menu-btn", type: "button", "aria-label": tr("menu.ouvrir"), onclick: () => menu(true) }, "☰"),
      marque(), compteMenu()),
    h("nav", { class: "side", "aria-label": tr("menu.principal") },
      h("div", { class: "side-head" }, h("div", { class: "row side-marque" }, marque()),
        h("button", { class: "menu-close", type: "button", "aria-label": tr("menu.fermer"), onclick: () => menu(false) }, "✕")),
      search,
      h("div", { class: "side-actions" },
        h("button", { class: "btn side-new", onclick: () => { location.hash = "#/new"; } }, tr("menu.nouveau_patient")),
        // Agenda du mois (étape 9.3) : une petite icône, en évidence quand la page est ouverte (markActive).
        h("button", { class: "side-agenda", id: "lien-agenda", type: "button", "aria-label": tr("menu.agenda"),
          title: tr("menu.agenda"), onclick: () => { location.hash = "#/agenda"; } },
        "📅", h("span", { class: "pastille", id: "pastille-agenda", hidden: true })),
        // Messagerie (étape 16.5d) : la boîte MedScribe du médecin, avec le nombre d'e-mails non lus.
        h("button", { class: "side-agenda side-messagerie", id: "lien-messagerie", type: "button",
          "aria-label": tr("messagerie.menu"), title: tr("messagerie.menu"), onclick: () => { location.hash = "#/messagerie"; } },
        "✉️", h("span", { class: "pastille", id: "pastille-messagerie", hidden: true }))),
      h("div", { class: "side-label", id: "plist-titre" }, tr("menu.patients_titre")),
      h("ul", { class: "plist", id: "plist", "aria-labelledby": "plist-titre" })),
    h("div", { class: "voile", onclick: () => menu(false) }),
    // Compte du médecin : discret, en haut à droite (usage courant ; ce n'est pas ce qu'il consulte au quotidien).
    h("div", { class: "contenu" }, h("div", { class: "barre-haut" }, compteMenu()),
      // Étape 17.5 : « on enregistre » visible sur toutes les pages (sauf la fiche du patient, qui a l'enregistreur).
      h("div", { class: "barre-enregistrement", id: "barre-enregistrement", role: "status", hidden: true }),
      h("main", { class: "main", id: "main" }))));
  clearInterval(minuteurBarre);
  minuteurBarre = setInterval(majBarreEnregistrement, 500);
  appliquerTheme(me.theme); // thème retenu sur le compte (Réglages), le même sur tous ses appareils
  appliquerCouleurs(me.palette); // couleur du site retenue sur le compte (étape 12.12c)
  carteMedecin();
  chargerPhoto().then(carteMedecin); // la photo arrive après : les initiales s'affichent en attendant
  loadPatients();
  route();
  initJarvis();
}

// Réglages : dans le menu du compte (nom du médecin, en haut). Le bouton ⚙️ qui faisait doublon en haut à gauche a été
// retiré à l'étape 12.2, à la demande du propriétaire.

// « MedScribe » ramène à l'accueil, comme sur la plupart des sites.
const marque = () => h("a", { class: "brand", href: "#/", title: tr("menu.accueil") },
  h("span", { class: "brand-mark", "aria-hidden": "true" }, "M"), "MedScribe");

// Menu du compte (en haut à droite) : nom du médecin, « Mon compte », « Déconnexion ». <details> natif : s'ouvre au
// clic, se referme quand on clique ailleurs ou qu'on change de page.
function compteMenu() {
  return h("details", { class: "compte" },
    h("summary", { "aria-label": tr("menu.mon_compte") },
      h("span", { class: "compte-init" }), h("span", { class: "compte-nom" })),
    h("div", { class: "compte-menu" },
      h("p", { class: "compte-id" }, h("strong", { class: "compte-nom" }), h("span", { class: "compte-spec" })),
      h("button", { type: "button", onclick: () => { location.hash = "#/securite"; } }, tr("menu.mon_compte")),
      h("button", { type: "button", onclick: () => { location.hash = "#/reglages"; } }, tr("menu.reglages")),
      h("button", { type: "button", onclick: () => deconnexionVoulue() }, tr("menu.deconnexion"))));
}

// Photo du médecin si elle existe, sinon ses initiales (pastille du compte, page « Mon compte »).
function avatarMedecin(cls) {
  if (photoMedecin) return h("img", { class: "avatar photo " + cls, src: photoMedecin, alt: "" });
  const mots = me.full_name.split(/\s+/).filter(Boolean);
  return h("span", { class: "avatar " + cls, "aria-hidden": "true" },
    ((mots[0] || "")[0] || "") + ((mots.length > 1 ? mots[mots.length - 1] : "")[0] || ""));
}

async function chargerPhoto() {
  try { photoMedecin = me && me.a_photo ? (await api("/auth/photo")).photo : null; }
  catch { photoMedecin = null; } // pas de photo affichée : les initiales suffisent
}

// Nom et photo du médecin dans le menu du compte (mis à jour quand il modifie son profil ou sa photo).
function carteMedecin() {
  if (!me) return;
  document.querySelectorAll(".compte-nom").forEach((el) => { el.textContent = tr("medecin.titre", { nom: me.full_name }); });
  document.querySelectorAll(".compte-spec").forEach((el) => { el.textContent = me.specialty || ""; });
  document.querySelectorAll(".compte-init").forEach((el) => { el.replaceChildren(avatarMedecin("petit")); });
}

document.addEventListener("click", (e) => {
  document.querySelectorAll("details.compte[open]").forEach((d) => { if (!d.contains(e.target)) d.open = false; });
});

// Menu des patients, par pages de 100 (18.3 : un cabinet en a ~2 000) : le titre donne le vrai total, « Afficher la
// suite » ajoute la page suivante (`suite`) sous celles déjà là.
async function loadPatients(q = "", suite = false) {
  const list = document.getElementById("plist");
  if (!list) return;
  const seq = suite ? listSeq : ++listSeq;
  const deja = suite ? list.querySelectorAll("button[data-id]").length : 0;
  try {
    const { liste: patients, total } = await api(`/patients?q=${encodeURIComponent(q)}&offset=${deja}`, { total: true });
    if (seq !== listSeq) return; // une recherche plus récente a été lancée entre-temps
    document.getElementById("plist-titre").textContent = q ? tr("menu.resultats", { n: total })
      : tr("menu.patients_nombre", { n: total });
    const lignes = patients.map((p) => h("li", {},
      h("button", { type: "button", "data-id": p.id, onclick: () => { location.hash = "#/p/" + p.id; } },
        h("span", { class: "avatar " + classeAvatar(p.id), "aria-hidden": "true" }, initiales(p)),
        h("span", { class: "pl-txt" }, h("span", { class: "pl-nom" }, `${p.nom.toUpperCase()} ${p.prenom}`),
          h("span", { class: "pl-meta" }, [age(p.date_naissance), { F: tr("sexe.femme"), M: tr("sexe.homme") }[p.sexe]]
            .filter(Boolean).join(" · "))))));
    if (suite) { list.querySelectorAll(".plist-suite").forEach((li) => li.remove()); list.append(...lignes); }
    else list.replaceChildren(...lignes);
    if (!deja && !patients.length) list.append(h("li", { class: "who" }, q ? tr("menu.aucun_resultat") : tr("menu.aucun_patient")));
    if (patients.length && deja + patients.length < total) {
      list.append(h("li", { class: "plist-suite" }, h("button", { type: "button", onclick: () => loadPatients(q, true) },
        tr("menu.suite"))));
    }
    markActive();
  } catch (e) { if (seq === listSeq) list.replaceChildren(h("li", { class: "msg err" }, e.message)); }
}

function markActive() {
  document.querySelectorAll("#plist button").forEach((b) => {
    if (+b.dataset.id === activePatient) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current");
  });
  const agenda = document.getElementById("lien-agenda");
  if (agenda) agenda.toggleAttribute("aria-current", location.hash.startsWith("#/agenda"));
  const messagerie = document.getElementById("lien-messagerie");
  if (messagerie) messagerie.toggleAttribute("aria-current", location.hash.startsWith("#/messagerie"));
}

async function route() {
  const main = document.getElementById("main");
  if (!me || !main) return;
  const seq = ++routeSeq;
  appliquerCouleurs(me.palette); // Réglages quittés pendant un aperçu de couleur : la couleur retenue revient
  clearTimeout(pollTimer);
  document.querySelectorAll(".zikaron-robot").forEach((r) => r.remove()); // celui des archives est reposé par leur page
  releaseMic(); // fiche quittée : remet l'enregistreur à zéro, sauf une écoute en direct qui continue (17.5)
  
  // Nettoyage de la mémoire du Copilot
  copilotListeners.forEach(cb => window.removeEventListener("copilot-action", cb));
  copilotListeners = [];
  
  const [, kind, id] = location.hash.split("/");
  if (kind !== "new") rdvARattacher = null;
  const shell = document.querySelector(".shell");
  if (shell) shell.classList.remove("menu-ouvert"); // petit écran : le tiroir se ferme quand on change de page
  document.querySelectorAll("details.compte").forEach((d) => { d.open = false; });
  document.querySelectorAll("dialog.fenetre").forEach((d) => d.remove()); // une fenêtre ne survit pas au changement de page
  // Rendu dans un conteneur détaché : si l'utilisateur navigue pendant le chargement, ce rendu périmé est jeté
  // au lieu de s'empiler dans la page.
  const stage = h("div", {});
  let active = null;
  try {
    if (kind === "p" && location.hash.split("/")[3] === "historique") active = await viewHistoriquePatient(stage, +id);
    else if (kind === "p" && location.hash.split("/")[3] === "messages") active = await viewMessagesPatient(stage, +id);
    else if (kind === "p" && location.hash.split("/")[3] === "espace") active = await viewEspacePatient(stage, +id);
    else if (kind === "p") active = await viewPatient(stage, +id);
    else if (kind === "c") active = await viewConsultation(stage, +id, location.hash.split("/")[3] === "modifier");
    else if (kind === "new") viewNewPatient(stage);
    else if (kind === "securite") await viewSecurity(stage);
    else if (kind === "reglages") await viewReglages(stage);
    else if (kind === "signature") viewSignature(stage);
    else if (kind === "agenda") await viewAgenda(stage);
    else if (kind === "messagerie") await viewMessagerie(stage);
    else if (kind === "archives") await viewArchives(stage, id, location.hash.split("/")[3]);
    else if (kind === "edit") { viewEditPatient(stage, await api("/patients/" + +id)); active = +id; }
    else await viewAccueil(stage);
  } catch (e) { stage.replaceChildren(h("p", { class: "msg err", role: "alert" }, e.message)); }
  if (seq !== routeSeq) return;
  // Espace « Archives » (étape 12.13) : ambiance marron clair (pas retenue : la page suivante remet la couleur du
  // médecin) et Jarvis caché, car il n'a pas accès aux archives.
  if (stage.couleurs) appliquerCouleurs(stage.couleurs, false);
  document.body.classList.toggle("en-archives", kind === "archives");
  if (kind !== "archives") Object.assign(zikaronEtat, { echanges: [], resultats: [], ouvert: false }); // effacée hors des archives
  activePatient = active;
  releaseMic = stage.releaseMic || (() => {});
  main.replaceChildren(...stage.childNodes);
  // Nouvel écran : on repart du haut (sur téléphone, la fiche s'ouvrait défilée comme la liste d'avant). Même adresse
  // (rafraîchissement, action) : le médecin garde sa place.
  if (location.hash !== dernierEcran) window.scrollTo(0, 0);
  dernierEcran = location.hash;
  markActive();
  majPastilleMessagerie();
  majPastilleAgenda();
}

// Pastille d'une icône du menu (messagerie 16.5d, agenda 19.5) : un nombre, cachée à zéro, « 99+ » au-delà.
// Un confort : une erreur ne dérange pas.
async function majPastille(id, compter) {
  const pastille = document.getElementById(id);
  if (!pastille) return;
  try {
    const n = await compter();
    pastille.textContent = n > 99 ? "99+" : String(n);
    pastille.hidden = n === 0;
  } catch { /* rien */ }
}
window.addEventListener("hashchange", route);

// ---------- Enregistrement continu dans tout le site (étape 17.5) ----------
// Le MÊME enregistreur reste vivant quand le médecin quitte la fiche (agenda, autre patient, Jarvis...) ; seuls
// « Terminer », la déconnexion, la fermeture de l'onglet ou une coupure du micro l'arrêtent. Cette barre le rappelle.
let minuteurBarre = null;

function arreterEnregistrementGlobal() {
  const g = enregistrementGlobal;
  enregistrementGlobal = null;
  if (g && g.pane) g.pane.reset(); // déconnexion : coupure (13.1c2), ce qui a été dit part et reste gardé sur le poste
  majBarreEnregistrement();
}

function majBarreEnregistrement() {
  const barre = document.getElementById("barre-enregistrement");
  if (!barre) return;
  let g = enregistrementGlobal;
  const etat = g && g.pane ? g.pane.etat() : null;
  if (etat && !etat.enCours && !g.redaction) g = enregistrementGlobal = null; // remis à zéro ailleurs
  if (!g || location.hash === `#/p/${g.patientId}` || (g.pret && location.hash === `#/c/${g.cid}`)) {
    if (g && g.pret && location.hash === `#/c/${g.cid}`) enregistrementGlobal = null; // compte-rendu ouvert
    barre.hidden = true; barre.replaceChildren(); delete barre.dataset.etat;
    return;
  }
  const genre = g.pret ? "pret" : g.redaction ? "redaction" : etat.coupe ? "coupe" : "enregistre";
  const texte = genre === "pret" ? tr("enreg.barre_pret", { nom: isoler(g.nom) })
    : genre === "redaction" ? tr("enreg.barre_redaction", { nom: isoler(g.nom) })
    : genre === "coupe" ? tr("enreg.barre_coupe", { nom: isoler(g.nom) })
    : tr("enreg.barre", { nom: isoler(g.nom), duree: dureeLue(etat.secondes) }) + (etat.alerte ? " — " + etat.alerte : "");
  barre.hidden = false;
  barre.className = "barre-enregistrement " + genre;
  if (barre.dataset.etat === genre + g.patientId) { barre.querySelector(".barre-texte").textContent = texte; return; }
  // Boutons recréés seulement quand l'état change (sinon le clic ou le focus se perdrait toutes les 500 ms).
  barre.dataset.etat = genre + g.patientId;
  const fiche = () => { location.hash = `#/p/${g.patientId}`; };
  barre.replaceChildren(...[
    h("span", { class: "barre-point", "aria-hidden": "true" }),
    h("span", { class: "barre-texte" }, texte),
    genre === "pret"
      ? h("button", { class: "btn small", type: "button", onclick: () => { location.hash = `#/c/${g.cid}`; } }, tr("enreg.barre_ouvrir"))
      : h("button", { class: "btn ghost small", type: "button", onclick: fiche }, tr("enreg.barre_revenir")),
    genre === "enregistre" && h("button", { class: "btn small", type: "button", id: "barre-terminer",
      onclick: () => g.pane.terminerEnCours() }, tr("enreg.barre_terminer")),
    genre === "pret" && h("button", { class: "btn ghost small", type: "button", "aria-label": tr("commun.fermer"),
      onclick: () => { enregistrementGlobal = null; majBarreEnregistrement(); } }, "×"),
  ].filter(Boolean)); // replaceChildren() écrirait « false » pour un bouton absent
}

// Bandeau d'alertes en haut de page, redessiné par appliquerLangue (il suit la langue de l'interface).
function afficherBandeau() {
  const alertes = [];
  // Étape 11.1 : un serveur qui ne confirme pas que son code est à jour (lancé avant une mise à jour sans --reload, ou
  // trop ancien pour le savoir) sert cette interface avec une API périmée → écrans cassés. On le dit clairement.
  if ("demo" in config && config.code_a_jour !== true) alertes.push(tr("bandeau.ancien_code"));
  // Étape 11.3 : base restée à une ancienne migration → tables ou colonnes manquantes, pages en erreur.
  if (config.base_a_jour === false) alertes.push(tr("bandeau.base"));
  if (config.demo) {
    alertes.push(tr("bandeau.demo"));
    if (config.llm_backend === "stub") alertes.push(tr("bandeau.ia_simulee"));
    if (config.demo_email) {
      alertes.push(tr("bandeau.identifiants",
        { email: isoler(config.demo_email), mot_de_passe: isoler(config.demo_password) }));
    }
    alertes.push(tr("bandeau.rien_de_reel"));
  }
  $banner.hidden = !alertes.length;
  $banner.textContent = alertes.join(" ");
  mesurerBandeau();
}
// Le menu fixe se place sous le bandeau (sa hauteur change selon la largeur de l'écran et la langue).
const mesurerBandeau = () => document.documentElement.style.setProperty("--bandeau", $banner.offsetHeight + "px");
window.addEventListener("resize", mesurerBandeau);
