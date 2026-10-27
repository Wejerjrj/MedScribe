"use strict";
// MedScribe — Enregistrement en direct : micro, paquets, audio gardé chiffré sur le poste, notes, reprise.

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
      return paquets.map(({ parts, ...p }) => ({ ...p, blob: new Blob(parts) })); // le serveur reconnaît WebM ou MP4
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
  const enDirect = mime === "audio/webm" || mime === "audio/mp4"; // MP4 : Safari d'iPhone avant 18.4 (18.7b)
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
      fd.append("duree_ms", String(Math.min(Math.round(p.duree), 600000))); fd.append("paquet", p.blob, "paquet." + (mime === "audio/mp4" ? "mp4" : "webm"));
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
      e.file.push({ segment: e.segment, numero: e.numero++, duree: e.duree, blob: new Blob(e.chunks, { type: mime }) });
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
