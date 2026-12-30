"use strict";
// MedScribe — Jarvis: chat, actions on the page, confirmations, documents, dictation, voice settings.

// ---------- JARVIS: THE GLOBAL AI AGENT ----------
// Minimal formatting of Jarvis's answers: **bold**, “-” lists and “##” headings (shown in bold). Builds DOM nodes,
// never innerHTML: text stays text, no tag can be injected.
function inlineBold(line) {
  const parts = String(line).split("**");
  if (parts.length % 2 === 0) { const last = parts.pop(); parts[parts.length - 1] += "**" + last; } // orphan “**”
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

// Document written by Jarvis: editable text (the doctor stays the author), then PDF with the practice's header.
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
  // Document written by Jarvis (in French until step 11.8g): in the direction of its own language.
  return h("div", { class: "jarvis-doc", dir: "auto" }, h("strong", {}, "📄 " + titre),
    h("p", { class: "who" }, tr("jarvis.doc_relire")), zone, telecharger, msg);
}

// Results message prepared by Jarvis (step 11.13): the doctor reviews it, edits it if they want, and sends it
// themselves.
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

// Notes added to the conversation FOR THE AI (never shown to the doctor): what happened after a suggestion from Jarvis.
// In French, like its instructions on the server side (step 11.8g).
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

// Reading voice (the browser's speech synthesis): that of the language of the text read. Since step 11.8g-4, Jarvis
// answers in the doctor's language, that of the interface.
const VOIX = { fr: "fr-FR", en: "en-GB", he: "he-IL", ar: "ar-SA", ru: "ru-RU", es: "es-ES" };

// Pages Jarvis can show: only addresses of the application (never an outside link).
const pageAutorisee = (hash) => /^#\/((p|c)\/\d+|agenda(\/\d{4}-\d{2}(\/\d{4}-\d{2}-\d{2})?)?|securite)?$/.test(String(hash));

