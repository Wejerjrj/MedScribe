"use strict";
// MedScribe — Live recording: microphone, chunks, audio kept encrypted on the computer, notes, resume.

// Voice indicator during the recording (like WhatsApp voice messages): scrolling bars, tall when speaking loudly, flat
// in silence. Everything is computed in the browser (Web Audio), nothing is sent.
const VU_SILENCE = 0.04; // below: silence
const VU_FORT = 0.85; // above: probable clipping

function voiceMeter(stream, canvas) {
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) return null; // browser too old: the recording works anyway, without the waves
  const audio = new Ctx();
  if (audio.state === "suspended") audio.resume().catch(() => {}); // some browsers start it paused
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
    etat.niveau = Math.min(1, Math.sqrt(somme / echantillons.length) * 4); // normal voice ≈ 0.3 to 0.6
    if (etat.niveau > VU_SILENCE) etat.dernierSon = Date.now();
    if (instant - dernierAjout > 60) { niveaux.push(etat.niveau); niveaux.shift(); dernierAjout = instant; } // ≈ 16 bars/s
    const style = getComputedStyle(canvas); // theme colours (dark mode included)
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

// Live listening (steps 13.1b2 and 13.1c2): during the recording, a chunk goes out every 30 s and the server
// transcribes it at once; “Finish” only sends the end then starts the writing. Each recorded second is also kept on
// this computer (IndexedDB) until the server has received it: a closed tab, a computer switched off or a crashed
// browser lose nothing, and the file then suggests “Resume” (bandeauxDirect). Browser without WebM (old Safari): the
// recording goes out as a single file at the end, with a preview and a “Generate” button, as before.
const PAQUET_MS = 30000;
const DEBIT_AUDIO = 32000; // bit/s: same transcription quality as the default bitrate (~120 kbit/s), 4 times lighter (13.1a)
const ESSAIS_FIN = 6; // at the end: ~1 min of tries before suggesting “Retry sending”
const DUREE_MAX_S = 3600; // a consultation is recorded for 1 h at most (13.1c2): warned 5 min before, then a clean stop
const PREVENIR_S = 300;
const VEILLE_MS = 10000; // more than 10 s without data from the microphone: the computer was asleep
const VERROU_DIRECT = "medscribe-direct-"; // + id: only one tab records a consultation (navigator.locks)
// Step 14.3b: audio not yet received by the server, kept at most 48 h on the computer (encrypted: 14.3b2), then erased.
const AUDIO_GARDE_MAX_MS = 48 * 3600 * 1000;

// Step 14.3b2: the doctor's AES-GCM key, given by the server to the logged-in doctor. Never written on the computer
// (neither IndexedDB nor sessionStorage) and not exportable: a stolen computer lets nobody read the kept audio without
// the doctor's password. The same at each login: the kept audio can be resumed after logging in again. null = no key
// (offline, insecure page without WebCrypto): then nothing is kept on the computer.
function cleAudioPoste() {
  if (!cleAudio) {
    const demande = cleAudio = (async () => {
      const r = await api("/auth/cle-audio");
      const brute = Uint8Array.from(atob(r.cle), (c) => c.charCodeAt(0));
      return crypto.subtle.importKey("raw", brute, "AES-GCM", false, ["encrypt", "decrypt"]);
    })().catch(() => {
      if (cleAudio === demande) cleAudio = null; // asked for again next time
      return null;
    });
  }
  return cleAudio;
}

