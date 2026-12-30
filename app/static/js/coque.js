"use strict";
// MedScribe — Shell: mandatory 2FA, menu, patients in the menu, router, recording bar, warnings banner.

// ---------- Application shell ----------
// Step 14.3e2: two-factor authentication required and not yet turned on → this screen only (the server refuses
// everything else).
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

  // Left menu (step 8.1): always on the left (on the right in Hebrew and Arabic); on a small screen, it becomes a
  // drawer opened by ☰.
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
        // Month calendar (step 9.3): a small icon, highlighted when the page is open (markActive).
        h("button", { class: "side-agenda", id: "lien-agenda", type: "button", "aria-label": tr("menu.agenda"),
          title: tr("menu.agenda"), onclick: () => { location.hash = "#/agenda"; } },
        "📅", h("span", { class: "pastille", id: "pastille-agenda", hidden: true })),
        // Messages (step 16.5d): the doctor's MedScribe mailbox, with the number of unread e-mails.
        h("button", { class: "side-agenda side-messagerie", id: "lien-messagerie", type: "button",
          "aria-label": tr("messagerie.menu"), title: tr("messagerie.menu"), onclick: () => { location.hash = "#/messagerie"; } },
        "✉️", h("span", { class: "pastille", id: "pastille-messagerie", hidden: true }))),
      h("div", { class: "side-label", id: "plist-titre" }, tr("menu.patients_titre")),
      h("ul", { class: "plist", id: "plist", "aria-labelledby": "plist-titre" })),
    h("div", { class: "voile", onclick: () => menu(false) }),
    // Doctor's account: discreet, at the top right (common practice; it is not what they look at every day).
    h("div", { class: "contenu" }, h("div", { class: "barre-haut" }, compteMenu()),
      // Step 17.5: “recording” visible on every page (except the patient's file, which has the recorder).
      h("div", { class: "barre-enregistrement", id: "barre-enregistrement", role: "status", hidden: true }),
      h("main", { class: "main", id: "main" }))));
  clearInterval(minuteurBarre);
  minuteurBarre = setInterval(majBarreEnregistrement, 500);
  appliquerTheme(me.theme); // theme kept on the account (Settings), the same on all their devices
  appliquerCouleurs(me.palette); // site colour kept on the account (step 12.12c)
  carteMedecin();
  chargerPhoto().then(carteMedecin); // the photo arrives later: the initials are shown meanwhile
  loadPatients();
  route();
  initJarvis();
}

// Settings: in the account menu (the doctor's name, at the top). The ⚙️ button that duplicated it at the top left was
// removed at step 12.2, at the owner's request.

// “MedScribe” goes back to the home screen, as on most sites.
const marque = () => h("a", { class: "brand", href: "#/", title: tr("menu.accueil") },
  h("span", { class: "brand-mark", "aria-hidden": "true" }, "M"), "MedScribe");

// Account menu (at the top right): the doctor's name, “My account”, “Log out”. Native <details>: opens on click, closes
// when clicking elsewhere or changing page.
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

// The doctor's photo if there is one, otherwise their initials (account badge, “My account” page).
function avatarMedecin(cls) {
  if (photoMedecin) return h("img", { class: "avatar photo " + cls, src: photoMedecin, alt: "" });
  const mots = me.full_name.split(/\s+/).filter(Boolean);
  return h("span", { class: "avatar " + cls, "aria-hidden": "true" },
    ((mots[0] || "")[0] || "") + ((mots.length > 1 ? mots[mots.length - 1] : "")[0] || ""));
}

async function chargerPhoto() {
  try { photoMedecin = me && me.a_photo ? (await api("/auth/photo")).photo : null; }
  catch { photoMedecin = null; } // no photo shown: the initials are enough
}

// The doctor's name and photo in the account menu (updated when they change their profile or photo).
function carteMedecin() {
  if (!me) return;
  document.querySelectorAll(".compte-nom").forEach((el) => { el.textContent = tr("medecin.titre", { nom: me.full_name }); });
  document.querySelectorAll(".compte-spec").forEach((el) => { el.textContent = me.specialty || ""; });
  document.querySelectorAll(".compte-init").forEach((el) => { el.replaceChildren(avatarMedecin("petit")); });
}

document.addEventListener("click", (e) => {
  document.querySelectorAll("details.compte[open]").forEach((d) => { if (!d.contains(e.target)) d.open = false; });
});

