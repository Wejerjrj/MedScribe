"use strict";
// MedScribe — Connexion, inscription, mot de passe oublié, déconnexion et session (inactivité, renouvellement).

// ---------- Connexion ----------

// Langue des écrans de connexion (étape 11.7), en bas du formulaire : retenue sur cet appareil ; une fois connecté,
// c'est celle du compte qui s'applique.
function choixLangueConnexion(redessiner) {
  const liste = h("select", { id: "f-langue", "aria-label": tr("connexion.langue"), onchange: async () => {
    await appliquerLangue(liste.value);
    redessiner();
  } }, optionsLangues());
  liste.value = langue;
  return h("p", { class: "auth-langue" }, h("span", { "aria-hidden": "true" }, "🌐"), liste);
}

function renderAuth(mode = "login", notice = "") {
  $app.replaceChildren();
  const msg = h("p", { class: "msg", role: "alert" }, notice);
  const profil = champsProfil({});
  const inputs = {
    email: h("input", { type: "email", autocomplete: "username", required: true, value: config.demo ? (config.demo_email || "demo@medscribe.dev") : "" }),
    password: h("input", { type: "password", autocomplete: mode === "login" ? "current-password" : "new-password", required: true, minLength: mode === "login" ? 1 : 10,
      value: config.demo && mode === "login" ? (config.demo_password || "") : "" }),
    otp: h("input", { type: "text", inputMode: "numeric", autocomplete: "one-time-code", maxLength: 20 }),
  };
  // Champ de double authentification : caché tant que le serveur ne le demande pas (mot de passe correct, 2FA activée).
  const otpField = field(tr("connexion.code_2fa"), inputs.otp, "f-otp");
  otpField.hidden = true;
  const reg = mode === "register";
  const form = h("form", { class: "auth", onsubmit: async (e) => {
    e.preventDefault(); flash(msg, "");
    try {
      if (reg) {
        await api("/auth/register", { method: "POST", json: {
          ...profil.valeurs(), email: inputs.email.value, password: inputs.password.value, langue } });
        location.hash = "#/signature"; // étape 12.7 : la signature est demandée juste après l'inscription
      }
      const params = new URLSearchParams({ username: inputs.email.value, password: inputs.password.value });
      if (!otpField.hidden && inputs.otp.value.trim()) params.set("otp", inputs.otp.value.trim());
      const t = await api("/auth/login", { method: "POST", form: params });
      token = t.access_token; sessionStorage.setItem("ms_token", token);
      lastActivity = lastRefresh = Date.now();
      await boot();
    } catch (err) {
      if (err.code === "serveur.code_requis") { // code stable du serveur (routers/auth.py : CODE_REQUIS), toutes langues
        otpField.hidden = false;
        inputs.otp.focus();
        flash(msg, tr("connexion.code_2fa_demande"));
      } else {
        flash(msg, err.message, "err");
      }
    }
  } },
  h("h1", {}, "MedScribe"),
  h("p", { class: "lead" }, reg ? tr("connexion.lead_inscription") : tr("connexion.lead")),
  reg && profil.champs,
  reg && h("p", { class: "who" }, tr("connexion.infos_profil")),
  field(tr("connexion.email"), inputs.email, "f-email"),
  field(reg ? tr("connexion.mot_de_passe_nouveau") : tr("commun.mot_de_passe"), inputs.password, "f-pass"),
  otpField,
  msg,
  h("div", { class: "row" },
    h("button", { class: "btn", type: "submit" }, reg ? tr("connexion.creer_compte") : tr("connexion.se_connecter")),
    (reg || config.allow_registration) && h("button", { class: "btn ghost", type: "button", onclick: () => renderAuth(reg ? "login" : "register") },
      reg ? tr("connexion.deja_compte") : tr("connexion.vers_inscription"))),
  !reg && h("p", {}, h("button", { class: "btn ghost small", type: "button", onclick: renderForgot }, tr("connexion.oublie"))),
  choixLangueConnexion(() => renderAuth(mode, notice)));
  $app.append(form);
}

// Mot de passe oublié : la réponse est toujours la même (on ne révèle pas quels e-mails ont un compte).
function renderForgot() {
  const email = h("input", { type: "email", autocomplete: "username", required: true });
  const msg = h("p", { class: "msg", role: "alert" });
  $app.replaceChildren(h("form", { class: "auth", onsubmit: async (e) => {
    e.preventDefault();
    try {
      const r = await api("/auth/password/forgot", { method: "POST", json: { email: email.value.trim() } });
      flash(msg, r.detail, "ok");
    } catch (err) { flash(msg, err.message, "err"); }
  } },
    h("h1", {}, tr("oubli.titre")),
    h("p", { class: "lead" }, tr("oubli.lead")),
    field(tr("connexion.email"), email, "f-forgot"), msg,
    h("div", { class: "row" },
      h("button", { class: "btn", type: "submit" }, tr("oubli.envoyer")),
      h("button", { class: "btn ghost", type: "button", onclick: () => renderAuth() }, tr("oubli.retour"))),
    choixLangueConnexion(renderForgot)));
}

