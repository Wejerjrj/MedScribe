"use strict";
// MedScribe — Core: shared state, colours and theme, languages, utilities (h, api, dates, shared fields).
/* MedScribe — doctor interface. JS without dependencies. No innerHTML: all content (possibly coming from the AI or
   typed by a patient) goes through textContent → no XSS. */

const $app = document.getElementById("app");
const $banner = document.getElementById("banner");
let token = sessionStorage.getItem("ms_token");
let me = null, config = {}, activePatient = null, searchTimer = null;
let cleAudio = null; // key of the audio kept on the computer (14.3b2): in memory only, forgotten at logout
let rdvARattacher = null; // “new patient” appointment to attach to the record being created (9.4)
let photoMedecin = null; // photo of the logged-in doctor (“data:image/jpeg...”), loaded once per session
let recordingNow = false; // a recording counts as activity: no logout in the middle of a consultation
// Step 17.5: live listening goes on outside the file. { pane, patientId, nom } while it records (or is cut without the
// file having been left); + redaction during the writing; { pret, cid } afterwards.
let enregistrementGlobal = null;
// Live notes (16.8): the panel SHOWN for a listening ({ cid, afficher }). The last chunks of a recorder that was left
// (file closed then reopened, “Resume”) arrive afterwards; their notes go to this panel, not to the old one.
let afficheurNotes = null;

// Event handler for the AI Copilot
let copilotListeners = [];
const onCopilot = (cb) => {
  window.addEventListener("copilot-action", cb);
  copilotListeners.push(cb);
};

let routeSeq = 0, listSeq = 0, pollTimer = null, releaseMic = () => {}, dernierEcran = null;

