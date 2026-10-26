"use strict";
// MedScribe — Documents reçus (relecture, validation) et messages de résultats au patient.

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
