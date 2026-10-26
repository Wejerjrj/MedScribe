"use strict";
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

let routeSeq = 0, listSeq = 0, pollTimer = null, releaseMic = () => {};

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


// Informations professionnelles du médecin (en-tête des PDF, documents de Jarvis) : inscription et « Mon compte ».
function champsProfil(d) {
  const input = (props, valeur) => h("input", { type: "text", value: valeur || "", ...props });
  const inputs = {
    full_name: input({ autocomplete: "name", required: true, maxLength: 120 }, d.full_name),
    specialty: input({ required: true, maxLength: 80 }, d.specialty || tr("profil.specialite_defaut")),
    adresse_cabinet: input({ autocomplete: "street-address", required: true, maxLength: 300 }, d.adresse_cabinet),
    // Code postal israélien (מיקוד) : 7 chiffres.
    code_postal: input({ autocomplete: "postal-code", inputMode: "numeric", required: true, pattern: "[0-9]{7}",
      maxLength: 7, title: tr("profil.code_postal_aide") }, d.code_postal),
    ville: input({ autocomplete: "address-level2", required: true, maxLength: 100 }, d.ville),
    // Licence du ministère de la Santé (מ.ר., étape 12.9) : seul identifiant du médecin (13.5b).
    numero_licence: input({ pattern: "([0-9]{1,2}-)?[0-9]{4,7}", maxLength: 10, title: tr("profil.licence_aide") },
      d.numero_licence),
  };
  const tel = champTelephone("pf-tel", d.telephone_infos, d.telephone, { required: true });
  const valeurs = () => ({
    ...Object.fromEntries(Object.entries(inputs).map(([k, el]) => [k, el.value.trim() || null])), ...tel.valeurs() });
  const champs = h("div", {},
    h("div", { class: "grid2" }, field(tr("profil.nom"), inputs.full_name, "pf-nom"),
      field(tr("profil.specialite"), inputs.specialty, "pf-spec")),
    field(tr("profil.adresse"), inputs.adresse_cabinet, "pf-adresse"),
    h("div", { class: "grid2" }, field(tr("profil.code_postal"), inputs.code_postal, "pf-cp"),
      field(tr("profil.ville"), inputs.ville, "pf-ville")),
    h("div", {}, h("label", { for: "pf-tel" }, tr("profil.telephone")), tel.el),
    field(tr("profil.licence"), inputs.numero_licence, "pf-licence"));
  return { champs, valeurs };
}

function profilPanel() {
  const profil = champsProfil(me);
  const msg = h("p", { class: "msg", role: "alert" });
  return h("section", { class: "panel", id: "profil" },
    h("h3", {}, tr("compte.profil_titre")),
    h("p", { class: "who" }, tr("compte.profil_aide")),
    h("form", { onsubmit: async (e) => {
      e.preventDefault();
      try {
        me = await api("/auth/profil", { method: "PUT", json: profil.valeurs() });
        carteMedecin(); // nom et spécialité du menu du compte
        flash(msg, tr("compte.profil_enregistre"), "ok");
      } catch (err) { flash(msg, err.message, "err"); }
    } }, profil.champs, msg, h("button", { class: "btn", type: "submit" }, tr("compte.profil_enregistrer"))));
}

// Signature du médecin (étape 12.7) : dessinée dans le cadre (souris, doigt, stylet) ou prise en photo sur une feuille
// blanche ; le serveur ne garde que l'encre (app/signatures.py) et l'appose sur ses PDF. `apres` : appelée après un
// enregistrement (page qui suit l'inscription).
function panneauSignature(apres) {
  const msg = h("p", { class: "msg", role: "alert" });
  const actuelle = h("div", { class: "signature-actuelle" });
  // Signature déjà enregistrée : elle est montrée, et le cadre de dessin n'apparaît qu'au clic sur « Changer ».
  const montrer = async () => {
    let image = null;
    try { image = me.a_signature ? (await api("/auth/signature")).signature : null; } catch { image = null; }
    editeur.hidden = Boolean(image);
    const changer = h("button", { class: "btn ghost small", type: "button", onclick: () => { editeur.hidden = false; changer.hidden = true; } },
      tr("signature.changer"));
    actuelle.replaceChildren(image
      ? h("div", {}, h("p", { class: "who" }, tr("signature.actuelle")),
          h("img", { class: "signature-image", src: image, alt: tr("signature.titre") }),
          h("div", { class: "row" }, changer,
            h("button", { class: "btn ghost small", type: "button", onclick: async () => {
              try { me = await api("/auth/signature", { method: "DELETE" }); await montrer(); flash(msg, tr("signature.supprimee"), "ok"); }
              catch (e) { flash(msg, e.message, "err"); }
            } }, tr("signature.supprimer"))))
      : h("p", { class: "who" }, tr("signature.aucune")));
  };

  // Cadre de dessin : 900 x 300 points, affiché à la largeur de l'écran ; les positions sont ramenées à ces points.
  const toile = h("canvas", { class: "signature-toile", width: 900, height: 300, role: "img", "aria-label": tr("signature.zone") });
  const ctx = toile.getContext("2d");
  let trace = false, crayon = null;
  const point = (e) => {
    const r = toile.getBoundingClientRect();
    return [(e.clientX - r.left) * toile.width / r.width, (e.clientY - r.top) * toile.height / r.height];
  };
  toile.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    toile.setPointerCapture(e.pointerId);
    crayon = e.pointerId; trace = true;
    Object.assign(ctx, { lineWidth: 5, lineCap: "round", lineJoin: "round", strokeStyle: getComputedStyle(toile).color });
    const [x, y] = point(e);
    ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + 0.1, y); ctx.stroke(); // un simple point (accent, i) se voit
  });
  toile.addEventListener("pointermove", (e) => {
    if (e.pointerId !== crayon) return;
    const fins = (e.getCoalescedEvents && e.getCoalescedEvents()) || []; // tous les points du geste : trait lisse
    for (const ev of fins.length ? fins : [e]) { const [x, y] = point(ev); ctx.lineTo(x, y); }
    ctx.stroke();
    const [x, y] = point(e);
    ctx.beginPath(); ctx.moveTo(x, y);
  });
  const lever = (e) => { if (e.pointerId === crayon) crayon = null; };
  toile.addEventListener("pointerup", lever);
  toile.addEventListener("pointercancel", lever);
  const effacer = () => { ctx.clearRect(0, 0, toile.width, toile.height); trace = false; };

  const envoyer = async (image, nom) => {
    if (image.size > 5 * 1024 * 1024) { flash(msg, tr("compte.photo_lourde"), "err"); return; }
    const fd = new FormData(); fd.append("signature", image, nom);
    try {
      me = await api("/auth/signature", { method: "PUT", form: fd });
      effacer(); await montrer();
      flash(msg, tr("signature.enregistree"), "ok");
      if (apres) apres();
    } catch (e) { flash(msg, e.message, "err"); }
  };
  const fichier = h("input", { type: "file", accept: "image/jpeg,image/png,image/webp", hidden: true });
  fichier.addEventListener("change", () => { const f = fichier.files[0]; fichier.value = ""; if (f) envoyer(f, f.name); });

  const editeur = h("div", { class: "signature-editeur" },
    h("p", { class: "who" }, tr("signature.aide")),
    toile,
    h("div", { class: "row" },
      h("button", { class: "btn", type: "button", onclick: () => {
        if (!trace) { flash(msg, tr("signature.vide_dessin"), "err"); return; }
        toile.toBlob((image) => envoyer(image, "signature.png"), "image/png");
      } }, tr("signature.enregistrer")),
      h("button", { class: "btn ghost", type: "button", onclick: () => { effacer(); flash(msg, ""); } }, tr("signature.effacer")),
      h("button", { class: "btn ghost", type: "button", onclick: () => fichier.click() }, tr("signature.photo")),
      fichier),
    h("p", { class: "who" }, tr("signature.photo_aide")));
  montrer();
  return h("section", { class: "panel", id: "signature" },
    h("h3", {}, tr("signature.panneau")),
    actuelle, editeur,
    h("p", { class: "who" }, tr("signature.securite")),
    msg);
}

// Page qui suit l'inscription (étape 12.7) : la signature est demandée tout de suite, « Plus tard » possible.
function viewSignature(main) {
  const suite = h("button", { class: "btn ghost", type: "button", onclick: () => { location.hash = "#/"; } }, tr("signature.plus_tard"));
  main.append(enTete(tr("signature.titre"), tr("signature.sous_titre")),
    panneauSignature(() => { suite.textContent = tr("signature.continuer"); suite.className = "btn"; }),
    h("div", { class: "row" }, suite),
    h("p", { class: "who" }, tr("signature.plus_tard_aide")));
}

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
  logout();
}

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
          title: tr("menu.agenda"), onclick: () => { location.hash = "#/agenda"; } }, "📅"),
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
  markActive();
  majPastilleMessagerie();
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

// En-tête commun des pages : titre (+ sous-titre) à gauche, actions à droite.
function enTete(titre, sousTitre, ...actions) {
  return h("div", { class: "page-head" },
    h("div", {}, h("h1", {}, titre), sousTitre && h("p", { class: "who" }, sousTitre)),
    actions.length ? h("div", { class: "row" }, actions) : null);
}

// ---------- Accueil : les prochains rendez-vous (étape 9.2) ----------
// L'agenda suit le fuseau horaire de l'appareil du médecin : il est envoyé au serveur, qui calcule « aujourd'hui » /
// « demain » et renvoie les heures dans ce fuseau, avec leur décalage (« 2026-10-20T09:00:00+02:00 ») ; on lit donc
// l'heure et la date dans le texte. Les heures saisies partent en heure exacte (toISOString).
const FUSEAU_APPAREIL = Intl.DateTimeFormat().resolvedOptions().timeZone || "Europe/Paris";
const avecFuseau = (url) => url + (url.includes("?") ? "&" : "?") + "fuseau=" + encodeURIComponent(FUSEAU_APPAREIL);
const heureDe = (iso) => iso.slice(11, 16);
const jourDe = (iso) => iso.slice(0, 10);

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

function dansCombien(ms) {
  const min = Math.round(ms / 60000);
  if (min < 60) return tr("accueil.dans_minutes", { n: min });
  const hres = Math.floor(min / 60), reste = min % 60;
  return reste ? tr("accueil.dans_heures", { h: hres, min: String(reste).padStart(2, "0") })
    : tr("accueil.dans_heures_pile", { h: hres });
}

// Tâches et rappels (étape 10.9), à côté des rendez-vous : cochées, elles restent barrées jusqu'au lendemain.
function panneauTaches(taches) {
  const msg = h("p", { class: "msg", role: "alert" });
  const agir = async (url, options) => {
    try { await api(avecFuseau(url), options); route(); } catch (e) { flash(msg, e.message, "err"); }
  };
  const texte = h("input", { type: "text", id: "tache-texte", maxLength: 300, required: true,
    placeholder: tr("taches.exemple"), "aria-label": tr("taches.nouvelle") });
  const echeance = h("input", { type: "date", id: "tache-date", required: true, value: new Date().toLocaleDateString("sv-SE"),
    "aria-label": tr("taches.echeance") });
  const ligne = (t) => h("li", { class: "tache" + (t.faite ? " faite" : "") + (t.en_retard ? " retard" : "") },
    h("input", { type: "checkbox", checked: t.faite,
      "aria-label": t.faite ? tr("taches.remettre", { texte: t.texte }) : tr("taches.cocher", { texte: t.texte }),
      onchange: (e) => agir("/taches/" + t.id, { method: "PATCH", json: { faite: e.target.checked } }) }),
    h("div", { class: "tache-txt" }, h("span", {}, isoler(t.texte)),
      h("span", { class: "who" }, t.en_retard ? tr("taches.en_retard") + " · " + libelleJour(t.echeance) : libelleJour(t.echeance),
        t.patient && [" · ", h("a", { href: "#/p/" + t.patient_id }, isoler(t.patient))])),
    h("button", { type: "button", class: "tache-suppr", title: tr("commun.supprimer"),
      "aria-label": tr("taches.supprimer", { texte: t.texte }),
      onclick: () => agir("/taches/" + t.id, { method: "DELETE" }) }, "✕"));
  const restantes = taches.filter((t) => !t.faite).length;
  return h("section", { class: "panel taches-panel" },
    h("div", { class: "rdv-tete" }, h("div", {}, h("h3", {}, tr("taches.titre")),
      h("p", { class: "who" }, restantes ? tr("taches.a_faire", { n: restantes }) : tr("taches.rien")))),
    taches.length ? h("ul", { class: "taches" }, taches.map(ligne))
      : h("p", { class: "who" }, tr("taches.aide")),
    h("form", { class: "tache-ajout", onsubmit: (e) => {
      e.preventDefault();
      agir("/taches", { method: "POST", json: { texte: texte.value.trim(), echeance: echeance.value } });
    } }, texte, echeance, h("button", { class: "btn small", type: "submit" }, tr("taches.ajouter"))),
    msg);
}

// Date du jour sur l'accueil (étape 17.6, « plus grande, à un meilleur endroit ») : une vignette de calendrier à droite
// de « Bonjour », lue en entier par un lecteur d'écran (jour, date, mois et année).
function vignetteDate() {
  const d = new Date();
  const format = (options) => d.toLocaleDateString(formatLocal(), options);
  return h("div", { class: "date-du-jour", role: "img",
    "aria-label": majuscule(format({ weekday: "long", day: "numeric", month: "long", year: "numeric" })) },
  h("span", { class: "dj-jour" }, format({ weekday: "long" })),
  h("span", { class: "dj-num" }, format({ day: "numeric" })),
  h("span", { class: "dj-mois" }, format({ month: "long", year: "numeric" })));
}

async function viewAccueil(main) {
  const [p, taches] = await Promise.all([api(avecFuseau("/rdv/prochains")), api(avecFuseau("/taches"))]);
  const maintenant = Date.now();
  const enCours = (r) => new Date(r.debut).getTime() <= maintenant && maintenant < new Date(r.fin).getTime();
  const suivant = p.rendez_vous.find((r) => new Date(r.debut).getTime() > maintenant);

  const carte = (r) => {
    const badges = [
      enCours(r) && h("span", { class: "badge en-cours" }, tr("accueil.en_cours")),
      r === suivant && h("span", { class: "badge suivant" }, dansCombien(new Date(r.debut).getTime() - maintenant)),
      r.patient_id == null && h("span", { class: "badge" }, tr("rdv.nouveau_patient")),
      r.en_ligne && h("span", { class: "badge en-ligne", title: tr("rdv.en_ligne_aide") }, "🌐 " + tr("rdv.en_ligne")),
    ];
    const nom = r.patient.split(" ");
    return h("li", { class: "frise-item" + (enCours(r) ? " actif" : "") },
      h("div", { class: "frise-heure" }, h("strong", {}, heureDe(r.debut)),
        h("span", {}, tr("commun.minutes", { n: r.duree_minutes }))),
      h("div", { class: "frise-carte" },
        h("button", { class: "frise-ouvrir", type: "button", title: r.patient_id ? tr("commun.ouvrir_dossier") : tr("commun.modifier"),
          onclick: () => { if (r.patient_id) location.hash = "#/p/" + r.patient_id; else fenetreRdv(r); } },
          h("span", { class: "avatar moyen " + classeAvatar(r.patient_id, r.patient), "aria-hidden": "true" },
            (nom[0][0] || "") + ((nom[1] || "")[0] || "")),
          h("span", { class: "frise-txt" }, h("strong", {}, isoler(r.patient)),
            h("span", {}, r.motif ? isoler(r.motif) : tr("accueil.sans_motif")))),
        h("span", { class: "frise-badges" }, badges),
        r.patient_id != null && (enCours(r) || r === suivant) && h("button", { class: "btn small", type: "button",
          title: tr("accueil.demarrer_aide"),
          onclick: () => { location.hash = `#/p/${r.patient_id}/consultation`; } }, tr("accueil.demarrer")),
        h("button", { class: "btn ghost small", type: "button", "aria-label": tr("rdv.modifier_de", { patient: isoler(r.patient) }),
          onclick: () => fenetreRdv(r) }, tr("commun.modifier"))));
  };

  const ajouter = h("button", { class: "btn", type: "button", onclick: () => fenetreRdv(null, { jour: p.jour }) },
    tr("accueil.ajouter_rdv"));
  main.append(enTete(tr("accueil.bonjour", { medecin: tr("medecin.titre", { nom: me.full_name }) }), null, vignetteDate()),
    h("div", { class: "accueil-grille" }, h("section", { class: "panel rdv-panel" },
      h("div", { class: "rdv-tete" },
        h("div", {}, h("h3", {}, tr("accueil.prochains")),
          p.jour && h("p", { class: "who" },
            libelleJour(p.jour) + " · " + tr("accueil.nombre_rdv", { n: p.rendez_vous.length }))),
        ajouter),
      p.rendez_vous.length
        ? h("ol", { class: "frise" }, p.rendez_vous.map(carte))
        : h("div", { class: "vide" }, h("p", {}, tr("accueil.aucun_rdv")))),
      panneauTaches(taches)));
  // Les « En cours » / « Dans 25 min » restent justes : rafraîchissement chaque minute (sauf fenêtre ouverte).
  const rafraichir = () => {
    if (!["", "#", "#/"].includes(location.hash)) return;
    if (document.querySelector("dialog[open]")) { pollTimer = setTimeout(rafraichir, 60000); return; }
    route();
  };
  pollTimer = setTimeout(rafraichir, 60000);
}

// ---------- Agenda : le calendrier du mois (étape 9.3) ----------
// Adresse : #/agenda/AAAA-MM/AAAA-MM-JJ (mois affiché, jour choisi) : un rechargement garde la vue.
// Les jours sont ceux de l'appareil du médecin (même fuseau que le serveur grâce à avecFuseau).
const cleJour = (d) => d.toLocaleDateString("sv-SE"); // « 2026-10-20 »
// Premier jour de la semaine (étape 11.8b) : le dimanche en Israël (hébreu), le lundi ailleurs (France, Maghreb...).
// getDay() : 0 = dimanche. Rang d'un jour dans la semaine affichée : 0 à 6.
const premierJourSemaine = () => (langue === "he" ? 0 : 1);
const rangDansSemaine = (d) => (d.getDay() - premierJourSemaine() + 7) % 7;

// « Lundi 19 octobre » (sans « Aujourd'hui » : dans le calendrier, c'est la date qui compte).
const libelleCase = (d) => majuscule(d.toLocaleDateString(formatLocal(), { weekday: "long", day: "numeric", month: "long" }));

async function viewAgenda(main) {
  const [, , moisTexte, jourTexte] = location.hash.split("/");
  const auj = cleJour(new Date());
  const [an, mois] = /^\d{4}-\d{2}$/.test(moisTexte || "") ? moisTexte.split("-").map(Number)
    : [new Date().getFullYear(), new Date().getMonth() + 1];
  const premier = new Date(an, mois - 1, 1);
  // Grille du début de la semaine du 1er à la fin de la semaine du dernier jour du mois (5 ou 6 semaines).
  const debut = new Date(an, mois - 1, 1 - rangDansSemaine(premier));
  const dernier = new Date(an, mois, 0);
  const fin = new Date(an, mois - 1, dernier.getDate() + 6 - rangDansSemaine(dernier));
  const rdvs = await api(avecFuseau(`/rdv?debut=${cleJour(debut)}&fin=${cleJour(fin)}`));
  const parJour = {};
  for (const r of rdvs) (parJour[jourDe(r.debut)] = parJour[jourDe(r.debut)] || []).push(r);

  const cleMois = (a, m) => `${a}-${String(m).padStart(2, "0")}`;
  const moisVoisin = (decalage) => { const d = new Date(an, mois - 1 + decalage, 1); return cleMois(d.getFullYear(), d.getMonth() + 1); };
  const dansLeMois = (cle) => cle.startsWith(cleMois(an, mois));
  const choisi = /^\d{4}-\d{2}-\d{2}$/.test(jourTexte || "") ? jourTexte : (dansLeMois(auj) ? auj : cleJour(premier));
  const aller = (m, j) => { location.hash = `#/agenda/${m}` + (j ? "/" + j : ""); };
  const titre = premier.toLocaleDateString(formatLocal(), { month: "long", year: "numeric" });
  // En-têtes des colonnes : les 7 premiers jours de la grille, abrégés par le navigateur (« Lun », « Mon », « יום ב׳ »).
  const entetes = Array.from({ length: 7 }, (_, i) => majuscule(
    new Date(debut.getFullYear(), debut.getMonth(), debut.getDate() + i)
      .toLocaleDateString(formatLocal(), { weekday: "short" }).replace(/\.$/, "")));

  const cases = [];
  for (let d = new Date(debut); d <= fin; d = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1)) {
    const cle = cleJour(d), liste = parJour[cle] || [];
    cases.push(h("button", { type: "button", role: "gridcell",
      class: ["jour", dansLeMois(cle) ? "" : "hors-mois", cle === auj ? "aujourdhui" : "", cle === choisi ? "choisi" : ""].join(" ").trim(),
      "aria-label": liste.length ? tr("agenda.jour_aria", { jour: libelleCase(d), nombre: tr("accueil.nombre_rdv",
        { n: liste.length }) }) : libelleCase(d),
      onclick: () => aller(cle.slice(0, 7), cle) },
      h("span", { class: "jour-num" }, String(d.getDate())),
      liste.length ? h("span", { class: "jour-point", "aria-hidden": "true" }, String(liste.length)) : null,
      // dir="auto" : la pastille prend le sens de son contenu. Sinon, en hébreu, un nom en lettres latines trop long est
      // coupé au début (« …ouveau patient) » au lieu de « M. Leroy (n… ») : vu sur les captures.
      h("span", { class: "jour-rdv" }, liste.slice(0, 3).map((r) => h("span", { class: "puce-rdv", dir: "auto" },
        h("b", {}, heureDe(r.debut)), " " + r.patient)),
        liste.length > 3 ? h("span", { class: "puce-plus" }, tr("agenda.autres", { n: liste.length - 3 })) : null)));
  }

  // Le jour choisi : ses rendez-vous, à ajouter / modifier / annuler.
  const duJour = parJour[choisi] || [];
  const dateChoisie = new Date(choisi + "T00:00:00");
  const jourLong = libelleCase(dateChoisie);
  const ligne = (r) => h("li", {},
    h("span", { class: "j-heure" }, h("strong", {}, heureDe(r.debut)), h("span", {}, tr("commun.minutes", { n: r.duree_minutes }))),
    h("button", { class: "j-patient", type: "button", title: r.patient_id ? tr("commun.ouvrir_dossier") : tr("commun.modifier"),
      onclick: () => { if (r.patient_id) location.hash = "#/p/" + r.patient_id; else fenetreRdv(r); } },
      h("strong", {}, isoler(r.patient)), h("span", {}, r.motif ? isoler(r.motif) : tr("accueil.sans_motif")),
      r.patient_id == null ? h("span", { class: "badge" }, tr("rdv.nouveau_patient")) : null,
      r.en_ligne ? h("span", { class: "badge en-ligne", title: tr("rdv.en_ligne_aide") }, "🌐 " + tr("rdv.en_ligne")) : null),
    h("button", { class: "btn ghost small", type: "button", onclick: () => fenetreRdv(r) }, tr("commun.modifier")));

  main.append(
    enTete(tr("agenda.titre"), null,
      h("button", { class: "btn ghost small", type: "button", onclick: () => aller(cleJour(new Date()).slice(0, 7), auj) },
        libelleJour(auj)),
      h("button", { class: "btn", type: "button", onclick: () => fenetreRdv(null, { jour: choisi }) }, tr("accueil.ajouter_rdv"))),
    h("section", { class: "panel calendrier" },
      h("div", { class: "cal-tete" },
        // ‹ et › se retournent d'eux-mêmes en hébreu et en arabe (caractères « miroir ») : « précédent » pointe vers la droite.
        h("button", { class: "btn ghost small", type: "button", "aria-label": tr("agenda.mois_precedent"),
          onclick: () => aller(moisVoisin(-1)) }, "‹"),
        h("h2", { "aria-live": "polite" }, majuscule(titre)),
        h("button", { class: "btn ghost small", type: "button", "aria-label": tr("agenda.mois_suivant"),
          onclick: () => aller(moisVoisin(1)) }, "›")),
      h("div", { class: "cal-grille", role: "grid", "aria-label": tr("agenda.grille") },
        entetes.map((j) => h("span", { class: "cal-entete", role: "columnheader" }, j)), cases)),
    h("section", { class: "panel jour-detail" },
      h("div", { class: "rdv-tete" },
        h("div", {}, h("h3", {}, jourLong),
          h("p", { class: "who" }, duJour.length ? tr("accueil.nombre_rdv", { n: duJour.length }) : tr("agenda.aucun"))),
        h("button", { class: "btn ghost small", type: "button", onclick: () => fenetreRdv(null, { jour: choisi }) },
          tr("agenda.ajouter_jour"))),
      duJour.length ? h("ul", { class: "jour-liste" }, duJour.map(ligne)) : null));
}