// ---------- Site colour (step 12.12c) ----------
// Chosen by the doctor in Settings (rainbow bar). All colours come from the server (app/couleurs.py: readable for each
// hue, light and dark) and replace those at the top of style.css; null = original colour. Set through the CSSOM
// (allowed by the CSP, unlike a style attribute). A copy on the device avoids an indigo flash at load time, before
// login.
let paletteSite = null, clesPosees = [];
function couleursEnregistrees() {
  // Read back with suspicion (the device's storage can be edited by hand): only names and “#rrggbb”.
  try {
    const p = JSON.parse(localStorage.getItem("ms_couleurs"));
    const valide = (theme) => theme != null && typeof theme === "object" && Object.entries(theme).every(([cle, valeur]) =>
      /^[a-z0-9-]+$/.test(cle) && /^#[0-9a-f]{6}$/.test(valeur));
    return p && valide(p.clair) && valide(p.sombre) ? { clair: p.clair, sombre: p.sombre } : null;
  } catch { return null; }
}
function poserCouleurs() {
  const style = document.documentElement.style;
  clesPosees.forEach((cle) => style.removeProperty("--" + cle));
  const couleurs = paletteSite && paletteSite[document.documentElement.dataset.theme === "dark" ? "sombre" : "clair"];
  clesPosees = couleurs ? Object.keys(couleurs) : [];
  clesPosees.forEach((cle) => style.setProperty("--" + cle, couleurs[cle]));
}
// retenir = false: preview while the slider moves (nothing is kept on the device).
function appliquerCouleurs(palette, retenir = true) {
  paletteSite = palette || null;
  poserCouleurs();
  if (!retenir) return;
  try {
    if (paletteSite) localStorage.setItem("ms_couleurs", JSON.stringify(paletteSite));
    else localStorage.removeItem("ms_couleurs");
  } catch { /* storage refused: no consequence */ }
}
paletteSite = couleursEnregistrees();

// ---------- Theme (step 11.6) ----------
// “auto” follows the device (and its changes, e.g. switching to night mode), “light” / “dark” force it. The CSS only
// reads data-theme. The choice is kept on the account (Settings); a copy on the device avoids a flash of the wrong
// colour at load time, before login.
const ecranSombre = window.matchMedia("(prefers-color-scheme: dark)");
let themeChoisi = "auto";
function appliquerTheme(choix) {
  themeChoisi = ["auto", "clair", "sombre"].includes(choix) ? choix : "auto";
  const sombre = themeChoisi === "sombre" || (themeChoisi === "auto" && ecranSombre.matches);
  document.documentElement.dataset.theme = sombre ? "dark" : "light";
  document.documentElement.style.colorScheme = sombre ? "dark" : "light"; // lists, calendars, scrollbars
  try { localStorage.setItem("ms_theme", themeChoisi); } catch { /* storage refused: no consequence */ }
  poserCouleurs(); // the light or dark half of the chosen colour (step 12.12c)
}
ecranSombre.addEventListener("change", () => appliquerTheme(themeChoisi));
try { appliquerTheme(localStorage.getItem("ms_theme")); } catch { appliquerTheme("auto"); }

// ---------- Languages (step 11.7) ----------
// The interface's texts are in static/langues/<code>.json: one key per sentence, the same keys in every language (a
// test refuses a missing or extra key). Same list as app/langues.py. Language names are written in their own language,
// never translated. Hebrew and Arabic: right to left (dir=“rtl”: the CSS only uses “start / end” sides, the whole page
// mirrors).
const LANGUES = [["fr", "Français"], ["en", "English"], ["he", "עברית"], ["ar", "العربية"], ["ru", "Русский"], ["es", "Español"]];
const DROITE_A_GAUCHE = ["he", "ar"];
// Writing direction of a text whose language is known (page, consent, Jarvis's and Zikaron's answers). For a text of
// unknown language (typed by the doctor, a name, a quote), dir=“auto”: it follows its first letter.
const sensDe = (code) => DROITE_A_GAUCHE.includes(code) ? "rtl" : "ltr";
const dictionnaires = {};
let langue = "fr", textes = {};

// Interface text in the chosen language. “{nom}” is replaced by vars.nom. A text that depends on a number has one form
// per case of the language (“1 year / 2 years”; Russian has 4, Arabic 6), chosen from vars.n.
function tr(cle, vars = {}) {
  let texte = textes[cle];
  if (texte == null) { console.error("Texte sans traduction : " + cle); return cle; }
  if (typeof texte === "object") texte = texte[new Intl.PluralRules(langue).select(vars.n)] || texte.other;
  return texte.replace(/\{(\w+)\}/g, (tout, nom) => (nom in vars ? String(vars[nom]) : tout));
}

async function lireDictionnaire(code) {
  if (!dictionnaires[code]) {
    const r = await fetch(`/static/langues/${code}.json`);
    if (!r.ok) throw new Error("Langue indisponible : " + code);
    dictionnaires[code] = await r.json();
  }
  return dictionnaires[code];
}

// Before login: the language chosen on this device, otherwise the browser's, otherwise French. After: the account's
// (Settings).
function langueDeLAppareil() {
  let retenue = null;
  try { retenue = localStorage.getItem("ms_langue"); } catch { /* storage refused: the browser's language */ }
  const souhaits = [retenue, ...(navigator.languages || [navigator.language])].filter(Boolean)
    .map((l) => l.slice(0, 2).toLowerCase());
  return souhaits.find((s) => LANGUES.some(([code]) => code === s)) || "fr";
}

// French is the base: a text missing from a dictionary (file that does not load) stays readable.
async function appliquerLangue(code) {
  if (!LANGUES.some(([c]) => c === code)) code = "fr";
  let base = {}, choisis = {};
  try { base = await lireDictionnaire("fr"); } catch { /* server unreachable: nothing would show anyway */ }
  if (code !== "fr") { try { choisis = await lireDictionnaire(code); } catch { code = "fr"; } }
  textes = { ...base, ...choisis };
  langue = code;
  document.documentElement.lang = code;
  document.documentElement.dir = sensDe(code);
  document.title = tr("page.titre");
  try { localStorage.setItem("ms_langue", code); } catch { /* storage refused: no consequence */ }
  afficherBandeau();
}

// Typed text (name, address, phone, reason...) shown in a page in Hebrew or Arabic: isolated (U+2068 … U+2069, like
// <bdi>) to keep its own writing direction. Without it “1 rue de l'Exemple” was shown as “rue de l'Exemple 1” and "+972
// 54-412-3456“ as ”54-412-3456 972+" (seen on the screenshots, step 11.8c). Invisible in French.
const isoler = (texte) => "\u2068" + texte + "\u2069";

// List of languages (login, Settings): each name in its own language and writing direction.
const optionsLangues = () => LANGUES.map(([code, nom]) => h("option", { value: code, lang: code }, nom));

// ---------- Utilities ----------
function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === false || v == null) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k in el) {
      // Some properties are read-only (input.list, input.form...): the HTML attribute is used instead. Without this,
      // the drug autocompletion crashed the display of every draft.
      try { el[k] = v; } catch { el.setAttribute(k, v); }
    }
    else el.setAttribute(k, v);
  }
  // flat(Infinity): a list of lists (e.g. <dt>/<dd> pairs) showed “[object HTMLElement]” on screen.
  for (const kid of kids.flat(Infinity)) if (kid != null && kid !== false) el.append(kid.nodeType ? kid : String(kid));
  return el;
}
const fmtDate = (iso) => (iso ? new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + "Z")
  .toLocaleString(formatLocal(), { dateStyle: "short", timeStyle: "short" }) : "");
const fmtDay = (d) => (d ? new Date(d + "T00:00:00").toLocaleDateString(formatLocal()) : "");
const fmtJourInstant = (iso) => (iso ? new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + "Z")
  .toLocaleDateString(formatLocal()) : "");

