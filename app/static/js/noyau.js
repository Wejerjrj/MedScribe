"use strict";
// MedScribe — Socle : état partagé, couleurs et thème, langues, utilitaires (h, api, dates, champs communs).
/* MedScribe — interface praticien. JS sans dépendance. Aucun innerHTML : tout le contenu
   (potentiellement issu de l'IA ou saisi par un patient) passe par textContent → pas de XSS. */

const $app = document.getElementById("app");
const $banner = document.getElementById("banner");
let token = sessionStorage.getItem("ms_token");
let me = null, config = {}, activePatient = null, searchTimer = null;
let cleAudio = null; // clé de l'audio gardé sur le poste (14.3b2) : en mémoire seulement, oubliée à la déconnexion
let rdvARattacher = null; // rendez-vous « nouveau patient » à rattacher au dossier en cours de création (9.4)
let photoMedecin = null; // photo du médecin connecté (« data:image/jpeg... »), chargée une fois par session
let recordingNow = false; // un enregistrement compte comme une activité : pas de déconnexion en pleine consultation
// Étape 17.5 : l'écoute en direct continue hors de la fiche. { pane, patientId, nom } tant qu'elle enregistre (ou est
// coupée sans que la fiche ait été quittée) ; + redaction pendant la rédaction ; { pret, cid } ensuite.
let enregistrementGlobal = null;
// Notes en direct (16.8) : le panneau AFFICHÉ pour une écoute ({ cid, afficher }). Les derniers paquets d'un enregistreur
// quitté (fiche fermée puis rouverte, « Reprendre ») arrivent après ; leurs notes vont à ce panneau, pas à l'ancien.
let afficheurNotes = null;

// Gestionnaire d'événements pour le Copilot IA
let copilotListeners = [];
const onCopilot = (cb) => {
  window.addEventListener("copilot-action", cb);
  copilotListeners.push(cb);
};

let routeSeq = 0, listSeq = 0, pollTimer = null, releaseMic = () => {}, dernierEcran = null;