// Fenêtre « Rendez-vous » : création (rdv = null) ou modification / annulation. Le patient est un patient du cabinet
// (cherché par son nom) ou une personne sans dossier (nom libre).
function fenetreRdv(rdv, { jour = null, patient = null } = {}) {
  const prochainQuart = () => {
    const d = new Date(Date.now() + 15 * 60000);
    return `${String(d.getHours()).padStart(2, "0")}:${String(Math.floor(d.getMinutes() / 15) * 15).padStart(2, "0")}`;
  };
  const aujourdHui = new Date().toLocaleDateString("sv-SE"); // AAAA-MM-JJ dans le fuseau du navigateur
  let choisi = rdv && rdv.patient_id ? { id: rdv.patient_id, nom: rdv.patient } : patient;
  const sansDossier = h("input", { type: "checkbox", id: "rdv-nouveau", checked: Boolean(rdv && rdv.patient_id == null) });
  const recherche = h("input", { type: "search", id: "rdv-patient", placeholder: tr("rdv.nom_patient"), autocomplete: "off" });
  const suggestions = h("ul", { class: "suggestions", role: "listbox" });
  const puce = h("div", { class: "puce-patient" });
  const nomLibre = h("input", { type: "text", id: "rdv-nom", maxLength: 120, value: rdv && rdv.patient_id == null ? rdv.patient : "",
    placeholder: tr("rdv.nom_exemple") });
  const date = h("input", { type: "date", id: "rdv-date", required: true,
    value: rdv ? jourDe(rdv.debut) : (jour || aujourdHui) });
  const heure = h("input", { type: "time", id: "rdv-heure", required: true, step: 300, value: rdv ? heureDe(rdv.debut) : prochainQuart() });
  const duree = choix([10, 15, 20, 30, 45, 60, 90].map((m) => [String(m), tr("commun.minutes", { n: m })]), String(rdv ? rdv.duree_minutes : 20));
  const motif = h("input", { type: "text", id: "rdv-motif", maxLength: 300, value: (rdv && rdv.motif) || "",
    placeholder: tr("rdv.motif_exemple") });
  const msg = h("p", { class: "msg", role: "alert" });
  const dialog = h("dialog", { class: "fenetre", "aria-labelledby": "rdv-titre" });

  const dessinerPatient = () => {
    const libre = sansDossier.checked;
    nomLibre.parentElement.hidden = !libre;
    recherche.parentElement.hidden = libre || Boolean(choisi);
    puce.hidden = libre || !choisi;
    puce.replaceChildren(...(choisi ? [h("span", {}, choisi.nom), h("button", { type: "button", "aria-label": tr("rdv.changer_patient"),
      onclick: () => { choisi = null; dessinerPatient(); recherche.focus(); } }, "✕")] : []));
  };
  let minuterie = null;
  recherche.addEventListener("input", () => {
    clearTimeout(minuterie);
    minuterie = setTimeout(async () => {
      const q = recherche.value.trim();
      if (!q) { suggestions.replaceChildren(); return; }
      try {
        const res = await api("/patients?q=" + encodeURIComponent(q));
        suggestions.replaceChildren(...(res.length ? res.slice(0, 8).map((x) => h("li", {},
          h("button", { type: "button", onclick: () => {
            choisi = { id: x.id, nom: `${x.prenom} ${x.nom.toUpperCase()}` };
            recherche.value = ""; suggestions.replaceChildren(); dessinerPatient();
          } }, `${x.nom.toUpperCase()} ${x.prenom}`, x.date_naissance ? h("span", { class: "who" }, " · " + age(x.date_naissance)) : null)))
          : [h("li", { class: "who" }, tr("rdv.aucun_patient"))]));
      } catch (e) { flash(msg, e.message, "err"); }
    }, 250);
  });
  sansDossier.addEventListener("change", dessinerPatient);

  const fermer = () => { dialog.close(); dialog.remove(); };
  const apres = async () => { fermer(); route(); };
  dialog.addEventListener("cancel", (e) => { e.preventDefault(); fermer(); }); // touche Échap

  dialog.append(h("form", { onsubmit: async (e) => {
    e.preventDefault();
    const libre = sansDossier.checked;
    if (!libre && !choisi) { flash(msg, tr("rdv.choisir_patient"), "err"); return; }
    const corps = { debut: new Date(`${date.value}T${heure.value}`).toISOString(), // heure locale → instant exact
      duree_minutes: Number(duree.value), motif: motif.value.trim() || null,
      patient_id: libre ? null : choisi.id, nom_libre: libre ? nomLibre.value.trim() || null : null };
    try { await api(avecFuseau(rdv ? "/rdv/" + rdv.id : "/rdv"), { method: rdv ? "PUT" : "POST", json: corps }); await apres(); }
    catch (err) { flash(msg, err.message, "err"); }
  } },
  h("h2", { id: "rdv-titre" }, rdv ? tr("rdv.titre_modifier") : tr("rdv.titre_nouveau")),
  rdv && h("div", { class: "row fenetre-liens" }, rdv.patient_id != null
    ? [h("button", { class: "btn ghost small", type: "button", onclick: () => { location.hash = "#/p/" + rdv.patient_id; } },
        tr("commun.ouvrir_dossier")),
       h("button", { class: "btn small", type: "button",
         onclick: () => { location.hash = `#/p/${rdv.patient_id}/consultation`; } }, tr("rdv.demarrer_consultation")),
       // Étape 16.5e2 : confirmation au patient par e-mail (accord e-mail exigé ; aucune information médicale).
       new Date(rdv.debut) > new Date() && h("button", { class: "btn ghost small", type: "button", id: "rdv-confirmer",
         onclick: async (ev) => {
           const bouton = ev.currentTarget;
           bouton.disabled = true;
           try {
             const a = annonceEnvoi((await api(`/rdv/${rdv.id}/confirmation`, { method: "POST" })).envoi,
               tr("envoi.confirmation_envoyee"));
             flash(msg, a.texte, a.genre);
           } catch (err) { flash(msg, err.message, "err"); }
           bouton.disabled = false;
         } }, "✉️ " + tr("envoi.confirmer_rdv"))]
    : [h("button", { class: "btn small", type: "button", onclick: () => { rdvARattacher = rdv; location.hash = "#/new"; } },
        tr("rdv.creer_dossier"))]),
  // Étape 16.7d : pris par le patient sur la page publique : ses coordonnées, pour le joindre.
  rdv && rdv.en_ligne && h("p", { class: "note-rdv", role: "note" }, "🌐 " + tr("rdv.en_ligne_aide"),
    rdv.contact_telephone ? [h("br"), "📞 ", h("bdi", { dir: "ltr" }, rdv.contact_telephone)] : null,
    rdv.contact_email ? [h("br"), "✉️ ", h("bdi", { dir: "ltr" }, rdv.contact_email)] : null),
  h("div", { class: "row" }, sansDossier, h("label", { for: "rdv-nouveau", style: "margin:0" }, tr("rdv.sans_dossier"))),
  field(tr("rdv.patient"), recherche, "rdv-patient"), suggestions, puce,
  field(tr("rdv.nom_personne"), nomLibre, "rdv-nom"),
  h("div", { class: "grid3" }, field(tr("rdv.date"), date, "rdv-date"), field(tr("rdv.heure"), heure, "rdv-heure"),
    field(tr("rdv.duree"), duree, "rdv-duree")),
  field(tr("rdv.motif"), motif, "rdv-motif"),
  msg,
  h("div", { class: "row fenetre-actions" },
    h("button", { class: "btn", type: "submit" }, rdv ? tr("commun.enregistrer") : tr("rdv.ajouter")),
    h("button", { class: "btn ghost", type: "button", onclick: fermer }, tr("commun.fermer")),
    rdv && h("button", { class: "btn danger", type: "button", style: "margin-inline-start:auto", onclick: async () => {
      if (!confirm(tr("rdv.annuler_confirmation", { patient: isoler(rdv.patient), heure: heureDe(rdv.debut) }))) return;
      try { await api("/rdv/" + rdv.id, { method: "DELETE" }); await apres(); } catch (err) { flash(msg, err.message, "err"); }
    } }, tr("rdv.annuler")))));
  document.body.append(dialog);
  dessinerPatient();
  dialog.showModal();
  (sansDossier.checked ? nomLibre : choisi ? date : recherche).focus();
}

// ---------- Mon compte : préférences de rédaction, mot de passe, double authentification ----------
async function preferencesPanel() {
  const { preferences } = await api("/auth/preferences");
  const zone = h("textarea", { rows: 6, maxLength: 2000, value: preferences,
    placeholder: tr("pref.exemples") });
  const compteur = h("span", { class: "who" });
  const majCompteur = () => { compteur.textContent = `${zone.value.length} / 2000`; };
  zone.addEventListener("input", majCompteur); majCompteur();
  const msg = h("p", { class: "msg", role: "alert" });
  return h("section", { class: "panel" },
    h("h3", {}, tr("pref.titre")),
    h("p", {}, tr("pref.aide")),
    h("form", { onsubmit: async (e) => {
      e.preventDefault();
      try {
        const r = await api("/auth/preferences", { method: "PUT", json: { preferences: zone.value } });
        zone.value = r.preferences; majCompteur();
        flash(msg, tr("pref.enregistrees"), "ok");
      } catch (err) { flash(msg, err.message, "err"); }
    } }, field(tr("pref.label"), zone, "pref-texte"), compteur, msg,
      h("button", { class: "btn", type: "submit" }, tr("pref.enregistrer"))));
}

function passwordPanel() {
  const actuel = h("input", { type: "password", autocomplete: "current-password", required: true });
  const nouveau = h("input", { type: "password", autocomplete: "new-password", required: true, minLength: 10 });
  const confirmation = h("input", { type: "password", autocomplete: "new-password", required: true, minLength: 10 });
  const msg = h("p", { class: "msg", role: "alert" });
  return h("section", { class: "panel" },
    h("h3", {}, tr("mdp.titre")),
    h("form", { onsubmit: async (e) => {
      e.preventDefault();
      if (nouveau.value !== confirmation.value) { flash(msg, tr("mdp.differents"), "err"); return; }
      try {
        const t = await api("/auth/password", { method: "POST",
          json: { current_password: actuel.value, new_password: nouveau.value } });
        token = t.access_token; sessionStorage.setItem("ms_token", token); // les autres sessions sont fermées
        actuel.value = nouveau.value = confirmation.value = "";
        flash(msg, tr("mdp.change"), "ok");
      } catch (err) { flash(msg, err.message, "err"); }
    } },
      field(tr("mdp.actuel"), actuel, "pw-actuel"),
      h("div", { class: "grid2" }, field(tr("mdp.nouveau"), nouveau, "pw-nouveau"),
        field(tr("mdp.confirmation"), confirmation, "pw-confirm")),
      msg,
      h("button", { class: "btn", type: "submit" }, tr("mdp.changer"))));
}

// En-tête de « Mon compte » : la photo du médecin en grand, en haut à gauche, et de quoi la changer.
function enteteCompte() {
  const msg = h("p", { class: "msg", role: "alert" });
  const fichier = h("input", { type: "file", accept: "image/jpeg,image/png,image/webp", hidden: true });
  const apres = async (r) => { me = r; await chargerPhoto(); carteMedecin(); route(); };
  fichier.addEventListener("change", async () => {
    const f = fichier.files[0];
    if (!f) return;
    if (f.size > 5 * 1024 * 1024) { flash(msg, tr("compte.photo_lourde"), "err"); return; }
    const fd = new FormData(); fd.append("photo", f);
    try { await apres(await api("/auth/photo", { method: "PUT", form: fd })); } catch (e) { flash(msg, e.message, "err"); }
  });
  return h("div", { class: "fiche-tete compte-tete" }, avatarMedecin("grand"),
    h("div", { class: "fiche-id" },
      h("h1", {}, tr("menu.mon_compte")),
      h("p", { class: "who" }, tr("medecin.titre", { nom: me.full_name }) + " · " + isoler(me.email)),
      h("div", { class: "row", style: "margin-top:.5rem" },
        h("button", { class: "btn ghost small", type: "button", onclick: () => fichier.click() },
          me.a_photo ? tr("compte.photo_changer") : tr("compte.photo_ajouter")),
        me.a_photo && h("button", { class: "btn ghost small", type: "button", onclick: async () => {
          try { await apres(await api("/auth/photo", { method: "DELETE" })); } catch (e) { flash(msg, e.message, "err"); }
        } }, tr("compte.photo_supprimer")),
        fichier),
      msg));
}

// « Mon compte » : qui je suis (photo, profil professionnel, signature). La sécurité, l'apparence, la langue et les
// archives sont dans les Réglages (étapes 11.6, 11.7, 12.13).
async function viewSecurity(main) {
  me = await api("/auth/me");
  main.append(enteteCompte(), profilPanel(), panneauSignature());
}

// Réglages de l'application (étapes 11.6, 11.7) : apparence, langue, archives, sécurité.
async function viewReglages(main) {
  me = await api("/auth/me"); // état à jour (double authentification activée ou non, thème, langue)
  main.append(enTete(tr("reglages.titre"), tr("reglages.sous_titre")),
    panneauApparence(), panneauCouleur(), panneauLangue(), panneauArchives(), panneauDonnees(), panneauMessagerie(),
    panneauPriseRdv(),
    h("h2", { class: "titre-section" }, tr("reglages.securite")), panneau2FA(), passwordPanel());
}

// Boîte MedScribe (étape 16.5c) : le médecin choisit son adresse ; l'ancienne ne reçoit plus rien (elle lui reste,
// jamais redonnée à un autre médecin). Adresse écrite de gauche à droite, même en hébreu / arabe.
function panneauMessagerie() {
  const msg = h("p", { class: "msg", role: "status" });
  const actuelle = h("p", { class: "who" });
  const champ = h("input", { type: "text", id: "alias-messagerie", maxLength: 40, dir: "ltr", autocomplete: "off",
    spellcheck: false, placeholder: "dr.cohen" });
  const domaine = h("span", { class: "alias-domaine" });
  const simulation = h("p", { class: "who", hidden: true }, tr("messagerie.simulation"));
  const montrer = (r) => {
    champ.value = r.alias || "";
    domaine.textContent = "@" + r.domaine;
    actuelle.textContent = r.adresse ? tr("messagerie.actuelle", { adresse: r.adresse }) : tr("messagerie.aucune");
    simulation.hidden = !r.simulation;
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
    h("p", { class: "who" }, tr("messagerie.aide")), actuelle, form, simulation, msg);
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
    h("p", { class: "who" }, tr("prise_rdv.aide")), form, msg);
}

// ---------- Messagerie (étape 16.5d) ----------
// Boîte MedScribe du médecin : à gauche les dossiers et la liste, à droite l'e-mail ouvert (sur téléphone, l'un ou
// l'autre). Tout ce qui vient d'un expéditeur s'affiche en texte (jamais en HTML) et garde son propre sens d'écriture
// (dir="auto") ; les adresses restent de gauche à droite.
const DOSSIERS_MESSAGERIE = ["recus", "non_lus", "patients", "inconnus", "indesirables", "envoyes"];
const ETIQUETTES_DOSSIER = {
  recus: () => tr("messagerie.dossier_recus"), non_lus: () => tr("messagerie.dossier_non_lus"),
  patients: () => tr("messagerie.dossier_patients"), inconnus: () => tr("messagerie.dossier_inconnus"),
  indesirables: () => tr("messagerie.dossier_indesirables"), envoyes: () => tr("messagerie.dossier_envoyes"),
};
let messageMessagerie = null; // confirmation à montrer après le rechargement de l'écran : { texte, genre }

function texteAlerteCourriel(a) {
  if (a.code === "expediteur_non_verifie") return tr("messagerie.alerte_expediteur_non_verifie");
  if (a.code === "texte_coupe") return tr("messagerie.alerte_texte_coupe");
  if (a.code === "pieces_non_analysees") return tr("messagerie.alerte_pieces_non_analysees");
  if (a.code === "trop_de_pieces") return tr("messagerie.alerte_trop_de_pieces");
  if (a.code === "piece_refusee") return tr("messagerie.alerte_piece_refusee", { nom: a.nom || "" });
  return null;
}

// Pastille du menu : nombre d'e-mails non lus (cachée à zéro). Un confort : une erreur ne dérange pas.
async function majPastilleMessagerie() {
  const pastille = document.getElementById("pastille-messagerie");
  if (!pastille) return;
  try {
    const n = (await api("/messagerie?dossier=non_lus&limite=1")).compteurs.non_lus;
    pastille.textContent = n > 99 ? "99+" : String(n);
    pastille.hidden = n === 0;
  } catch { /* rien */ }
}

// « De : Nom (adresse) » : le nom suit son propre sens d'écriture, l'adresse reste de gauche à droite, même dans une
// phrase en hébreu ou en arabe. `modele` contient #NOM# à la place du nom.
function ligneAdresse(modele, nom, adresse) {
  const [avant, apres] = modele.split("#NOM#");
  return h("span", {}, avant, nom ? [h("bdi", {}, nom), " ("] : null, h("bdi", { dir: "ltr" }, adresse), nom ? ")" : null, apres);
}

const nomPatientCourriel = (p) => `${p.nom.toUpperCase()} ${p.prenom}`;

async function viewMessagerie(main) {
  const [, , dossierTexte, idTexte] = location.hash.split("/");
  const dossier = DOSSIERS_MESSAGERIE.includes(dossierTexte) ? dossierTexte : "recus";
  const ouvert = /^\d+$/.test(idTexte || "") ? +idTexte : null;
  const aller = (d, id) => { location.hash = "#/messagerie/" + d + (id ? "/" + id : ""); };
  // L'e-mail ouvert d'abord : l'ouvrir le marque lu, et les compteurs de la liste doivent déjà le savoir.
  let detail = null, erreurDetail = null;
  if (ouvert !== null) { try { detail = await api("/messagerie/" + ouvert); } catch (e) { erreurDetail = e; } }
  const [liste, adresse] = await Promise.all([api(`/messagerie?dossier=${dossier}&limite=50`), api("/messagerie/adresse")]);

  const nombres = { non_lus: liste.compteurs.non_lus, inconnus: liste.compteurs.inconnus, indesirables: liste.compteurs.indesirables };
  const onglets = h("div", { class: "tabs", role: "tablist", "aria-label": tr("messagerie.dossiers") },
    DOSSIERS_MESSAGERIE.map((d) => h("button", { type: "button", role: "tab", "aria-selected": String(d === dossier),
      onclick: () => aller(d) }, ETIQUETTES_DOSSIER[d](), nombres[d] ? h("span", { class: "nombre-dossier" }, nombres[d]) : null)));

  const ligne = (c) => {
    const envoye = c.sens === "envoye";
    const qui = envoye ? tr("messagerie.destinataire_ligne", { nom: c.destinataire || "" }) : (c.expediteur_nom || c.expediteur);
    return h("li", {}, h("button", { type: "button", class: "courriel-ligne" + (c.lu ? "" : " non-lu"),
      "aria-current": c.id === ouvert ? "true" : null, onclick: () => aller(dossier, c.id) },
      h("span", { class: "courriel-haut" }, h("span", { class: "courriel-qui", dir: "auto" }, qui),
        h("span", { class: "courriel-date" }, fmtDate(c.recu_le))),
      h("span", { class: "courriel-sujet", dir: "auto" }, (c.nb_pieces ? "📎 " : "") + (c.sujet || tr("messagerie.sans_objet"))),
      h("span", { class: "courriel-extrait", dir: "auto" }, c.extrait),
      c.patient ? h("span", { class: "badge" }, nomPatientCourriel(c.patient)) : null,
      envoye && c.envoi === "echec" ? h("span", { class: "badge envoi-echec" }, tr("envoi.etat_echec")) : null,
      c.lu ? null : h("span", { class: "visuel-cache" }, tr("messagerie.non_lu"))));
  };
  const items = h("ul", { class: "courriel-liste", "aria-label": tr("messagerie.liste") }, liste.courriels.map(ligne));
  const voirPlus = h("button", { class: "btn ghost small", type: "button", hidden: liste.total <= liste.courriels.length,
    onclick: async () => {
      const suite = await api(`/messagerie?dossier=${dossier}&limite=50&decalage=${items.children.length}`);
      items.append(...suite.courriels.map(ligne));
      voirPlus.hidden = items.children.length >= suite.total;
    } }, tr("messagerie.plus"));
  const vide = liste.courriels.length ? null : h("p", { class: "who" }, adresse.adresse ? tr("messagerie.vide")
    : [tr("messagerie.vide_adresse") + " ", h("a", { href: "#/reglages" }, tr("messagerie.choisir_adresse"))]);

  const volet = h("section", { class: "panel courriel-volet", "aria-live": "polite" });
  if (ouvert !== null) { // aucun message ouvert : la liste suffit (17.7b, plus de « Choisissez un message »)
    if (detail) afficherCourriel(volet, detail, dossier);
    else volet.append(h("p", { class: "msg err", role: "alert" }, erreurDetail.message));
  }
  // h() ignore les éléments absents (null) : un append() du navigateur écrirait « null » à l'écran.
  main.append(h("div", {}, enTete(tr("messagerie.page_titre"), adresse.adresse || tr("messagerie.aucune")),
    adresse.simulation || adresse.envoi_simulation ? h("p", { class: "who" }, [adresse.simulation ? tr("messagerie.simulation") : "",
      adresse.envoi_simulation ? tr("messagerie.simulation_envoi") : ""].filter(Boolean).join(" ")) : null,
    h("div", { class: "messagerie" + (ouvert === null ? "" : " ouvert") },
      h("div", { class: "messagerie-liste" }, onglets, vide, items, voirPlus), volet)));
}

function afficherCourriel(volet, c, dossier) {
  const retour = () => { location.hash = "#/messagerie/" + dossier; };
  const msg = h("p", { class: "msg", role: "status" });
  if (messageMessagerie) { flash(msg, messageMessagerie.texte, messageMessagerie.genre); messageMessagerie = null; }
  const recharger = (texte) => { if (texte) messageMessagerie = { texte, genre: "ok" }; route(); };
  const envoye = c.sens === "envoye";

  // Rattachement : un patient reconnu à son adresse, un choix dans une famille, ou une recherche.
  const rattacher = async (patient) => {
    try {
      await api(`/messagerie/${c.id}/patient`, { method: "PUT", json: { patient_id: patient ? patient.id : null } });
      recharger(patient ? tr("messagerie.rattache", { nom: nomPatientCourriel(patient) }) : tr("messagerie.detache"));
    } catch (e) { flash(msg, e.message, "err"); }
  };
  const resultats = h("ul", { class: "courriel-patients" });
  const proposer = (patients) => resultats.replaceChildren(...(patients.length ? patients.map((p) => h("li", {},
    h("button", { type: "button", class: "btn ghost small", onclick: () => rattacher(p) },
      tr("messagerie.rattacher_a", { nom: nomPatientCourriel(p) })))) : [h("li", { class: "who" }, tr("messagerie.aucun_patient_trouve"))]));
  if (c.patients_possibles.length) proposer(c.patients_possibles);
  let recherche = 0;
  const champ = h("input", { type: "search", "aria-label": tr("messagerie.chercher"), placeholder: tr("messagerie.chercher"),
    oninput: async () => {
      const mien = ++recherche;
      if (!champ.value.trim()) { resultats.replaceChildren(); return; }
      try {
        const patients = await api("/patients?limit=8&q=" + encodeURIComponent(champ.value.trim()));
        if (mien === recherche) proposer(patients);
      } catch (e) { flash(msg, e.message, "err"); }
    } });
  const ligneAlerte = (texte) => h("p", { class: "alerte-courriel", role: "note" }, texte);
  const alertes = c.alertes.map(texteAlerteCourriel).filter(Boolean).map(ligneAlerte);
  if (c.indesirable) alertes.unshift(ligneAlerte(tr("messagerie.indesirable")));

  const blocPatient = envoye ? null : h("div", { class: "courriel-patient" },
    c.patient
      ? h("p", {}, tr("messagerie.patient_ligne", { nom: nomPatientCourriel(c.patient) }), " ",
        h("button", { type: "button", class: "btn small", onclick: () => { location.hash = "#/p/" + c.patient.id; } }, tr("messagerie.ouvrir_dossier")), " ",
        h("button", { type: "button", class: "btn ghost small", onclick: () => rattacher(null) }, tr("messagerie.detacher")))
      : h("p", { class: "who" }, tr("messagerie.sans_patient")),
    c.indesirable ? null : h("details", { class: "courriel-rattacher", open: !c.patient && c.patients_possibles.length > 0 },
      h("summary", {}, tr("messagerie.rattacher_titre")),
      c.patients_possibles.length > 1 ? h("p", { class: "who" }, tr("messagerie.famille")) : null, champ, resultats));

  // Pièces jointes : téléchargées ; un PDF d'un e-mail rattaché peut devenir un document reçu (relu par le médecin).
  const blocPieces = c.pieces.length ? h("div", { class: "courriel-pieces" }, h("h3", {}, tr("messagerie.pieces")),
    h("ul", {}, c.pieces.map((p) => {
      const etat = h("span", { class: "who" });
      const verser = h("button", { type: "button", class: "btn ghost small", onclick: async () => {
        verser.disabled = true;
        flash(msg, tr("messagerie.vers_documents_en_cours"));
        try {
          await api(`/messagerie/${c.id}/pieces/${p.id}/document`, { method: "POST" });
          recharger(tr("messagerie.vers_documents_fait", { nom: nomPatientCourriel(c.patient) }));
        } catch (e) { verser.disabled = false; flash(msg, e.message, "err"); }
      } }, tr("messagerie.vers_documents"));
      if (p.fichier_id) etat.textContent = tr("messagerie.deja_ajoutee");
      else if (p.type_mime !== "application/pdf") etat.textContent = tr("messagerie.piece_image");
      else if (!c.patient) etat.textContent = tr("messagerie.piece_sans_patient");
      return h("li", {}, h("span", { class: "piece-nom", dir: "auto" }, "📎 " + p.nom),
        h("span", { class: "who" }, " " + tr("messagerie.taille", { ko: Math.max(1, Math.round(p.taille / 1024)).toLocaleString(formatLocal()) })), " ",
        h("button", { type: "button", class: "btn ghost small", onclick: async () => {
          try { download(await api(`/messagerie/${c.id}/pieces/${p.id}`, { blob: true }), p.nom); }
          catch (e) { flash(msg, e.message, "err"); }
        } }, tr("messagerie.telecharger")),
        !p.fichier_id && p.type_mime === "application/pdf" && c.patient ? [" ", verser] : null, etat.textContent ? [" ", etat] : null);
    }))) : null;

  // Réponse en texte, à l'expéditeur vérifié seulement.
  const peutRepondre = !envoye && c.expediteur_verifie && !c.indesirable;
  const texteReponse = h("textarea", { rows: 5, maxLength: 10000, dir: "auto", id: "texte-reponse", required: true });
  const formReponse = peutRepondre ? h("form", { class: "courriel-reponse", onsubmit: async (e) => {
    e.preventDefault();
    try {
      const r = await api(`/messagerie/${c.id}/reponse`, { method: "POST", json: { texte: texteReponse.value } });
      messageMessagerie = annonceEnvoi(r.envoi, tr("messagerie.reponse_envoyee"));
      route();
    } catch (err) { flash(msg, err.message, "err"); }
  } }, h("label", { for: "texte-reponse" }, tr("messagerie.reponse_label")), texteReponse,
    h("p", { class: "who" }, tr("messagerie.reponse_note")),
    h("button", { class: "btn", type: "submit" }, tr("messagerie.envoyer"))) : null;

  const reponses = c.reponses.length ? h("div", { class: "courriel-reponses" }, h("h3", {}, tr("messagerie.reponses_titre")),
    c.reponses.map((r) => h("article", { class: "courriel-envoye" },
      h("p", { class: "who" + (r.envoi === "echec" ? " envoi-echec" : "") },
        tr("messagerie.vous") + " · " + fmtDate(r.recu_le) + " · " + etatEnvoi(r.envoi)),
      h("p", { class: "courriel-texte", dir: "auto" }, r.extrait)))) : null;

  volet.replaceChildren(h("div", {},
    h("button", { type: "button", class: "btn ghost small messagerie-retour", onclick: retour }, tr("messagerie.retour")),
    h("h2", { class: "courriel-titre", dir: "auto" }, c.sujet || tr("messagerie.sans_objet")),
    h("p", { class: "who courriel-meta" },
      envoye ? ligneAdresse(tr("messagerie.destinataire_ligne", { nom: "#NOM#" }), null, c.destinataire || "")
        : ligneAdresse(tr("messagerie.expediteur_ligne", { nom: "#NOM#" }), c.expediteur_nom, c.expediteur),
      " · ", fmtDate(c.recu_le),
      envoye ? h("span", { class: c.envoi === "echec" ? "envoi-echec" : null },
        " · " + [genreEnvoi(c.genre), etatEnvoi(c.envoi)].filter(Boolean).join(" · ")) : null),
    alertes, blocPatient,
    h("div", { class: "courriel-texte", dir: "auto" }, c.texte),
    blocPieces, reponses,
    peutRepondre ? formReponse : (envoye ? null : h("p", { class: "who" }, tr("messagerie.pas_de_reponse"))),
    envoye ? null : h("button", { type: "button", class: "btn ghost small", onclick: async () => {
      try { await api(`/messagerie/${c.id}/non-lu`, { method: "POST" }); retour(); } catch (e) { flash(msg, e.message, "err"); }
    } }, tr("messagerie.marquer_non_lu")),
    msg));
}

// Porte de l'espace « Archives » (étape 12.13, demande du propriétaire : « un bloc Archives dans les Réglages qui fait
// entrer dans les archives »).
function panneauArchives() {
  return h("section", { class: "panel panneau-archives" }, h("h3", {}, tr("archives.titre")),
    h("p", { class: "who" }, tr("reglages.archives_aide")),
    h("button", { class: "btn ghost", type: "button", id: "entrer-archives",
      onclick: () => { location.hash = "#/archives"; } }, "🗄️ " + tr("archives.entrer")));
}

// « Mes données » (étape 16.2a) : copie de tout le cabinet en ZIP (données, CSV pour Excel, PDF des consultations).
function panneauDonnees() {
  const msg = h("p", { class: "msg", role: "status" });
  const bouton = h("button", { class: "btn ghost", type: "button", id: "export-cabinet" }, "📦 " + tr("donnees.exporter"));
  bouton.addEventListener("click", async () => {
    bouton.disabled = true;
    flash(msg, tr("donnees.export_en_cours"), "ok");
    try {
      download(await api("/export/cabinet", { blob: true }), `medscribe_cabinet_${new Date().toISOString().slice(0, 10)}.zip`);
      flash(msg, tr("donnees.export_fait"), "ok");
    } catch (e) { flash(msg, e.message, "err"); }
    finally { bouton.disabled = false; }
  });
  return h("div", {}, h("section", { class: "panel" }, h("h3", {}, tr("donnees.titre")),
    h("p", { class: "who" }, tr("donnees.aide")), bouton, msg), panneauImport(), panneauImportCabinet());
}