function flash(el, text, kind = "") { el.className = "msg " + kind; el.textContent = text; }

// Step 16.5e: what the doctor reads after an e-mail sent from their mailbox (“simule” as long as the e-mail provider is
// not plugged in; “echec”: kept in “Sent”, to send again later).
function annonceEnvoi(envoi, texteEnvoye) {
  if (envoi === "echec") return { texte: tr("envoi.echec"), genre: "err" };
  return { texte: envoi === "simule" ? tr("envoi.simule") : texteEnvoye, genre: "ok" };
}
const etatEnvoi = (envoi) => ({ simule: tr("messagerie.simulee"), envoye: tr("envoi.etat_envoye"),
  echec: tr("envoi.etat_echec") })[envoi] || "";
// Automatic e-mails (reminders, appointment page) are never shown (step 12.2): no label here.
const genreEnvoi = (genre) => ({ reponse: tr("envoi.genre_reponse"), confirmation_rdv: tr("envoi.genre_confirmation_rdv"),
  document: tr("envoi.genre_document") })[genre] || "";

// What Jarvis has just written flashes for a few seconds (the theme's warning colour: readable in dark mode).
function surligner(el) {
  if (!el) return;
  el.classList.add("jarvis-flash");
  setTimeout(() => el.classList.remove("jarvis-flash"), 3000);
}

// `total`: paginated list, returned with the total number of results given by the server (X-Total-Count header).
async function api(path, { method = "GET", json, form, blob, total } = {}) {
  // Accept-Language: the server answers in the language shown (error messages, step 11.8g).
  const headers = { "Accept-Language": langue, ...(token ? { Authorization: "Bearer " + token } : {}) };
  let body;
  if (json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(json); }
  if (form instanceof URLSearchParams) { headers["Content-Type"] = "application/x-www-form-urlencoded"; body = form.toString(); }
  else if (form) body = form;
  const r = await fetch("/api" + path, { method, headers, body });
  if (r.status === 401 && token) {
    logout(tr("session.expiree_fermee"), false); // token already invalid: nothing to revoke
    throw new Error(tr("session.expiree"));
  }
  if (!r.ok) {
    let d = "", code = null;
    try {
      const j = await r.json();
      code = j.code || null; // stable code of the error (dictionary key), the same in every language
      // Our own validation messages (“Value error, Numéro de téléphone invalide...”) are shown; the library's technical
      // ones, in English, stay replaced by a general message.
      const nos = Array.isArray(j.detail) ? j.detail.map((e) => e.msg || "").filter((m) => m.startsWith("Value error, ")) : [];
      d = typeof j.detail === "string" ? j.detail
        : nos.length ? nos.map((m) => m.slice("Value error, ".length)).join(" ") : tr("erreur.donnees_invalides");
    } catch { /* empty body */ }
    throw Object.assign(new Error(d || tr("erreur.code", { code: r.status })), { code });
  }
  if (blob) return r.blob();
  if (total) {
    const liste = await r.json(), n = Number(r.headers.get("X-Total-Count"));
    return { liste, total: r.headers.has("X-Total-Count") && Number.isFinite(n) ? n : liste.length };
  }
  return r.status === 204 ? null : r.json();
}