// ---------- Couleur du site (étape 12.12c) ----------
// Choisie par le médecin dans les Réglages (barre arc-en-ciel). Toutes les couleurs viennent du serveur
// (app/couleurs.py : lisibles pour chaque teinte, en clair et en sombre) et remplacent celles du haut de style.css ;
// null = couleur d'origine. Posées par le CSSOM (permis par la CSP, contrairement à un attribut style). Une copie sur
// l'appareil évite un éclair indigo au chargement, avant la connexion.
let paletteSite = null, clesPosees = [];
function couleursEnregistrees() {
  // Relue avec méfiance (le stockage de l'appareil se modifie à la main) : seulement des noms et des « #rrggbb ».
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
// retenir = false : aperçu pendant que le curseur glisse (rien n'est gardé sur l'appareil).
function appliquerCouleurs(palette, retenir = true) {
  paletteSite = palette || null;
  poserCouleurs();
  if (!retenir) return;
  try {
    if (paletteSite) localStorage.setItem("ms_couleurs", JSON.stringify(paletteSite));
    else localStorage.removeItem("ms_couleurs");
  } catch { /* stockage refusé : sans conséquence */ }
}
paletteSite = couleursEnregistrees();

// ---------- Thème (étape 11.6) ----------
// « auto » suit l'appareil (et ses changements, ex. passage en mode nuit), « clair » / « sombre » le forcent. Le CSS
// ne lit que data-theme. Le choix est retenu sur le compte (Réglages) ; une copie sur l'appareil évite un flash de
// la mauvaise couleur au chargement, avant la connexion.
const ecranSombre = window.matchMedia("(prefers-color-scheme: dark)");
let themeChoisi = "auto";
function appliquerTheme(choix) {
  themeChoisi = ["auto", "clair", "sombre"].includes(choix) ? choix : "auto";
  const sombre = themeChoisi === "sombre" || (themeChoisi === "auto" && ecranSombre.matches);
  document.documentElement.dataset.theme = sombre ? "dark" : "light";
  document.documentElement.style.colorScheme = sombre ? "dark" : "light"; // listes, calendriers, barres de défilement
  try { localStorage.setItem("ms_theme", themeChoisi); } catch { /* stockage refusé : sans conséquence */ }
  poserCouleurs(); // la moitié claire ou sombre de la couleur choisie (étape 12.12c)
}
ecranSombre.addEventListener("change", () => appliquerTheme(themeChoisi));
try { appliquerTheme(localStorage.getItem("ms_theme")); } catch { appliquerTheme("auto"); }

// ---------- Langues (étape 11.7) ----------
// Les textes de l'interface sont dans static/langues/<code>.json : une clé par phrase, les mêmes clés dans toutes les
// langues (un test refuse une clé manquante ou en trop). Même liste que app/langues.py. Les noms des langues sont
// écrits dans leur propre langue, jamais traduits. Hébreu et arabe : de droite à gauche (dir="rtl" : le CSS
// n'utilise que des côtés « début / fin », la page entière se retourne).
const LANGUES = [["fr", "Français"], ["en", "English"], ["he", "עברית"], ["ar", "العربية"], ["ru", "Русский"], ["es", "Español"]];
const DROITE_A_GAUCHE = ["he", "ar"];
// Sens d'écriture d'un texte dont on connaît la langue (page, consentement, réponses de Jarvis et de Zikaron). Pour un
// texte de langue inconnue (saisi par le médecin, nom, citation), dir="auto" : il suit sa première lettre.
const sensDe = (code) => DROITE_A_GAUCHE.includes(code) ? "rtl" : "ltr";
const dictionnaires = {};
let langue = "fr", textes = {};

// Texte de l'interface dans la langue choisie. « {nom} » est remplacé par vars.nom. Un texte qui dépend d'un nombre
// a une forme par cas de la langue (« 1 an / 2 ans » ; le russe en a 4, l'arabe 6), choisie d'après vars.n.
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

// Avant la connexion : la langue choisie sur cet appareil, sinon celle du navigateur, sinon le français. Après :
// celle du compte (Réglages).
function langueDeLAppareil() {
  let retenue = null;
  try { retenue = localStorage.getItem("ms_langue"); } catch { /* stockage refusé : langue du navigateur */ }
  const souhaits = [retenue, ...(navigator.languages || [navigator.language])].filter(Boolean)
    .map((l) => l.slice(0, 2).toLowerCase());
  return souhaits.find((s) => LANGUES.some(([code]) => code === s)) || "fr";
}

// Le français sert de base : un texte absent d'un dictionnaire (fichier qui ne se charge pas) reste lisible.
async function appliquerLangue(code) {
  if (!LANGUES.some(([c]) => c === code)) code = "fr";
  let base = {}, choisis = {};
  try { base = await lireDictionnaire("fr"); } catch { /* serveur injoignable : rien ne s'afficherait de toute façon */ }
  if (code !== "fr") { try { choisis = await lireDictionnaire(code); } catch { code = "fr"; } }
  textes = { ...base, ...choisis };
  langue = code;
  document.documentElement.lang = code;
  document.documentElement.dir = sensDe(code);
  document.title = tr("page.titre");
  try { localStorage.setItem("ms_langue", code); } catch { /* stockage refusé : sans conséquence */ }
  afficherBandeau();
}

// Texte saisi (nom, adresse, téléphone, motif...) affiché dans une page en hébreu ou en arabe : isolé (U+2068 … U+2069,
// comme <bdi>) pour garder son propre sens d'écriture. Sans cela « 1 rue de l'Exemple » s'affichait « rue de l'Exemple
// 1 » et « +972 54-412-3456 » « 54-412-3456 972+ » (vu sur les captures, étape 11.8c). Invisible en français.
const isoler = (texte) => "\u2068" + texte + "\u2069";

// Liste des langues (connexion, Réglages) : chaque nom dans sa langue et son sens d'écriture.
const optionsLangues = () => LANGUES.map(([code, nom]) => h("option", { value: code, lang: code }, nom));

// ---------- Utilitaires ----------
function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === false || v == null) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k in el) {
      // Certaines propriétés sont en lecture seule (input.list, input.form...) : on passe alors par l'attribut HTML.
      // Sans ça, l'autocomplétion des médicaments faisait planter l'affichage de tout brouillon.
      try { el[k] = v; } catch { el.setAttribute(k, v); }
    }
    else el.setAttribute(k, v);
  }
  // flat(Infinity) : une liste de listes (ex. paires <dt>/<dd>) donnait « [object HTMLElement] » à l'écran.
  for (const kid of kids.flat(Infinity)) if (kid != null && kid !== false) el.append(kid.nodeType ? kid : String(kid));
  return el;
}
const fmtDate = (iso) => (iso ? new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + "Z")
  .toLocaleString(formatLocal(), { dateStyle: "short", timeStyle: "short" }) : "");
