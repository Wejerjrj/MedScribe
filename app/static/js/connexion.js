"use strict";
// MedScribe — Login, sign-up, forgotten password, logout and session (inactivity, renewal).

// ---------- Login ----------

// Language of the login screens (step 11.7), at the bottom of the form: kept on this device; once logged in, the
// account's language applies.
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
  // Two-factor authentication field: hidden as long as the server does not ask for it (correct password, 2FA turned
  // on).
  const otpField = field(tr("connexion.code_2fa"), inputs.otp, "f-otp");
  otpField.hidden = true;
  const reg = mode === "register";
  const form = h("form", { class: "auth", onsubmit: async (e) => {
    e.preventDefault(); flash(msg, "");
    try {
      if (reg) {
        await api("/auth/register", { method: "POST", json: {
          ...profil.valeurs(), email: inputs.email.value, password: inputs.password.value, langue } });
        location.hash = "#/signature"; // step 12.7: the signature is asked for right after sign-up
      }
      const params = new URLSearchParams({ username: inputs.email.value, password: inputs.password.value });
      if (!otpField.hidden && inputs.otp.value.trim()) params.set("otp", inputs.otp.value.trim());
      const t = await api("/auth/login", { method: "POST", form: params });
      token = t.access_token; sessionStorage.setItem("ms_token", token);
      lastActivity = lastRefresh = Date.now();
      await boot();
    } catch (err) {
      if (err.code === "serveur.code_requis") { // stable code from the server (routers/auth.py: CODE_REQUIS), all languages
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

// Forgotten password: the answer is always the same (we do not reveal which e-mails have an account).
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

// Page opened from the e-mail's link: #/reinitialiser/<jeton> (after the “#”: never sent to the server).
function renderReset(jeton) {
  const nouveau = h("input", { type: "password", autocomplete: "new-password", required: true, minLength: 10 });
  const confirmation = h("input", { type: "password", autocomplete: "new-password", required: true, minLength: 10 });
  const msg = h("p", { class: "msg", role: "alert" });
  $app.replaceChildren(h("form", { class: "auth", onsubmit: async (e) => {
    e.preventDefault();
    if (nouveau.value !== confirmation.value) { flash(msg, tr("mdp.differents"), "err"); return; }
    try {
      await api("/auth/password/reset", { method: "POST", json: { token: jeton, new_password: nouveau.value } });
      history.replaceState(null, "", location.pathname); // the token (already used) disappears from the address bar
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
  // Server-side revocation: the token must no longer work, even if it was copied. Without waiting for the answer.
  if (token && revoke) fetch("/api/auth/logout", { method: "POST", headers: { Authorization: "Bearer " + token } }).catch(() => {});
  routeSeq++; clearTimeout(pollTimer); releaseMic(); arreterEnregistrementGlobal();
  token = null; me = null; activePatient = null; photoMedecin = null; sessionStorage.removeItem("ms_token");
  cleAudio = null;
  if (location.hash) location.hash = ""; // otherwise the next doctor would land on the previous one's file
  // Jarvis's chat (outside #app) contains the conversation and patients' names: it disappears with the session,
  // otherwise the next doctor on a shared computer would read the previous one's conversation.
  const jarvis = document.getElementById("jarvis-widget");
  if (jarvis) jarvis.remove();
  document.querySelectorAll(".zikaron-robot").forEach((r) => r.remove()); // same for Zikaron (archives)
  Object.assign(zikaronEtat, { echanges: [], resultats: [], ouvert: false });
  // Same reason for a window left open (appointment: patient's name, reason), e.g. logout after inactivity.
  document.querySelectorAll("dialog.fenetre").forEach((d) => d.remove());
  renderAuth("login", notice);
}

// Step 14.3b: logout chosen by the doctor. The audio not yet received by the server (listening cut off) is kept on this
// computer (encrypted since 14.3b2): if there is some, the doctor confirms, then everything is erased from this
// computer. The automatic logout (inactivity, expired session) keeps it: the doctor will resume it after logging in
// again (48 h at most).
async function deconnexionVoulue() {
  if ((await paquetsGardes.consultations()).length && !confirm(tr("direct.deconnexion_audio"))) return;
  await paquetsGardes.toutEffacer();
  await oublierNotifications();
  logout();
}

// 18.7g: after a deliberate logout, this device no longer receives this doctor's notifications (shared computer). The
// automatic logout (inactivity) keeps them. Never blocking.
async function oublierNotifications() {
  try {
    if (!("serviceWorker" in navigator)) return;
    const enregistrement = await navigator.serviceWorker.getRegistration();
    const s = enregistrement && enregistrement.pushManager && await enregistrement.pushManager.getSubscription();
    if (!s) return;
    await api("/push/abonnements", { method: "DELETE", json: { endpoint: s.endpoint } }).catch(() => {});
    await s.unsubscribe();
  } catch { /* the logout goes on */ }
}

// ---------- Session: logout after inactivity, renewal as long as the doctor is active ----------
let lastActivity = Date.now(), lastRefresh = Date.now();
for (const ev of ["keydown", "pointerdown", "pointermove", "touchstart", "scroll"]) {
  window.addEventListener(ev, () => { lastActivity = Date.now(); }, { passive: true, capture: true });
}
setInterval(async () => {
  if (!token) return;
  const now = Date.now();
  if (recordingNow) lastActivity = now; // consultation being recorded: the doctor is talking, not typing
  const idleMin = config.idle_minutes || 15;
  if (now - lastActivity > idleMin * 60000) {
    // Screen left open in the practice: the session is closed to protect the records.
    logout(tr("session.inactivite", { n: idleMin }));
    return;
  }
  if (now - lastRefresh > 5 * 60000 && now - lastActivity < 5 * 60000) {
    try {
      const t = await api("/auth/refresh", { method: "POST" });
      token = t.access_token; sessionStorage.setItem("ms_token", token); lastRefresh = now;
    } catch { /* token already expired: api() has logged the doctor out */ }
  }
}, 30000);