function download(blob, name) {
  const a = h("a", { href: URL.createObjectURL(blob), download: name });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

// PDF to read (patient's consent...): the tab opens at once, during the click (otherwise the browser blocks it as a
// pop-up), then receives the file; tab refused → download.
async function ouvrirPdf(chemin, nom) {
  const onglet = window.open("", "_blank");
  try {
    const blob = await api(chemin, { blob: true });
    if (!onglet) { download(blob, nom); return; }
    const url = URL.createObjectURL(blob);
    onglet.location.href = url;
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  } catch (e) { if (onglet) onglet.close(); throw e; }
}

function field(label, input, id) {
  input.id = id;
  return h("div", {}, h("label", { for: id }, label), input);
}

// Phone with its country (step 11.5). The server checks the number for THAT country and saves it in international
// format (+33612345678). A wrong country gives a valid but wrong number (“054 123 45 67” exists in France as well as in
// Israel): so the country is always shown next to the number. No flags: Windows does not draw them. Country names in
// the interface's language, provided by the browser (Intl.DisplayNames, step 11.7).
const PAYS_TEL = [
  ["IL", 972], ["FR", 33], ["BE", 32], ["CH", 41], ["LU", 352], ["MC", 377], ["GP", 590], ["MQ", 596], ["GF", 594],
  ["RE", 262], ["YT", 262], ["PM", 508], ["NC", 687], ["PF", 689], ["MA", 212], ["DZ", 213], ["TN", 216], ["SN", 221],
  ["CI", 225], ["DE", 49], ["ES", 34], ["IT", 39], ["PT", 351], ["NL", 31], ["GB", 44], ["US", 1], ["CA", 1], ["RU", 7],
  ["UA", 380],
];
// “hébreu”, “Hebrew”, “עברית”...: name of a language (ISO 639-1 code) in the interface's language.
function nomLangue(code) {
  try { return new Intl.DisplayNames([langue], { type: "language" }).of(code) || code; } catch { return code; }
}
function nomPays(code) {
  try { return new Intl.DisplayNames([langue], { type: "region" }).of(code) || code; } catch { return code; }
}
function champTelephone(id, infos, brut, props = {}) {
  // <bdi> is impossible in an <option>: the calling code is isolated by direction marks (otherwise “+972” becomes
  // “972+” in Hebrew and Arabic).
  const pays = h("select", { class: "tel-pays", "aria-label": tr("telephone.pays") },
    PAYS_TEL.map(([code, indicatif]) => h("option", { value: code }, `${nomPays(code)} (\u2066+${indicatif}\u2069)`)),
    h("option", { value: "" }, tr("telephone.autre_pays")));
  const connu = infos && PAYS_TEL.some(([code]) => code === infos.pays);
  pays.value = !infos ? "IL" : connu ? infos.pays : ""; // new number: Israel (13.5c)
  // Country in the list: the number as dialled in that country; another country: its international form; old number
  // without a calling code (before 11.5): as is, with a warning.
  const numero = h("input", { type: "tel", id, autocomplete: "tel", maxLength: 40, ...props,
    value: !infos ? (brut || "") : connu ? infos.national : infos.affiche });
  const alerte = !infos && brut
    ? h("p", { class: "msg err", role: "note" }, tr("telephone.sans_indicatif"))
    : null;
  return { el: h("div", {}, h("div", { class: "tel" }, pays, numero), alerte), numero,
    valeurs: () => ({ telephone: numero.value.trim() || null, telephone_pays: pays.value || null }) };
}

// Dates in the chosen language (step 11.8), written by the browser (Intl). Latin digits in every language: the times
// (“09:30”) come as they are from the server, and it is common usage in Israel and in the Maghreb.
const FORMATS_DATE = { fr: "fr-FR", en: "en-GB", he: "he-IL", ar: "ar-u-nu-latn", ru: "ru-RU", es: "es-ES" };
const formatLocal = () => FORMATS_DATE[langue] || "fr-FR";
const majuscule = (texte) => texte.charAt(0).toLocaleUpperCase(formatLocal()) + texte.slice(1);

// “Today”, “Tomorrow”, otherwise “Monday 19 October” (with the year if it is not the current one). `cle`: “2026-10-19”,
// a day of the doctor's device (the same as the server's, thanks to avecFuseau).
function libelleJour(cle) {
  const jour = new Date(cle + "T00:00:00"), auj = new Date();
  auj.setHours(0, 0, 0, 0);
  const ecart = Math.round((jour - auj) / 86400000); // rounded: a clock change gives 23 h or 25 h
  if (ecart === 0 || ecart === 1) {
    return majuscule(new Intl.RelativeTimeFormat(formatLocal(), { numeric: "auto" }).format(ecart, "day"));
  }
  return majuscule(jour.toLocaleDateString(formatLocal(), { weekday: "long", day: "numeric", month: "long",
    year: jour.getFullYear() === auj.getFullYear() ? undefined : "numeric" }));
}

// Shared page header: title (+ subtitle) on the left, actions on the right.
function enTete(titre, sousTitre, ...actions) {
  return h("div", { class: "page-head" },
    h("div", {}, h("h1", {}, titre), sousTitre && h("p", { class: "who" }, sousTitre)),
    actions.length ? h("div", { class: "row" }, actions) : null);
}

const initiales = (p) => ((p.prenom || "")[0] || "") + ((p.nom || "")[0] || "");
// Colour of a patient's avatar (step 12.12b): taken from their number, so the same in the menu, the day's timeline and
// their file, and different for two patients created one after the other; without a number (new patient), from the
// name.
function classeAvatar(id, nom) {
  const n = id != null ? id : [...(nom || "")].reduce((s, c) => (s * 31 + c.codePointAt(0)) % 9973, 0);
  return "av-" + (n % 6);
}
function age(dateNaissance) {
  if (!dateNaissance) return "";
  const n = new Date(dateNaissance + "T00:00:00"), auj = new Date();
  let a = auj.getFullYear() - n.getFullYear();
  if (auj.getMonth() < n.getMonth() || (auj.getMonth() === n.getMonth() && auj.getDate() < n.getDate())) a -= 1;
  return tr("age.ans", { n: a });
}

function choix(options, valeur) {
  const el = h("select", {}, options.map(([v, libelle]) => h("option", { value: v }, libelle)));
  el.value = valeur || ""; // after the options: otherwise the value cannot be selected
  return el;
}

const dureeLue = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