const fmtDay = (d) => (d ? new Date(d + "T00:00:00").toLocaleDateString(formatLocal()) : "");
const fmtJourInstant = (iso) => (iso ? new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + "Z")
  .toLocaleDateString(formatLocal()) : "");

function flash(el, text, kind = "") { el.className = "msg " + kind; el.textContent = text; }

// Étape 16.5e : ce que le médecin lit après un e-mail envoyé par sa boîte (« simule » tant que le fournisseur d'e-mails
// n'est pas branché ; « echec » : gardé dans « Envoyés », à renvoyer plus tard).
function annonceEnvoi(envoi, texteEnvoye) {
  if (envoi === "echec") return { texte: tr("envoi.echec"), genre: "err" };
  return { texte: envoi === "simule" ? tr("envoi.simule") : texteEnvoye, genre: "ok" };
}
const etatEnvoi = (envoi) => ({ simule: tr("messagerie.simulee"), envoye: tr("envoi.etat_envoye"),
  echec: tr("envoi.etat_echec") })[envoi] || "";
// Les e-mails automatiques (rappels, page de rendez-vous) ne sont jamais montrés (étape 12.2) : pas de libellé ici.
const genreEnvoi = (genre) => ({ reponse: tr("envoi.genre_reponse"), confirmation_rdv: tr("envoi.genre_confirmation_rdv"),
  document: tr("envoi.genre_document") })[genre] || "";

// Ce que Jarvis vient d'écrire clignote quelques secondes (couleur d'avertissement du thème : lisible en mode sombre).
function surligner(el) {
  if (!el) return;
  el.classList.add("jarvis-flash");
  setTimeout(() => el.classList.remove("jarvis-flash"), 3000);
}

