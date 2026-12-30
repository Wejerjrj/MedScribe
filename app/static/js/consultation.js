"use strict";
// MedScribe — Consultation: draft, prescription, validation, PDF, additions, corrections, sending to the patient.

// ---------- Consultation file ----------

function textField(label, obj, key, locked, id) {
  const el = h("textarea", { value: obj[key], disabled: locked, oninput: (e) => { obj[key] = e.target.value; } });
  
  // Copilot listener
  onCopilot((e) => {
    if (locked) return;
    const { action, payload } = e.detail;
    if (action === "ecrire_recommandations" && key === "recommandations_generales") { // step 10.3
      obj[key] = payload.texte;
      el.value = payload.texte;
      surligner(el);
      return;
    }
    if (action === "modifier_diagnostic" && key === "diagnostic_presume") {
      obj[key] = payload.nouveau_diagnostic; // Update the data
      el.value = payload.nouveau_diagnostic; // Update the view
      surligner(el);
    }
  });

  return field(label, el, id);
}

// Weight and height measured during the consultation (step 13.1f2b): at validation, the server puts them into the
// patient's record (owner's choice); the doctor can correct or clear them before.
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

// Message after validation: what the server changed in the record (weight, height: step 13.1f2b).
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

  // Copilot listener
  onCopilot((e) => {
    if (locked) return;
    const { action, payload } = e.detail;
    if (action === "modifier_examens" && id === "c-exam") { // step 10.3
      for (const r of payload.retires || []) { const i = arr.indexOf(r); if (i >= 0) arr.splice(i, 1); }
      arr.push(...(payload.ajoutes || []));
      draw();
      const champs = box.querySelectorAll(".item input");
      (payload.ajoutes || []).forEach((_, k) => surligner(champs[champs.length - 1 - k]));
      return;
    }
    // Finding dictated to Jarvis (step 13.1f2b3): shown the same way as an added symptom.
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

// Step 19.2: the drugs the doctor prescribes most (their validated prescriptions), with their usual dosage.
async function medicamentsFrequents() {
  try { return (await api("/medicaments/frequents")).medicaments; } catch { return []; } // suggestion only
}

function medsField(arr, locked) {
  const box = h("div", { id: "meds-container" });
  let newMedNom = "";
  let newMedPoso = "";
  let timeoutId = null;
  const listId = "datalist-medicaments";
  // 19.2: one click adds the drug with the usual dosage (editable afterwards, like any line).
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
            if (newMedNom.trim().length < 2) return; // added (field cleared) before the end of the wait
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

      // 18.3: a name chosen from the list keeps its registry label; otherwise the server judges the typed name with the
      // same rule as the draft's warnings (“acamol”, “Acamol 500 mg” accepted as they are; “Doliprane” refused with its
      // molecule). Enter in either field = “Add”.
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

// Copilot listener (Prescription)
  onCopilot((e) => {
    if (locked) return;
    const { action, payload } = e.detail;
    if (action === "retirer_medicament" || action === "modifier_medicament") { // step 10.3
      const i = arr.findIndex((m) => m.nom === (action === "retirer_medicament" ? payload.nom : payload.ancien));
      if (i < 0) return;
      if (action === "retirer_medicament") arr.splice(i, 1); else arr[i] = { nom: payload.nom, posologie: payload.posologie };
      draw();
      if (action === "modifier_medicament") setTimeout(() => surligner(box.querySelectorAll(".item")[i]), 50);
      return;
    }
    if (action === "ajouter_medicament") {
      // 1. Add the data to the JavaScript list
      arr.push({ nom: payload.nom, posologie: payload.posologie });
      // 2. Redraw the whole interface
      draw();
      
      // 3. Make the new item flash in yellow
      setTimeout(() => {
        const items = box.querySelectorAll('.item');
        if (items.length > 1) { 
          surligner(items[items.length - 2]); // -2 because the last one is the manual add bar
        }
      }, 50);
    }
  });

  return h("div", {}, h("label", {}, tr("med.titre")), box);
}

// Validated consultation: the text stays locked, dated additions are added to it (test result, phone call...). An
// addition can be neither edited nor deleted: a mistake is corrected by a new addition. `lectureSeule`: “Archives”
// space (step 12.13), the additions are read without adding any.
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

// A list missing from the answer (server from an older version than the interface: step 11.1) becomes an empty list
// instead of crashing the screen (“Cannot read properties of undefined (reading 'length')”).
function normaliserConsultation(c) {
  c.compte_rendu = c.compte_rendu || {};
  c.ordonnance = c.ordonnance || {};
  c.warnings = c.warnings || [];
  c.complements = c.complements || [];
  c.versions = c.versions || [];
  c.compte_rendu.symptomes = c.compte_rendu.symptomes || [];
  c.compte_rendu.examen_clinique = c.compte_rendu.examen_clinique || []; // step 13.1f2b: missing before
  c.compte_rendu.mesures = c.compte_rendu.mesures || { poids_kg: null, taille_cm: null };
  c.ordonnance.medicaments = c.ordonnance.medicaments || [];
  c.ordonnance.examens_a_realiser = c.ordonnance.examens_a_realiser || [];
  return c;
}

// `modification` (step 12.5): VALIDATED consultation reopened for a correction (#/c/<id>/modifier); the current version
// goes into the history, nothing is lost. `archive` (step 12.13): the same page read-only, in the “Archives” space
// (#/archives/c/<id>): PDF, consent, and “Restore” instead of “Edit”.
async function viewConsultation(main, id, modification = false, archive = false) {
  let c = normaliserConsultation(await api((archive ? "/archives/consultations/" : "/consultations/") + id));

  if (c.status === "processing") {
    // Live listening not finished (13.1c2): recorded elsewhere or cut off; it can be resumed from the file.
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
    // Live listening (13.1c2): the audio is kept; we restart the writing (or resume from the file) instead of offering
    // to delete everything.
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
  // Consultation without recording (step 12.4): the doctor writes their notes themselves; the AI wrote nothing.
  const manuel = c.source === "manuel";
  const notes = manuel ? h("textarea", { id: "c-notes", rows: 6, maxLength: 50000, dir: "auto", readOnly: locked,
    value: c.transcription || "" }) : null;
  // Correction (12.5): the transcript of a recorded consultation too (“the AI misheard”), and the reason.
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
  // Archives: only a consultation archived ON ITS OWN is restored alone; that of a patient who left comes back with
  // them.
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
           annonceValidation = annonceDossier(r.dossier_mis_a_jour || []); // shown by the redrawn page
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
    // Manual consultation (17.4): no “AI checks” column, the AI neither wrote nor checked anything.
    h("div", { class: "sheet" + (manuel ? " seule" : "") },
      h("article", { class: "paper" },
        h("div", { class: "page-head" },
          h("div", {}, h("h1", {}, tr("consult.titre", { date: fmtDate(c.created_at) })),
            // Step 11.9: language spoken during the consultation (the report is written in the doctor's).
            c.langue_source && h("p", { class: "who" }, tr("consult.langue_parlee", { langue: nomLangue(c.langue_source) })),
            archive && h("p", { class: "who" }, tr("archives.consultation_de", { patient: isoler(c.patient) }) + " · "
              + (c.archived_at ? tr("archives.archivee_le", { date: fmtDate(c.archived_at) }) : tr("archives.avec_patient"))),
            c.modifiee_le && h("p", { class: "who" }, tr("consult.modifiee_le", { date: fmtDate(c.modifiee_le) })),
            corrige && h("p", { class: "note" }, tr("consult.modification_aide"))),
          h("div", { class: "row" },
            // Step 11.4: PDF of the consent collected at the start (missing for older consultations).
            // Manual consultation: no consent (the older ones have a PDF of the reason, in the archives).
            c.consentement_id && !manuel && h("button", { class: "btn ghost small", type: "button", id: "c-consentement",
              title: tr("consult.consentement_titre"), "aria-label": tr("consult.consentement_ouvrir"),
              onclick: () => ouvrirPdf(`${archive ? "/archives" : ""}/fichiers/${c.consentement_id}`, `consentement_${id}.pdf`)
                .catch((e) => flash(msg, e.message, "err")) },
              tr("consult.consentement")),
            h("span", { class: "tag " + c.status }, c.status === "validated" ? tr("consult.validee_le", { date: fmtDate(c.validated_at) })
              : tr("consult.a_relire")))),
        corrige && field(tr("consult.raison_modification"), raison, "c-raison"),
        manuel && field(tr("consult.notes"), notes, "c-notes"),
        // Renewal (19.1): a drug that has left the registry since is flagged here (no checks column).
        manuel && !locked && warnList.length > 0 && h("div", { class: "alertes-manuel" },
          warnList.map((w) => h("div", { class: "note", role: "note" }, w))),
        h("h3", { class: "section" }, tr("consult.compte_rendu")),
        textField(tr("consult.motif"), cr, "motif_consultation", locked, "c-motif"),
        // Old field (reports from before step 7.2): shown only if it exists; the patient record replaces it.
        cr.historique_medical && textField(tr("consult.ancien_antecedents"), cr, "historique_medical", locked, "c-hist"),
        listField(tr("consult.symptomes"), cr.symptomes, locked, "c-sympt"),
        // Locked without an examination (consultations from before step 13.1f2b): no empty section.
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
        // dir=“auto”: the transcript keeps the direction of its language (French in a Hebrew page...).
        transcriptionCorrigee && field(tr("consult.transcription"), transcriptionCorrigee, "c-transcription"),
        historiqueVersions(c),
        !manuel && !corrige && c.transcription && h("details", {}, h("summary", {}, tr("consult.transcription")),
          h("div", { class: "transcript", dir: "auto" }, c.transcription)),
        // Sticky action bar (step 8.1): always visible while reviewing a long report.
        h("div", { class: "barre-actions" }, h("div", { class: "row" }, buttons, !corrige && !archive && h("button", { class: "btn danger", onclick: async () => {
          // Validated = medical record: archived (kept, can be restored). Draft: deleted permanently.
          if (!confirm(locked ? tr("consult.archiver_confirmation") : tr("consult.supprimer_brouillon"))) return;
          try { await api("/consultations/" + id, { method: "DELETE" }); location.hash = "#/p/" + c.patient_id; }
          catch (e) { flash(msg, e.message, "err"); }
        } }, locked ? tr("consult.archiver") : tr("commun.supprimer"))), msg)),
      !manuel && h("aside", { class: "margin", "aria-label": tr("consult.controles") },
        h("h3", {}, tr("consult.controles")),
        warnings, h("p", { class: "who" }, tr("consult.genere_par")))));

  return c.patient_id;
}

// Step 19.1: “Renew the prescription” on a validated consultation that has drugs: a draft without recording takes the
// same drugs and dosages, to be reviewed and validated (nothing is sent to the AI).
function boutonRenouveler(c, msg) {
  if (c.status !== "validated" || !c.ordonnance.medicaments.length) return null;
  return h("button", { class: "btn ghost", type: "button", id: "c-renouveler", title: tr("consult.renouveler_aide"),
    onclick: async () => {
      try { location.hash = "#/c/" + (await api(`/consultations/${c.id}/renouveler`, { method: "POST" })).id; }
      catch (e) { flash(msg, e.message, "err"); }
    } }, tr("consult.renouveler"));
}

// Step 16.5e3: the PDF goes to the patient through a secure link (they type their ת״ז; 14 days, 5 tries, can be
// revoked), never as an attachment. List of the links already sent for this consultation: status, openings, revocation.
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
  // 19.3: an impossible sending is stated BEFORE the click (no address, no patient consent, no ת״ז, no MedScribe
  // mailbox): button greyed out and reason written, with the same rule as the sending.
  const pourquoi = h("p", { class: "who", id: "c-envoi-pourquoi" });
  const verifier = async () => {
    const r = await api(`/consultations/${id}/envoi-possible`);
    bouton.disabled = !r.possible;
    pourquoi.textContent = r.raison || "";
  };
  verifier().catch(() => {}); // no answer: button left active, the sending will say itself what is wrong
  dessiner().catch((e) => flash(msg, e.message, "err"));
  return h("section", { class: "envoi-patient" }, h("h3", { class: "section" }, tr("envoi.titre")),
    h("p", { class: "who" }, tr("envoi.aide")), h("div", { class: "row" }, genre, bouton), pourquoi, msg, liste);
}

// Replaced versions of a consultation corrected after validation (step 12.5), most recent first: what was written
// before each correction, with the date and the reason. Read-only.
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