// Import de patients depuis un CSV (étape 16.2b) : fichier → aperçu (rien n'est créé : colonnes ignorées, valeurs
// refusées, doublons) → confirmation du médecin → import. Le fichier est renvoyé à la confirmation (le serveur ne le garde pas).
function panneauImport() {
  const msg = h("p", { class: "msg", role: "status" });
  const champ = h("input", { type: "file", id: "import-fichier", accept: ".csv,.txt,text/csv",
    "aria-label": tr("donnees.import_choisir") });
  const resume = h("div", { class: "import-apercu" });
  const confirmer = h("button", { class: "btn", type: "button", id: "import-confirmer" }, tr("donnees.import_confirmer"));
  confirmer.hidden = true;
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
  const envoi = (chemin) => {
    const fd = new FormData(); fd.append("fichier", champ.files[0], champ.files[0].name);
    return api(chemin, { method: "POST", form: fd });
  };
  const vider = () => { resume.replaceChildren(); confirmer.hidden = true; confirmer.disabled = true; };
  champ.addEventListener("change", async () => {
    vider();
    if (!champ.files.length) return;
    try {
      const a = await envoi("/import/patients/apercu");
      resume.replaceChildren(...[ // replaceChildren écrirait « null » pour une valeur vide : on les écarte
        h("p", {}, h("strong", {}, tr("donnees.import_prets", { n: a.importables }))),
        a.doublons ? h("p", { class: "who" }, tr("donnees.import_doublons", { n: a.doublons })) : null,
        liste(a.doublons_liste.map((d) => tr("donnees.import_ligne_doublon", { ligne: d.ligne, nom: isoler(d.nom), motif: motif(d.motif) }))),
        a.invalides ? h("p", { class: "who" }, tr("donnees.import_invalides", { n: a.invalides })) : null,
        liste(a.lignes_invalides.map((l) => tr("donnees.import_ligne_invalide", { ligne: l.ligne, raison: raison(l.raison) }))),
        a.colonnes_ignorees.length ? h("p", { class: "msg err", role: "note" },
          tr("donnees.import_ignorees", { liste: a.colonnes_ignorees.map(isoler).join(", ") })) : null,
        a.nb_valeurs_non_reprises ? h("p", { class: "who" }, tr("donnees.import_non_reprises", { n: a.nb_valeurs_non_reprises })) : null,
        liste(a.valeurs_non_reprises.map((v) => tr("donnees.import_ligne_valeur", { ligne: v.ligne, champ: libelleChamp(v.champ), valeur: isoler(v.valeur) })))].filter(Boolean));
      if (a.importables) { confirmer.hidden = false; confirmer.disabled = false; }
      else flash(msg, tr("donnees.import_rien"), "err");
    } catch (e) { flash(msg, e.message, "err"); }
  });
  confirmer.addEventListener("click", async () => {
    confirmer.disabled = true;
    try {
      const r = await envoi("/import/patients");
      flash(msg, tr("donnees.import_fait", r), "ok");
      vider(); champ.value = "";
      loadPatients(); // les nouveaux dossiers apparaissent dans le menu
    } catch (e) { flash(msg, e.message, "err"); confirmer.disabled = false; }
  });
  const exemple = h("button", { class: "btn ghost small", type: "button" }, tr("donnees.import_exemple"));
  exemple.addEventListener("click", async () => {
    try { download(await api("/import/patients/exemple.csv", { blob: true }), "medscribe_exemple_patients.csv"); }
    catch (e) { flash(msg, e.message, "err"); }
  });
  return h("section", { class: "panel" }, h("h3", {}, tr("donnees.import_titre")),
    h("p", { class: "who" }, tr("donnees.import_aide")), exemple, h("div", { class: "row" }, champ), resume, confirmer, msg);
}