// One-second pieces kept on this computer until the server confirms (step 13.1c2). Key: [consultation, recorder, chunk,
// piece]. Without IndexedDB (private browsing in some browsers...) or without a key (14.3b2), everything stays in
// memory as before: none of these functions fails. Each piece is encrypted (AES-GCM, fresh vector) and bound to its
// place (additionalData): it cannot be moved in place of another.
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
  const plage = (...debut) => IDBKeyRange.bound(debut, [...debut, []]); // [] sorts after every number
  const place = (cid, segment, numero, morceau) => new TextEncoder().encode(`${cid}/${segment}/${numero}/${morceau}`);
  // Writes and erasures in the order of the calls: encryption takes a moment, a “forget” must never go before the write
  // of the piece it erases (otherwise that piece would stay on the computer).
  let suite = Promise.resolve();
  const enOrdre = (action) => (suite = suite.then(action).catch(() => {}));
  return {
    garder: (cid, segment, numero, morceau, blob, duree) => enOrdre(async () => {
      const cle = await cleAudioPoste();
      if (!cle) return; // never clear-text audio on the computer: it stays in memory and goes to the server
      const iv = crypto.getRandomValues(new Uint8Array(12));
      const chiffre = await crypto.subtle.encrypt({ name: "AES-GCM", iv, additionalData: place(cid, segment, numero, morceau) },
                                                 cle, await blob.arrayBuffer());
      await faire("readwrite", (s) => s.put({ segment, numero, morceau, iv, chiffre, duree, le: Date.now() },
                                            [cid, segment, numero, morceau]));
    }),
    oublier: (cid, segment, numero) => enOrdre(() => faire("readwrite", (s) => s.delete(plage(cid, segment, numero)))),
    effacer: (cid) => enOrdre(() => faire("readwrite", (s) => s.delete(plage(cid)))),
    // Step 14.3b: this audio does not stay on the computer longer than needed.
    toutEffacer: () => enOrdre(() => faire("readwrite", (s) => s.clear())),
    async consultations() {
      try { return [...new Set((await faire("readonly", (s) => s.getAllKeys())).map((k) => k[0]))]; } catch { return []; }
    },
    async purgerAnciens() {
      let cles, morceaux;
      try { [cles, morceaux] = await Promise.all([faire("readonly", (s) => s.getAllKeys()), faire("readonly", (s) => s.getAll())]); }
      catch { return; }
      const limite = Date.now() - AUDIO_GARDE_MAX_MS;
      // Without a date (before 14.3b) or in clear text (before 14.3b2, no real patient then): erased too.
      const vieux = cles.filter((_, i) => { const m = morceaux[i]; return !(m.le > limite) || !m.chiffre; });
      for (const cle of vieux) enOrdre(() => faire("readwrite", (s) => s.delete(cle)));
    },
    // File open: the kept audio of one of its consultations that no longer waits for a resume (finished on another
    // computer...) is no longer of use and does not stay on this computer.
    async nettoyer(consultations) {
      let cles;
      try { cles = await faire("readonly", (s) => s.getAllKeys()); } catch { return; }
      const gardees = new Set(cles.map((k) => k[0]));
      for (const c of consultations) if (!c.en_direct && gardees.has(c.id)) paquetsGardes.effacer(c.id);
    },
    // Seconds kept here for a consultation, not yet received by the server (“interrupted” banner, 14.3b3). A chunk
    // received just before a cut, not yet forgotten here, may be counted twice (30 s at most).
    async secondes(cid) {
      try {
        await suite;
        const morceaux = await faire("readonly", (s) => s.getAll(plage(cid)));
        return morceaux.reduce((total, m) => total + (m.chiffre ? m.duree : 0), 0) / 1000;
      } catch { return 0; }
    },
    // Kept chunks of a consultation, decrypted, in sending order: [{ segment, numero, duree, blob }].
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
        } catch { continue; } // in clear text (before 14.3b2), another key (another doctor on this computer) or damaged piece
        const p = paquets[paquets.length - 1];
        if (p && p.segment === m.segment && p.numero === m.numero) { p.parts.push(audio); p.duree += m.duree; }
        else paquets.push({ segment: m.segment, numero: m.numero, duree: m.duree, parts: [audio] });
      }
      return paquets.map(({ parts, ...p }) => ({ ...p, blob: new Blob(parts) })); // the server recognises WebM or MP4
    },
  };
})();
paquetsGardes.purgerAnciens(); // 14.3b: when the page loads, audio older than 48 h does not stay on the computer

// Lock of a recorded consultation (step 13.1c2): the function that releases it, or null if another tab has it. Browser
// without navigator.locks: always granted.
function verrouillerDirect(cid) {
  if (!navigator.locks) return Promise.resolve(() => {});
  return new Promise((ok) => {
    navigator.locks.request(VERROU_DIRECT + cid, { ifAvailable: true }, (verrou) => {
      if (!verrou) { ok(null); return undefined; }
      return new Promise((liberer) => ok(liberer));
    }).catch(() => ok(() => {}));
  });
}

// Sound alert for a cut (step 13.1c2): two short beeps made by the browser, no file.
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
  } catch { /* the sound is a bonus: the alert stays shown */ }
}