function initJarvis() {
  if (document.getElementById("jarvis-widget")) return; // Avoids duplicates

  let history = [];
  let isOpen = false;

  // Chat window
  const msgBox = h("div", { class: "jarvis-msgs", role: "log", "aria-live": "polite" });
  const input = h("input", { type: "text", placeholder: tr("jarvis.placeholder"), "aria-label": tr("jarvis.message") });
  
  // Image handler; a PDF (step 11.10b) is a received document to file in a record, not an image.
  let currentImageBase64 = null;
  const fileInput = h("input", { type: "file", accept: "image/*,application/pdf,.pdf", hidden: true });
  fileInput.addEventListener("change", (e) => {
    const file = e.target.files[0];
    fileInput.value = ""; // the same file can be attached again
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

  // Function to add chat bubbles
  // Voice settings (step 10.6): specific to this device (browser storage), turned off by default.
  const lireReglage = (cle) => { try { return localStorage.getItem(cle) === "1"; } catch { return false; } };
  const ecrireReglage = (cle, oui) => { try { localStorage.setItem(cle, oui ? "1" : "0"); } catch { /* storage unavailable */ } };
  const reglagesVoix = { envoiAuto: lireReglage("ms_jarvis_envoi_auto"), lire: lireReglage("ms_jarvis_lire") };
  // Reading aloud with the browser's speech synthesis (nothing is sent); without the bold or the bullets.
  const lireAVoixHaute = (texte, langueTexte) => {
    if (!reglagesVoix.lire || !window.speechSynthesis) return;
    const phrase = new SpeechSynthesisUtterance(String(texte).replace(/[*#_`>]/g, "").replace(/^\s*[-•]\s+/gm, ""));
    phrase.lang = VOIX[langueTexte] || VOIX.fr;
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(phrase);
  };

  // langueTexte: that of the text shown (Jarvis's answers and the interface's messages: the chosen language). It gives
  // the reading voice and the writing direction of the bubble (12.15b: with dir=“auto”, an answer in Hebrew that
  // started with a Latin name was shown left to right). The doctor's text keeps dir=“auto” (they may change language).
  const addMsg = (role, text, langueTexte = langue) => {
    if (role === "ai") lireAVoixHaute(text, langueTexte);
    const isAI = role === "ai" || role === "sys";
    const msgBubble = h("div", { class: "jarvis-bubble " + (isAI ? "ai" : "user"), lang: role === "user" ? null : langueTexte,
      dir: role === "user" ? "auto" : sensDe(langueTexte) }, role === "ai" ? richText(text) : text); // only Jarvis is formatted; the doctor's text stays raw
    msgBox.append(msgBubble);
    msgBox.scrollTop = msgBox.scrollHeight;
  };

  // Change to the record suggested by Jarvis (allergy removed, history corrected...): before / after, and nothing
  // changes without the doctor's click (step 10.2).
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

  // Irreversible action suggested by Jarvis (deleting a record): nothing is done without the doctor's click.
  // Cancellation of an appointment suggested by Jarvis (step 10.10): done only on the doctor's click.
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
      garder.disabled = annuler.disabled = true; // no double cancellation on a double click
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

  // Attached PDF (step 11.10b): filed in the open record; otherwise the server looks in the PDF for the names of the
  // doctor's patients (without AI, nothing is saved) and the doctor chooses the record. Then a normal upload (read by
  // the AI, checks) and review window. No page change: a draft in progress is never left.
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
      if (location.hash === "#/p/" + pid) route(); // the list of documents of the file shown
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
    const choix = h("div", { role: "group", class: "jarvis-confirm jarvis-choix" }, // ordinary choice, not a warning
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
    // Neutral label: depending on the record, it will be archived (validated consultations) or deleted (see the
    // message).
    const confirmBtn = h("button", { type: "button", class: "jarvis-btn danger" }, tr("jarvis.confirmer_retrait"));
    const done = (text) => { cancel.disabled = confirmBtn.disabled = true; addMsg("ai", text); };
    cancel.addEventListener("click", () => {
      done(tr("jarvis.suppression_annulee", { patient: isoler(patient) }));
      history.push({ role: "assistant", content: NOTES_JARVIS.suppressionAnnulee() });
    });
    confirmBtn.addEventListener("click", async () => {
      cancel.disabled = confirmBtn.disabled = true; // no double deletion on a double click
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

    const payload = {
      patient_id: activePatient || null, // record shown (file or consultation): the server checks that it belongs to this doctor
      message: text,
      history: currentHistory,
      image: currentImageBase64,
      fuseau: FUSEAU_APPAREIL, // today's date and appointment times in the device's time zone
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
        // A search changed nothing: no ✅ if that is all Jarvis did.
        addMsg("ai", (recherches.length === actions.length ? "" : "✅ ") + res.reply);
        history.push({ role: "assistant", content: res.reply });
        // Patients found across the practice (step 10.8): one button per patient to open their record.
        recherches.forEach((a) => {
          msgBox.append(h("div", { class: "jarvis-resultats" }, (a.payload.patients || []).map((p) =>
            h("button", { type: "button", class: "jarvis-patient", onclick: () => {
              location.hash = "#/p/" + p.id;
              if (window.matchMedia("(max-width: 600px)").matches) toggleChat(); // phone: the page is shown
            } }, "📁 " + isoler(p.nom)))));
          msgBox.scrollTop = msgBox.scrollHeight;
        });

        // Jarvis can do several actions in one message: one event per action, so that each field concerned
        // (prescription, symptoms, diagnosis) updates and flashes yellow.
        if (actions.some((a) => a.action === "creer_patient")) loadPatients(); // new record: visible in the menu
        // Record changed while it is shown: the file is reloaded to show the new value.
        const dossierAffiche = actions.some((a) => a.payload && (
          (a.action === "modifier_dossier" && a.payload.patient_id === activePatient)
          || (a.action === "ajouter_complement" && location.hash === "#/c/" + a.payload.consultation_id)));
        // Task (10.9) or appointment (10.10) changed by Jarvis: the home screen, calendar or file shown is updated.
        const surAccueil = ["", "#", "#/"].includes(location.hash);
        const accueilAJour = (surAccueil && actions.some((a) => a.action === "creer_tache" || a.action === "cocher_tache"))
          || ((surAccueil || /^#\/(agenda|p\/)/.test(location.hash))
            && actions.some((a) => a.action === "creer_rdv" || a.action === "modifier_rdv"));
        const notify = () => actions.forEach((a) => window.dispatchEvent(new CustomEvent("copilot-action", { detail: a })));
        const pid = res.payload && res.payload.patient_id;
        // Navigation asked of Jarvis (step 10.5): address built by the server, checked again here.
        const nav = actions.filter((a) => a.action === "ouvrir_page" && a.payload && pageAutorisee(a.payload.hash)).pop();
        if (nav) {
          if (location.hash === nav.payload.hash) route(); else location.hash = nav.payload.hash;
          if (window.matchMedia("(max-width: 600px)").matches) toggleChat(); // phone: the page is shown
        } else if (pid && activePatient !== pid) {
          location.hash = "#/p/" + pid; // the doctor was on another record: they are taken to the one changed
          setTimeout(notify, 500); // time for the page to load before the flash
        } else if (dossierAffiche || accueilAJour) {
          route();
        } else {
          notify();
        }
      } else if (res.status === "message_resultats") {
        // Step 11.13: preview of the results message; only the doctor's click sends it.
        addMsg("ai", res.reply);
        history.push({ role: "assistant", content: res.reply });
        msgBox.append(messageResultatsJarvis(res.payload || {}, {
          envoye: (patient) => history.push({ role: "assistant", content: NOTES_JARVIS.resultatsEnvoye(patient) }),
          annule: () => history.push({ role: "assistant", content: NOTES_JARVIS.resultatsAnnule() }) }));
        msgBox.scrollTop = msgBox.scrollHeight;
      } else if (res.status === "document") {
        // Letter, certificate... written by Jarvis: the doctor reviews it, corrects it if needed, then downloads it as
        // a PDF.
        msgBox.append(documentJarvis(res.payload || {}));
        msgBox.scrollTop = msgBox.scrollHeight;
        history.push({ role: "assistant", content: res.reply });
      } else {
        addMsg("ai", res.reply); // Plain answer (text), in the doctor's language
        history.push({ role: "assistant", content: res.reply });
      }
    } catch (e) {
      loading.remove();
      addMsg("ai", tr("jarvis.erreur_connexion"));
    }
  };

  const btn = h("button", { type: "button", class: "jarvis-send", onclick: send }, tr("jarvis.envoyer"));
  input.addEventListener("keypress", (e) => { if (e.key === "Enter") send(); });

  // AI settings (⚙️, step 7.6): the writing preferences are shown instead of the conversation.
  // ---------- Talking to Jarvis (step 10.6) ----------
  // 🎤: the dictation is transcribed on the practice's server (local Whisper, audio deleted at once), then the text
  // arrives in the field. By default the doctor reviews before sending (a drug name may be misheard); automatic sending
  // and reading aloud (the browser's speech synthesis, nothing is sent) are set in ⚙️.
  const PLACEHOLDER = input.placeholder;
  const micro = h("button", { type: "button", class: "jarvis-micro", "aria-label": tr("jarvis.parler"), "aria-pressed": "false",
    title: tr("jarvis.parler_aide") }, "🎤");
  let dictee = null;
  const arreterDictee = () => { if (dictee && dictee.mr.state !== "inactive") dictee.mr.stop(); };
  micro.addEventListener("click", async () => {
    if (dictee) { arreterDictee(); return; }
    if (window.speechSynthesis) window.speechSynthesis.cancel(); // Jarvis goes quiet when the doctor speaks
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
    catch { addMsg("sys", "🎤 " + tr("enreg.micro_refuse")); return; }
    const mime = ["audio/webm", "audio/mp4", "audio/ogg"].find((t) => window.MediaRecorder && MediaRecorder.isTypeSupported(t));
    const mr = new MediaRecorder(stream, mime ? { mimeType: mime } : {});
    const morceaux = [];
    // End of sentence detected from the volume (Web Audio, in the browser): 1.5 s of silence after speaking.
    const Ctx = window.AudioContext || window.webkitAudioContext;
    const audio = Ctx ? new Ctx() : null;
    const analyser = audio ? audio.createAnalyser() : null;
    if (audio) { analyser.fftSize = 1024; audio.createMediaStreamSource(stream).connect(analyser); }
    const echantillons = new Uint8Array(1024);
    const debut = Date.now();
    let dernierSon = Date.now(), aParle = !analyser; // without Web Audio, we rely on the button and the maximum length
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
        panneauVoix(), await preferencesPanel()); // read again at each opening: always the saved state
    } catch (e) { settings.replaceChildren(h("p", { class: "msg err", role: "alert" }, e.message)); }
  };
  gear.addEventListener("click", () => showSettings(settings.hidden));

  // The full chat widget (hidden by default). Styles: the .jarvis-* classes of style.css (dark mode, mobile).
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

  // The floating button
  const fab = h("button", { type: "button", class: "jarvis-fab", "aria-label": tr("jarvis.ouvrir"), onclick: () => toggleChat() }, "🤖");

  // Open/close logic
  const toggleChat = () => {
    isOpen = !isOpen;
    chatContainer.hidden = !isOpen;
    document.body.classList.toggle("jarvis-ouvert", isOpen); // phone: the round button no longer hides “Send”
    fab.setAttribute("aria-label", isOpen ? tr("jarvis.fermer") : tr("jarvis.ouvrir"));
    if (isOpen) {
        input.focus();
        // Jarvis's welcome message when it opens
        if (history.length === 0) {
            addMsg("sys", tr("jarvis.accueil", { medecin: tr("medecin.titre", { nom: me.full_name }) }));
        }
    }
  };

  const wrapper = h("div", { id: "jarvis-widget" }, chatContainer, fab);
  document.body.append(wrapper);
}
