"use strict";
// MedScribe — Jarvis : chat, actions sur la page, confirmations, documents, dictée, réglages de voix.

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

    const payload = {
      patient_id: activePatient || null, // dossier affiché (fiche ou consultation) : le serveur vérifie qu'il est à ce médecin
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