// Patients menu, in pages of 100 (18.3: a practice has ~2,000): the title gives the real total, “Show more” adds the
// next page (`suite`) under the ones already there.
async function loadPatients(q = "", suite = false) {
  const list = document.getElementById("plist");
  if (!list) return;
  const seq = suite ? listSeq : ++listSeq;
  const deja = suite ? list.querySelectorAll("button[data-id]").length : 0;
  try {
    const { liste: patients, total } = await api(`/patients?q=${encodeURIComponent(q)}&offset=${deja}`, { total: true });
    if (seq !== listSeq) return; // a more recent search was started in the meantime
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
  appliquerCouleurs(me.palette); // Settings left during a colour preview: the saved colour comes back
  clearTimeout(pollTimer);
  document.querySelectorAll(".zikaron-robot").forEach((r) => r.remove()); // the archives' colour is set again by their page
  releaseMic(); // file left: resets the recorder, except a live listening that goes on (17.5)
  
  // Clean up the Copilot's memory
  copilotListeners.forEach(cb => window.removeEventListener("copilot-action", cb));
  copilotListeners = [];
  
  const [, kind, id] = location.hash.split("/");
  if (kind !== "new") rdvARattacher = null;
  const shell = document.querySelector(".shell");
  if (shell) shell.classList.remove("menu-ouvert"); // small screen: the drawer closes when the page changes
  document.querySelectorAll("details.compte").forEach((d) => { d.open = false; });
  document.querySelectorAll("dialog.fenetre").forEach((d) => d.remove()); // a window does not survive a page change
  // Rendered in a detached container: if the user navigates during loading, this outdated render is thrown away instead
  // of piling up in the page.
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
  // “Archives” space (step 12.13): light brown look (not saved: the next page puts back the doctor's colour) and Jarvis
  // hidden, because it has no access to the archives.
  if (stage.couleurs) appliquerCouleurs(stage.couleurs, false);
  document.body.classList.toggle("en-archives", kind === "archives");
  if (kind !== "archives") Object.assign(zikaronEtat, { echanges: [], resultats: [], ouvert: false }); // erased outside the archives
  activePatient = active;
  releaseMic = stage.releaseMic || (() => {});
  main.replaceChildren(...stage.childNodes);
  // New screen: we start again from the top (on a phone, the file opened scrolled like the previous list). Same address
  // (refresh, action): the doctor keeps their place.
  if (location.hash !== dernierEcran) window.scrollTo(0, 0);
  dernierEcran = location.hash;
  markActive();
  majPastilleMessagerie();
  majPastilleAgenda();
}

// Badge of a menu icon (messages 16.5d, calendar 19.5): a number, hidden at zero, “99+” beyond. A comfort: an error
// does not get in the way.
async function majPastille(id, compter) {
  const pastille = document.getElementById(id);
  if (!pastille) return;
  try {
    const n = await compter();
    pastille.textContent = n > 99 ? "99+" : String(n);
    pastille.hidden = n === 0;
  } catch { /* nothing */ }
}
window.addEventListener("hashchange", route);

// ---------- Continuous recording across the whole site (step 17.5) ----------
// The SAME recorder stays alive when the doctor leaves the file (calendar, another patient, Jarvis...); only “Finish”,
// logout, closing the tab or a microphone cut stop it. This bar reminds them of it.
let minuteurBarre = null;

function arreterEnregistrementGlobal() {
  const g = enregistrementGlobal;
  enregistrementGlobal = null;
  if (g && g.pane) g.pane.reset(); // logout: a cut (13.1c2), what was said is sent and stays kept on the computer
  majBarreEnregistrement();
}

function majBarreEnregistrement() {
  const barre = document.getElementById("barre-enregistrement");
  if (!barre) return;
  let g = enregistrementGlobal;
  const etat = g && g.pane ? g.pane.etat() : null;
  if (etat && !etat.enCours && !g.redaction) g = enregistrementGlobal = null; // reset elsewhere
  if (!g || location.hash === `#/p/${g.patientId}` || (g.pret && location.hash === `#/c/${g.cid}`)) {
    if (g && g.pret && location.hash === `#/c/${g.cid}`) enregistrementGlobal = null; // report open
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
  // Buttons recreated only when the state changes (otherwise the click or the focus would be lost every 500 ms).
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
  ].filter(Boolean)); // replaceChildren() would write “false” for a missing button
}

// Warnings banner at the top of the page, redrawn by appliquerLangue (it follows the interface's language).
function afficherBandeau() {
  const alertes = [];
  // Step 11.1: a server that does not confirm its code is up to date (started before an update without --reload, or too
  // old to know) serves this interface with an outdated API → broken screens. We say so clearly.
  if ("demo" in config && config.code_a_jour !== true) alertes.push(tr("bandeau.ancien_code"));
  // Step 11.3: database left at an old migration → missing tables or columns, pages in error.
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
// The fixed menu sits under the banner (its height changes with the screen width and the language).
const mesurerBandeau = () => document.documentElement.style.setProperty("--bandeau", $banner.offsetHeight + "px");
window.addEventListener("resize", mesurerBandeau);
