"use strict";
// MedScribe — Consultation : brouillon, ordonnance, validation, PDF, compléments, corrections, envoi au patient.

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

// Étape 19.2 : les médicaments que le médecin prescrit le plus (ses ordonnances validées), avec sa posologie habituelle.
async function medicamentsFrequents() {
  try { return (await api("/medicaments/frequents")).medicaments; } catch { return []; } // proposition seulement
}

function medsField(arr, locked) {
  const box = h("div", { id: "meds-container" });
  let newMedNom = "";
  let newMedPoso = "";
  let timeoutId = null;
  const listId = "datalist-medicaments";
  // 19.2 : un clic ajoute le médicament avec la posologie habituelle (modifiable ensuite, comme toute ligne).
  let frequents = [];
  const zoneFrequents = h("div", { class: "frequents" });
  const remplirFrequents = () => {
    const pris = new Set(arr.map((m) => m.nom.trim().toLocaleLowerCase()));
    const proposes = frequents.filter((f) => !pris.has(f.nom.toLocaleLowerCase())).slice(0, 8);
    zoneFrequents.replaceChildren(...(proposes.length ? [h("span", { class: "who" }, tr("med.frequents")),
      ...proposes.map((f) => h("button", { class: "btn ghost small", type: "button", title: f.posologie,
        "aria-label": tr("med.ajouter_frequent", { nom: f.nom }),
        onclick: () => { arr.push({ nom: f.nom, posologie: f.posologie }); draw(); } }, f.nom))] : []));
  };
  if (!locked) medicamentsFrequents().then((liste) => { frequents = liste; remplirFrequents(); });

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
        const habituel = frequents.find((f) => f.nom.toLocaleLowerCase() === nom.toLocaleLowerCase());
        arr.push({ nom, posologie: newMedPoso.trim() || (habituel ? habituel.posologie : "") });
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
      ), zoneFrequents);
      remplirFrequents();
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
    ? [...pdfs(), boutonRenouveler(c, msg),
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
        // Renouvellement (19.1) : un médicament sorti du registre depuis est signalé ici (pas de colonne des contrôles).
        manuel && !locked && warnList.length > 0 && h("div", { class: "alertes-manuel" },
          warnList.map((w) => h("div", { class: "note", role: "note" }, w))),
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

// Étape 19.1 : « Renouveler l'ordonnance » sur une consultation validée qui a des médicaments : un brouillon sans
// enregistrement reprend les mêmes médicaments et posologies, à relire et valider (rien n'est envoyé à l'IA).
function boutonRenouveler(c, msg) {
  if (c.status !== "validated" || !c.ordonnance.medicaments.length) return null;
  return h("button", { class: "btn ghost", type: "button", id: "c-renouveler", title: tr("consult.renouveler_aide"),
    onclick: async () => {
      try { location.hash = "#/c/" + (await api(`/consultations/${c.id}/renouveler`, { method: "POST" })).id; }
      catch (e) { flash(msg, e.message, "err"); }
    } }, tr("consult.renouveler"));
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
    verifier().catch(() => { bouton.disabled = false; });
  } }, "✉️ " + tr("envoi.envoyer_document"));
  // 19.3 : un envoi impossible se dit AVANT le clic (pas d'adresse, pas d'accord du patient, pas de ת״ז, pas de boîte
  // MedScribe) : bouton grisé et raison écrite, avec la même règle que l'envoi.
  const pourquoi = h("p", { class: "who", id: "c-envoi-pourquoi" });
  const verifier = async () => {
    const r = await api(`/consultations/${id}/envoi-possible`);
    bouton.disabled = !r.possible;
    pourquoi.textContent = r.raison || "";
  };
  verifier().catch(() => {}); // sans réponse : bouton laissé actif, l'envoi dira lui-même ce qui ne va pas
  dessiner().catch((e) => flash(msg, e.message, "err"));
  return h("section", { class: "envoi-patient" }, h("h3", { class: "section" }, tr("envoi.titre")),
    h("p", { class: "who" }, tr("envoi.aide")), h("div", { class: "row" }, genre, bouton), pourquoi, msg, liste);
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