// `total` : liste paginée, renvoyée avec le nombre total de résultats donné par le serveur (en-tête X-Total-Count).
async function api(path, { method = "GET", json, form, blob, total } = {}) {
  // Accept-Language : le serveur répond dans la langue affichée (messages d'erreur, étape 11.8g).
  const headers = { "Accept-Language": langue, ...(token ? { Authorization: "Bearer " + token } : {}) };
  let body;
  if (json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(json); }
  if (form instanceof URLSearchParams) { headers["Content-Type"] = "application/x-www-form-urlencoded"; body = form.toString(); }
  else if (form) body = form;
  const r = await fetch("/api" + path, { method, headers, body });
  if (r.status === 401 && token) {
    logout(tr("session.expiree_fermee"), false); // jeton déjà invalide : rien à révoquer
    throw new Error(tr("session.expiree"));
  }
  if (!r.ok) {
    let d = "", code = null;
    try {
      const j = await r.json();
      code = j.code || null; // code stable de l'erreur (clé du dictionnaire), le même dans toutes les langues
      // Nos propres messages de validation (« Value error, Numéro de téléphone invalide... ») sont affichés ; ceux,
      // techniques et en anglais, de la bibliothèque restent remplacés par un message général.
      const nos = Array.isArray(j.detail) ? j.detail.map((e) => e.msg || "").filter((m) => m.startsWith("Value error, ")) : [];
      d = typeof j.detail === "string" ? j.detail
        : nos.length ? nos.map((m) => m.slice("Value error, ".length)).join(" ") : tr("erreur.donnees_invalides");
    } catch { /* corps vide */ }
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

// PDF à lire (consentement du patient...) : l'onglet s'ouvre tout de suite, pendant le clic (sinon le navigateur le
// bloque comme fenêtre surgissante), puis reçoit le fichier ; onglet refusé → téléchargement.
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

// Téléphone avec le pays (étape 11.5). Le serveur vérifie le numéro pour CE pays et l'enregistre au format
// international (+33612345678). Un mauvais pays donne un numéro valide mais faux (« 054 123 45 67 » existe en France
// comme en Israël) : le pays reste donc toujours affiché à côté du numéro. Pas de drapeaux : Windows ne les dessine pas.
// Noms des pays dans la langue de l'interface, fournis par le navigateur (Intl.DisplayNames, étape 11.7).
const PAYS_TEL = [
  ["IL", 972], ["FR", 33], ["BE", 32], ["CH", 41], ["LU", 352], ["MC", 377], ["GP", 590], ["MQ", 596], ["GF", 594],
  ["RE", 262], ["YT", 262], ["PM", 508], ["NC", 687], ["PF", 689], ["MA", 212], ["DZ", 213], ["TN", 216], ["SN", 221],
  ["CI", 225], ["DE", 49], ["ES", 34], ["IT", 39], ["PT", 351], ["NL", 31], ["GB", 44], ["US", 1], ["CA", 1], ["RU", 7],
  ["UA", 380],
];
// « hébreu », « Hebrew », « עברית »... : nom d'une langue (code ISO 639-1) dans la langue de l'interface.
function nomLangue(code) {
  try { return new Intl.DisplayNames([langue], { type: "language" }).of(code) || code; } catch { return code; }
}
function nomPays(code) {
  try { return new Intl.DisplayNames([langue], { type: "region" }).of(code) || code; } catch { return code; }
}
function champTelephone(id, infos, brut, props = {}) {
  // <bdi> impossible dans une <option> : l'indicatif est isolé par des marques de sens (sinon « +972 » devient
  // « 972+ » en hébreu et en arabe).
  const pays = h("select", { class: "tel-pays", "aria-label": tr("telephone.pays") },
    PAYS_TEL.map(([code, indicatif]) => h("option", { value: code }, `${nomPays(code)} (\u2066+${indicatif}\u2069)`)),
    h("option", { value: "" }, tr("telephone.autre_pays")));
  const connu = infos && PAYS_TEL.some(([code]) => code === infos.pays);
  pays.value = !infos ? "IL" : connu ? infos.pays : ""; // nouveau numéro : Israël (13.5c)
  // Pays de la liste : le numéro tel qu'on le compose dans ce pays ; autre pays : sa forme internationale ; ancien
  // numéro sans indicatif (avant 11.5) : tel quel, avec un avertissement.
  const numero = h("input", { type: "tel", id, autocomplete: "tel", maxLength: 40, ...props,
    value: !infos ? (brut || "") : connu ? infos.national : infos.affiche });
  const alerte = !infos && brut
    ? h("p", { class: "msg err", role: "note" }, tr("telephone.sans_indicatif"))
    : null;
  return { el: h("div", {}, h("div", { class: "tel" }, pays, numero), alerte), numero,
    valeurs: () => ({ telephone: numero.value.trim() || null, telephone_pays: pays.value || null }) };
}

// Dates dans la langue choisie (étape 11.8), écrites par le navigateur (Intl). Chiffres latins dans toutes les
// langues : les heures (« 09:30 ») viennent telles quelles du serveur, et c'est l'usage courant en Israël et au Maghreb.
const FORMATS_DATE = { fr: "fr-FR", en: "en-GB", he: "he-IL", ar: "ar-u-nu-latn", ru: "ru-RU", es: "es-ES" };
const formatLocal = () => FORMATS_DATE[langue] || "fr-FR";
const majuscule = (texte) => texte.charAt(0).toLocaleUpperCase(formatLocal()) + texte.slice(1);

// « Aujourd'hui », « Demain », sinon « Lundi 19 octobre » (avec l'année si ce n'est pas celle en cours). `cle` :
// « 2026-10-19 », un jour de l'appareil du médecin (le même que celui du serveur, grâce à avecFuseau).
function libelleJour(cle) {
  const jour = new Date(cle + "T00:00:00"), auj = new Date();
  auj.setHours(0, 0, 0, 0);
  const ecart = Math.round((jour - auj) / 86400000); // arrondi : un changement d'heure donne 23 h ou 25 h
  if (ecart === 0 || ecart === 1) {
    return majuscule(new Intl.RelativeTimeFormat(formatLocal(), { numeric: "auto" }).format(ecart, "day"));
  }
  return majuscule(jour.toLocaleDateString(formatLocal(), { weekday: "long", day: "numeric", month: "long",
    year: jour.getFullYear() === auj.getFullYear() ? undefined : "numeric" }));
}

// En-tête commun des pages : titre (+ sous-titre) à gauche, actions à droite.
function enTete(titre, sousTitre, ...actions) {
  return h("div", { class: "page-head" },
    h("div", {}, h("h1", {}, titre), sousTitre && h("p", { class: "who" }, sousTitre)),
    actions.length ? h("div", { class: "row" }, actions) : null);
}

const initiales = (p) => ((p.prenom || "")[0] || "") + ((p.nom || "")[0] || "");
// Couleur de l'avatar d'un patient (étape 12.12b) : tirée de son numéro, donc la même dans le menu, la frise du jour
// et sa fiche, et différente pour deux patients créés l'un après l'autre ; sans numéro (nouveau patient), du nom.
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
  el.value = valeur || ""; // après les options : sinon la valeur ne peut pas être sélectionnée
  return el;
}

const dureeLue = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