// Screen kept on during the recording (step 13.1c2, Wake Lock): the browser releases it when the tab is hidden, we ask
// for it again when it comes back. Old browser: nothing.
let ecranVoulu = false, ecranVerrou = null;
async function garderEcranAllume(oui) {
  ecranVoulu = oui;
  if (!oui) { if (ecranVerrou) ecranVerrou.release().catch(() => {}); ecranVerrou = null; return; }
  if (ecranVerrou || !navigator.wakeLock || document.visibilityState !== "visible") return;
  try {
    const verrou = await navigator.wakeLock.request("screen");
    if (!ecranVoulu) { verrou.release().catch(() => {}); return; } // recording finished during the request
    ecranVerrou = verrou;
    verrou.addEventListener("release", () => { if (ecranVerrou === verrou) ecranVerrou = null; });
  } catch { ecranVerrou = null; }
}
document.addEventListener("visibilitychange", () => { if (ecranVoulu) garderEcranAllume(true); });
// Tab closed during the recording: the browser asks for confirmation (nothing would be lost, but the consultation would
// stop).
window.addEventListener("beforeunload", (ev) => { if (recordingNow) { ev.preventDefault(); ev.returnValue = ""; } });

// Live notes (step 13.1d2): important points noted by the AI during the consultation (server: app/notes.py), the latest
// at the top. Each point unfolds to show the sentence heard that proves it (in the spoken language).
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
  // What depends on the file shown (17.5): plugged back into the new file when the doctor comes back to it during the
  // recording (`root.rebrancher`), so as not to call the consent or the message of a page that was left.
  const liens = { onAudio, consentOk, avantEnregistrement, qui };
  const status = h("span", { class: "who", role: "status" }); // empty when nothing is happening (17.7b, no. 12)
  // Cut (13.1c2): alert shown, with sound and in the tab's title, until everything starts again.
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
  const enDirect = mime === "audio/webm" || mime === "audio/mp4"; // MP4: iPhone Safari before 18.4 (18.7b)
  // enr: the live recording (consultation, chunks not yet sent). It survives reset(): once the file is left, it
  // finishes sending what it has, the consultation stays open and the file will suggest “Resume”.
  let mr = null, chunks = [], stream = null, t0 = 0, timer = null, enr = null;
  const start = h("button", { class: "btn", type: "button" }, tr("enreg.demarrer"));
  const stop = h("button", { class: "btn ghost", type: "button", disabled: true }, tr("enreg.terminer"));
  const reessayer = h("button", { class: "btn small", type: "button", hidden: true }, tr("enreg.reessayer"));
  // Live notes (13.1d2): redrawn only when new ones arrive (an unfolded point stays open).
  const notesZone = h("div");
  const notesBloc = h("section", { class: "notes-direct", hidden: true, "aria-live": "polite" },
    h("h3", {}, tr("notes.titre")), h("p", { class: "hint" }, tr("notes.aide")), notesZone);
  let nbNotes = 0;
  // During a listening, notes are only added: an older answer (that of “Resume”, a snapshot taken before the chunk that
  // brought a note) arriving after a more recent one must not erase them (defect 16.8, seen in the preview since 16.2).
  // `remettre`: start of a new listening or end (the report takes over).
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

  // Chunks sent one by one, in order (those kept from a cut recorder first). Network failure: retried (growing wait, 30
  // s at most), endlessly during the recording, ESSAIS_FIN times at the end; at the 2nd failure, “connection lost”
  // alert (everything stays kept on this computer). Refused by the server (unreadable chunk, closed consultation): not
  // retried; the server then flags the missing passage on the draft.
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
    envoyer(e).catch(() => {}); // during the recording, no failure stops the sending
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
    afficherNotes([], true); // the report, written from the whole transcript, takes over
    if (afficheurNotes && afficheurNotes.cid === e.cid) afficheurNotes = null;
    if (enr === e) enr = null;
    if (!e.limite) alerter("");
    start.textContent = tr("enreg.demarrer"); status.textContent = "";
    // 17.5: the bar follows the writing; if the doctor is elsewhere at the end, it offers to open the report.
    const global = enregistrementGlobal && enregistrementGlobal.pane === root ? enregistrementGlobal : null;
    if (global) global.redaction = true;
    await direct.fini(c);
    if (global && enregistrementGlobal === global) {
      enregistrementGlobal = location.hash === `#/c/${e.cid}` ? null
        : { pret: true, cid: e.cid, patientId: global.patientId, nom: global.nom };
    }
    alerter(""); start.disabled = false; status.textContent = "";
  };
  // Microphone cut (unplugged, permission withdrawn, recorder in error) or file left: what was recorded is sent (and
  // stays kept on this computer); the consultation stays open. On the file: alert and “Resume”.
  const interrompre = (e) => {
    couper(e); e.coupe = true;
    if (e.quitte) { e.essaisMax = ESSAIS_FIN; e.liberer(); return; } // the reopened file will suggest “Resume”
    alerter(tr("enreg.coupure_micro"));
    start.textContent = tr("enreg.reprendre"); start.disabled = false; stop.disabled = false; status.textContent = "";
  };

  // A recorder on the open microphone: new consultation, resume (e), or the old single-file sending (e null).
  const lancer = (e, micro) => {
    try {
      mr = new MediaRecorder(micro, e ? { mimeType: mime, audioBitsPerSecond: DEBIT_AUDIO } : mime ? { mimeType: mime } : {});
    } catch { micro.getTracks().forEach((t) => t.stop()); start.disabled = false; status.textContent = tr("enreg.micro_refuse"); return false; }
    // Kept here: reset() sets mr and stream back to null before rec.onstop runs.
    const rec = mr;
    chunks = []; liens.onAudio(null); preview.hidden = true;
    if (e) e.debut = e.dernier = Date.now();
    rec.ondataavailable = (ev) => {
      if (!ev.data.size) return;
      if (!e) { chunks.push(ev.data); return; }
      const maintenant = Date.now();
      // No data at all for a while: the computer was asleep, that time is not recorded.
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
        terminerDirect(e); // the “Start” button comes back once the draft is ready
        return;
      }
      start.disabled = false;
      const type = rec.mimeType || mime || "audio/webm";
      const blob = new Blob(chunks, { type });
      const duree = dureeLue((Date.now() - t0) / 1000);
      if (blob.size < 2000) { // a few bytes: the microphone sent nothing
        liens.onAudio(null);
        status.textContent = tr("enreg.aucun_son");
        return;
      }
      preview.src = URL.createObjectURL(blob); preview.hidden = false;
      liens.onAudio(blob, type.includes("mp4") ? "mp4" : type.includes("ogg") ? "ogg" : "webm");
      // (Chrome's player shows 0:00 until it has been played: the real length is shown here.)
      status.textContent = tr("enreg.termine", { duree });
    };
    // Microphone unplugged or permission withdrawn: the recorder stops, onstop says “cut” (without “Finish”).
    rec.onerror = () => { if (rec.state !== "inactive") rec.stop(); };
    micro.getTracks().forEach((t) => { t.onended = () => { if (rec.state !== "inactive") rec.stop(); }; });
    // Data sent every second rather than in a single block at the end: more robust.
    rec.start(1000); recordingNow = true; t0 = Date.now(); start.disabled = true; stop.disabled = false;
    if (e && liens.qui) enregistrementGlobal = { pane: root, ...liens.qui }; // 17.5: goes on outside the file
    garderEcranAllume(true);
    ondes.hidden = false;
    try { vu = voiceMeter(micro, ondes); } catch { vu = null; } // the waves are a bonus: never blocking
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
    if (enr && enr.coupe) { await reprendre(enr); return; } // microphone back: the SAME consultation goes on
    // No recording before the patient's consent (step 7.8). Only one recording at a time (17.5): another patient's may
    // still be going on in another page.
    if (enregistrementGlobal && enregistrementGlobal.pane && enregistrementGlobal.pane !== root
        && enregistrementGlobal.pane.etat().enCours) {
      status.textContent = tr("enreg.deja_ailleurs", { nom: isoler(enregistrementGlobal.nom) });
      return;
    }
    if (!liens.consentOk()) { status.textContent = tr("enreg.consent_avant"); return; }
    // Step 11.4: consent PDF filed in the record before opening the microphone; if it fails, no recording.
    start.disabled = true; status.textContent = tr("enreg.consent_en_cours");
    const consentementPret = await liens.avantEnregistrement();
    if (!consentementPret) { start.disabled = false; status.textContent = tr("enreg.consent_echec"); return; }
    let micro;
    try { micro = await navigator.mediaDevices.getUserMedia({ audio: true }); }
    catch { start.disabled = false; status.textContent = tr("enreg.micro_refuse"); return; }
    stream = micro;
    let e = null;
    if (enDirect) {
      // Microphone opened BEFORE creating the consultation: a refused microphone leaves no consultation “in progress”.
      const c = await direct.demarrer();
      if (!c) { micro.getTracks().forEach((t) => t.stop()); start.disabled = false; status.textContent = ""; return; }
      e = enr = nouvelEnr(c.id, 0);
      afficherNotes([], true);
      afficheurNotes = { cid: c.id, afficher: afficherNotes };
      e.liberer = (await verrouillerDirect(c.id)) || (() => {});
    }
    if (!lancer(e, micro) && e) { // consultation created but recorder impossible: it can be resumed or finished
      e.coupe = true; start.textContent = tr("enreg.reprendre"); stop.disabled = false;
    }
  });
  // “Resume” (microphone back, or file reopened: bandeauxDirect): the SAME consultation goes on with a new recorder,
  // whose chunks go after the ones still to send (the server must receive those first).
  const reprendre = async (e) => {
    start.disabled = true; stop.disabled = true; status.textContent = tr("enreg.reprise_en_cours");
    const echec = (texte) => { start.disabled = false; stop.disabled = false; status.textContent = texte; return false; };
    let c;
    try { c = await api(`/consultations/${e.cid}/direct/reprise`, { method: "POST" }); }
    catch (err) {
      // Consultation already finished (or deleted): nothing left to resume here. Too many resumes: “Finish” stays.
      if (err.code && err.code !== "serveur.direct_trop_de_reprises") {
        e.liberer(); if (enr === e) enr = null;
        alerter(""); start.textContent = tr("enreg.demarrer");
      }
      return echec(err.message);
    }
    afficherNotes(c.direct.notes || []); // the notes already taken come back under the recorder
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
    else if (enr && enr.coupe) terminerDirect(enr); // cut: it is finished without resuming
  });
  // Stops everything (recording, microphone, timer, preview) and resets the panel. Live listening: leaving the file = a
  // cut (13.1c2); what was said is sent, the consultation stays open and is resumed on return.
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
  // Banner of the file (bandeauxDirect): consultation cut elsewhere (tab closed, computer switched off...). The chunks
  // kept on this computer go out first, then the new recorder (“Resume”) or the end (“Finish”).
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
    afficheurNotes = { cid, afficher: afficherNotes }; // before sending: the notes of its chunks are shown here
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
    return true; // microphone refused: the panel still suggests “Resume” and “Finish”
  };
  root.terminer = async (cid) => {
    terminerDirect(await depuisLePoste(cid));
    return true;
  };
  root.reset = reset;
  root.direct = enDirect;
  // Continuous recording (17.5): leaving the file only resets if nothing is being recorded live (a cut listening
  // follows the old path: chunks kept, “Resume” on return); the bar reads its state; the reopened file plugs this same
  // panel back in.
  root.actif = () => Boolean(enr && !enr.coupe);
  root.cid = () => (enr ? enr.cid : null);
  root.etat = () => ({ enCours: Boolean(enr), secondes: enr ? totalSecondes(enr) : 0, coupe: Boolean(enr && enr.coupe),
    alerte: alerte.hidden ? "" : alerte.textContent });
  root.terminerEnCours = () => { if (!stop.disabled) stop.click(); };
  root.rebrancher = (nouveaux) => { Object.assign(liens, nouveaux.liens); Object.assign(direct, nouveaux.direct); };
  return root;
}

// Live listening cut (step 13.1c2: tab closed, computer switched off, file left during the recording): nothing is lost.
// The file suggests resuming the SAME consultation or finishing it; a failed writing can be restarted.
async function bandeauxDirect(p, rec, finDirect, enDirect = null) {
  paquetsGardes.nettoyer(p.consultations);
  const bandeaux = [];
  for (const s of p.consultations) {
    if (!s.en_direct && !s.a_relancer) continue;
    if (s.id === enDirect) continue; // it is being recorded right now (17.5): nothing to resume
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
      const c = await api(`/consultations/${s.id}`).catch(() => null); // the length already received
      // + the length kept on this computer (14.3b3): network cut then crash, the server may have received nothing.
      const duree = dureeLue((c && c.direct ? c.direct.secondes : 0) + await paquetsGardes.secondes(s.id));
      bandeau.append(h("p", {}, tr("direct.interrompue", { date, duree })), boutons, msg);
      const notes = (c && c.direct && c.direct.notes) || []; // what the AI had already noted (13.1d2)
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