// Page ouverte depuis le lien de l'e-mail : #/reinitialiser/<jeton> (après le « # » : jamais envoyé au serveur).
function renderReset(jeton) {
  const nouveau = h("input", { type: "password", autocomplete: "new-password", required: true, minLength: 10 });
  const confirmation = h("input", { type: "password", autocomplete: "new-password", required: true, minLength: 10 });
  const msg = h("p", { class: "msg", role: "alert" });
  $app.replaceChildren(h("form", { class: "auth", onsubmit: async (e) => {
    e.preventDefault();
    if (nouveau.value !== confirmation.value) { flash(msg, tr("mdp.differents"), "err"); return; }
    try {
      await api("/auth/password/reset", { method: "POST", json: { token: jeton, new_password: nouveau.value } });
      history.replaceState(null, "", location.pathname); // le jeton (déjà consommé) disparaît de la barre d'adresse
      renderAuth("login", tr("reinit.fait"));
    } catch (err) { flash(msg, err.message, "err"); }
  } },
    h("h1", {}, tr("reinit.titre")),
    field(tr("mdp.nouveau"), nouveau, "f-reset1"),
    field(tr("mdp.confirmation"), confirmation, "f-reset2"), msg,
    h("button", { class: "btn", type: "submit" }, tr("reinit.enregistrer")),
    choixLangueConnexion(() => renderReset(jeton))));
}

function logout(notice = "", revoke = true) {
  // Révocation côté serveur : le jeton ne doit plus servir, même s'il a été copié. Sans attendre la réponse.
  if (token && revoke) fetch("/api/auth/logout", { method: "POST", headers: { Authorization: "Bearer " + token } }).catch(() => {});
  routeSeq++; clearTimeout(pollTimer); releaseMic(); arreterEnregistrementGlobal();
  token = null; me = null; activePatient = null; photoMedecin = null; sessionStorage.removeItem("ms_token");
  cleAudio = null;
  if (location.hash) location.hash = ""; // sinon le médecin suivant retomberait sur la fiche du précédent
  // Le chat de Jarvis (hors de #app) contient la conversation et des noms de patients : il disparaît avec la session,
  // sinon le médecin suivant sur un poste partagé lirait la conversation du précédent.
  const jarvis = document.getElementById("jarvis-widget");
  if (jarvis) jarvis.remove();
  document.querySelectorAll(".zikaron-robot").forEach((r) => r.remove()); // idem pour Zikaron (archives)
  Object.assign(zikaronEtat, { echanges: [], resultats: [], ouvert: false });
  // Même raison pour une fenêtre restée ouverte (rendez-vous : nom du patient, motif), ex. déconnexion après inactivité.
  document.querySelectorAll("dialog.fenetre").forEach((d) => d.remove());
  renderAuth("login", notice);
}

// Étape 14.3b : déconnexion voulue par le médecin. L'audio pas encore reçu par le serveur (écoute coupée) est gardé
// sur ce poste (chiffré depuis 14.3b2) : s'il y en a, le médecin confirme, puis tout est effacé de ce poste. La déconnexion
// automatique (inactivité, session expirée) le garde : le médecin le reprendra après s'être reconnecté (48 h au plus).
async function deconnexionVoulue() {
  if ((await paquetsGardes.consultations()).length && !confirm(tr("direct.deconnexion_audio"))) return;
  await paquetsGardes.toutEffacer();
  await oublierNotifications();
  logout();
}

// 18.7g : après une déconnexion voulue, cet appareil ne reçoit plus les notifications de ce médecin (poste partagé).
// La déconnexion automatique (inactivité) les garde. Jamais bloquant.
async function oublierNotifications() {
  try {
    if (!("serviceWorker" in navigator)) return;
    const enregistrement = await navigator.serviceWorker.getRegistration();
    const s = enregistrement && enregistrement.pushManager && await enregistrement.pushManager.getSubscription();
    if (!s) return;
    await api("/push/abonnements", { method: "DELETE", json: { endpoint: s.endpoint } }).catch(() => {});
    await s.unsubscribe();
  } catch { /* la déconnexion continue */ }
}

// ---------- Session : déconnexion après inactivité, renouvellement tant que le médecin est actif ----------
let lastActivity = Date.now(), lastRefresh = Date.now();
for (const ev of ["keydown", "pointerdown", "pointermove", "touchstart", "scroll"]) {
  window.addEventListener(ev, () => { lastActivity = Date.now(); }, { passive: true, capture: true });
}
setInterval(async () => {
  if (!token) return;
  const now = Date.now();
  if (recordingNow) lastActivity = now; // consultation en cours d'enregistrement : le médecin parle, il ne tape pas
  const idleMin = config.idle_minutes || 15;
  if (now - lastActivity > idleMin * 60000) {
    // Écran laissé ouvert dans le cabinet : on ferme la session pour protéger les dossiers.
    logout(tr("session.inactivite", { n: idleMin }));
    return;
  }
  if (now - lastRefresh > 5 * 60000 && now - lastActivity < 5 * 60000) {
    try {
      const t = await api("/auth/refresh", { method: "POST" });
      token = t.access_token; sessionStorage.setItem("ms_token", token); lastRefresh = now;
    } catch { /* jeton déjà expiré : api() a déconnecté le médecin */ }
  }
}, 30000);