// Import d'un export MedScribe (étape 16.2c) : même parcours (aperçu sans rien écrire, puis confirmation).
function panneauImportCabinet() {
  const msg = h("p", { class: "msg", role: "status" });
  const champ = h("input", { type: "file", id: "import-cabinet-fichier", accept: ".zip,.json,application/zip,application/json",
    "aria-label": tr("donnees.cabinet_choisir") });
  const resume = h("div", { class: "import-apercu" });
  const confirmer = h("button", { class: "btn", type: "button", id: "import-cabinet-confirmer" }, tr("donnees.cabinet_confirmer"));
  confirmer.hidden = true;
  const raison = (r) => ({ patient_invalide: tr("donnees.cabinet_raison_patient_invalide"),
    consultation_invalide: tr("donnees.cabinet_raison_consultation_invalide"),
    agenda_invalide: tr("donnees.cabinet_raison_agenda_invalide"),
    fichier_invalide: tr("donnees.cabinet_raison_fichier_invalide"),
    photo_invalide: tr("donnees.cabinet_raison_photo_invalide") }[r] || r);
  const envoi = (chemin) => {
    const fd = new FormData(); fd.append("fichier", champ.files[0], champ.files[0].name);
    return api(chemin, { method: "POST", form: fd });
  };
  const vider = () => { resume.replaceChildren(); confirmer.hidden = true; confirmer.disabled = true; };
  champ.addEventListener("change", async () => {
    vider();
    if (!champ.files.length) return;
    try {
      const a = await envoi("/import/cabinet/apercu");
      resume.replaceChildren(...[
        h("p", {}, h("strong", {}, tr("donnees.cabinet_prets", a))),
        a.doublons ? h("p", { class: "who" }, tr("donnees.cabinet_doublons", { n: a.doublons })) : null,
        a.nb_invalides ? h("p", { class: "msg err", role: "note" }, tr("donnees.cabinet_invalides", { n: a.nb_invalides })) : null,
        a.invalides.length ? h("ul", { class: "who" }, a.invalides.map((i) => h("li", {},
          tr("donnees.cabinet_invalide_ligne", { nom: isoler(i.nom || "?"), raison: raison(i.raison) })))) : null,
        a.messages_ignores ? h("p", { class: "msg err", role: "note" }, tr("donnees.cabinet_messages", { n: a.messages_ignores })) : null,
      ].filter(Boolean));
      if (a.patients) { confirmer.hidden = false; confirmer.disabled = false; }
      else flash(msg, tr("donnees.import_rien"), "err");
    } catch (e) { flash(msg, e.message, "err"); }
  });
  confirmer.addEventListener("click", async () => {
    confirmer.disabled = true;
    try {
      const r = await envoi("/import/cabinet");
      flash(msg, tr("donnees.cabinet_fait", r), "ok");
      vider(); champ.value = "";
      loadPatients();
    } catch (e) { flash(msg, e.message, "err"); confirmer.disabled = false; }
  });
  return h("section", { class: "panel" }, h("h3", {}, tr("donnees.cabinet_titre")),
    h("p", { class: "who" }, tr("donnees.cabinet_aide")), h("div", { class: "row" }, champ), resume, confirmer, msg);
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
// couleurs ») : une barre arc-en-ciel et son curseur ; tout le site change en direct pendant qu'il glisse. Rien n'est
// retenu avant « Enregistrer » : « Annuler » ou une autre page remettent la couleur d'avant.
function panneauCouleur() {
  const msg = h("p", { class: "msg", role: "status" });
  const ligneNom = h("p", { class: "couleur-nom", "aria-hidden": "true" });
  let table = null;
  const retenue = () => (me.couleur == null ? table.defaut : (Math.round(me.couleur / table.pas) * table.pas) % 360);
  const curseur = h("input", { type: "range", class: "arc-en-ciel", id: "r-couleur", min: 0, max: 355, step: 5,
    disabled: true, "aria-label": tr("couleur.titre"), oninput: () => montrer() });
  const enregistrer = h("button", { class: "btn", type: "button", disabled: true, onclick: async () => {
    try {
      me = await api("/auth/reglages", { method: "PUT", json: { couleur: Number(curseur.value) } });
      appliquerCouleurs(me.palette); montrer(); flash(msg, tr("couleur.enregistree"), "ok");
    } catch (e) { flash(msg, e.message, "err"); }
  } }, tr("commun.enregistrer"));
  const annuler = h("button", { class: "btn ghost", type: "button", disabled: true,
    onclick: () => { curseur.value = retenue(); montrer(); } }, tr("commun.annuler"));
  const origine = h("button", { class: "btn ghost", type: "button", disabled: true,
    onclick: () => { curseur.value = table.defaut; montrer(); } }, tr("couleur.origine"));
  function montrer() {
    const teinte = Number(curseur.value), p = table.palettes.find((x) => x.teinte === teinte);
    appliquerCouleurs({ clair: p.clair, sombre: p.sombre }, false); // aperçu sur tout le site, pas encore retenu
    ligneNom.textContent = tr("couleur.nom", { nom: nomCouleur(teinte) });
    curseur.setAttribute("aria-valuetext", nomCouleur(teinte));
    curseur.style.setProperty("--pouce", p.vive);
    enregistrer.disabled = annuler.disabled = teinte === retenue();
    origine.disabled = teinte === table.defaut;
  }
  api("/couleurs").then((t) => {
    table = t;
    curseur.style.setProperty("--arc", `linear-gradient(90deg, ${t.palettes.map((x) => x.vive).join(", ")})`);
    curseur.value = retenue(); curseur.disabled = false; montrer();
  }).catch((e) => flash(msg, e.message, "err"));
  return h("section", { class: "panel" }, h("h3", {}, tr("couleur.titre")),
    h("p", { class: "who" }, tr("couleur.aide")),
    ligneNom, curseur,
    // Aperçu : ce qui prend la couleur (menu, bouton, rendez-vous en cours, Jarvis), utile sur téléphone où le menu
    // est caché.
    h("div", { class: "apercu-couleur", "aria-hidden": "true" },
      h("span", { class: "apercu-menu" }, h("span", { class: "brand-mark" }, "M"), "MedScribe"),
      h("span", { class: "btn small" }, tr("accueil.demarrer")),
      h("span", { class: "badge en-cours" }, tr("accueil.en_cours")),
      h("span", { class: "apercu-jarvis" }, "🤖")),
    h("div", { class: "row" }, enregistrer, annuler, origine), msg);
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

// ---------- Dossier patient (étape 7.2) ----------
// Le dossier est PERMANENT (identité, allergies, antécédents, traitements de fond, mesures) ; la consultation ne
// garde que le jour même. Un seul formulaire pour la création et la modification.
// Fonction (pas une liste fixe) : les libellés suivent la langue choisie après le chargement de la page.
const sexes = () => [["", "—"], ["F", tr("sexe.femme")], ["M", tr("sexe.homme")]];
const GROUPES = ["", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"];

function choix(options, valeur) {
  const el = h("select", {}, options.map(([v, libelle]) => h("option", { value: v }, libelle)));
  el.value = valeur || ""; // après les options : sinon la valeur ne peut pas être sélectionnée
  return el;
}

// Caisses maladie israéliennes (קופות חולים, étape 12.9), dans la langue de l'interface.
const CAISSES_MALADIE = ["clalit", "maccabi", "meuhedet", "leumit"];
function nomCaisse(code) {
  return { clalit: tr("caisse.clalit"), maccabi: tr("caisse.maccabi"), meuhedet: tr("caisse.meuhedet"),
    leumit: tr("caisse.leumit") }[code] || code;
}

// Nouveau dossier ouvert depuis un rendez-vous pris en ligne (16.7d) : nom, prénom, téléphone et e-mail donnés par le
// patient sur la page publique. Les accords aux SMS / e-mails ne sont PAS cochés : il n'a accepté que pour ce rendez-vous.
function depuisRdvEnLigne(rv) {
  if (!rv || !rv.en_ligne) return {};
  const [prenom, ...nom] = rv.patient.split(" ");
  return { prenom, nom: nom.join(" "), email: rv.contact_email || "", telephone: rv.contact_telephone_e164,
    telephone_infos: rv.contact_telephone_infos };
}

function formulairePatient(main, patient) {
  const p = patient || depuisRdvEnLigne(rdvARattacher);
  const texte = (props, valeur) => h("input", { type: "text", value: valeur || "", ...props });
  const zone = (placeholder, valeur) => h("textarea", { rows: 2, maxLength: 4000, placeholder, value: valeur || "" });
  const nombre = (props, valeur) => h("input", { type: "number", inputMode: "decimal", value: valeur == null ? "" : valeur, ...props });
  const f = {
    nom: texte({ required: true, maxLength: 100 }, p.nom),
    prenom: texte({ required: true, maxLength: 100 }, p.prenom),
    date_naissance: h("input", { type: "date", value: p.date_naissance || "" }),
    sexe: choix(sexes(), p.sexe),
    numero_identite: texte({ maxLength: 12, inputMode: "numeric", title: tr("dossier.tz_aide") }, p.numero_identite),
    caisse_maladie: choix([["", tr("dossier.caisse_vide")], ...CAISSES_MALADIE.map((code) => [code, nomCaisse(code)])],
      p.caisse_maladie),
    medecin_traitant: texte({ maxLength: 200 }, p.medecin_traitant),
    adresse: texte({ maxLength: 300 }, p.adresse),
    // Adresse e-mail (16.5b) : de gauche à droite même en hébreu / arabe ; vérifiée et mise en minuscules par le serveur.
    email: h("input", { type: "email", maxLength: 254, dir: "ltr", autocomplete: "off", value: p.email || "" }),
    allergies: zone(tr("dossier.allergies_exemple"), p.allergies),
    antecedents: zone(tr("dossier.antecedents_exemple"), p.antecedents),
    traitements_fond: zone(tr("dossier.traitements_exemple"), p.traitements_fond),
    poids_kg: nombre({ min: 0.5, max: 500, step: 0.1 }, p.poids_kg),
    taille_cm: nombre({ min: 20, max: 260, step: 1 }, p.taille_cm),
    groupe_sanguin: choix(GROUPES.map((g) => [g, g || "—"]), p.groupe_sanguin),
  };
  const tel = champTelephone("p-tel", p.telephone_infos, p.telephone);
  // Messages au patient (étape 11.11) : accord recueilli auprès de lui ; langue de ses messages (vide = la mienne).
  const sms = h("input", { type: "checkbox", id: "p-sms", checked: Boolean(p.sms_accepte) });
  const emailAccord = h("input", { type: "checkbox", id: "p-email-accord", checked: Boolean(p.email_accepte) });
  const langueMessages = choix([["", tr("dossier.langue_messages_moi", { langue: nomLangue(langue) })],
    ...LANGUES.map(([code]) => [code, nomLangue(code)])], p.langue_messages || "");
  const valeurs = () => ({ ...Object.fromEntries(Object.entries(f).map(([k, el]) => {
    const v = el.value.trim();
    return [k, !v ? null : el.type === "number" ? Number(v) : v];
  })), ...tel.valeurs(), sms_accepte: sms.checked, email_accepte: emailAccord.checked,
  langue_messages: langueMessages.value || null });
  // Identifiants du patient (étape 12.9) : ת״ז et caisse maladie, toujours affichés (13.5c : plus de NIR français).
  const identifiants = [h("div", { class: "grid2" },
    field(tr("dossier.tz"), f.numero_identite, "p-tz"), field(tr("dossier.caisse"), f.caisse_maladie, "p-caisse"))];
  const msg = h("p", { class: "msg", role: "alert" });
  const retour = patient ? "#/p/" + patient.id : "#/";
  // « Retour » seulement pour un dossier existant. Jamais « patient && h(...) » ici : append() écrirait « null ».
  main.append(
    ...(patient ? [h("button", { class: "lien-retour", type: "button", onclick: () => { location.hash = retour; } }, tr("dossier.retour"))] : []),
    enTete(patient ? tr("dossier.titre_modifier", { patient: isoler(`${p.prenom} ${p.nom.toUpperCase()}`) }) : tr("dossier.titre_nouveau"),
      tr("dossier.sous_titre")),
    h("form", { class: "panel", onsubmit: async (e) => {
      e.preventDefault();
      try {
        const r = await api(patient ? "/patients/" + patient.id : "/patients",
          { method: patient ? "PUT" : "POST", json: valeurs() });
        if (!patient && rdvARattacher) { // le rendez-vous de ce « nouveau patient » suit son dossier
          const rv = rdvARattacher;
          await api(avecFuseau("/rdv/" + rv.id), { method: "PUT",
            json: { debut: rv.debut, duree_minutes: rv.duree_minutes, motif: rv.motif, patient_id: r.id } });
          rdvARattacher = null;
        }
        await loadPatients(); location.hash = "#/p/" + r.id;
      } catch (err) { flash(msg, err.message, "err"); }
    } },
    !patient && rdvARattacher && h("p", { class: "note-rdv", role: "note" }, tr("dossier.rdv_rattache",
      { jour: jourLisible(rdvARattacher.debut), heure: heureDe(rdvARattacher.debut), patient: isoler(rdvARattacher.patient) })),
    h("h3", {}, tr("dossier.identite")),
    h("div", { class: "grid2" }, field(tr("dossier.nom"), f.nom, "p-nom"), field(tr("dossier.prenom"), f.prenom, "p-prenom")),
    h("div", { class: "grid2" }, field(tr("dossier.naissance"), f.date_naissance, "p-dn"),
      field(tr("dossier.sexe"), f.sexe, "p-sexe")),
    ...identifiants,
    h("div", { class: "grid2" }, h("div", {}, h("label", { for: "p-tel" }, tr("dossier.telephone")), tel.el),
      field(tr("dossier.medecin_traitant"), f.medecin_traitant, "p-mt")),
    field(tr("dossier.adresse"), f.adresse, "p-adresse"),
    field(tr("dossier.email"), f.email, "p-email"),
    h("h3", { style: "margin-top:1.25rem" }, tr("dossier.messages_titre")),
    h("div", { class: "case-a-cocher" }, sms, h("label", { for: "p-sms" }, tr("dossier.sms_accepte"))),
    h("div", { class: "case-a-cocher" }, emailAccord, h("label", { for: "p-email-accord" }, tr("dossier.email_accepte"))),
    h("p", { class: "who" }, tr("dossier.sms_aide")),
    field(tr("dossier.langue_messages"), langueMessages, "p-langue-messages"),
    h("h3", { style: "margin-top:1.25rem" }, tr("dossier.medical")),
    field(tr("dossier.allergies"), f.allergies, "p-allergies"),
    field(tr("dossier.antecedents"), f.antecedents, "p-antecedents"),
    field(tr("dossier.traitements"), f.traitements_fond, "p-ttt"),
    h("div", { class: "grid3" }, field(tr("dossier.poids"), f.poids_kg, "p-poids"),
      field(tr("dossier.taille"), f.taille_cm, "p-taille"), field(tr("dossier.groupe"), f.groupe_sanguin, "p-groupe")),
    msg,
    h("button", { class: "btn", type: "submit" }, patient ? tr("dossier.enregistrer") : tr("dossier.creer"))));
}

function viewNewPatient(main) { formulairePatient(main, null); }

function viewEditPatient(main, patient) { formulairePatient(main, patient); }

// « lundi 19 octobre » (dans une phrase : sans majuscule).
const jourLisible = (iso) => new Date(jourDe(iso) + "T00:00:00")
  .toLocaleDateString(formatLocal(), { weekday: "long", day: "numeric", month: "long" });

// Fiche du patient rangée (étape 17.3, demande du propriétaire : « en désordre », « plein de lignes qui ne servent à
// rien ») : plus de bloc « rendez-vous » (l'agenda suffit) ; une case vide ne s'affiche pas (plus de « non renseigné »).

// Dossier médical permanent en cases (17.3c). Identité, ת״ז, caisse et coordonnées sont dans l'en-tête. Dossier vide :
// rien du tout (« Modifier le dossier » est dans l'en-tête).
function resumeDossier(p) {
  const imc = p.poids_kg && p.taille_cm ? (p.poids_kg / (p.taille_cm / 100) ** 2).toFixed(1) : null;
  const cases = [
    [tr("dossier.antecedents"), p.antecedents, true], [tr("dossier.traitements"), p.traitements_fond, true],
    [tr("dossier.poids_taille"), [p.poids_kg && tr("dossier.kg", { n: p.poids_kg }),
      p.taille_cm && tr("dossier.cm", { n: p.taille_cm }), imc && tr("dossier.imc", { n: imc })].filter(Boolean).join(" · ")],
    [tr("dossier.groupe"), p.groupe_sanguin], [tr("dossier.medecin_traitant"), p.medecin_traitant],
  ].filter(([, v]) => v);
  if (!cases.length) return null;
  return h("section", { class: "panel dossier-panel" }, h("h3", {}, tr("dossier.medical")),
    h("div", { class: "dossier-cases" }, cases.map(([titre, valeur, large]) =>
      h("div", { class: "dossier-case" + (large ? " large" : "") }, h("h4", {}, titre), h("p", {}, isoler(valeur))))));
}

// En-tête de la fiche (17.3b) : âge et sexe, puis coordonnées (accords SMS / e-mail en petite marque ✓), puis ת״ז et
// caisse. Rien n'est écrit pour ce qui manque.
function identitePatient(p) {
  const sexe = { F: tr("sexe.femme"), M: tr("sexe.homme") }[p.sexe];
  // Téléphone lisible (+972 50-765-4321) ; ancien numéro sans indicatif (avant 11.5) : tel quel, signalé.
  const telephone = p.telephone && (p.telephone_infos ? isoler(p.telephone_infos.affiche)
    : tr("patient.tel_a_verifier", { numero: isoler(p.telephone) }));
  const accord = (texte, titre) => h("span", { class: "accord-ok", title: titre }, `${texte} ✓`);
  const ligne = (...morceaux) => {
    const vrais = morceaux.filter(Boolean);
    return vrais.length ? h("p", { class: "fiche-ligne" }, vrais.flatMap((m, i) => (i ? [" · ", m] : [m]))) : null;
  };
  return [
    ligne(p.date_naissance && tr("patient.age_naissance", { age: age(p.date_naissance), date: fmtDay(p.date_naissance) }), sexe),
    ligne(telephone && h("span", {}, telephone, p.sms_accepte ? [" ", accord(tr("dossier.sms"), tr("dossier.sms_oui",
      { date: fmtJourInstant(p.sms_accepte_le), langue: nomLangue(p.langue_messages || langue) }))] : null),
    p.email && h("span", { dir: "ltr" }, isoler(p.email), p.email_accepte ? [" ", accord(tr("dossier.emails"),
      tr("dossier.email_oui", { date: fmtJourInstant(p.email_accepte_le) }))] : null),
    p.adresse && isoler(p.adresse)),
    ligne(p.numero_identite && `${tr("dossier.tz")} ${isoler(p.numero_identite)}`,
      p.caisse_maladie && nomCaisse(p.caisse_maladie)),
  ];
}

// Photo du patient (17.3e) : la pastille de l'en-tête. Sans photo, un clic ouvre le choix du fichier (ou l'appareil
// photo du téléphone) ; avec, une fenêtre la montre en grand avec « Changer » et « Supprimer ». Recadrée et ré-encodée
// par le serveur, chiffrée en base.
function photoPatient(p, msg) {
  const fichier = h("input", { type: "file", accept: "image/jpeg,image/png,image/webp", hidden: true });
  fichier.addEventListener("change", async () => {
    const f = fichier.files[0];
    fichier.value = "";
    if (!f) return;
    if (f.size > 5 * 1024 * 1024) { flash(msg, tr("compte.photo_lourde"), "err"); return; }
    const fd = new FormData(); fd.append("photo", f);
    try { await api(`/patients/${p.id}/photo`, { method: "PUT", form: fd }); route(); }
    catch (e) { flash(msg, e.message, "err"); }
  });
  const pastille = h("span", { class: "avatar grand " + classeAvatar(p.id), "aria-hidden": "true" }, initiales(p));
  let image = null;
  const fenetre = () => {
    const dialog = h("dialog", { class: "fenetre fenetre-photo", "aria-label": `${p.prenom} ${p.nom.toUpperCase()}` });
    const fermer = () => { dialog.close(); dialog.remove(); };
    dialog.addEventListener("cancel", (e) => { e.preventDefault(); fermer(); });
    const msgFenetre = h("p", { class: "msg", role: "alert" });
    dialog.append(h("img", { class: "photo-grande", src: image, alt: "" }), msgFenetre,
      h("div", { class: "row fenetre-actions" },
        h("button", { class: "btn", type: "button", onclick: () => { fermer(); fichier.click(); } }, tr("compte.photo_changer")),
        h("button", { class: "btn danger", type: "button", onclick: async () => {
          try { await api(`/patients/${p.id}/photo`, { method: "DELETE" }); fermer(); route(); }
          catch (e) { flash(msgFenetre, e.message, "err"); }
        } }, tr("compte.photo_supprimer")),
        h("button", { class: "btn ghost", type: "button", onclick: fermer }, tr("commun.fermer"))));
    document.body.append(dialog);
    dialog.showModal();
  };
  const bouton = h("button", { type: "button", class: "photo-patient", id: "photo-patient",
    "aria-label": p.a_photo ? tr("patient.photo_voir") : tr("compte.photo_ajouter"),
    onclick: () => (p.a_photo && image ? fenetre() : fichier.click()) },
  pastille, h("span", { class: "photo-badge", "aria-hidden": "true" }, "📷"));
  if (p.a_photo) {
    api(`/patients/${p.id}/photo`).then((r) => {
      image = r.photo;
      pastille.replaceWith(h("img", { class: "avatar grand photo", src: image, alt: "" }));
    }).catch(() => {}); // pas de photo affichée : les initiales suffisent
  }
  return [bouton, fichier];
}

// Historique des consultations et messages envoyés (17.3d) : un bouton chacun vers sa propre page.
function liensFiche(p, messages) {
  const lien = (cible, id, texte, n) => h("a", { class: "lien-fiche", id, href: `#/p/${p.id}/${cible}` },
    h("span", {}, texte), h("span", { class: "compte" }, String(n)), h("span", { class: "fleche", "aria-hidden": "true" }, "›"));
  return h("nav", { class: "liens-fiche" },
    lien("historique", "voir-historique", tr("patient.historique"), p.consultations.length),
    lien("messages", "voir-messages", tr("messages.titre"), messages.length));
}

const retourFiche = (id) => h("a", { class: "btn ghost small", href: "#/p/" + id }, tr("patient.retour_fiche"));

function listeConsultations(p) {
  const STATUTS = { validated: tr("statut.valide"), processing: tr("statut.analyse"), error: tr("statut.erreur"),
    draft: tr("statut.brouillon") };
  return p.consultations.length
    ? h("ul", { class: "clist" }, p.consultations.map((c) => h("li", {},
        h("button", { onclick: () => { location.hash = "#/c/" + c.id; } },
          h("span", { class: "c-ligne" }, h("span", { class: "c-date" }, fmtDate(c.created_at)),
            h("span", {}, c.motif ? isoler(c.motif) : c.en_direct ? tr("patient.a_reprendre")
              : c.status === "processing" ? tr("patient.generation") : tr("accueil.sans_motif"))),
          // Écoute en direct coupée (13.1c2) : ni « Analyse IA » ni « Erreur » ; elle attend une reprise.
          h("span", { class: "tag " + (c.en_direct ? "processing" : c.status) },
            c.en_direct ? tr("statut.interrompue") : STATUTS[c.status] || c.status)))))
    : h("p", { class: "who" }, tr("patient.aucune_consultation"));
}

async function viewHistoriquePatient(main, id) {
  const p = await api("/patients/" + id);
  main.append(enTete(tr("patient.historique"), `${p.prenom} ${p.nom.toUpperCase()}`, retourFiche(id)),
    h("section", { class: "panel" }, listeConsultations(p)));
  return id;
}

async function viewMessagesPatient(main, id) {
  const [p, messages] = await Promise.all([api("/patients/" + id), api(`/patients/${id}/messages`)]);
  main.append(enTete(tr("messages.titre"), `${p.prenom} ${p.nom.toUpperCase()}`, retourFiche(id)),
    messagesPatient(p, messages));
  return id;
}

// Bandeau des allergies (lu en premier par le médecin). Les anciens dossiers avaient les allergies mêlées aux
// antécédents : on invite à les ranger (tri automatique refusé : une erreur sur une allergie est grave). Le mot est
// cherché dans les 6 langues (le dossier est écrit dans la langue du médecin) : allergie, alergia, аллергия, אלרגיה,
// حساسية.
const MOT_ALLERGIE = /allerg|alerg|аллерг|אלרג|حساسي/i;
function bandeauAllergies(p) {
  if (p.allergies) return h("div", { class: "allergies", role: "note" }, tr("patient.allergies", { allergies: isoler(p.allergies) }));
  if (MOT_ALLERGIE.test(p.antecedents || "")) return h("div", { class: "note", role: "note" }, tr("patient.allergies_a_ranger"));
  return null; // rien de noté : rien d'écrit (17.3f, plus de « non renseigné »)
}

// Documents et résultats (étape 11.10) : PDF reçus (bilans, radios, courriers), lus par l'IA puis relus, corrigés et
// validés par le médecin. Rien n'entre dans le dossier sans sa validation ; le PDF reste toujours ouvrable.
function typesDocument() {
  return { biologie: tr("docs.type_biologie"), imagerie: tr("docs.type_imagerie"), courrier: tr("docs.type_courrier"),
    autre: tr("docs.type_autre") };
}

function documentsPatient(p, docs) {
  const msg = h("p", { class: "msg", role: "status" });
  const liste = h("ul", { class: "clist" });
  const vide = h("p", { class: "who" }, tr("docs.aucun"));
  const dessiner = (items) => {
    liste.replaceChildren(...items.map((d) => h("li", {},
      h("button", { type: "button", onclick: () => fenetreDocument(d, recharger) },
        h("span", { class: "c-ligne" },
          h("span", { class: "c-date" }, d.analyse.date_document ? fmtDay(d.analyse.date_document) : fmtDate(d.created_at)),
          h("span", {}, isoler(d.analyse.titre || d.nom))),
        h("span", { class: "tag " + (d.statut === "valide" ? "validated" : "processing") },
          d.statut === "valide" ? tr("docs.valide") : tr("docs.a_relire"))))));
    vide.hidden = items.length > 0;
  };
  const recharger = async () => {
    // Fiche redessinée entre-temps (autre action, Jarvis...) : cette liste n'est plus affichée, on recharge la fiche.
    if (!liste.isConnected) { if (location.hash === "#/p/" + p.id) route(); return; }
    try { dessiner(await api(`/patients/${p.id}/documents`)); } catch (e) { flash(msg, e.message, "err"); }
  };
  const fichier = h("input", { type: "file", accept: "application/pdf,.pdf", hidden: true });
  const ajouter = h("button", { class: "btn ghost small", type: "button", onclick: () => fichier.click() }, tr("docs.ajouter"));
  fichier.addEventListener("change", async () => {
    const f = fichier.files[0];
    fichier.value = ""; // le même fichier pourra être choisi à nouveau
    if (!f) return;
    ajouter.disabled = true;
    flash(msg, tr("docs.lecture", { nom: isoler(f.name) }));
    try {
      const fd = new FormData(); fd.append("fichier", f, f.name);
      const d = await api(`/patients/${p.id}/documents`, { method: "POST", form: fd });
      flash(msg, "");
      await recharger();
      fenetreDocument(d, recharger); // relecture tout de suite
    } catch (e) { flash(msg, e.message, "err"); }
    finally { ajouter.disabled = false; }
  });
  dessiner(docs);
  return h("section", { class: "panel" },
    h("div", { class: "rdv-tete" }, h("h3", {}, tr("docs.titre")), ajouter),
    fichier, liste, vide, msg);
}

// Message au patient après des résultats (étape 11.13) : le médecin dit « bons » ou « à revoir » et donne son conseil ;
// le serveur rédige avec les modèles fixes (aucune valeur, aucun diagnostic) ; le médecin relit, modifie s'il veut,
// puis envoie. Depuis la fiche (« Prévenir de résultats ») ou un document validé (« Prévenir le patient »).
function fenetreMessageResultats(patientId, { examen = "", documentId = null } = {}, apres = async () => {}) {
  const dialog = h("dialog", { class: "fenetre large", "aria-labelledby": "res-titre" });
  const msg = h("p", { class: "msg", role: "alert" });
  const fermer = () => { dialog.close(); dialog.remove(); };
  dialog.addEventListener("cancel", (e) => { e.preventDefault(); fermer(); }); // touche Échap
  const champExamen = h("input", { type: "text", maxLength: 100, value: examen, placeholder: tr("resultats.examen_exemple") });
  const bons = h("input", { type: "radio", name: "res-appreciation", id: "res-bons", checked: true });
  const revoir = h("input", { type: "radio", name: "res-appreciation", id: "res-revoir" });
  const conseil = h("input", { type: "text", id: "res-conseil", maxLength: 300 });
  const libelleConseil = h("label", { for: "res-conseil" });
  const texte = h("textarea", { rows: 5, maxLength: 1000, id: "res-texte", dir: "auto" });
  const cout = h("p", { class: "who" });
  const noteLangue = h("p", { class: "note" }); // patient qui lit une autre langue : examen et conseil dans SA langue
  const envoyer = h("button", { class: "btn", type: "button", disabled: true }, tr("resultats.envoyer"));
  const zoneMessage = h("div", { hidden: true }, noteLangue, h("label", { for: "res-texte" }, tr("resultats.texte")), texte,
    cout, envoyer);
  const majConseil = () => {
    libelleConseil.textContent = bons.checked ? tr("resultats.conseil_bons") : tr("resultats.conseil_a_revoir");
    conseil.placeholder = bons.checked ? tr("resultats.conseil_bons_exemple") : tr("resultats.conseil_a_revoir_exemple");
    zoneMessage.hidden = true; // une autre réponse : le message est à préparer de nouveau
  };
  [bons, revoir].forEach((r) => r.addEventListener("change", majConseil));
  const preparer = async () => {
    try {
      const a = await api(`/patients/${patientId}/messages/resultats/apercu`, { method: "POST", json: {
        examen: champExamen.value.trim(), appreciation: bons.checked ? "bons" : "a_revoir", conseil: conseil.value.trim() } });
      texte.value = a.texte;
      cout.textContent = tr("resultats.cout", { n: a.segments });
      noteLangue.textContent = a.langue !== langue ? tr("resultats.langue_patient", { langue: nomLangue(a.langue) }) : "";
      noteLangue.hidden = a.langue === langue;
      zoneMessage.hidden = false;
      envoyer.disabled = !a.envoi_possible;
      if (a.envoi_possible) flash(msg, ""); else flash(msg, a.raison, "err");
    } catch (e) { flash(msg, e.message, "err"); }
  };
  envoyer.addEventListener("click", async () => {
    envoyer.disabled = true;
    try {
      await api(`/patients/${patientId}/messages/resultats`, { method: "POST", json: { texte: texte.value, document_id: documentId } });
      fermer();
      await apres();
    } catch (e) { flash(msg, e.message, "err"); envoyer.disabled = false; }
  });
  majConseil();
  dialog.append(h("div", {},
    h("h2", { id: "res-titre" }, tr("resultats.titre")),
    h("p", { class: "who" }, tr("resultats.aide")),
    field(tr("resultats.examen"), champExamen, "res-examen"),
    h("fieldset", { class: "choix-resultats" }, h("legend", {}, tr("resultats.appreciation")),
      h("div", { class: "case-a-cocher" }, bons, h("label", { for: "res-bons" }, tr("resultats.bons"))),
      h("div", { class: "case-a-cocher" }, revoir, h("label", { for: "res-revoir" }, tr("resultats.a_revoir")))),
    libelleConseil, conseil,
    h("div", { class: "row", style: "margin-top:.6rem" }, h("button", { class: "btn ghost", type: "button", onclick: preparer },
      tr("resultats.voir"))),
    zoneMessage, msg,
    h("div", { class: "row fenetre-actions" },
      h("button", { class: "btn ghost", type: "button", onclick: fermer }, tr("commun.fermer")))));
  document.body.append(dialog);
  dialog.showModal();
}

// Messages envoyés au patient (étape 11.11) : rappels (11.12), résultats (11.13). En simulation, rien n'est parti.
function messagesPatient(p, messages) {
  // Les rappels de rendez-vous partent en arrière-plan et ne sont pas montrés (étape 12.2) : seuls les messages que le
  // médecin a envoyés lui-même apparaissent ici.
  const TYPES = { resultats: tr("messages.type_resultats") };
  const STATUTS = { simule: tr("messages.statut_simule"), envoye: tr("messages.statut_envoye"),
    echec: tr("messages.statut_echec") };
  const CLASSES = { envoye: "validated", echec: "error" };
  // Sa propre page depuis 17.3d (titre « Messages envoyés » en haut de la page).
  return h("section", { class: "panel" },
    h("div", { class: "row" },
      h("button", { class: "btn ghost small", type: "button", onclick: () => fenetreMessageResultats(p.id, {}, async () => route()) },
        tr("messages.prevenir"))),
    config.sms_simulation ? h("p", { class: "who" }, tr("messages.simulation")) : null,
    messages.length
      ? h("ul", { class: "clist messages" }, messages.map((m) => h("li", {},
          h("div", { class: "c-ligne" },
            h("span", { class: "c-date" }, [fmtDate(m.created_at), TYPES[m.type] || m.type, isoler(m.destinataire)].join(" · ")),
            h("span", { dir: "auto" }, m.texte)),
          h("span", { class: "tag " + (CLASSES[m.statut] || "") }, STATUTS[m.statut] || m.statut))))
      : h("p", { class: "who" }, tr("messages.aucun")));
}

// Fenêtre d'un document : relecture (formulaire, alertes du dépôt, PDF à côté) tant qu'il n'est pas validé, lecture
// seule ensuite. Valeurs et normes restent telles qu'écrites dans le document.
function fenetreDocument(d, apres) {
  const a = d.analyse;
  const valide = d.statut === "valide";
  const msg = h("p", { class: "msg", role: "alert" });
  const dialog = h("dialog", { class: "fenetre large", "aria-labelledby": "doc-titre" });
  const fermer = () => { dialog.close(); dialog.remove(); };
  dialog.addEventListener("cancel", (e) => { e.preventDefault(); fermer(); }); // touche Échap
  const ouvrir = h("button", { class: "btn ghost small", type: "button", onclick: async () => {
    try { await ouvrirPdf(`/fichiers/${d.id}`, d.nom); } catch (e) { flash(msg, e.message, "err"); }
  } }, tr("docs.ouvrir_pdf"));
  const entete = h("div", { class: "row fenetre-liens" }, h("span", { class: "who" }, isoler(d.nom)), ouvrir);
  const TYPES = typesDocument();

  if (valide) {
    const infos = [TYPES[a.type_document], a.date_document && fmtDay(a.date_document), a.emetteur && isoler(a.emetteur)]
      .filter(Boolean).join(" · ");
    // h() et non dialog.append() directement : append() écrirait « null » pour une partie absente (pas de conclusion).
    dialog.append(h("div", {},
      h("h2", { id: "doc-titre" }, a.titre || d.nom), entete,
      h("p", { class: "who" }, infos),
      a.resume ? h("p", { dir: "auto" }, a.resume) : null,
      a.resultats.length ? h("table", { class: "doc-table" },
        h("thead", {}, h("tr", {}, h("th", {}, tr("docs.col_examen")), h("th", {}, tr("docs.col_valeur")),
          h("th", {}, tr("docs.col_normes")))),
        h("tbody", {}, a.resultats.map((r) => h("tr", {},
          h("td", { dir: "auto" }, r.nom), h("td", { dir: "auto" }, [r.valeur, r.unite].filter(Boolean).join(" ")),
          h("td", { dir: "auto" }, r.normes))))) : null,
      a.conclusion ? h("div", {}, h("h3", {}, tr("docs.champ_conclusion")), h("p", { dir: "auto" }, a.conclusion)) : null,
      h("p", { class: "who" }, tr("docs.valide_le", { date: fmtDate(d.valide_le) })),
      msg,
      h("div", { class: "row fenetre-actions" },
        // Étape 11.13 : prévenir le patient que ces résultats sont arrivés (message lié à ce document).
        h("button", { class: "btn", type: "button", onclick: () => {
          fermer();
          fenetreMessageResultats(d.patient_id, { examen: a.titre || "", documentId: d.id }, apres);
        } }, tr("docs.prevenir")),
        h("button", { class: "btn ghost", type: "button", onclick: fermer }, tr("commun.fermer")))));
    document.body.append(dialog);
    dialog.showModal();
    return;
  }

  const type = choix(Object.entries(TYPES), a.type_document);
  const titre = h("input", { type: "text", maxLength: 200, value: a.titre });
  const date = h("input", { type: "date", value: a.date_document || "" });
  const emetteur = h("input", { type: "text", maxLength: 200, value: a.emetteur });
  const patientNom = h("input", { type: "text", maxLength: 200, value: a.patient_nom });
  const conclusion = h("textarea", { rows: 3, maxLength: 4000 }, a.conclusion);
  const resume = h("textarea", { rows: 3, maxLength: 2000 }, a.resume);
  // Une ligne par résultat. « ligne » (la ligne du document recopiée par l'IA, sa preuve) est gardée telle quelle.
  const lignes = h("div", { class: "doc-lignes" });
  const COLONNES = [["nom", tr("docs.col_examen"), 200], ["valeur", tr("docs.col_valeur"), 100],
    ["unite", tr("docs.col_unite"), 50], ["normes", tr("docs.col_normes"), 100]];
  const ajouterLigne = (r = {}) => {
    const champs = COLONNES.map(([cle, libelle, max]) => h("input", { type: "text", maxLength: max, value: r[cle] || "",
      "aria-label": libelle, placeholder: libelle, "data-cle": cle }));
    const ligne = h("div", { class: "doc-ligne" }, ...champs,
      h("button", { class: "btn ghost small", type: "button", "aria-label": tr("docs.retirer_ligne"),
        onclick: () => ligne.remove() }, "✕"));
    ligne.preuve = r.ligne || "";
    lignes.append(ligne);
  };
  a.resultats.forEach(ajouterLigne);
  const lire = () => ({
    type_document: type.value, titre: titre.value.trim(), date_document: date.value, emetteur: emetteur.value.trim(),
    patient_nom: patientNom.value.trim(), conclusion: conclusion.value.trim(), resume: resume.value.trim(),
    langue_document: a.langue_document,
    resultats: [...lignes.children].map((l) => ({
      ...Object.fromEntries([...l.querySelectorAll("input")].map((i) => [i.dataset.cle, i.value.trim()])),
      ligne: l.preuve })).filter((r) => r.nom || r.valeur),
  });
  const enregistrer = () => api(`/documents/${d.id}`, { method: "PUT", json: lire() });

  dialog.append(h("form", { onsubmit: async (e) => {
    e.preventDefault();
    try { await enregistrer(); flash(msg, tr("docs.enregistre"), "ok"); await apres(); } catch (err) { flash(msg, err.message, "err"); }
  } },
  h("h2", { id: "doc-titre" }, tr("docs.relire")), entete,
  h("p", { class: "who" }, tr("docs.consigne_relecture")),
  d.alertes.length ? h("div", {}, h("h3", {}, tr("docs.alertes")), d.alertes.map((x) => h("div", { class: "note", role: "note" }, x)))
    : null,
  h("div", { class: "grid3" }, field(tr("docs.champ_type"), type, "doc-type"), field(tr("docs.champ_date"), date, "doc-date"),
    field(tr("docs.champ_emetteur"), emetteur, "doc-emetteur")),
  field(tr("docs.champ_titre"), titre, "doc-titre-champ"),
  field(tr("docs.champ_patient"), patientNom, "doc-patient"),
  h("h3", {}, tr("docs.resultats")),
  lignes,
  h("button", { class: "btn ghost small", type: "button", onclick: () => ajouterLigne() }, tr("docs.ajouter_ligne")),
  field(tr("docs.champ_conclusion"), conclusion, "doc-conclusion"),
  field(tr("docs.champ_resume"), resume, "doc-resume"),
  msg,
  h("div", { class: "row fenetre-actions" },
    h("button", { class: "btn", type: "button", onclick: async () => {
      if (!confirm(tr("docs.valider_confirmation"))) return;
      try {
        await enregistrer();
        await api(`/documents/${d.id}/valider`, { method: "POST" });
        fermer(); await apres();
      } catch (err) { flash(msg, err.message, "err"); }
    } }, tr("docs.valider")),
    h("button", { class: "btn ghost", type: "submit" }, tr("commun.enregistrer")),
    h("button", { class: "btn ghost", type: "button", onclick: fermer }, tr("commun.fermer")),
    h("button", { class: "btn danger", type: "button", style: "margin-inline-start:auto", onclick: async () => {
      if (!confirm(tr("docs.supprimer_confirmation"))) return;
      try { await api(`/documents/${d.id}`, { method: "DELETE" }); fermer(); await apres(); }
      catch (err) { flash(msg, err.message, "err"); }
    } }, tr("commun.supprimer")))));
  document.body.append(dialog);
  dialog.showModal();
}

// Consentement (étape 7.8) : le patient écrit lui-même son nom complet, tel qu'il figure au dossier (« prénom nom »
// ou « nom prénom »). Majuscules et espaces en trop sont tolérés ; accents et traits d'union doivent être identiques.
const normNom = (s) => String(s || "").trim().replace(/\s+/g, " ").toLocaleLowerCase("fr");
function consentementValide(saisie, p) {
  const s = normNom(saisie);
  return s !== "" && [`${p.prenom} ${p.nom}`, `${p.nom} ${p.prenom}`].some((n) => normNom(n) === s);
}
// Phrase lue par le patient avant d'écrire son nom (étapes 11.2, 12.11) : le texte juridique du PAYS du cabinet
// (hébreu en Israël, français en France), quelle que soit la langue de l'interface. Donnée par le serveur
// (`/api/config`, app/consentement.py) : la même que dans le PDF, jamais recopiée ici. ⚠️ Texte PROVISOIRE, à
// faire valider par un avocat (6.3d).
function phraseConsentement() {
  const texte = config.consentement || { phrase: "", langue: "he" }; // texte israélien, le seul (13.5c)
  return { langue: texte.langue, phrase: texte.phrase.replace("{medecin}", isoler(me.full_name)) };
}

async function viewPatient(main, id) {
  const [p, docs, messages] = await Promise.all([api("/patients/" + id), api(`/patients/${id}/documents`),
    api(`/patients/${id}/messages`)]);
  const msg = h("p", { class: "msg", role: "status" });
  const attendu = `${p.prenom} ${p.nom.toUpperCase()}`;
  const consent = h("input", { type: "text", id: "consent", autocomplete: "off", spellcheck: false, maxLength: 210,
    placeholder: tr("patient.consent_exemple"), "aria-describedby": "consent-texte" });
  const consentEtat = h("p", { class: "who", role: "status" });
  // Sous « Démarrer l'enregistrement » (étape 11.2) : une phrase, et le patient écrit son nom dessous. Commun aux trois
  // façons de créer la consultation (enregistrement, fichier audio, texte).
  const phrase = phraseConsentement();
  const consentBloc = h("div", { class: "consent" },
    h("p", { class: "consent-texte", id: "consent-texte",
      lang: phrase.langue, dir: sensDe(phrase.langue) }, phrase.phrase),
    h("label", { for: "consent" }, tr("patient.consent_nom")), consent, consentEtat);
  const consentOk = () => consentementValide(consent.value, p);
  const MANQUE = tr("patient.consent_manque"); // comparé au message affiché : le même texte, dans toutes les langues
  let pending = null;
  const go = h("button", { class: "btn", type: "button", disabled: true }, tr("patient.generer"));
  const refresh = () => {
    const ok = consentOk();
    go.disabled = !(ok && pending);
    consentEtat.textContent = !consent.value.trim() ? ""
      : ok ? tr("patient.consent_ok") : tr("patient.consent_pas_identique", { attendu: isoler(attendu) });
    // Consultation prête mais pas de consentement : on dit pourquoi le bouton reste grisé.
    if (pending && !ok) flash(msg, MANQUE);
    else if (msg.textContent === MANQUE) flash(msg, "");
  };
  consent.addEventListener("input", refresh);
  const setPending = (v) => { pending = v; refresh(); };
  // Étape 11.4 : au démarrage de l'enregistrement, le serveur range le PDF de consentement dans le dossier AVANT
  // l'ouverture du micro ; réutilisé si l'on recommence sans changer le nom ; son id part avec l'audio.
  let consentementPdf = null; // { id, nom }
  const recueillirConsentement = async () => {
    if (consentementPdf && consentementPdf.nom === consent.value) return true;
    try {
      const f = await api(avecFuseau(`/patients/${id}/consentements`), { method: "POST", json: { consentement: consent.value } });
      consentementPdf = { id: f.id, nom: consent.value };
      return true;
    } catch (e) { flash(msg, e.message, "err"); return false; }
  };
  // Écoute en direct (étape 13.1b2) : la consultation naît au clic « Démarrer », avec le consentement recueilli.
  const demarrerDirect = async () => {
    try {
      const c = await api(avecFuseau(`/patients/${id}/consultations/direct`), { method: "POST", json: {
        consentement: consent.value,
        consentement_id: consentementPdf && consentementPdf.nom === consent.value ? consentementPdf.id : null } });
      consentementPdf = null; // rattaché à cette consultation : le prochain enregistrement en recueillera un neuf
      return c;
    } catch (e) { flash(msg, e.message, "err"); return null; }
  };
  // Brouillon « en cours » : interrogé jusqu'à la fin de l'IA, puis ouvert si le médecin est resté sur la fiche.
  const attendreBrouillon = async (c) => {
    while (c.status === "processing") {
      await new Promise((r) => setTimeout(r, 2500));
      if (!stillHere()) return;
      c = await api(`/consultations/${c.id}`);
    }
    if (c.status === "error") throw new Error((c.warnings && c.warnings[0]) || tr("patient.audio_echec"));
    if (stillHere()) location.hash = "#/c/" + c.id;
  };
  const finDirect = async (c) => {
    flash(msg, tr("enreg.redaction"));
    try { await attendreBrouillon(c); } catch (err) { if (stillHere()) flash(msg, err.message, "err"); }
  };

  const msgManuel = h("p", { class: "msg", role: "alert" });
  const commencer = h("button", { class: "btn", type: "button", onclick: async () => {
    commencer.disabled = true;
    try {
      const c = await api(`/patients/${id}/consultations/manuelle`, { method: "POST" });
      location.hash = "#/c/" + c.id;
    } catch (e) { flash(msgManuel, e.message, "err"); commencer.disabled = false; }
  } }, tr("patient.manuel_commencer"));
  // Bouton « Générer le compte-rendu » : seulement pour l'enregistrement (le consentement aussi).
  const ligneGo = h("div", { class: "row", style: "margin-top:.6rem" }, go);
  // Enregistrement continu (17.5) : la fiche rouverte pendant l'écoute de CE patient reprend le même panneau, rebranché
  // sur cette page ; sinon un panneau neuf.
  const enCours = enregistrementGlobal && enregistrementGlobal.patientId === id && enregistrementGlobal.pane
    ? enregistrementGlobal : null;
  const liensRec = { onAudio: (blob, ext) => setPending(blob ? { kind: "audio", blob, name: "consultation." + ext, enregistre: true } : null),
    consentOk, avantEnregistrement: recueillirConsentement, qui: { patientId: id, nom: attendu } };
  const directRec = { demarrer: demarrerDirect, fini: finDirect };
  if (enCours) enCours.pane.rebrancher({ liens: liensRec, direct: directRec });
  const panes = {
    rec: enCours ? enCours.pane
      : recorderPane(liensRec.onAudio, liensRec.consentOk, liensRec.avantEnregistrement, directRec, liensRec.qui),
    // Étape 12.4 : « Fichier audio » et « Texte » retirés à la demande du propriétaire. « Manuel » : rien n'est
    // enregistré, le médecin rédige lui-même. Étape 17.4 : plus de question « pourquoi » ni de PDF de la raison.
    manuel: h("div", { class: "manuel" }, commencer, msgManuel),
  };
  const labels = { rec: tr("patient.onglet_enregistrer"), manuel: tr("patient.onglet_manuel") };
  const tabs = h("div", { class: "tabs", role: "tablist" });
  const show = (key) => {
    // Pas d'onglet « Manuel » pendant une écoute : il couperait l'enregistrement (17.5).
    if (key !== "rec" && panes.rec.actif()) { flash(msg, tr("enreg.deja_en_cours"), "err"); return; }
    setPending(null);
    if (key !== "rec") panes.rec.reset();
    for (const [k, el] of Object.entries(panes)) el.hidden = k !== key;
    consentBloc.hidden = key === "manuel"; // sans enregistrement : rien à consentir ni à générer
    ligneGo.hidden = key === "manuel" || panes.rec.direct; // écoute en direct : « Terminer » lance la rédaction
    tabs.querySelectorAll("button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.k === key)));
  };
  for (const k of Object.keys(panes)) tabs.append(h("button", { type: "button", role: "tab", "data-k": k, onclick: () => show(k) }, labels[k]));

  const stillHere = () => location.hash === "#/p/" + id;
  go.addEventListener("click", async () => {
    go.disabled = true; flash(msg, tr("patient.analyse"));
    try {
      let c;
      const fd = new FormData(); fd.append("audio", pending.blob, pending.name);
      fd.append("consentement", consent.value); // vérifié et journalisé par le serveur (étape 7.9)
      // PDF de consentement recueilli au démarrage de l'enregistrement (sinon, le serveur en crée un maintenant).
      if (pending.enregistre && consentementPdf && consentementPdf.nom === consent.value) {
        fd.append("consentement_id", consentementPdf.id);
      }
      c = await api(avecFuseau(`/patients/${id}/consultations/audio`), { method: "POST", form: fd });
      await attendreBrouillon(c);
    } catch (err) {
      // Le consentement a pu être rattaché à une tentative en erreur : un nouvel essai en recevra un neuf du serveur.
      consentementPdf = null;
      if (stillHere()) { flash(msg, err.message, "err"); refresh(); }
    }
  });

  // En-tête de la fiche (étape 8.1, rangé en 17.3) : photo, identité, allergies et toutes les actions au même endroit ;
  // en dessous, deux colonnes : la consultation (ce qu'on fait maintenant) à gauche, le dossier permanent à droite.
  // Écoute en direct coupée (13.1c2) : « Reprendre », « Terminer » ou « Relancer », en tête de « Nouvelle consultation ».
  const bandeaux = await bandeauxDirect(p, panes.rec, finDirect, enCours && enCours.pane.cid());

  main.append(
    h("div", { class: "fiche-tete" },
      photoPatient(p, msg),
      h("div", { class: "fiche-id" },
        h("h1", {}, `${p.prenom} ${p.nom.toUpperCase()}`),
        identitePatient(p)),
      h("div", { class: "row fiche-actions" },
        h("button", { class: "btn small", onclick: () => { location.hash = "#/edit/" + id; } }, tr("patient.modifier_dossier")),
        // Résumé médical à remettre au patient (étape 12.6) ; l'export complet (JSON) ira dans les Archives.
        h("button", { class: "btn ghost small", onclick: async () => {
          try { await ouvrirPdf(`/patients/${id}/resume-medical`, `resume_medical_${id}.pdf`); }
          catch (e) { flash(msg, e.message, "err"); }
        } }, tr("patient.resume_medical")),
        h("button", { class: "btn danger small", onclick: async () => {
          if (!confirm(tr("patient.supprimer_confirmation"))) return;
          try { await api("/patients/" + id, { method: "DELETE" }); await loadPatients(); location.hash = "#/"; }
          catch (e) { flash(msg, e.message, "err"); }
        } }, tr("commun.supprimer")))),
    // Aucune allergie notée : rien (append() écrirait « null » pour un élément absent).
    ...[bandeauAllergies(p)].filter(Boolean),
    h("div", { class: "fiche" },
      h("div", {},
        h("section", { class: "panel" }, h("h3", {}, tr("patient.nouvelle_consultation")),
          bandeaux, tabs, panes.rec, panes.manuel, consentBloc, ligneGo, msg),
        documentsPatient(p, docs)),
      h("div", { class: "fiche-droite" }, liensFiche(p, messages), resumeDossier(p))));
  main.releaseMic = () => { if (!panes.rec.actif()) panes.rec.reset(); };
  show("rec");
  // « Démarrer la consultation » (depuis un rendez-vous) : on arrive sur le consentement, prêt à commencer. L'adresse
  // redevient celle de la fiche (le reste de la page compare l'adresse à « #/p/<id> »).
  if (location.hash === `#/p/${id}/consultation`) {
    history.replaceState(null, "", `#/p/${id}`);
    setTimeout(() => { consent.closest(".panel").scrollIntoView({ block: "start" }); consent.focus(); }, 0);
  }
  return id;
}

// Indicateur de voix pendant l'enregistrement (comme les messages vocaux de WhatsApp) : barres qui défilent, hautes
// quand on parle fort, plates en silence. Tout est calculé dans le navigateur (Web Audio), rien n'est envoyé.
const VU_SILENCE = 0.04; // en dessous : silence
const VU_FORT = 0.85; // au-dessus : saturation probable

function voiceMeter(stream, canvas) {
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) return null; // navigateur trop ancien : l'enregistrement fonctionne quand même, sans les ondes
  const audio = new Ctx();
  if (audio.state === "suspended") audio.resume().catch(() => {}); // certains navigateurs le démarrent en pause
  const analyser = audio.createAnalyser();
  analyser.fftSize = 1024;
  audio.createMediaStreamSource(stream).connect(analyser);
  const echantillons = new Uint8Array(analyser.fftSize);
  const ctx = canvas.getContext("2d");
  const barre = 3, espace = 2, nbBarres = Math.floor(canvas.width / (barre + espace));
  const niveaux = new Array(nbBarres).fill(0);
  const etat = { niveau: 0, dernierSon: Date.now() };
  let frame = 0, dernierAjout = 0;

  const dessiner = (instant) => {
    analyser.getByteTimeDomainData(echantillons);
    let somme = 0;
    for (const v of echantillons) { const x = (v - 128) / 128; somme += x * x; }
    etat.niveau = Math.min(1, Math.sqrt(somme / echantillons.length) * 4); // voix normale ≈ 0,3 à 0,6
    if (etat.niveau > VU_SILENCE) etat.dernierSon = Date.now();
    if (instant - dernierAjout > 60) { niveaux.push(etat.niveau); niveaux.shift(); dernierAjout = instant; } // ≈ 16 barres/s
    const style = getComputedStyle(canvas); // couleurs du thème (mode sombre compris)
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    niveaux.forEach((n, i) => {
      const hauteur = Math.max(2, n * canvas.height);
      ctx.fillStyle = (n > VU_FORT ? style.getPropertyValue("--danger")
        : n > VU_SILENCE ? style.color : style.getPropertyValue("--line")).trim();
      ctx.fillRect(i * (barre + espace), (canvas.height - hauteur) / 2, barre, hauteur);
    });
    frame = requestAnimationFrame(dessiner);
  };
  frame = requestAnimationFrame(dessiner);
  etat.arreter = () => { cancelAnimationFrame(frame); audio.close().catch(() => {}); };
  return etat;
}

// Écoute en direct (étapes 13.1b2 et 13.1c2) : pendant l'enregistrement, un paquet part toutes les 30 s et le serveur
// le transcrit aussitôt ; « Terminer » n'envoie que la fin puis lance la rédaction. Chaque seconde enregistrée est aussi
// gardée sur ce poste (IndexedDB) jusqu'à ce que le serveur l'ait reçue : onglet fermé, PC éteint ou navigateur planté
// ne font rien perdre, et la fiche propose ensuite « Reprendre » (bandeauxDirect). Navigateur sans WebM (ancien
// Safari) : l'enregistrement part en un seul fichier à la fin, avec aperçu et bouton « Générer », comme avant.
const PAQUET_MS = 30000;
const DEBIT_AUDIO = 32000; // bit/s : même qualité de transcription que le débit par défaut (~120 kbit/s), 4 fois moins lourd (13.1a)
const ESSAIS_FIN = 6; // à la fin : ~1 min de tentatives avant de proposer « Réessayer l'envoi »
const DUREE_MAX_S = 3600; // une consultation s'enregistre 1 h au plus (13.1c2) : prévenu 5 min avant, puis arrêt propre
const PREVENIR_S = 300;
const VEILLE_MS = 10000; // plus de 10 s sans données du micro : l'ordinateur était en veille
const VERROU_DIRECT = "medscribe-direct-"; // + id : un seul onglet enregistre une consultation (navigator.locks)
// Étape 14.3b : audio pas encore reçu par le serveur, gardé au plus 48 h sur le poste (chiffré : 14.3b2), puis effacé.
const AUDIO_GARDE_MAX_MS = 48 * 3600 * 1000;

// Étape 14.3b2 : clé AES-GCM du médecin, donnée par le serveur au médecin connecté. Jamais écrite sur le poste (ni
// IndexedDB ni sessionStorage) et non exportable : un ordinateur volé ne laisse rien lire de l'audio gardé sans le mot
// de passe du médecin. La même à chaque connexion : l'audio gardé se reprend après une reconnexion. null = pas de clé
// (hors connexion, page non sécurisée sans WebCrypto) : alors rien n'est gardé sur le poste.
function cleAudioPoste() {
  if (!cleAudio) {
    const demande = cleAudio = (async () => {
      const r = await api("/auth/cle-audio");
      const brute = Uint8Array.from(atob(r.cle), (c) => c.charCodeAt(0));
      return crypto.subtle.importKey("raw", brute, "AES-GCM", false, ["encrypt", "decrypt"]);
    })().catch(() => {
      if (cleAudio === demande) cleAudio = null; // redemandée la prochaine fois
      return null;
    });
  }
  return cleAudio;
}

const dureeLue = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

// Morceaux d'une seconde gardés sur ce poste jusqu'à l'accord du serveur (étape 13.1c2). Clé : [consultation,
// enregistreur, paquet, morceau]. Sans IndexedDB (navigation privée de certains navigateurs...) ou sans clé (14.3b2),
// tout reste en mémoire comme avant : aucune de ces fonctions n'échoue. Chaque morceau est chiffré (AES-GCM, vecteur
// neuf) et lié à sa place (additionalData) : il ne peut pas être déplacé à la place d'un autre.
const paquetsGardes = (() => {
  let base = null;
  const ouvrir = () => base || (base = new Promise((ok, ko) => {
    const r = indexedDB.open("medscribe-direct", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("morceaux");
    r.onsuccess = () => ok(r.result);
    r.onerror = () => ko(r.error);
  }).catch((err) => { base = null; throw err; }));
  const faire = (mode, action) => ouvrir().then((db) => new Promise((ok, ko) => {
    const tx = db.transaction("morceaux", mode);
    const r = action(tx.objectStore("morceaux"));
    tx.oncomplete = () => ok(r.result);
    tx.onerror = tx.onabort = () => ko(tx.error);
  }));
  const plage = (...debut) => IDBKeyRange.bound(debut, [...debut, []]); // [] se classe après tous les nombres
  const place = (cid, segment, numero, morceau) => new TextEncoder().encode(`${cid}/${segment}/${numero}/${morceau}`);
  // Écritures et effacements dans l'ordre des appels : le chiffrement prend un instant, un « oublier » ne doit jamais
  // passer avant l'écriture du morceau qu'il efface (sinon ce morceau resterait sur le poste).
  let suite = Promise.resolve();
  const enOrdre = (action) => (suite = suite.then(action).catch(() => {}));
  return {
    garder: (cid, segment, numero, morceau, blob, duree) => enOrdre(async () => {
      const cle = await cleAudioPoste();
      if (!cle) return; // jamais d'audio en clair sur le poste : il reste en mémoire et part au serveur
      const iv = crypto.getRandomValues(new Uint8Array(12));
      const chiffre = await crypto.subtle.encrypt({ name: "AES-GCM", iv, additionalData: place(cid, segment, numero, morceau) },
                                                 cle, await blob.arrayBuffer());
      await faire("readwrite", (s) => s.put({ segment, numero, morceau, iv, chiffre, duree, le: Date.now() },
                                            [cid, segment, numero, morceau]));
    }),
    oublier: (cid, segment, numero) => enOrdre(() => faire("readwrite", (s) => s.delete(plage(cid, segment, numero)))),
    effacer: (cid) => enOrdre(() => faire("readwrite", (s) => s.delete(plage(cid)))),
    // Étape 14.3b : cet audio ne reste pas sur le poste plus que nécessaire.
    toutEffacer: () => enOrdre(() => faire("readwrite", (s) => s.clear())),
    async consultations() {
      try { return [...new Set((await faire("readonly", (s) => s.getAllKeys())).map((k) => k[0]))]; } catch { return []; }
    },
    async purgerAnciens() {
      let cles, morceaux;
      try { [cles, morceaux] = await Promise.all([faire("readonly", (s) => s.getAllKeys()), faire("readonly", (s) => s.getAll())]); }
      catch { return; }
      const limite = Date.now() - AUDIO_GARDE_MAX_MS;
      // Sans date (avant 14.3b) ou en clair (avant 14.3b2, aucun vrai patient alors) : effacé aussi.
      const vieux = cles.filter((_, i) => { const m = morceaux[i]; return !(m.le > limite) || !m.chiffre; });
      for (const cle of vieux) enOrdre(() => faire("readwrite", (s) => s.delete(cle)));
    },
    // Fiche ouverte : l'audio gardé d'une de ses consultations qui n'attend plus de reprise (terminée sur un autre
    // poste...) ne sert plus et ne reste pas sur cet ordinateur.
    async nettoyer(consultations) {
      let cles;
      try { cles = await faire("readonly", (s) => s.getAllKeys()); } catch { return; }
      const gardees = new Set(cles.map((k) => k[0]));
      for (const c of consultations) if (!c.en_direct && gardees.has(c.id)) paquetsGardes.effacer(c.id);
    },
    // Secondes gardées ici pour une consultation, pas encore reçues par le serveur (bandeau « interrompue », 14.3b3).
    // Un paquet reçu juste avant une coupure, pas encore oublié ici, peut être compté deux fois (30 s au plus).
    async secondes(cid) {
      try {
        await suite;
        const morceaux = await faire("readonly", (s) => s.getAll(plage(cid)));
        return morceaux.reduce((total, m) => total + (m.chiffre ? m.duree : 0), 0) / 1000;
      } catch { return 0; }
    },
    // Paquets gardés d'une consultation, déchiffrés, dans l'ordre d'envoi : [{ segment, numero, duree, blob }].
    async lister(cid) {
      let morceaux;
      try { await suite; morceaux = await faire("readonly", (s) => s.getAll(plage(cid))); } catch { return []; }
      const cle = morceaux.length ? await cleAudioPoste() : null;
      if (!cle) return [];
      const paquets = [];
      for (const m of morceaux) {
        let audio;
        try {
          audio = await crypto.subtle.decrypt({ name: "AES-GCM", iv: m.iv, additionalData: place(cid, m.segment, m.numero, m.morceau) },
                                              cle, m.chiffre);
        } catch { continue; } // en clair (avant 14.3b2), autre clé (autre médecin sur ce poste) ou morceau abîmé
        const p = paquets[paquets.length - 1];
        if (p && p.segment === m.segment && p.numero === m.numero) { p.parts.push(audio); p.duree += m.duree; }
        else paquets.push({ segment: m.segment, numero: m.numero, duree: m.duree, parts: [audio] });
      }
      return paquets.map(({ parts, ...p }) => ({ ...p, blob: new Blob(parts, { type: "audio/webm" }) }));
    },
  };
})();
paquetsGardes.purgerAnciens(); // 14.3b : au chargement de la page, l'audio de plus de 48 h ne reste pas sur le poste

// Verrou d'une consultation enregistrée (étape 13.1c2) : la fonction qui le libère, ou null si un autre onglet l'a.
// Navigateur sans navigator.locks : toujours accordé.
function verrouillerDirect(cid) {
  if (!navigator.locks) return Promise.resolve(() => {});
  return new Promise((ok) => {
    navigator.locks.request(VERROU_DIRECT + cid, { ifAvailable: true }, (verrou) => {
      if (!verrou) { ok(null); return undefined; }
      return new Promise((liberer) => ok(liberer));
    }).catch(() => ok(() => {}));
  });
}

// Alerte sonore d'une coupure (étape 13.1c2) : deux bips courts produits par le navigateur, aucun fichier.
function bip() {
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    const ctx = new Ctx();
    for (const t of [0, 0.3]) {
      const o = ctx.createOscillator(), g = ctx.createGain();
      o.frequency.value = 880; g.gain.value = 0.2;
      o.connect(g); g.connect(ctx.destination);
      o.start(ctx.currentTime + t); o.stop(ctx.currentTime + t + 0.18);
    }
    setTimeout(() => ctx.close().catch(() => {}), 1000);
  } catch { /* le son est un plus : l'alerte reste affichée */ }
}

// Écran gardé allumé pendant l'enregistrement (étape 13.1c2, Wake Lock) : le navigateur le relâche quand l'onglet est
// caché, on le redemande à son retour. Ancien navigateur : rien.
let ecranVoulu = false, ecranVerrou = null;
async function garderEcranAllume(oui) {
  ecranVoulu = oui;
  if (!oui) { if (ecranVerrou) ecranVerrou.release().catch(() => {}); ecranVerrou = null; return; }
  if (ecranVerrou || !navigator.wakeLock || document.visibilityState !== "visible") return;
  try {
    const verrou = await navigator.wakeLock.request("screen");
    if (!ecranVoulu) { verrou.release().catch(() => {}); return; } // enregistrement fini pendant la demande
    ecranVerrou = verrou;
    verrou.addEventListener("release", () => { if (ecranVerrou === verrou) ecranVerrou = null; });
  } catch { ecranVerrou = null; }
}
document.addEventListener("visibilitychange", () => { if (ecranVoulu) garderEcranAllume(true); });
// Onglet fermé pendant l'enregistrement : le navigateur demande confirmation (rien ne serait perdu, mais la
// consultation s'arrêterait).
window.addEventListener("beforeunload", (ev) => { if (recordingNow) { ev.preventDefault(); ev.returnValue = ""; } });

// Notes en direct (étape 13.1d2) : points importants notés par l'IA pendant la consultation (serveur : app/notes.py),
// les derniers en haut. Chaque point se déplie pour montrer la phrase entendue qui le prouve (dans la langue parlée).
const CATEGORIES_NOTES = {
  motif: () => tr("notes.motif"), symptome: () => tr("notes.symptome"), antecedent: () => tr("notes.antecedent"),
  medicament: () => tr("notes.medicament"), allergie: () => tr("notes.allergie"), examen: () => tr("notes.examen"),
  decision: () => tr("notes.decision"),
};
function listeNotes(notes) {
  return h("ul", { class: "notes-liste" }, ...[...notes].reverse().map((n) => h("li", {},
    h("details", { title: tr("notes.entendu", { citation: n.citation }) },
      h("summary", {}, h("span", { class: "notes-cat" }, (CATEGORIES_NOTES[n.categorie] || CATEGORIES_NOTES.decision)()),
        " ", h("span", { dir: "auto" }, n.texte)),
      h("q", { class: "notes-preuve", dir: "auto" }, n.citation)))));
}

function recorderPane(onAudio, consentOk, avantEnregistrement, direct, qui) {
  // Ce qui dépend de la fiche affichée (17.5) : rebranché sur la nouvelle fiche quand le médecin y revient pendant
  // l'enregistrement (`root.rebrancher`), pour ne pas appeler le consentement ou le message d'une page quittée.
  const liens = { onAudio, consentOk, avantEnregistrement, qui };
  const status = h("span", { class: "who", role: "status" }); // vide quand rien ne se passe (17.7b, n° 12)
  // Coupure (13.1c2) : alerte affichée, sonore et dans le titre de l'onglet, jusqu'à ce que tout reparte.
  const alerte = h("p", { class: "alerte-direct", role: "alert", hidden: true });
  const alerter = (texte, son = true) => {
    alerte.hidden = !texte; alerte.textContent = texte || "";
    document.title = (texte ? "⚠️ " : "") + tr("page.titre");
    if (texte && son) bip();
  };
  const ondes = h("canvas", { class: "vu", width: 320, height: 48, hidden: true, "aria-hidden": "true" });
  let vu = null;
  const arreterOndes = () => { if (vu) vu.arreter(); vu = null; ondes.hidden = true; };
  const preview = h("audio", { controls: true, hidden: true });
  const mime = ["audio/webm", "audio/mp4", "audio/ogg"].find((t) => window.MediaRecorder && MediaRecorder.isTypeSupported(t));
  const enDirect = mime === "audio/webm";
  // enr : l'enregistrement en direct (consultation, paquets pas encore envoyés). Il survit à reset() : la fiche
  // quittée, il finit d'envoyer ce qu'il a, la consultation reste ouverte et la fiche proposera « Reprendre ».
  let mr = null, chunks = [], stream = null, t0 = 0, timer = null, enr = null;
  const start = h("button", { class: "btn", type: "button" }, tr("enreg.demarrer"));
  const stop = h("button", { class: "btn ghost", type: "button", disabled: true }, tr("enreg.terminer"));
  const reessayer = h("button", { class: "btn small", type: "button", hidden: true }, tr("enreg.reessayer"));
  // Notes en direct (13.1d2) : redessinées seulement quand il en arrive de nouvelles (un point déplié reste ouvert).
  const notesZone = h("div");
  const notesBloc = h("section", { class: "notes-direct", hidden: true, "aria-live": "polite" },
    h("h3", {}, tr("notes.titre")), h("p", { class: "hint" }, tr("notes.aide")), notesZone);
  let nbNotes = 0;
  // Pendant une écoute, les notes ne font que s'ajouter : une réponse plus ancienne (celle de « Reprendre », photo prise
  // avant le paquet qui a apporté une note) arrivée après une plus récente ne doit pas les effacer (défaut 16.8, vu dans
  // l'aperçu depuis 16.2). `remettre` : début d'une nouvelle écoute ou fin (le compte-rendu prend le relais).
  const afficherNotes = (notes, remettre = false) => {
    if (remettre ? notes.length === nbNotes : notes.length <= nbNotes) return;
    nbNotes = notes.length; notesBloc.hidden = !nbNotes;
    notesZone.replaceChildren(listeNotes(notes));
  };

  const nouvelEnr = (cid, segment) => ({ cid, segment, numero: 0, morceau: 0, file: [], chunks: [], duree: 0,
    dureeEnreg: 0, secondesAvant: 0, envoi: null, essaisMax: Infinity, debut: Date.now(), dernier: Date.now(),
    fin: false, limite: false, coupe: false, quitte: false, horsLigne: false, prevenu: false, sansCompte: false,
    liberer: () => {} });
  const totalSecondes = (e) => e.secondesAvant + e.dureeEnreg / 1000;

  // Paquets envoyés un par un, dans l'ordre (ceux gardés d'un enregistreur coupé d'abord). Échec réseau : réessayé
  // (attente croissante, 30 s au plus), indéfiniment pendant l'enregistrement, ESSAIS_FIN fois à la fin ; au 2e échec,
  // alerte « connexion perdue » (tout reste gardé sur ce poste). Refus du serveur (paquet illisible, consultation
  // close) : pas réessayé ; le serveur signale alors le passage manquant sur le brouillon.
  const envoyer = (e) => e.envoi || (e.envoi = (async () => {
    let essais = 0;
    while (e.file.length) {
      const p = e.file[0];
      const fd = new FormData();
      fd.append("segment", String(p.segment)); fd.append("numero", String(p.numero));
      fd.append("duree_ms", String(Math.min(Math.round(p.duree), 600000))); fd.append("paquet", p.blob, "paquet.webm");
      try {
        const r = await api(`/consultations/${e.cid}/direct/paquets`, { method: "POST", form: fd });
        if (!e.fin && r && r.notes && afficheurNotes && afficheurNotes.cid === e.cid) afficheurNotes.afficher(r.notes);
      } catch (err) {
        if (!err.code) {
          if (++essais === 2 && !e.horsLigne) {
            e.horsLigne = true;
            if (enr === e && !e.quitte && !e.fin) alerter(tr("enreg.coupure_reseau"));
          }
          if (essais >= e.essaisMax) throw err;
          await new Promise((r) => setTimeout(r, Math.min(30000, 1000 * 2 ** essais)));
          continue;
        }
      }
      e.file.shift(); essais = 0;
      paquetsGardes.oublier(e.cid, p.segment, p.numero);
      if (e.horsLigne) { e.horsLigne = false; if (enr === e && !e.coupe && !e.quitte) alerter(""); }
    }
  })().finally(() => { e.envoi = null; }));
  const couper = (e) => {
    if (e.chunks.length) {
      e.file.push({ segment: e.segment, numero: e.numero++, duree: e.duree, blob: new Blob(e.chunks, { type: "audio/webm" }) });
    }
    e.chunks = []; e.duree = 0; e.morceau = 0; e.debut = Date.now();
    envoyer(e).catch(() => {}); // pendant l'enregistrement, aucun échec n'arrête l'envoi
  };
  const terminerDirect = async (e) => {
    couper(e); e.essaisMax = ESSAIS_FIN; e.fin = true;
    reessayer.hidden = true; start.disabled = true; stop.disabled = true; status.textContent = tr("enreg.envoi_fin");
    let c;
    try {
      while (e.envoi || e.file.length) await (e.envoi || envoyer(e));
      c = await api(`/consultations/${e.cid}/direct/fin`, { method: "POST",
        ...(e.sansCompte ? {} : { json: { segment: e.segment, paquets: e.numero } }) });
    } catch {
      status.textContent = tr("enreg.envoi_echec"); reessayer.hidden = false;
      reessayer.onclick = () => terminerDirect(e);
      return;
    }
    e.liberer(); paquetsGardes.effacer(e.cid);
    afficherNotes([], true); // le compte-rendu, rédigé sur toute la transcription, prend le relais
    if (afficheurNotes && afficheurNotes.cid === e.cid) afficheurNotes = null;
    if (enr === e) enr = null;
    if (!e.limite) alerter("");
    start.textContent = tr("enreg.demarrer"); status.textContent = "";
    // 17.5 : la barre suit la rédaction ; si le médecin est ailleurs à la fin, elle propose d'ouvrir le compte-rendu.
    const global = enregistrementGlobal && enregistrementGlobal.pane === root ? enregistrementGlobal : null;
    if (global) global.redaction = true;
    await direct.fini(c);
    if (global && enregistrementGlobal === global) {
      enregistrementGlobal = location.hash === `#/c/${e.cid}` ? null
        : { pret: true, cid: e.cid, patientId: global.patientId, nom: global.nom };
    }
    alerter(""); start.disabled = false; status.textContent = "";
  };
  // Micro coupé (débranché, autorisation retirée, enregistreur en erreur) ou fiche quittée : ce qui a été enregistré
  // part (et reste gardé sur ce poste) ; la consultation reste ouverte. Sur la fiche : alerte et « Reprendre ».
  const interrompre = (e) => {
    couper(e); e.coupe = true;
    if (e.quitte) { e.essaisMax = ESSAIS_FIN; e.liberer(); return; } // la fiche rouverte proposera « Reprendre »
    alerter(tr("enreg.coupure_micro"));
    start.textContent = tr("enreg.reprendre"); start.disabled = false; stop.disabled = false; status.textContent = "";
  };

  // Un enregistreur sur le micro ouvert : nouvelle consultation, reprise (e), ou ancien envoi d'un seul fichier (e null).
  const lancer = (e, micro) => {
    try {
      mr = new MediaRecorder(micro, e ? { mimeType: mime, audioBitsPerSecond: DEBIT_AUDIO } : mime ? { mimeType: mime } : {});
    } catch { micro.getTracks().forEach((t) => t.stop()); start.disabled = false; status.textContent = tr("enreg.micro_refuse"); return false; }
    // Gardé ici : reset() remet mr et stream à null avant que rec.onstop ne s'exécute.
    const rec = mr;
    chunks = []; liens.onAudio(null); preview.hidden = true;
    if (e) e.debut = e.dernier = Date.now();
    rec.ondataavailable = (ev) => {
      if (!ev.data.size) return;
      if (!e) { chunks.push(ev.data); return; }
      const maintenant = Date.now();
      // Plus aucune donnée pendant un moment : l'ordinateur était en veille, ce temps-là n'est pas enregistré.
      if (maintenant - e.dernier > VEILLE_MS) {
        alerter(tr("enreg.coupure_veille", { duree: dureeLue((maintenant - e.dernier) / 1000) }));
      }
      const duree = Math.min(maintenant - e.dernier, 1000);
      e.dernier = maintenant;
      paquetsGardes.garder(e.cid, e.segment, e.numero, e.morceau++, ev.data, duree);
      e.chunks.push(ev.data); e.duree += duree; e.dureeEnreg += duree;
      const total = totalSecondes(e);
      if (total >= DUREE_MAX_S - PREVENIR_S && !e.prevenu) { e.prevenu = true; alerter(tr("enreg.limite_proche")); }
      if (total >= DUREE_MAX_S && !e.fin) { e.fin = true; e.limite = true; rec.stop(); return; }
      if (maintenant - e.debut >= PAQUET_MS) couper(e);
    };
    rec.onstop = () => {
      micro.getTracks().forEach((t) => t.stop()); clearInterval(timer); recordingNow = false; arreterOndes();
      garderEcranAllume(false);
      stop.disabled = true;
      if (e) {
        if (!e.fin) { interrompre(e); return; }
        if (e.limite) alerter(tr("enreg.limite_atteinte"), false);
        terminerDirect(e); // le bouton « Démarrer » revient une fois le brouillon prêt
        return;
      }
      start.disabled = false;
      const type = rec.mimeType || mime || "audio/webm";
      const blob = new Blob(chunks, { type });
      const duree = dureeLue((Date.now() - t0) / 1000);
      if (blob.size < 2000) { // quelques octets : le micro n'a rien transmis
        liens.onAudio(null);
        status.textContent = tr("enreg.aucun_son");
        return;
      }
      preview.src = URL.createObjectURL(blob); preview.hidden = false;
      liens.onAudio(blob, type.includes("mp4") ? "mp4" : type.includes("ogg") ? "ogg" : "webm");
      // (Le lecteur de Chrome affiche 0:00 tant qu'on ne l'a pas lu : la vraie durée est indiquée ici.)
      status.textContent = tr("enreg.termine", { duree });
    };
    // Micro débranché ou autorisation retirée : l'enregistreur s'arrête, onstop dit « coupé » (sans « Terminer »).
    rec.onerror = () => { if (rec.state !== "inactive") rec.stop(); };
    micro.getTracks().forEach((t) => { t.onended = () => { if (rec.state !== "inactive") rec.stop(); }; });
    // Données transmises toutes les secondes plutôt qu'en un seul bloc à la fin : plus robuste.
    rec.start(1000); recordingNow = true; t0 = Date.now(); start.disabled = true; stop.disabled = false;
    if (e && liens.qui) enregistrementGlobal = { pane: root, ...liens.qui }; // 17.5 : continue hors de la fiche
    garderEcranAllume(true);
    ondes.hidden = false;
    try { vu = voiceMeter(micro, ondes); } catch { vu = null; } // les ondes sont un plus : jamais bloquantes
    timer = setInterval(() => {
      const s = e ? totalSecondes(e) : (Date.now() - t0) / 1000;
      let complement = "";
      if (e && e.file.length > 1) complement = " — " + tr("enreg.envoi_retard");
      else if (vu && Date.now() - vu.dernierSon > 4000) complement = " — " + tr("enreg.silence");
      else if (vu && vu.niveau > VU_FORT) complement = " — " + tr("enreg.trop_fort");
      status.textContent = tr("enreg.en_cours", { duree: dureeLue(s) }) + complement;
    }, 500);
    return true;
  };

  start.addEventListener("click", async () => {
    if (enr && enr.coupe) { await reprendre(enr); return; } // micro revenu : la MÊME consultation continue
    // Pas d'enregistrement avant le consentement du patient (étape 7.8).
    // Un seul enregistrement à la fois (17.5) : celui d'un autre patient continue peut-être sur une autre page.
    if (enregistrementGlobal && enregistrementGlobal.pane && enregistrementGlobal.pane !== root
        && enregistrementGlobal.pane.etat().enCours) {
      status.textContent = tr("enreg.deja_ailleurs", { nom: isoler(enregistrementGlobal.nom) });
      return;
    }
    if (!liens.consentOk()) { status.textContent = tr("enreg.consent_avant"); return; }
    // Étape 11.4 : PDF de consentement rangé au dossier avant d'ouvrir le micro ; s'il échoue, pas d'enregistrement.
    start.disabled = true; status.textContent = tr("enreg.consent_en_cours");
    const consentementPret = await liens.avantEnregistrement();
    if (!consentementPret) { start.disabled = false; status.textContent = tr("enreg.consent_echec"); return; }
    let micro;
    try { micro = await navigator.mediaDevices.getUserMedia({ audio: true }); }
    catch { start.disabled = false; status.textContent = tr("enreg.micro_refuse"); return; }
    stream = micro;
    let e = null;
    if (enDirect) {
      // Micro ouvert AVANT de créer la consultation : un micro refusé ne laisse pas de consultation « en cours ».
      const c = await direct.demarrer();
      if (!c) { micro.getTracks().forEach((t) => t.stop()); start.disabled = false; status.textContent = ""; return; }
      e = enr = nouvelEnr(c.id, 0);
      afficherNotes([], true);
      afficheurNotes = { cid: c.id, afficher: afficherNotes };
      e.liberer = (await verrouillerDirect(c.id)) || (() => {});
    }
    if (!lancer(e, micro) && e) { // consultation créée mais enregistreur impossible : elle se reprend ou se termine
      e.coupe = true; start.textContent = tr("enreg.reprendre"); stop.disabled = false;
    }
  });
  // « Reprendre » (micro revenu, ou fiche rouverte : bandeauxDirect) : la MÊME consultation continue avec un nouvel
  // enregistreur, dont les paquets passent derrière ceux qui restent à envoyer (le serveur doit recevoir ceux-là avant).
  const reprendre = async (e) => {
    start.disabled = true; stop.disabled = true; status.textContent = tr("enreg.reprise_en_cours");
    const echec = (texte) => { start.disabled = false; stop.disabled = false; status.textContent = texte; return false; };
    let c;
    try { c = await api(`/consultations/${e.cid}/direct/reprise`, { method: "POST" }); }
    catch (err) {
      // Consultation déjà terminée (ou supprimée) : plus rien à reprendre ici. Trop de reprises : « Terminer » reste.
      if (err.code && err.code !== "serveur.direct_trop_de_reprises") {
        e.liberer(); if (enr === e) enr = null;
        alerter(""); start.textContent = tr("enreg.demarrer");
      }
      return echec(err.message);
    }
    afficherNotes(c.direct.notes || []); // les notes déjà prises reviennent sous l'enregistreur
    e.secondesAvant = c.direct.secondes + e.file.reduce((s, p) => s + p.duree, 0) / 1000;
    e.dureeEnreg = 0;
    if (totalSecondes(e) >= DUREE_MAX_S) return echec(tr("enreg.limite_atteinte"));
    let micro;
    try { micro = await navigator.mediaDevices.getUserMedia({ audio: true }); }
    catch { return echec(tr("enreg.micro_refuse")); }
    stream = micro;
    Object.assign(e, { segment: Math.max(c.direct.segment, e.segment + 1), numero: 0, morceau: 0, coupe: false,
      quitte: false, fin: false, sansCompte: false, prevenu: totalSecondes(e) >= DUREE_MAX_S - PREVENIR_S });
    enr = e; alerter(""); start.textContent = tr("enreg.demarrer");
    return lancer(e, micro);
  };
  stop.addEventListener("click", () => {
    if (mr && mr.state !== "inactive") { if (enr) enr.fin = true; mr.stop(); }
    else if (enr && enr.coupe) terminerDirect(enr); // coupée : on la termine sans reprendre
  });
  // Arrête tout (enregistrement, micro, minuteur, aperçu) et remet le panneau à zéro. Écoute en direct : la fiche
  // quittée = une coupure (13.1c2) ; ce qui a été dit part, la consultation reste ouverte et se reprend au retour.
  const reset = () => {
    clearInterval(timer); recordingNow = false; arreterOndes();
    if (enregistrementGlobal && enregistrementGlobal.pane === root) enregistrementGlobal = null;
    if (enr) {
      enr.quitte = true;
      if (enr.coupe) { enr.essaisMax = ESSAIS_FIN; enr.liberer(); }
    }
    if (mr && mr.state !== "inactive") {
      if (!enr) mr.onstop = null;
      mr.stop();
    }
    if (stream) stream.getTracks().forEach((t) => t.stop());
    mr = null; stream = null; chunks = [];
    if (preview.src) { URL.revokeObjectURL(preview.src); preview.removeAttribute("src"); }
    preview.hidden = true; start.disabled = Boolean(enr); stop.disabled = true;
    document.title = tr("page.titre");
    if (!enr) status.textContent = "";
  };
  // Bandeau de la fiche (bandeauxDirect) : consultation coupée ailleurs (onglet fermé, PC éteint...). Les paquets
  // gardés sur ce poste repartent d'abord, puis le nouvel enregistreur (« Reprendre ») ou la fin (« Terminer »).
  const depuisLePoste = async (cid) => {
    if (enr) throw new Error(tr("enreg.deja_en_cours"));
    if (enregistrementGlobal && enregistrementGlobal.pane && enregistrementGlobal.pane !== root
        && enregistrementGlobal.pane.etat().enCours) {
      throw new Error(tr("enreg.deja_ailleurs", { nom: isoler(enregistrementGlobal.nom) }));
    }
    const liberer = await verrouillerDirect(cid);
    if (!liberer) throw new Error(tr("enreg.autre_onglet"));
    const e = nouvelEnr(cid, -1);
    e.liberer = liberer; e.coupe = true;
    afficheurNotes = { cid, afficher: afficherNotes }; // avant l'envoi : les notes de ses paquets s'affichent ici
    e.file = await paquetsGardes.lister(cid);
    const dernier = e.file[e.file.length - 1];
    if (dernier) { e.segment = dernier.segment; e.numero = dernier.numero + 1; } else e.sansCompte = true;
    enr = e;
    envoyer(e).catch(() => {});
    start.textContent = tr("enreg.reprendre"); start.disabled = false; stop.disabled = false;
    return e;
  };
  const root = h("div", {}, alerte, h("div", { class: "row" }, start, stop, status, reessayer), ondes, notesBloc,
    h("div", { style: "margin-top:.6rem" }, preview));
  root.reprendre = async (cid) => {
    const e = await depuisLePoste(cid);
    await reprendre(e);
    return true; // micro refusé : le panneau propose encore « Reprendre » et « Terminer »
  };
  root.terminer = async (cid) => {
    terminerDirect(await depuisLePoste(cid));
    return true;
  };
  root.reset = reset;
  root.direct = enDirect;
  // Enregistrement continu (17.5) : la fiche quittée ne remet à zéro que si rien ne s'enregistre en direct (une écoute
  // coupée suit l'ancien chemin : paquets gardés, « Reprendre » au retour) ; la barre lit son état ; la fiche rouverte
  // rebranche ce même panneau.
  root.actif = () => Boolean(enr && !enr.coupe);
  root.cid = () => (enr ? enr.cid : null);
  root.etat = () => ({ enCours: Boolean(enr), secondes: enr ? totalSecondes(enr) : 0, coupe: Boolean(enr && enr.coupe),
    alerte: alerte.hidden ? "" : alerte.textContent });
  root.terminerEnCours = () => { if (!stop.disabled) stop.click(); };
  root.rebrancher = (nouveaux) => { Object.assign(liens, nouveaux.liens); Object.assign(direct, nouveaux.direct); };
  return root;
}

// Écoute en direct coupée (étape 13.1c2 : onglet fermé, PC éteint, fiche quittée pendant l'enregistrement) : rien
// n'est perdu. La fiche propose de reprendre la MÊME consultation ou de la terminer ; une rédaction échouée se relance.
async function bandeauxDirect(p, rec, finDirect, enDirect = null) {
  paquetsGardes.nettoyer(p.consultations);
  const bandeaux = [];
  for (const s of p.consultations) {
    if (!s.en_direct && !s.a_relancer) continue;
    if (s.id === enDirect) continue; // elle s'enregistre en ce moment même (17.5) : rien à reprendre
    const date = fmtDate(s.created_at);
    const msg = h("p", { class: "msg", role: "status" });
    const boutons = h("div", { class: "row" });
    const bandeau = h("div", { class: "alerte-direct" });
    const agir = (action) => async () => {
      boutons.querySelectorAll("button").forEach((b) => { b.disabled = true; });
      try { if (await action()) { bandeau.remove(); return; } }
      catch (err) { flash(msg, err.message, "err"); }
      boutons.querySelectorAll("button").forEach((b) => { b.disabled = false; });
    };
    if (s.a_relancer) {
      bandeau.append(h("p", {}, tr("direct.relancer_texte", { date })), boutons, msg);
      boutons.append(h("button", { class: "btn small", type: "button", onclick: agir(async () => {
        finDirect(await api(`/consultations/${s.id}/direct/fin`, { method: "POST" }));
        return true;
      }) }, tr("direct.relancer")));
    } else {
      const c = await api(`/consultations/${s.id}`).catch(() => null); // la durée déjà reçue
      // + celle gardée sur ce poste (14.3b3) : réseau coupé puis plantage, le serveur n'a peut-être rien reçu.
      const duree = dureeLue((c && c.direct ? c.direct.secondes : 0) + await paquetsGardes.secondes(s.id));
      bandeau.append(h("p", {}, tr("direct.interrompue", { date, duree })), boutons, msg);
      const notes = (c && c.direct && c.direct.notes) || []; // ce que l'IA avait déjà noté (13.1d2)
      if (notes.length) {
        bandeau.append(h("details", { class: "notes-direct" },
          h("summary", {}, tr("notes.resume", { n: notes.length })), listeNotes(notes)));
      }
      if (rec.direct) {
        boutons.append(h("button", { class: "btn small", type: "button", onclick: agir(() => rec.reprendre(s.id)) },
          tr("enreg.reprendre")));
      }
      boutons.append(h("button", { class: "btn ghost small", type: "button", onclick: agir(() => rec.terminer(s.id)) },
        tr("direct.terminer")));
    }
    bandeaux.push(bandeau);
  }
  return bandeaux;
}

// ---------- Dossier de consultation ----------

function textField(label, obj, key, locked, id) {
  const el = h("textarea", { value: obj[key], disabled: locked, oninput: (e) => { obj[key] = e.target.value; } });
  
  // Écouteur Copilot
  onCopilot((e) => {
    if (locked) return;
    const { action, payload } = e.detail;
    if (action === "ecrire_recommandations" && key === "recommandations_generales") { // étape 10.3
      obj[key] = payload.texte;
      el.value = payload.texte;
      surligner(el);
      return;
    }
    if (action === "modifier_diagnostic" && key === "diagnostic_presume") {
      obj[key] = payload.nouveau_diagnostic; // Mise à jour de la donnée
      el.value = payload.nouveau_diagnostic; // Mise à jour du visuel
      surligner(el);
    }
  });

  return field(label, el, id);
}

// Poids et taille mesurés pendant la consultation (étape 13.1f2b) : à la validation, le serveur les met dans le
// dossier du patient (choix du propriétaire) ; le médecin peut les corriger ou les vider avant.
function mesuresField(mesures, locked) {
  const champ = (cle, libelle, min, max, id) => h("div", { class: "mesure" },
    h("label", { for: id }, libelle),
    h("input", { type: "number", id, min, max, step: 0.1, disabled: locked, value: mesures[cle] == null ? "" : mesures[cle],
      oninput: (e) => { const v = e.target.valueAsNumber; mesures[cle] = Number.isFinite(v) ? v : null; } }));
  return h("div", { class: "mesures", id: "c-mesures" },
    h("h4", {}, tr("consult.mesures")),
    h("div", { class: "row" }, champ("poids_kg", tr("consult.poids_kg"), 0.1, 500, "c-poids"),
      champ("taille_cm", tr("consult.taille_cm"), 20, 260, "c-taille")),
    locked ? null : h("p", { class: "note" }, tr("consult.mesures_aide")));
}

// Message après la validation : ce que le serveur a changé dans le dossier (poids, taille : étape 13.1f2b).
let annonceValidation = "";
function annonceDossier(changements) {
  const nombre = (x) => Number(x).toLocaleString(formatLocal());
  return changements.map(({ champ, avant, apres }) => avant == null
    ? (champ === "poids_kg" ? tr("consult.dossier_poids_nouveau", { apres: nombre(apres) })
      : tr("consult.dossier_taille_nouvelle", { apres: nombre(apres) }))
    : (champ === "poids_kg" ? tr("consult.dossier_poids", { avant: nombre(avant), apres: nombre(apres) })
      : tr("consult.dossier_taille", { avant: nombre(avant), apres: nombre(apres) }))).join(" ");
}

function listField(label, arr, locked, id) {
  const box = h("div", {});
  const draw = () => {
    box.replaceChildren(...arr.map((v, i) => h("div", { class: "item" },
      h("input", { type: "text", value: v, disabled: locked, "aria-label": `${label} ${i + 1}`, oninput: (e) => { arr[i] = e.target.value; } }),
      !locked && h("button", { class: "btn ghost small", type: "button", "aria-label": tr("commun.retirer"), onclick: () => { arr.splice(i, 1); draw(); } }, "×"))));
    if (!locked) box.append(h("button", { class: "btn ghost small", type: "button", onclick: () => { arr.push(""); draw(); box.querySelector(".item:last-of-type input").focus(); } }, tr("commun.ajouter")));
  };
  draw();

  // Écouteur Copilot
  onCopilot((e) => {
    if (locked) return;
    const { action, payload } = e.detail;
    if (action === "modifier_examens" && id === "c-exam") { // étape 10.3
      for (const r of payload.retires || []) { const i = arr.indexOf(r); if (i >= 0) arr.splice(i, 1); }
      arr.push(...(payload.ajoutes || []));
      draw();
      const champs = box.querySelectorAll(".item input");
      (payload.ajoutes || []).forEach((_, k) => surligner(champs[champs.length - 1 - k]));
      return;
    }
    // Constatation dictée à Jarvis (étape 13.1f2b3) : même affichage qu'un symptôme ajouté.
    if ((action === "ajouter_symptome" && id === "c-sympt") || (action === "ajouter_examen_clinique" && id === "c-examen-clinique")) {
      arr.push(action === "ajouter_symptome" ? payload.description : payload.constatation);
      draw();
      const items = box.querySelectorAll('.item input');
      if (items.length) {
        const last = items[items.length - 1];
        surligner(last);
      }
    }
  });

  return h("div", {}, h("label", { id }, label), box);
}

function medsField(arr, locked) {
  const box = h("div", { id: "meds-container" });
  let newMedNom = "";
  let newMedPoso = "";
  let timeoutId = null;
  const listId = "datalist-medicaments";

  const draw = () => {
    box.replaceChildren();
    const datalist = h("datalist", { id: listId });
    box.append(datalist);

    arr.forEach((m, i) => {
      const el = h("div", { class: "item" },
        h("input", { type: "text", value: m.nom, disabled: locked, placeholder: tr("med.nom"), "aria-label": tr("med.nom_n", { n: i + 1 }), oninput: (e) => { m.nom = e.target.value; } }),
        h("input", { type: "text", class: "posologie", value: m.posologie, disabled: locked, placeholder: tr("med.posologie"), "aria-label": tr("med.posologie_n", { n: i + 1 }), oninput: (e) => { m.posologie = e.target.value; } }),
        !locked && h("button", { class: "btn ghost small", type: "button", "aria-label": tr("commun.retirer"), onclick: () => { arr.splice(i, 1); draw(); } }, "×")
      );
      box.append(el);
    });

    if (!locked) {
      const errSpan = h("span", { class: "msg err", style: "display:none; font-size: 0.85em; margin-inline-start: 10px;" }, tr("med.introuvable"));
      
      const inputNom = h("input", { 
        type: "text", 
        list: listId, 
        placeholder: tr("med.recherche"), 
        autocomplete: "off",
        value: newMedNom,
        oninput: (e) => {
          newMedNom = e.target.value;
          errSpan.style.display = 'none'; 
          
          if (newMedNom.length < 2) return;
          
          clearTimeout(timeoutId);
          timeoutId = setTimeout(async () => {
            if (newMedNom.trim().length < 2) return; // ajouté (champ vidé) avant la fin de l'attente
            try {
              const res = await api(`/medicaments/search?q=${encodeURIComponent(newMedNom)}`);
              datalist.replaceChildren(...res.resultats.map(med => h("option", { value: med })));
            } catch (err) {
              console.error("Erreur API Médicaments:", err);
            }
          }, 300); 
        } 
      });

      const inputPoso = h("input", { 
        type: "text", 
        class: "posologie", 
        placeholder: tr("med.posologie"), 
        value: newMedPoso,
        oninput: (e) => { newMedPoso = e.target.value; }
      });

      // 18.3 : un nom choisi dans la liste garde son libellé du registre ; sinon le serveur juge le nom tapé avec la même
      // règle que les alertes du brouillon (« acamol », « Acamol 500 mg » acceptés tels quels ; « Doliprane » refusé
      // avec sa molécule). Entrée dans un des deux champs = « Ajouter ».
      const ajouter = async () => {
        const saisi = newMedNom.trim();
        if (!saisi) return;
        const propose = Array.from(datalist.options).map((o) => o.value)
          .find((o) => o.toLocaleLowerCase() === saisi.toLocaleLowerCase());
        let nom = propose, molecules = [];
        if (!nom) {
          try {
            const r = await api(`/medicaments/verifier?nom=${encodeURIComponent(saisi)}`);
            if (r.valide) nom = saisi; else molecules = r.molecules;
          } catch (err) { errSpan.textContent = err.message; errSpan.style.display = "inline-block"; return; }
        }
        if (!nom) {
          errSpan.textContent = molecules.length ? tr("med.etranger", { nom: isoler(saisi), molecules: molecules.join(", ") })
            : tr("med.introuvable");
          errSpan.style.display = "inline-block";
          return;
        }
        clearTimeout(timeoutId);
        arr.push({ nom, posologie: newMedPoso.trim() });
        newMedNom = "";
        newMedPoso = "";
        draw();
        box.querySelector("input[list]").focus();
      };
      const parEntree = (e) => { if (e.key === "Enter") { e.preventDefault(); ajouter(); } };
      inputNom.addEventListener("keydown", parEntree);
      inputPoso.addEventListener("keydown", parEntree);
      const btnAdd = h("button", { class: "btn ghost small", type: "button", onclick: ajouter }, tr("commun.ajouter"));

      box.append(h("div", { class: "item", style: "margin-top: 1rem; border-top: 1px dashed var(--line); padding-top: 1rem;" },
        inputNom, inputPoso, btnAdd, errSpan
      ));
    }

    if (!arr.length && locked) box.append(h("p", { class: "who" }, tr("med.aucun")));
  };
  
  draw();

// Écouteur Copilot (Ordonnance)
  onCopilot((e) => {
    if (locked) return;
    const { action, payload } = e.detail;
    if (action === "retirer_medicament" || action === "modifier_medicament") { // étape 10.3
      const i = arr.findIndex((m) => m.nom === (action === "retirer_medicament" ? payload.nom : payload.ancien));
      if (i < 0) return;
      if (action === "retirer_medicament") arr.splice(i, 1); else arr[i] = { nom: payload.nom, posologie: payload.posologie };
      draw();
      if (action === "modifier_medicament") setTimeout(() => surligner(box.querySelectorAll(".item")[i]), 50);
      return;
    }
    if (action === "ajouter_medicament") {
      // 1. On ajoute la donnée dans la liste javascript
      arr.push({ nom: payload.nom, posologie: payload.posologie });
      // 2. On redessine complètement l'interface
      draw();
      
      // 3. On fait clignoter le petit nouveau en jaune
      setTimeout(() => {
        const items = box.querySelectorAll('.item');
        if (items.length > 1) { 
          surligner(items[items.length - 2]); // -2 car le dernier c'est la barre d'ajout manuel
        }
      }, 50);
    }
  });

  return h("div", {}, h("label", {}, tr("med.titre")), box);
}

// Consultation validée : le texte reste verrouillé, on y ajoute des compléments datés (résultat d'examen, appel...).
// Un complément ne se modifie ni ne se supprime : une erreur se corrige par un nouveau complément.
// `lectureSeule` : espace « Archives » (étape 12.13), on lit les compléments sans en ajouter.
function complementsField(c, lectureSeule = false) {
  const list = h("div", {});
  const draw = () => list.replaceChildren(...(c.complements.length
    ? c.complements.map((x) => h("div", { class: "complement", dir: "auto" }, h("strong", {}, fmtDate(x.date) + " — "), x.texte))
    : lectureSeule ? [h("p", { class: "who" }, tr("compl.aucun"))] : []));
  draw();
  if (lectureSeule) return h("div", { id: "c-complements" }, h("h3", { class: "section" }, tr("compl.titre")), list);
  const zone = h("textarea", { rows: 3, maxLength: 4000, "aria-label": tr("compl.nouveau"),
    placeholder: tr("compl.exemple") });
  const msg = h("p", { class: "msg", role: "status" });
  const ajouter = h("button", { class: "btn ghost small", type: "button", onclick: async () => {
    if (!zone.value.trim()) { flash(msg, tr("compl.vide"), "err"); return; }
    if (!confirm(tr("compl.confirmation"))) return;
    try {
      const r = await api(`/consultations/${c.id}/complements`, { method: "POST", json: { texte: zone.value } });
      c.complements = normaliserConsultation(r).complements; zone.value = ""; draw(); surligner(list.lastElementChild);
      flash(msg, tr("compl.ajoute"), "ok");
    } catch (e) { flash(msg, e.message, "err"); }
  } }, tr("compl.ajouter"));
  return h("div", { id: "c-complements" },
    h("h3", { class: "section" }, tr("compl.titre")),
    h("p", { class: "who" }, tr("compl.aide")),
    list, zone, h("div", { class: "row" }, ajouter), msg);
}

// Une liste absente de la réponse (serveur d'une version plus ancienne que l'interface : étape 11.1) devient une
// liste vide au lieu de faire planter l'écran (« Cannot read properties of undefined (reading 'length') »).
function normaliserConsultation(c) {
  c.compte_rendu = c.compte_rendu || {};
  c.ordonnance = c.ordonnance || {};
  c.warnings = c.warnings || [];
  c.complements = c.complements || [];
  c.versions = c.versions || [];
  c.compte_rendu.symptomes = c.compte_rendu.symptomes || [];
  c.compte_rendu.examen_clinique = c.compte_rendu.examen_clinique || []; // étape 13.1f2b : absente avant
  c.compte_rendu.mesures = c.compte_rendu.mesures || { poids_kg: null, taille_cm: null };
  c.ordonnance.medicaments = c.ordonnance.medicaments || [];
  c.ordonnance.examens_a_realiser = c.ordonnance.examens_a_realiser || [];
  return c;
}

// `modification` (étape 12.5) : consultation VALIDÉE rouverte pour une correction (#/c/<id>/modifier) ; la version
// actuelle part dans l'historique, rien n'est perdu. `archive` (étape 12.13) : la même page en lecture seule, dans
// l'espace « Archives » (#/archives/c/<id>) : PDF, consentement, et « Restaurer » au lieu de « Modifier ».
async function viewConsultation(main, id, modification = false, archive = false) {
  let c = normaliserConsultation(await api((archive ? "/archives/consultations/" : "/consultations/") + id));

  if (c.status === "processing") {
    // Écoute en direct pas terminée (13.1c2) : enregistrée ailleurs ou coupée ; elle se reprend depuis la fiche.
    const enregistree = c.direct && c.direct.ouvert;
    main.append(
      h("button", { class: "lien-retour", type: "button", onclick: () => { location.hash = "#/p/" + c.patient_id; } }, tr("consult.retour")),
      h("div", { class: "panel", style: "text-align: center; padding: 3rem;" },
        h("h3", {}, enregistree ? tr("consult.direct_titre") : tr("consult.en_cours_titre")),
        h("p", { class: "who" }, enregistree ? tr("consult.direct_texte") : tr("consult.en_cours_texte"))
      )
    );
    pollTimer = setTimeout(() => { if (location.hash === "#/c/" + id) route(); }, 2500);
    return c.patient_id;
  }

  if (c.status === "error") {
    const errMsg = h("p", { class: "msg err", role: "alert" },
      (c.warnings && c.warnings[0]) || tr("consult.erreur_ia"));
    // Écoute en direct (13.1c2) : l'audio est gardé ; on relance la rédaction (ou on reprend depuis la fiche) au lieu
    // de proposer de tout supprimer.
    const relancer = c.direct && !c.direct.ouvert ? h("button", { class: "btn", type: "button", onclick: async (ev) => {
      ev.currentTarget.disabled = true;
      try { await api(`/consultations/${id}/direct/fin`, { method: "POST" }); route(); }
      catch (e) { flash(errMsg, e.message, "err"); relancer.disabled = false; }
    } }, tr("direct.relancer")) : null;
    main.append(
      h("button", { class: "lien-retour", type: "button", onclick: () => { location.hash = "#/p/" + c.patient_id; } }, tr("consult.retour")),
      h("div", { class: "panel" },
        h("h3", {}, tr("consult.echec_titre")), errMsg,
        c.direct ? relancer : h("div", {},
          h("p", { class: "who" }, tr("consult.echec_aide")),
          h("button", { class: "btn danger", onclick: async () => {
            try { await api("/consultations/" + id, { method: "DELETE" }); location.hash = "#/p/" + c.patient_id; }
            catch (e) { flash(errMsg, e.message, "err"); }
          } }, tr("consult.supprimer_tentative")))));
    return c.patient_id;
  }

  const corrige = modification && c.status === "validated" && !archive;
  const locked = (c.status === "validated" || archive) && !corrige;
  const cr = c.compte_rendu, od = c.ordonnance;
  // Consultation sans enregistrement (étape 12.4) : le médecin écrit lui-même ses notes ; l'IA n'a rien rédigé.
  const manuel = c.source === "manuel";
  const notes = manuel ? h("textarea", { id: "c-notes", rows: 6, maxLength: 50000, dir: "auto", readOnly: locked,
    value: c.transcription || "" }) : null;
  // Correction (12.5) : la transcription d'une consultation enregistrée aussi (« l'IA a mal entendu »), et la raison.
  const transcriptionCorrigee = corrige && !manuel ? h("textarea", { id: "c-transcription", rows: 6, maxLength: 120000,
    dir: "auto", value: c.transcription || "" }) : null;
  const raison = corrige ? h("input", { type: "text", maxLength: 300, placeholder: tr("consult.raison_exemple") }) : null;
  const msg = h("p", { class: "msg", role: "status" });
  if (annonceValidation) { flash(msg, annonceValidation, "ok"); annonceValidation = ""; }
  const clean = () => ({
    compte_rendu: { ...cr, symptomes: cr.symptomes.map((s) => s.trim()).filter(Boolean),
      examen_clinique: cr.examen_clinique.map((s) => s.trim()).filter(Boolean) },
    ordonnance: { ...od, medicaments: od.medicaments.filter((m) => m.nom.trim()).map((m) => ({ nom: m.nom.trim(), posologie: m.posologie.trim() })),
      examens_a_realiser: od.examens_a_realiser.map((s) => s.trim()).filter(Boolean) },
    ...(manuel ? { transcription: notes.value } : {}),
    ...(transcriptionCorrigee ? { transcription: transcriptionCorrigee.value } : {}),
  });
  const save = async () => { c = normaliserConsultation(await api("/consultations/" + id, { method: "PATCH", json: clean() })); };

  const pdfs = () => [["cr", "compte-rendu", tr("consult.pdf_cr")], ["ordonnance", "ordonnance", tr("consult.pdf_ordonnance")]]
    .map(([kind, file, label]) => h("button", { class: "btn", onclick: async () => {
      try { download(await api(`${archive ? "/archives" : ""}/consultations/${id}/pdf?kind=${kind}`, { blob: true }), `${file}_${id}.pdf`); }
      catch (e) { flash(msg, e.message, "err"); }
    } }, label));
  // Archives : seule une consultation archivée À PART se restaure seule ; celle d'un patient parti revient avec lui.
  const restaurer = () => h("button", { class: "btn ghost", type: "button", id: "c-restaurer", onclick: async () => {
    if (!confirm(tr("archives.restaurer_consultation_confirmation"))) return;
    try { await api(`/consultations/${id}/restore`, { method: "POST" }); location.hash = "#/c/" + id; }
    catch (e) { flash(msg, e.message, "err"); }
  } }, tr("archives.restaurer_consultation"));
  const buttons = archive
    ? [c.status === "validated" && pdfs(), c.patient_archive ? h("p", { class: "who" }, tr("archives.restaurer_patient_avant"))
        : restaurer()]
    : corrige
    ? [h("button", { class: "btn", onclick: async () => {
        try {
          await api(`/consultations/${id}/modification`, { method: "POST", json: { ...clean(), raison: raison.value.trim() || null } });
          location.hash = "#/c/" + id;
        } catch (e) { flash(msg, e.message, "err"); }
      } }, tr("consult.enregistrer_modification")),
       h("button", { class: "btn ghost", type: "button", onclick: () => { location.hash = "#/c/" + id; } }, tr("commun.annuler"))]
    : locked
    ? [...pdfs(),
       h("button", { class: "btn ghost", type: "button", id: "c-modifier", onclick: () => { location.hash = `#/c/${id}/modifier`; } },
         tr("consult.modifier"))]
    : [h("button", { class: "btn ghost", onclick: async () => { try { await save(); flash(msg, tr("consult.enregistre"), "ok"); } catch (e) { flash(msg, e.message, "err"); } } }, tr("commun.enregistrer")),
       h("button", { class: "btn", onclick: async () => {
         if (!confirm(tr("consult.valider_confirmation"))) return;
         try {
           await save();
           const r = await api(`/consultations/${id}/validate`, { method: "POST" });
           annonceValidation = annonceDossier(r.dossier_mis_a_jour || []); // affichée par la page redessinée
           route();
         } catch (e) { flash(msg, e.message, "err"); }
       } }, tr("consult.valider"))];

  const warnList = c.warnings || [];
  const warnings = warnList.length
    ? warnList.map((w) => h("div", { class: "note", role: "note" }, w))
    : [h("p", { class: "good" }, tr("consult.citations_ok"))];

  const retour = archive ? (c.patient_archive ? "#/archives/p/" + c.patient_id : "#/archives") : "#/p/" + c.patient_id;
  main.append(
    h("button", { class: "lien-retour", type: "button", onclick: () => { location.hash = retour; } },
      archive ? tr("archives.retour") : tr("consult.retour")),
    // Consultation manuelle (17.4) : pas de colonne « Contrôles de l'IA », l'IA n'a rien rédigé ni vérifié.
    h("div", { class: "sheet" + (manuel ? " seule" : "") },
      h("article", { class: "paper" },
        h("div", { class: "page-head" },
          h("div", {}, h("h1", {}, tr("consult.titre", { date: fmtDate(c.created_at) })),
            // Étape 11.9 : langue parlée pendant la consultation (le compte-rendu est rédigé dans celle du médecin).
            c.langue_source && h("p", { class: "who" }, tr("consult.langue_parlee", { langue: nomLangue(c.langue_source) })),
            archive && h("p", { class: "who" }, tr("archives.consultation_de", { patient: isoler(c.patient) }) + " · "
              + (c.archived_at ? tr("archives.archivee_le", { date: fmtDate(c.archived_at) }) : tr("archives.avec_patient"))),
            c.modifiee_le && h("p", { class: "who" }, tr("consult.modifiee_le", { date: fmtDate(c.modifiee_le) })),
            corrige && h("p", { class: "note" }, tr("consult.modification_aide"))),
          h("div", { class: "row" },
            // Étape 11.4 : PDF du consentement recueilli au démarrage (absent pour les consultations d'avant).
            // Consultation manuelle : pas de consentement (les anciennes ont un PDF de la raison, dans les archives).
            c.consentement_id && !manuel && h("button", { class: "btn ghost small", type: "button", id: "c-consentement",
              title: tr("consult.consentement_titre"), "aria-label": tr("consult.consentement_ouvrir"),
              onclick: () => ouvrirPdf(`${archive ? "/archives" : ""}/fichiers/${c.consentement_id}`, `consentement_${id}.pdf`)
                .catch((e) => flash(msg, e.message, "err")) },
              tr("consult.consentement")),
            h("span", { class: "tag " + c.status }, c.status === "validated" ? tr("consult.validee_le", { date: fmtDate(c.validated_at) })
              : tr("consult.a_relire")))),
        corrige && field(tr("consult.raison_modification"), raison, "c-raison"),
        manuel && field(tr("consult.notes"), notes, "c-notes"),
        h("h3", { class: "section" }, tr("consult.compte_rendu")),
        textField(tr("consult.motif"), cr, "motif_consultation", locked, "c-motif"),
        // Ancien champ (comptes-rendus d'avant l'étape 7.2) : affiché seulement s'il existe ; le dossier patient le remplace.
        cr.historique_medical && textField(tr("consult.ancien_antecedents"), cr, "historique_medical", locked, "c-hist"),
        listField(tr("consult.symptomes"), cr.symptomes, locked, "c-sympt"),
        // Verrouillée sans examen (consultations d'avant l'étape 13.1f2b) : pas de section vide.
        (!locked || cr.examen_clinique.length > 0) && listField(tr("consult.examen_clinique"), cr.examen_clinique,
          locked, "c-examen-clinique"),
        (!locked || cr.mesures.poids_kg != null || cr.mesures.taille_cm != null) && mesuresField(cr.mesures, locked),
        textField(tr("consult.diagnostic"), cr, "diagnostic_presume", locked, "c-diag"),
        h("h3", { class: "section" }, tr("consult.ordonnance")),
        medsField(od.medicaments, locked),
        listField(tr("consult.examens"), od.examens_a_realiser, locked, "c-exam"),
        textField(tr("consult.recommandations"), od, "recommandations_generales", locked, "c-reco"),
        locked && complementsField(c, archive),
        locked && !archive && c.status === "validated" && envoiAuPatient(id),
        // dir="auto" : la transcription garde le sens de sa langue (français dans une page en hébreu...).
        transcriptionCorrigee && field(tr("consult.transcription"), transcriptionCorrigee, "c-transcription"),
        historiqueVersions(c),
        !manuel && !corrige && c.transcription && h("details", {}, h("summary", {}, tr("consult.transcription")),
          h("div", { class: "transcript", dir: "auto" }, c.transcription)),
        // Barre d'actions collante (étape 8.1) : toujours visible pendant la relecture d'un long compte-rendu.
        h("div", { class: "barre-actions" }, h("div", { class: "row" }, buttons, !corrige && !archive && h("button", { class: "btn danger", onclick: async () => {
          // Validée = dossier médical : archivée (conservée, restaurable). Brouillon : supprimé définitivement.
          if (!confirm(locked ? tr("consult.archiver_confirmation") : tr("consult.supprimer_brouillon"))) return;
          try { await api("/consultations/" + id, { method: "DELETE" }); location.hash = "#/p/" + c.patient_id; }
          catch (e) { flash(msg, e.message, "err"); }
        } }, locked ? tr("consult.archiver") : tr("commun.supprimer"))), msg)),
      !manuel && h("aside", { class: "margin", "aria-label": tr("consult.controles") },
        h("h3", {}, tr("consult.controles")),
        warnings, h("p", { class: "who" }, tr("consult.genere_par")))));

  return c.patient_id;
}

// Étape 16.5e3 : le PDF part au patient par un lien sécurisé (il tape son ת״ז ; 14 jours, 5 essais, révocable), jamais
// en pièce jointe. Liste des liens déjà envoyés pour cette consultation : état, ouvertures, révocation.
function envoiAuPatient(id) {
  const msg = h("p", { class: "msg", role: "status" });
  const liste = h("ul", { class: "liens-envoyes" });
  const GENRES = { cr: tr("envoi.genre_cr"), ordonnance: tr("envoi.genre_ordonnance") };
  const ETATS = { valide: tr("envoi.lien_valide"), expire: tr("envoi.lien_expire"), bloque: tr("envoi.lien_bloque"),
    revoque: tr("envoi.lien_revoque") };
  const genre = choix(Object.entries(GENRES), "ordonnance");
  genre.setAttribute("aria-label", tr("envoi.quel_document"));
  const dessiner = async () => {
    const liens = await api(`/consultations/${id}/liens`);
    liste.replaceChildren(...liens.map((l) => h("li", {},
      h("span", {}, GENRES[l.genre] + " · " + fmtDate(l.created_at)), " ",
      h("span", { class: "badge" + (l.etat === "valide" ? " lien-actif" : "") }, ETATS[l.etat]), " ",
      h("span", { class: "who" }, [tr("envoi.ouvertures", { n: l.ouvertures }),
        l.etat === "valide" ? tr("envoi.jusquau", { date: fmtDate(l.expire_le) }) : "",
        l.envoi === "echec" ? tr("envoi.etat_echec") : l.envoi === "simule" ? tr("messagerie.simulee") : ""]
        .filter(Boolean).join(" · ")),
      l.etat === "valide" ? [" ", h("button", { type: "button", class: "btn ghost small", onclick: async () => {
        if (!confirm(tr("envoi.revoquer_confirmation"))) return;
        try { await api(`/liens/${l.id}/revoquer`, { method: "POST" }); flash(msg, tr("envoi.revoque_fait"), "ok"); await dessiner(); }
        catch (e) { flash(msg, e.message, "err"); }
      } }, tr("envoi.revoquer"))] : null)));
  };
  const bouton = h("button", { type: "button", class: "btn", id: "c-envoyer-patient", onclick: async () => {
    bouton.disabled = true;
    try {
      const r = await api(`/consultations/${id}/envoi-courriel`, { method: "POST", json: { kind: genre.value } });
      const a = annonceEnvoi(r.envoi, tr("envoi.document_envoye"));
      flash(msg, a.texte, a.genre);
      await dessiner();
    } catch (e) { flash(msg, e.message, "err"); }
    bouton.disabled = false;
  } }, "✉️ " + tr("envoi.envoyer_document"));
  dessiner().catch((e) => flash(msg, e.message, "err"));
  return h("section", { class: "envoi-patient" }, h("h3", { class: "section" }, tr("envoi.titre")),
    h("p", { class: "who" }, tr("envoi.aide")), h("div", { class: "row" }, genre, bouton), msg, liste);
}

// Versions remplacées d'une consultation corrigée après validation (étape 12.5), la plus récente d'abord : ce qui
// était écrit avant chaque correction, avec la date et la raison. Lecture seule.
function historiqueVersions(c) {
  if (!c.versions.length) return null;
  const ligne = (libelle, valeur) => valeur ? h("p", {}, h("strong", {}, libelle + " : "), h("span", { dir: "auto" }, valeur)) : null;
  return h("details", { class: "historique-versions" },
    h("summary", {}, tr("consult.historique", { n: c.versions.length })),
    [...c.versions].reverse().map((v) => h("div", { class: "version" },
      h("p", { class: "who" }, tr("consult.version_du", { date: fmtDate(v.remplacee_le) }),
        v.raison ? h("span", { dir: "auto" }, " · " + v.raison) : null),
      ligne(tr("consult.motif"), v.compte_rendu.motif_consultation),
      ligne(tr("consult.symptomes"), (v.compte_rendu.symptomes || []).join(", ")),
      ligne(tr("consult.examen_clinique"), (v.compte_rendu.examen_clinique || []).join(", ")),
      ligne(tr("consult.diagnostic"), v.compte_rendu.diagnostic_presume),
      ligne(tr("consult.ordonnance"), (v.ordonnance.medicaments || []).map((m) => `${m.nom} (${m.posologie})`).join(" ; ")),
      ligne(tr("consult.examens"), (v.ordonnance.examens_a_realiser || []).join(", ")),
      ligne(tr("consult.recommandations"), v.ordonnance.recommandations_generales),
      ligne(tr("consult.transcription"), v.transcription))));
}

// ---------- Espace « Archives » (étape 12.13, remarque R4 du propriétaire) ----------
// Ce qui a quitté l'activité : patients partis et consultations archivées à part. Tout s'y lit sans désarchiver, rien
// ne s'y modifie ; on restaure au choix un patient OU une consultation. Ambiance marron clair (posée par route()),
// Jarvis caché (il n'y a pas accès). #/archives, #/archives/p/<id>, #/archives/c/<id>.
async function viewArchives(main, sous, id) {
  const couleurs = api("/couleurs").then((t) => t.archives).catch(() => null); // sans elles, la page reste lisible
  main.append(h("div", { class: "bandeau-archives", role: "note" },
    h("span", {}, "🗄️ " + tr("archives.lecture_seule")),
    h("button", { class: "btn ghost small", type: "button", onclick: () => { location.hash = "#/"; } },
      tr("archives.quitter"))));
  document.body.append(robotZikaron()); // hors de la page (comme Jarvis) : toujours en bas de l'écran
  if (sous === "p") await archivePatient(main, +id);
  else if (sous === "c") await viewConsultation(main, +id, false, true);
  else {
    const a = await api("/archives");
    const msg = h("p", { class: "msg", role: "status" });
    // Filtre sans accents ni majuscules, sur ce qui est écrit à l'écran (nom, motif, dates).
    const simple = (texte) => texte.normalize("NFD").replace(/[̀-ͯ]/g, "").toLocaleLowerCase();
    const ligne = (cherche, lien, ...contenu) => {
      const li = h("li", {}, h("button", { type: "button", onclick: () => { location.hash = lien; } }, contenu));
      li.dataset.cherche = simple(cherche);
      return li;
    };
    const patients = a.patients.map((p) => {
      const nom = `${p.nom.toUpperCase()} ${p.prenom}`;
      const infos = [p.date_naissance && fmtDay(p.date_naissance), tr("archives.archive_le", { date: fmtDate(p.archived_at) }),
        tr("archives.nb_consultations", { n: p.consultations })].filter(Boolean).join(" · ");
      return ligne(nom + " " + infos, "#/archives/p/" + p.id,
        h("span", { class: "avatar " + classeAvatar(p.id), "aria-hidden": "true" }, initiales(p)),
        h("span", { class: "pl-txt" }, h("span", { class: "pl-nom" }, isoler(nom)), h("span", { class: "who" }, infos)));
    });
    const consultations = a.consultations.map((c) => {
      const motif = c.motif || tr("accueil.sans_motif");
      const infos = tr("archives.archivee_le", { date: fmtDate(c.archived_at) });
      return ligne([fmtDate(c.created_at), c.patient, motif, infos].join(" "), "#/archives/c/" + c.id,
        h("span", { class: "c-ligne" }, h("span", { class: "c-date" }, fmtDate(c.created_at)),
          h("span", {}, isoler(c.patient) + " — ", isoler(motif))), h("span", { class: "who" }, infos));
    });
    const listeP = h("ul", { class: "clist liste-archives" }, patients);
    const listeC = h("ul", { class: "clist" }, consultations);
    const videP = h("p", { class: "who" }, tr("archives.aucun_patient"));
    const videC = h("p", { class: "who" }, tr("archives.aucune_consultation"));
    const filtre = h("input", { type: "search", id: "archives-filtre", maxLength: 100, autocomplete: "off",
      placeholder: tr("archives.filtrer"), "aria-label": tr("archives.filtrer") });
    const resultats = h("div", { hidden: true },
      h("section", { class: "panel" }, h("h3", {}, tr("archives.patients", { n: patients.length })), listeP, videP),
      h("section", { class: "panel" }, h("h3", {}, tr("archives.consultations", { n: consultations.length })), listeC,
        videC));
    const filtrer = () => {
      const mots = simple(filtre.value).split(/\s+/).filter(Boolean);
      resultats.hidden = !mots.length; // la liste des archives ne s'affiche qu'une fois quelque chose tapé
      for (const [lignes, vide, aucun] of [[patients, videP, tr("archives.aucun_patient")], [consultations, videC,
        tr("archives.aucune_consultation")]]) {
        lignes.forEach((li) => { li.hidden = !mots.every((m) => li.dataset.cherche.includes(m)); });
        vide.hidden = lignes.some((li) => !li.hidden);
        vide.textContent = lignes.length ? tr("archives.aucun_resultat") : aucun;
      }
    };
    filtre.addEventListener("input", filtrer);
    main.append(enTete(tr("archives.titre"), tr("archives.sous_titre")),
      h("section", { class: "panel bienvenue-archives" }, h("h3", {}, "👋 " + tr("archives.bienvenue")),
        h("p", { class: "who" }, tr("archives.bienvenue_aide")), filtre),
      resultats, panneauExport(a.patients, msg), msg);
    filtrer();
  }
  main.couleurs = await couleurs;
}

// Zikaron (étape 12.14) : l'agent des archives, en haut de leur accueil. Il cherche, lit et ouvre ; pour restaurer, il
// propose et seul le clic « Confirmer » du médecin appelle la route habituelle. La conversation survit à la navigation
// dans les archives et s'efface quand on les quitte (`route()`).
const zikaronEtat = { echanges: [], resultats: [], ouvert: false };
const NOTES_ZIKARON = {
  restaure: (element) => `Restauration de « ${element} » confirmée par le médecin : sorti des archives.`,
  conserve: (element) => `Restauration de « ${element} » refusée par le médecin : resté aux archives.`,
};

// Zikaron (étape 16.3) : robot flottant en bas à droite de toutes les pages des archives, tête différente de Jarvis et
// aucun lien avec lui. Un clic ouvre / ferme sa fenêtre ; l'état ouvert survit à la navigation entre les archives.
function robotZikaron() {
  const fenetre = h("div", { class: "zikaron-fenetre", role: "dialog", "aria-label": tr("zikaron.titre"),
    hidden: !zikaronEtat.ouvert }, panneauZikaron());
  const robot = h("button", { type: "button", class: "zikaron-fab", "aria-label": tr("zikaron.robot_ouvrir"),
    "aria-expanded": String(zikaronEtat.ouvert) }, "👾");
  robot.addEventListener("click", () => {
    zikaronEtat.ouvert = fenetre.hidden;
    fenetre.hidden = !zikaronEtat.ouvert;
    robot.setAttribute("aria-expanded", String(zikaronEtat.ouvert));
    if (zikaronEtat.ouvert) fenetre.querySelector("input").focus();
  });
  return h("div", { class: "zikaron-robot" }, fenetre, robot);
}

function panneauZikaron() {
  const fil = h("div", { class: "zikaron-fil", role: "log", "aria-live": "polite" });
  const cartes = h("div", {});
  const bulle = (role, texte) => {
    // Réponse dans le sens de la langue de l'interface (12.15b : un nom latin en tête ne la retourne plus).
    fil.append(h("div", { class: "zikaron-bulle " + role, dir: role === "user" ? "auto" : sensDe(langue),
      lang: role === "user" ? null : langue },
      role === "ai" ? richText(texte) : texte)); // seul Zikaron met en forme ; le texte du médecin reste brut
  };
  // Éléments trouvés par la dernière recherche : tirés du résultat de l'outil (serveur), jamais du texte de l'IA.
  const montrerCartes = (resultats) => {
    zikaronEtat.resultats = resultats || [];
    cartes.replaceChildren(h("ul", { class: "clist zikaron-cartes" }, zikaronEtat.resultats.map((r) => {
      const lien = (r.type === "patient" ? "#/archives/p/" : "#/archives/c/") + r.id;
      const contenu = r.type === "patient"
        ? [h("span", { class: "avatar " + classeAvatar(r.id), "aria-hidden": "true" }, "📁"),
          h("span", { class: "pl-txt" }, h("span", { class: "pl-nom" }, isoler(r.nom)),
            h("span", { class: "who" }, tr("archives.nb_consultations", { n: r.consultations })))]
        : [h("span", { class: "c-ligne" }, h("span", { class: "c-date" }, fmtDate(r.date)),
          h("span", {}, isoler(r.patient) + " — ", isoler(r.motif || tr("accueil.sans_motif")))),
        h("span", { class: "who" }, r.a_part ? tr("archives.a_part") : tr("zikaron.patient_parti"))];
      return h("li", {}, h("button", { type: "button", class: r.type === "patient" ? "carte-patient" : null,
        onclick: () => { if (innerWidth <= 800) zikaronEtat.ouvert = false; location.hash = lien; } }, contenu));
    })));  // petit écran : la fenêtre se ferme pour montrer la page ouverte
  };
  const noter = (role, texte, affiche = texte) => {
    zikaronEtat.echanges.push({ role, content: texte, affiche }); // content : pour Zikaron ; affiche : à l'écran
    bulle(role === "user" ? "user" : "ai", affiche);
  };
  // Restauration proposée : rien ne change sans le clic du médecin (routes `restore`, journalisées).
  const confirmer = (res) => {
    const { type, id, libelle } = res.payload || {};
    const annuler = h("button", { type: "button", class: "btn ghost small" }, tr("commun.annuler"));
    const ok = h("button", { type: "button", class: "btn small" }, tr("zikaron.confirmer"));
    const fini = () => { annuler.disabled = ok.disabled = true; };
    annuler.addEventListener("click", () => {
      fini();
      noter("assistant", NOTES_ZIKARON.conserve(libelle), tr("zikaron.restauration_annulee"));
    });
    ok.addEventListener("click", async () => {
      fini();
      try {
        await api(type === "patient" ? `/patients/${id}/restore` : `/consultations/${id}/restore`, { method: "POST" });
        noter("assistant", NOTES_ZIKARON.restaure(libelle), "✅ " + tr("zikaron.restaure", { element: isoler(libelle) }));
        zikaronEtat.resultats = [];
        if (type === "patient") loadPatients(); // le dossier revient dans le menu des patients
        route(); // l'élément quitte la liste des archives
      } catch (e) { bulle("ai", "❌ " + e.message); }
    });
    fil.append(h("div", { role: "alertdialog", class: "zikaron-confirm" }, "⚠️ " + isoler(res.reply),
      h("div", { class: "jarvis-actions" }, annuler, ok)));
  };
  const champ = h("input", { type: "text", id: "zikaron-question", maxLength: 4000, autocomplete: "off",
    placeholder: tr("zikaron.placeholder"), "aria-label": tr("zikaron.question") });
  const bouton = h("button", { class: "btn small", type: "submit" }, tr("zikaron.envoyer"));
  const envoyer = async (e) => {
    e.preventDefault();
    const message = champ.value.trim();
    if (!message || bouton.disabled) return;
    const historique = zikaronEtat.echanges.slice(-20).map(({ role, content }) => ({ role, content }));
    noter("user", message);
    champ.value = "";
    bouton.disabled = true;
    const attente = h("div", { class: "zikaron-bulle ai attente", role: "status" }, tr("zikaron.cherche"));
    fil.append(attente);
    try {
      const res = await api("/archives/zikaron", { method: "POST", json: {
        message, history: historique, fuseau: Intl.DateTimeFormat().resolvedOptions().timeZone } });
      attente.remove();
      if (res.status === "confirmation") {
        zikaronEtat.echanges.push({ role: "assistant", content: res.reply, affiche: res.reply });
        confirmer(res);
      }
      else noter("assistant", res.reply, res.status === "error" ? "❌ " + res.reply : res.reply);
      if (res.status !== "error" && res.resultats) montrerCartes(res.resultats);
      // Page demandée à Zikaron : adresse construite par le serveur, revérifiée ici (archives seulement).
      const cible = res.status === "action" && res.payload && res.payload.hash;
      if (cible && /^#\/archives\/[pc]\/\d+$/.test(cible)) location.hash = cible;
    } catch (err) {
      attente.remove();
      bulle("ai", "❌ " + err.message);
    } finally {
      bouton.disabled = false;
    }
  };
  zikaronEtat.echanges.forEach((m) => bulle(m.role === "user" ? "user" : "ai", m.affiche));
  montrerCartes(zikaronEtat.resultats);
  return h("section", { class: "panel zikaron", "aria-labelledby": "zikaron-titre" },
    h("h3", { id: "zikaron-titre" }, "🕯️ " + tr("zikaron.titre")),
    h("p", { class: "who" }, tr("zikaron.intro")),
    fil, cartes,
    h("form", { class: "zikaron-form", onsubmit: envoyer }, champ, bouton));
}

// Fiche d'un patient parti, en lecture seule : dossier médical, consultations (même archivées à part), PDF.
async function archivePatient(main, id) {
  const p = await api(`/archives/patients/${id}`);
  const msg = h("p", { class: "msg", role: "status" });
  const nom = `${p.prenom} ${p.nom.toUpperCase()}`;
  const identite = [p.date_naissance && tr("patient.age_naissance", { age: age(p.date_naissance), date: fmtDay(p.date_naissance) }),
    { F: tr("sexe.femme"), M: tr("sexe.homme") }[p.sexe], tr("archives.archive_le", { date: fmtDate(p.archived_at) })];
  const STATUTS = { validated: tr("statut.valide"), draft: tr("statut.brouillon") };
  const nomPdf = (f) => f.categorie === "document" ? isoler(f.titre || f.nom)
    : f.nom.startsWith("sans_enregistrement") ? tr("consult.sans_enregistrement") : tr("consult.consentement");
  main.append(
    h("button", { class: "lien-retour", type: "button", onclick: () => { location.hash = "#/archives"; } },
      tr("archives.retour")),
    h("div", { class: "fiche-tete" },
      h("span", { class: "avatar grand " + classeAvatar(p.id), "aria-hidden": "true" }, initiales(p)),
      // Coordonnées, ת״ז et caisse : les mêmes lignes que sur la fiche (17.3), sous la date d'archivage.
      h("div", { class: "fiche-id" }, h("h1", {}, nom), h("p", { class: "who" }, identite.filter(Boolean).join(" · ")),
        identitePatient({ ...p, date_naissance: null, sexe: null })),
      h("div", { class: "row fiche-actions" },
        h("button", { class: "btn small", type: "button", id: "restaurer-patient", onclick: async () => {
          if (!confirm(tr("archives.restaurer_patient_confirmation", { patient: isoler(nom) }))) return;
          try { await api(`/patients/${id}/restore`, { method: "POST" }); await loadPatients(); location.hash = "#/p/" + id; }
          catch (e) { flash(msg, e.message, "err"); }
        } }, tr("archives.restaurer_patient")),
        boutonExport(p.id, msg))),
    msg, ...[bandeauAllergies(p)].filter(Boolean),
    h("div", { class: "fiche" },
      h("div", {},
        h("section", { class: "panel" }, h("h3", {}, tr("patient.historique")),
          p.consultations.length ? h("ul", { class: "clist" }, p.consultations.map((c) => h("li", {},
            h("button", { type: "button", onclick: () => { location.hash = "#/archives/c/" + c.id; } },
              h("span", { class: "c-ligne" }, h("span", { class: "c-date" }, fmtDate(c.created_at)),
                h("span", {}, c.motif ? isoler(c.motif) : tr("accueil.sans_motif"))),
              h("span", { class: "row" }, c.archivee && h("span", { class: "tag" }, tr("archives.a_part")),
                h("span", { class: "tag " + c.status }, STATUTS[c.status] || c.status))))))
            : h("p", { class: "who" }, tr("patient.aucune_consultation")),
          p.consultations.some((c) => c.archivee) && h("p", { class: "who" }, tr("archives.a_part_aide"))),
        h("section", { class: "panel" }, h("h3", {}, tr("archives.pdf_titre")),
          p.fichiers.length ? h("ul", { class: "clist" }, p.fichiers.map((f) => h("li", {},
            h("button", { type: "button", onclick: () => ouvrirPdf(`/archives/fichiers/${f.id}`, f.nom)
              .catch((e) => flash(msg, e.message, "err")) },
              h("span", { class: "c-ligne" }, h("span", { class: "c-date" }, fmtDate(f.created_at)), h("span", {}, nomPdf(f))),
              f.categorie === "document" && h("span", { class: "tag " + (f.statut === "valide" ? "validated" : "processing") },
                f.statut === "valide" ? tr("docs.valide") : tr("docs.a_relire"))))))
            : h("p", { class: "who" }, tr("docs.aucun")))),
      h("div", { class: "fiche-droite" }, resumeDossier(p))));
}

// Export complet d'un dossier en JSON (demandes légales : droit d'accès, portabilité, tribunal) : déplacé dans les
// archives à la demande du propriétaire (12.6). Patient actif OU archivé.
function boutonExport(patientId, msg) {
  return h("button", { class: "btn ghost small", type: "button", onclick: async () => {
    try { download(await api(`/patients/${patientId}/export`, { blob: true }), `dossier_${patientId}.json`); }
    catch (e) { flash(msg, e.message, "err"); }
  } }, tr("archives.export"));
}

function panneauExport(archives, msg) {
  const resultats = h("ul", { class: "clist" });
  const recherche = h("input", { type: "search", id: "export-recherche", maxLength: 100,
    placeholder: tr("archives.export_recherche"), "aria-label": tr("archives.export_recherche") });
  let seq = 0;
  recherche.addEventListener("input", async () => {
    const q = recherche.value.trim(), mien = ++seq;
    if (q.length < 2) { resultats.replaceChildren(); return; }
    try {
      const actifs = await api("/patients?q=" + encodeURIComponent(q) + "&limit=20");
      if (mien !== seq) return; // une recherche plus récente a été lancée entre-temps
      const mots = q.toLocaleLowerCase().split(/\s+/);
      const partis = archives.filter((p) => mots.every((m) => `${p.nom} ${p.prenom}`.toLocaleLowerCase().includes(m)));
      const ligne = (p, etat) => h("li", { class: "row ligne-export" },
        h("span", {}, isoler(`${p.nom.toUpperCase()} ${p.prenom}`), " ", h("span", { class: "tag" }, etat)),
        boutonExport(p.id, msg));
      resultats.replaceChildren(...actifs.map((p) => ligne(p, tr("archives.dossier_actif"))),
        ...partis.map((p) => ligne(p, tr("archives.dossier_archive"))));
      if (!resultats.childElementCount) resultats.append(h("li", { class: "who" }, tr("menu.aucun_resultat")));
    } catch (e) { flash(msg, e.message, "err"); }
  });
  return h("section", { class: "panel" }, h("h3", {}, tr("archives.export_titre")),
    h("p", { class: "who" }, tr("archives.export_aide")), recherche, resultats);
}

// ---------- JARVIS : L'AGENT IA GLOBAL ----------
// Mise en forme minimale des réponses de Jarvis : **gras**, listes « - » et titres « ## » (affichés en gras).
// Construit des nœuds DOM, jamais d'innerHTML : le texte reste du texte, aucune balise ne peut être injectée.
function inlineBold(line) {
  const parts = String(line).split("**");
  if (parts.length % 2 === 0) { const last = parts.pop(); parts[parts.length - 1] += "**" + last; } // « ** » orphelin
  return parts.map((p, i) => (i % 2 === 1 ? h("strong", {}, p) : p));
}

function richText(text) {
  const out = [];
  let list = null;
  for (const line of String(text || "").split("\n")) {
    const item = /^\s*(?:[-•]|\*(?!\*))\s+(.*)$/.exec(line);
    if (item) {
      if (!list) { list = h("ul", { class: "jarvis-list" }); out.push(list); }
      list.append(h("li", {}, inlineBold(item[1])));
      continue;
    }
    list = null;
    const titre = /^\s*#{1,6}\s+(.*)$/.exec(line);
    if (titre) out.push(h("div", {}, h("strong", {}, titre[1])));
    else if (line.trim()) out.push(h("div", {}, inlineBold(line)));
    else out.push(h("div", { class: "jarvis-gap" }));
  }
  return out;
}

// Document rédigé par Jarvis : texte modifiable (le médecin reste l'auteur), puis PDF avec l'en-tête du cabinet.
function documentJarvis({ titre_document: titre = tr("jarvis.doc_defaut"), contenu_redige: contenu = "", patient_id: patientId = null }) {
  const zone = h("textarea", { class: "jarvis-doc-body", rows: 12, value: contenu, "aria-label": tr("jarvis.doc_texte") });
  const msg = h("p", { class: "msg", role: "status" });
  const telecharger = h("button", { class: "btn small", type: "button", onclick: async () => {
    if (/\[[^\]]*\]/.test(zone.value)
      && !confirm(tr("jarvis.doc_crochets"))) return;
    try {
      const pdf = await api("/copilot/document/pdf", { method: "POST", blob: true,
        json: { titre, contenu: zone.value, patient_id: patientId } });
      download(pdf, (titre.replace(/[\\/:*?"<>|.]+/g, "").trim().replace(/\s+/g, "_") || "document") + ".pdf");
      flash(msg, tr("jarvis.doc_telecharge"), "ok");
    } catch (e) { flash(msg, e.message, "err"); }
  } }, tr("jarvis.doc_telecharger"));
  // Document rédigé par Jarvis (en français jusqu'à l'étape 11.8g) : dans le sens de sa propre langue.
  return h("div", { class: "jarvis-doc", dir: "auto" }, h("strong", {}, "📄 " + titre),
    h("p", { class: "who" }, tr("jarvis.doc_relire")), zone, telecharger, msg);
}

// Message de résultats préparé par Jarvis (étape 11.13) : le médecin le relit, le modifie s'il veut, et l'envoie lui-même.
function messageResultatsJarvis({ patient_id: pid, patient = "", texte: propose = "" }, notes) {
  const zone = h("textarea", { class: "jarvis-doc-body", rows: 6, maxLength: 1000, value: propose, dir: "auto",
    "aria-label": tr("resultats.texte") });
  const msg = h("p", { class: "msg", role: "status" });
  const envoyer = h("button", { class: "btn small", type: "button" }, tr("resultats.envoyer"));
  const annuler = h("button", { class: "btn ghost small", type: "button" }, tr("commun.annuler"));
  const fini = () => { envoyer.disabled = annuler.disabled = zone.readOnly = true; };
  envoyer.addEventListener("click", async () => {
    envoyer.disabled = true;
    try {
      const m = await api(`/patients/${pid}/messages/resultats`, { method: "POST", json: { texte: zone.value } });
      fini();
      flash(msg, m.statut === "simule" ? tr("jarvis.resultats_simule", { patient: isoler(patient) })
        : tr("jarvis.resultats_envoye", { patient: isoler(patient) }), "ok");
      notes.envoye(patient);
      if (location.hash === "#/p/" + pid) route();
    } catch (e) { flash(msg, e.message, "err"); envoyer.disabled = false; }
  });
  annuler.addEventListener("click", () => { fini(); flash(msg, tr("jarvis.resultats_annule")); notes.annule(); });
  return h("div", { class: "jarvis-doc", dir: "auto" }, h("strong", {}, "✉️ " + isoler(patient)),
    h("p", { class: "who" }, tr("jarvis.resultats_relire")), zone, h("div", { class: "row" }, envoyer, annuler), msg);
}

// Notes ajoutées à la conversation POUR L'IA (jamais affichées au médecin) : ce qui s'est passé après une proposition
// de Jarvis. En français, comme ses consignes côté serveur (étape 11.8g).
const NOTES_JARVIS = {
  dossierAnnule: (libelle) => `Modification de « ${libelle} » annulée par le médecin.`,
  dossierModifie: (libelle, patient) => `« ${libelle} » de ${patient} modifié après confirmation.`,
  rdvConserve: () => "Annulation refusée par le médecin : rendez-vous conservé.",
  rdvAnnule: (rdv) => "Rendez-vous annulé après confirmation : " + rdv + ".",
  suppressionAnnulee: () => "Suppression annulée par le médecin.",
  documentRange: (nom) => `PDF « ${nom} » rangé dans le dossier du patient, à relire puis valider par le médecin.`,
  documentNonRange: () => "PDF joint non rangé : le médecin a annulé.",
  resultatsEnvoye: (patient) => `Message de résultats envoyé à ${patient} par le médecin, après relecture.`,
  resultatsAnnule: () => "Message de résultats non envoyé : le médecin a annulé.",
  dossierRetire: (patient, archive) => "Dossier de " + patient + (archive ? " archivé" : " supprimé") + " après confirmation.",
};

// Voix de lecture (synthèse vocale du navigateur) : celle de la langue du texte lu. Depuis l'étape 11.8g-4, Jarvis
// répond dans la langue du médecin, celle de l'interface.
const VOIX = { fr: "fr-FR", en: "en-GB", he: "he-IL", ar: "ar-SA", ru: "ru-RU", es: "es-ES" };

// Pages que Jarvis peut afficher : uniquement des adresses de l'application (jamais un lien extérieur).
const pageAutorisee = (hash) => /^#\/((p|c)\/\d+|agenda(\/\d{4}-\d{2}(\/\d{4}-\d{2}-\d{2})?)?|securite)?$/.test(String(hash));

function initJarvis() {
  if (document.getElementById("jarvis-widget")) return; // Évite les doublons

  let history = [];
  let isOpen = false;

  // Fenêtre de discussion
  const msgBox = h("div", { class: "jarvis-msgs", role: "log", "aria-live": "polite" });
  const input = h("input", { type: "text", placeholder: tr("jarvis.placeholder"), "aria-label": tr("jarvis.message") });
  
  // Gestionnaire d'image ; un PDF (étape 11.10b) est un document reçu à ranger dans un dossier, pas une image.
  let currentImageBase64 = null;
  const fileInput = h("input", { type: "file", accept: "image/*,application/pdf,.pdf", hidden: true });
  fileInput.addEventListener("change", (e) => {
    const file = e.target.files[0];
    fileInput.value = ""; // le même fichier pourra être joint à nouveau
    if (!file) return;
    if (file.type === "application/pdf" || /[.]pdf$/i.test(file.name)) { deposerPdf(file); return; }
    const reader = new FileReader();
    reader.onload = (ev) => {
      currentImageBase64 = ev.target.result.split(",")[1];
      addMsg("sys", tr("jarvis.joint", { nom: isoler(file.name) }));
    };
    reader.readAsDataURL(file);
  });
  const attachBtn = h("button", { type: "button", class: "jarvis-attach", onclick: () => fileInput.click(),
    "aria-label": tr("jarvis.joindre") }, "📎");

  // Fonction pour ajouter des bulles de chat
  // Réglages de voix (étape 10.6) : propres à cet appareil (stockage du navigateur), désactivés par défaut.
  const lireReglage = (cle) => { try { return localStorage.getItem(cle) === "1"; } catch { return false; } };
  const ecrireReglage = (cle, oui) => { try { localStorage.setItem(cle, oui ? "1" : "0"); } catch { /* stockage indisponible */ } };
  const reglagesVoix = { envoiAuto: lireReglage("ms_jarvis_envoi_auto"), lire: lireReglage("ms_jarvis_lire") };
  // Lecture à voix haute avec la synthèse vocale du navigateur (rien n'est envoyé) ; sans le gras ni les puces.
  const lireAVoixHaute = (texte, langueTexte) => {
    if (!reglagesVoix.lire || !window.speechSynthesis) return;
    const phrase = new SpeechSynthesisUtterance(String(texte).replace(/[*#_`>]/g, "").replace(/^\s*[-•]\s+/gm, ""));
    phrase.lang = VOIX[langueTexte] || VOIX.fr;
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(phrase);
  };

  // langueTexte : celle du texte affiché (réponses de Jarvis et messages de l'interface : la langue choisie). Elle donne
  // la voix de lecture et le sens d'écriture de la bulle (12.15b : en dir="auto", une réponse en hébreu qui commençait
  // par un nom latin s'affichait de gauche à droite). Le texte du médecin garde dir="auto" (il peut changer de langue).
  const addMsg = (role, text, langueTexte = langue) => {
    if (role === "ai") lireAVoixHaute(text, langueTexte);
    const isAI = role === "ai" || role === "sys";
    const msgBubble = h("div", { class: "jarvis-bubble " + (isAI ? "ai" : "user"), lang: role === "user" ? null : langueTexte,
      dir: role === "user" ? "auto" : sensDe(langueTexte) }, role === "ai" ? richText(text) : text); // seul Jarvis met en forme ; le texte du médecin reste brut
    msgBox.append(msgBubble);
    msgBox.scrollTop = msgBox.scrollHeight;
  };

  // Modification du dossier proposée par Jarvis (allergie retirée, antécédent corrigé...) : avant / après, et rien ne
  // change sans le clic du médecin (étape 10.2).
  const confirmerDossier = (res) => {
    const { patient_id: pid, patient, champ, libelle, avant, apres } = res.payload || {};
    const cancel = h("button", { type: "button", class: "jarvis-btn cancel" }, tr("commun.annuler"));
    const confirmBtn = h("button", { type: "button", class: "jarvis-btn danger" }, tr("jarvis.confirmer"));
    const done = (text) => { cancel.disabled = confirmBtn.disabled = true; addMsg("ai", text); };
    cancel.addEventListener("click", () => {
      done(tr("jarvis.dossier_annule", { libelle: isoler(libelle) }));
      history.push({ role: "assistant", content: NOTES_JARVIS.dossierAnnule(libelle) });
    });
    confirmBtn.addEventListener("click", async () => {
      cancel.disabled = confirmBtn.disabled = true;
      try {
        await api(`/patients/${pid}/dossier`, { method: "PATCH", json: { champ, valeur: apres } });
        done(tr("jarvis.dossier_maj", { patient: isoler(patient), libelle: isoler(libelle) }));
        history.push({ role: "assistant", content: NOTES_JARVIS.dossierModifie(libelle, patient) });
        if (activePatient === pid) route(); else location.hash = "#/p/" + pid;
      } catch (e) { done("❌ " + e.message); }
    });
    msgBox.append(h("div", { role: "alertdialog", class: "jarvis-confirm" }, "⚠️ " + isoler(res.reply),
      h("dl", { class: "avant-apres" }, h("dt", {}, tr("jarvis.avant")), h("dd", { dir: "auto" }, avant || tr("jarvis.vide")),
        h("dt", {}, tr("jarvis.apres")), h("dd", { dir: "auto" }, apres || tr("jarvis.vide"))),
      h("div", { class: "jarvis-actions" }, cancel, confirmBtn)));
    msgBox.scrollTop = msgBox.scrollHeight;
  };

  // Action irréversible proposée par Jarvis (suppression d'un dossier) : rien n'est fait sans le clic du médecin.
  // Annulation d'un rendez-vous proposée par Jarvis (étape 10.10) : faite seulement sur le clic du médecin.
  const confirmerAnnulation = (res) => {
    const { rdv_id: rid, rdv } = res.payload || {};
    const garder = h("button", { type: "button", class: "jarvis-btn cancel" }, tr("jarvis.rdv_garder"));
    const annuler = h("button", { type: "button", class: "jarvis-btn danger" }, tr("rdv.annuler"));
    const done = (text) => { garder.disabled = annuler.disabled = true; addMsg("ai", text); };
    garder.addEventListener("click", () => {
      done(tr("jarvis.rdv_conserve"));
      history.push({ role: "assistant", content: NOTES_JARVIS.rdvConserve() });
    });
    annuler.addEventListener("click", async () => {
      garder.disabled = annuler.disabled = true; // pas de double annulation sur un double-clic
      try {
        await api("/rdv/" + rid, { method: "DELETE" });
        done(tr("jarvis.rdv_annule", { rdv: isoler(rdv) }));
        history.push({ role: "assistant", content: NOTES_JARVIS.rdvAnnule(rdv) });
        route();
      } catch (e) { done("❌ " + e.message); }
    });
    msgBox.append(h("div", { role: "alertdialog", class: "jarvis-confirm" }, "⚠️ " + isoler(res.reply),
      h("div", { class: "jarvis-actions" }, garder, annuler)));
    msgBox.scrollTop = msgBox.scrollHeight;
  };

  // PDF joint (étape 11.10b) : rangé dans le dossier ouvert ; sinon le serveur cherche dans le PDF le nom des patients
  // du médecin (sans IA, rien n'est enregistré) et le médecin choisit le dossier. Puis dépôt normal (lecture par
  // l'IA, contrôles) et fenêtre de relecture. Pas de changement de page : un brouillon en cours n'est jamais quitté.
  const ranger = async (pid, file) => {
    const lecture = h("div", { class: "jarvis-loading" }, tr("docs.lecture", { nom: isoler(file.name) }));
    msgBox.append(lecture);
    msgBox.scrollTop = msgBox.scrollHeight;
    try {
      const fd = new FormData(); fd.append("fichier", file, file.name);
      const d = await api(`/patients/${pid}/documents`, { method: "POST", form: fd });
      lecture.remove();
      addMsg("ai", tr("jarvis.document_range"));
      history.push({ role: "assistant", content: NOTES_JARVIS.documentRange(file.name) });
      if (location.hash === "#/p/" + pid) route(); // la liste des documents de la fiche affichée
      fenetreDocument(d, async () => { if (location.hash === "#/p/" + pid) route(); });
    } catch (err) { lecture.remove(); addMsg("ai", "❌ " + err.message); }
  };
  const deposerPdf = async (file) => {
    addMsg("sys", tr("jarvis.joint", { nom: isoler(file.name) }));
    if (activePatient) { await ranger(activePatient, file); return; }
    let candidats;
    try {
      const fd = new FormData(); fd.append("fichier", file, file.name);
      candidats = await api("/documents/patients-probables", { method: "POST", form: fd });
    } catch (err) { addMsg("ai", "❌ " + err.message); return; }
    if (!candidats.length) { addMsg("ai", tr("jarvis.document_patient_inconnu")); return; }
    const fini = () => choix.querySelectorAll("button").forEach((b) => { b.disabled = true; });
    const choix = h("div", { role: "group", class: "jarvis-confirm jarvis-choix" }, // choix ordinaire, pas une alerte
      candidats.length === 1 ? tr("jarvis.document_un_patient", { patient: isoler(candidats[0].nom) })
        : tr("jarvis.document_plusieurs"),
      h("div", { class: "jarvis-actions" },
        candidats.map((p) => h("button", { type: "button", class: "jarvis-patient", onclick: () => { fini(); ranger(p.id, file); } },
          "📁 " + isoler(p.nom))),
        h("button", { type: "button", class: "jarvis-btn cancel", onclick: () => {
          fini();
          addMsg("ai", tr("jarvis.document_annule"));
          history.push({ role: "assistant", content: NOTES_JARVIS.documentNonRange() });
        } }, tr("commun.annuler"))));
    msgBox.append(choix);
    msgBox.scrollTop = msgBox.scrollHeight;
  };

  const askConfirmation = (res) => {
    if (res.action === "modifier_dossier") { confirmerDossier(res); return; }
    if (res.action === "annuler_rdv") { confirmerAnnulation(res); return; }
    const { patient_id: pid, patient } = res.payload || {};
    const cancel = h("button", { type: "button", class: "jarvis-btn cancel" }, tr("commun.annuler"));
    // Libellé neutre : selon le dossier, il sera archivé (consultations validées) ou supprimé (voir le message).
    const confirmBtn = h("button", { type: "button", class: "jarvis-btn danger" }, tr("jarvis.confirmer_retrait"));
    const done = (text) => { cancel.disabled = confirmBtn.disabled = true; addMsg("ai", text); };
    cancel.addEventListener("click", () => {
      done(tr("jarvis.suppression_annulee", { patient: isoler(patient) }));
      history.push({ role: "assistant", content: NOTES_JARVIS.suppressionAnnulee() });
    });
    confirmBtn.addEventListener("click", async () => {
      cancel.disabled = confirmBtn.disabled = true; // pas de double suppression sur un double-clic
      try {
        const r = await api("/patients/" + pid, { method: "DELETE" });
        const archive = r && r.resultat === "archive";
        done(archive ? tr("jarvis.dossier_archive", { patient: isoler(patient) })
          : tr("jarvis.dossier_supprime", { patient: isoler(patient) }));
        history.push({ role: "assistant", content: NOTES_JARVIS.dossierRetire(patient, archive) });
        await loadPatients();
        if (activePatient === pid) location.hash = "#/";
      } catch (e) {
        done("❌ " + e.message);
      }
    });
    msgBox.append(h("div", { role: "alertdialog", class: "jarvis-confirm" },
      "⚠️ " + isoler(res.reply), h("div", { class: "jarvis-actions" }, cancel, confirmBtn)));
    msgBox.scrollTop = msgBox.scrollHeight;
  };

  const send = async () => {
    const text = input.value.trim();
    if (!text && !currentImageBase64) return;
    
    input.value = "";
    if (text) addMsg("user", text);
    
    const currentHistory = [...history];
    if (text) history.push({ role: "user", content: text });
    
    const loading = h("div", { class: "jarvis-loading" }, tr("jarvis.reflechit"));
    msgBox.append(loading);
    msgBox.scrollTop = msgBox.scrollHeight;

    // Payload de transition (le consultation_id=0 évite un crash backend temporaire)
    const payload = { 
      consultation_id: 0, 
      patient_id: activePatient || null, // ✨ On envoie le bon ID au bon endroit
      message: text, 
      history: currentHistory,
      image: currentImageBase64,
      fuseau: FUSEAU_APPAREIL, // date du jour et heures des rendez-vous dans le fuseau de l'appareil
    };
    currentImageBase64 = null;

    try {
      const res = await api("/copilot/chat", { method: "POST", json: payload });
      loading.remove();
      
      if (res.status === "error") {
        addMsg("ai", "❌ " + res.reply);
      } else if (res.status === "confirmation") {
        askConfirmation(res);
      } else if (res.status === "action") {
        const actions = res.actions || [{ action: res.action, payload: res.payload }];
        const recherches = actions.filter((a) => a.action === "resultats_patients" && a.payload);
        // Une recherche n'a rien modifié : pas de ✅ si c'est tout ce que Jarvis a fait.
        addMsg("ai", (recherches.length === actions.length ? "" : "✅ ") + res.reply);
        history.push({ role: "assistant", content: res.reply });
        // Patients trouvés dans la patientèle (étape 10.8) : un bouton par patient pour ouvrir son dossier.
        recherches.forEach((a) => {
          msgBox.append(h("div", { class: "jarvis-resultats" }, (a.payload.patients || []).map((p) =>
            h("button", { type: "button", class: "jarvis-patient", onclick: () => {
              location.hash = "#/p/" + p.id;
              if (window.matchMedia("(max-width: 600px)").matches) toggleChat(); // téléphone : on montre la page
            } }, "📁 " + isoler(p.nom)))));
          msgBox.scrollTop = msgBox.scrollHeight;
        });

        // Jarvis peut faire plusieurs actions en un message : un événement par action, pour que chaque champ
        // concerné (ordonnance, symptômes, diagnostic) se mette à jour et clignote en jaune.
        if (actions.some((a) => a.action === "creer_patient")) loadPatients(); // nouveau dossier : visible dans le menu
        // Dossier modifié alors qu'il est affiché : on recharge la fiche pour montrer la nouvelle valeur.
        const dossierAffiche = actions.some((a) => a.payload && (
          (a.action === "modifier_dossier" && a.payload.patient_id === activePatient)
          || (a.action === "ajouter_complement" && location.hash === "#/c/" + a.payload.consultation_id)));
        // Tâche (10.9) ou rendez-vous (10.10) changé par Jarvis : l'accueil, l'agenda ou la fiche affichés se mettent à jour.
        const surAccueil = ["", "#", "#/"].includes(location.hash);
        const accueilAJour = (surAccueil && actions.some((a) => a.action === "creer_tache" || a.action === "cocher_tache"))
          || ((surAccueil || /^#\/(agenda|p\/)/.test(location.hash))
            && actions.some((a) => a.action === "creer_rdv" || a.action === "modifier_rdv"));
        const notify = () => actions.forEach((a) => window.dispatchEvent(new CustomEvent("copilot-action", { detail: a })));
        const pid = res.payload && res.payload.patient_id;
        // Navigation demandée à Jarvis (étape 10.5) : adresse construite par le serveur, revérifiée ici.
        const nav = actions.filter((a) => a.action === "ouvrir_page" && a.payload && pageAutorisee(a.payload.hash)).pop();
        if (nav) {
          if (location.hash === nav.payload.hash) route(); else location.hash = nav.payload.hash;
          if (window.matchMedia("(max-width: 600px)").matches) toggleChat(); // téléphone : on montre la page
        } else if (pid && activePatient !== pid) {
          location.hash = "#/p/" + pid; // le médecin était sur un autre dossier : on l'emmène sur celui modifié
          setTimeout(notify, 500); // le temps que la page se charge avant le clignotement
        } else if (dossierAffiche || accueilAJour) {
          route();
        } else {
          notify();
        }
      } else if (res.status === "message_resultats") {
        // Étape 11.13 : aperçu du message de résultats ; seul le clic du médecin l'envoie.
        addMsg("ai", res.reply);
        history.push({ role: "assistant", content: res.reply });
        msgBox.append(messageResultatsJarvis(res.payload || {}, {
          envoye: (patient) => history.push({ role: "assistant", content: NOTES_JARVIS.resultatsEnvoye(patient) }),
          annule: () => history.push({ role: "assistant", content: NOTES_JARVIS.resultatsAnnule() }) }));
        msgBox.scrollTop = msgBox.scrollHeight;
      } else if (res.status === "document") {
        // Courrier, certificat... rédigé par Jarvis : le médecin le relit, le corrige si besoin, puis le télécharge en PDF.
        msgBox.append(documentJarvis(res.payload || {}));
        msgBox.scrollTop = msgBox.scrollHeight;
        history.push({ role: "assistant", content: res.reply });
      } else {
        addMsg("ai", res.reply); // Réponse classique (texte), dans la langue du médecin
        history.push({ role: "assistant", content: res.reply });
      }
    } catch (e) {
      loading.remove();
      addMsg("ai", tr("jarvis.erreur_connexion"));
    }
  };

  const btn = h("button", { type: "button", class: "jarvis-send", onclick: send }, tr("jarvis.envoyer"));
  input.addEventListener("keypress", (e) => { if (e.key === "Enter") send(); });

  // Réglages de l'IA (⚙️, étape 7.6) : les préférences de rédaction s'affichent à la place de la conversation.
  // ---------- Parler à Jarvis (étape 10.6) ----------
  // 🎤 : la dictée est transcrite sur le serveur du cabinet (Whisper local, audio supprimé aussitôt), puis le texte
  // arrive dans le champ. Par défaut le médecin relit avant d'envoyer (un nom de médicament peut être mal entendu) ;
  // l'envoi automatique et la lecture à voix haute (synthèse du navigateur, rien n'est envoyé) se règlent dans ⚙️.
  const PLACEHOLDER = input.placeholder;
  const micro = h("button", { type: "button", class: "jarvis-micro", "aria-label": tr("jarvis.parler"), "aria-pressed": "false",
    title: tr("jarvis.parler_aide") }, "🎤");
  let dictee = null;
  const arreterDictee = () => { if (dictee && dictee.mr.state !== "inactive") dictee.mr.stop(); };
  micro.addEventListener("click", async () => {
    if (dictee) { arreterDictee(); return; }
    if (window.speechSynthesis) window.speechSynthesis.cancel(); // Jarvis se tait quand le médecin parle
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
    catch { addMsg("sys", "🎤 " + tr("enreg.micro_refuse")); return; }
    const mime = ["audio/webm", "audio/mp4", "audio/ogg"].find((t) => window.MediaRecorder && MediaRecorder.isTypeSupported(t));
    const mr = new MediaRecorder(stream, mime ? { mimeType: mime } : {});
    const morceaux = [];
    // Fin de phrase détectée au volume (Web Audio, dans le navigateur) : 1,5 s de silence après avoir parlé.
    const Ctx = window.AudioContext || window.webkitAudioContext;
    const audio = Ctx ? new Ctx() : null;
    const analyser = audio ? audio.createAnalyser() : null;
    if (audio) { analyser.fftSize = 1024; audio.createMediaStreamSource(stream).connect(analyser); }
    const echantillons = new Uint8Array(1024);
    const debut = Date.now();
    let dernierSon = Date.now(), aParle = !analyser; // sans Web Audio, on se fie au bouton et à la durée maximale
    const surveillance = setInterval(() => {
      if (analyser) {
        analyser.getByteTimeDomainData(echantillons);
        let somme = 0;
        for (const v of echantillons) { const x = (v - 128) / 128; somme += x * x; }
        if (Math.sqrt(somme / echantillons.length) * 4 > VU_SILENCE) { dernierSon = Date.now(); aParle = true; }
      }
      const silence = Date.now() - dernierSon;
      if ((aParle && silence > 1500) || (!aParle && silence > 6000) || Date.now() - debut > 60000) arreterDictee();
    }, 100);
    dictee = { mr };
    micro.classList.add("ecoute"); micro.setAttribute("aria-pressed", "true"); micro.textContent = "■";
    input.placeholder = tr("jarvis.ecoute");
    mr.ondataavailable = (e) => { if (e.data.size) morceaux.push(e.data); };
    mr.onstop = async () => {
      clearInterval(surveillance);
      stream.getTracks().forEach((t) => t.stop());
      if (audio) audio.close().catch(() => {});
      dictee = null;
      micro.classList.remove("ecoute"); micro.setAttribute("aria-pressed", "false"); micro.textContent = "🎤";
      input.placeholder = PLACEHOLDER;
      const type = mr.mimeType || mime || "audio/webm";
      const blob = new Blob(morceaux, { type });
      if (!aParle || blob.size < 2000) { addMsg("sys", tr("jarvis.rien_entendu")); return; }
      const attente = h("div", { class: "jarvis-loading" }, tr("jarvis.transcription"));
      msgBox.append(attente); msgBox.scrollTop = msgBox.scrollHeight;
      try {
        const fd = new FormData();
        fd.append("audio", blob, "dictee." + (type.includes("mp4") ? "mp4" : type.includes("ogg") ? "ogg" : "webm"));
        const r = await api("/copilot/transcrire", { method: "POST", form: fd });
        attente.remove();
        input.value = r.texte;
        input.focus();
        if (reglagesVoix.envoiAuto) send();
      } catch (e) { attente.remove(); addMsg("sys", "🎤 " + e.message); }
    };
    mr.start(250);
  });

  const inputRow = h("div", { class: "jarvis-input" }, attachBtn, fileInput, micro, input, btn);
  const settings = h("div", { class: "jarvis-settings", hidden: true });
  const gear = h("button", { type: "button", class: "jarvis-close", "aria-label": tr("jarvis.reglages"),
    "aria-expanded": "false", title: tr("jarvis.reglages_aide") }, "⚙️");
  const panneauVoix = () => {
    const option = (cle, prop, libelle) => {
      const c = h("input", { type: "checkbox", id: "voix-" + prop, checked: reglagesVoix[prop] });
      c.addEventListener("change", () => {
        reglagesVoix[prop] = c.checked; ecrireReglage(cle, c.checked);
        if (prop === "lire" && !c.checked && window.speechSynthesis) window.speechSynthesis.cancel();
      });
      return h("div", { class: "row voix-option" }, c, h("label", { for: c.id }, libelle));
    };
    return h("section", { class: "panel" }, h("h3", {}, tr("jarvis.voix_titre")),
      option("ms_jarvis_envoi_auto", "envoiAuto", tr("jarvis.voix_envoi")),
      option("ms_jarvis_lire", "lire", tr("jarvis.voix_lire")),
      h("p", { class: "who" }, tr("jarvis.voix_aide")));
  };
  const showSettings = async (open) => {
    settings.hidden = !open; msgBox.hidden = inputRow.hidden = open;
    gear.setAttribute("aria-expanded", String(open));
    if (!open) { input.focus(); return; }
    settings.replaceChildren(h("p", { class: "who" }, tr("jarvis.chargement")));
    try {
      settings.replaceChildren(
        h("button", { type: "button", class: "btn ghost small", onclick: () => showSettings(false) }, tr("jarvis.retour_chat")),
        panneauVoix(), await preferencesPanel()); // relues à chaque ouverture : toujours l'état enregistré
    } catch (e) { settings.replaceChildren(h("p", { class: "msg err", role: "alert" }, e.message)); }
  };
  gear.addEventListener("click", () => showSettings(settings.hidden));

  // Le widget de chat complet (masqué par défaut). Styles : classes .jarvis-* de style.css (mode sombre, mobile).
  const chatContainer = h("div", { class: "jarvis-panel", role: "dialog", "aria-label": tr("jarvis.panneau"), hidden: true },
    h("div", { class: "jarvis-head" },
      h("div", { class: "jarvis-title" }, h("span", { class: "jarvis-dot", "aria-hidden": "true" }), tr("jarvis.titre")),
      h("div", { class: "jarvis-tools" }, gear,
        h("button", { type: "button", class: "jarvis-close", "aria-label": tr("jarvis.fermer"), onclick: () => toggleChat() }, "✖"))
    ),
    msgBox,
    settings,
    inputRow
  );

  // Le bouton flottant
  const fab = h("button", { type: "button", class: "jarvis-fab", "aria-label": tr("jarvis.ouvrir"), onclick: () => toggleChat() }, "🤖");

  // Logique d'ouverture/fermeture
  const toggleChat = () => {
    isOpen = !isOpen;
    chatContainer.hidden = !isOpen;
    document.body.classList.toggle("jarvis-ouvert", isOpen); // téléphone : le bouton rond ne cache plus « Envoyer »
    fab.setAttribute("aria-label", isOpen ? tr("jarvis.fermer") : tr("jarvis.ouvrir"));
    if (isOpen) {
        input.focus();
        // Message d'accueil de Jarvis à l'ouverture
        if (history.length === 0) {
            addMsg("sys", tr("jarvis.accueil", { medecin: tr("medecin.titre", { nom: me.full_name }) }));
        }
    }
  };

  const wrapper = h("div", { id: "jarvis-widget" }, chatContainer, fab);
  document.body.append(wrapper);
}

// ---------- Démarrage ----------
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

async function boot() {
  try { config = await (await fetch("/api/config")).json(); } catch { config = {}; }
  await appliquerLangue(langueDeLAppareil()); // avant tout texte affiché
  const reset = /^#\/reinitialiser\/([\w-]+)$/.exec(location.hash); // lien « mot de passe oublié » reçu par e-mail
  if (reset) { renderReset(reset[1]); return; }
  if (token) {
    try {
      me = await api("/auth/me");
      await appliquerLangue(me.langue); // la langue du compte l'emporte sur celle de l'appareil
      renderShell();
      return;
    } catch { token = null; sessionStorage.removeItem("ms_token"); }
  }
  renderAuth();
}
boot();