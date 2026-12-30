"use strict";
// MedScribe — “Archives” space: read-only, restore, Zikaron, export of a record.

// ---------- “Archives” space (step 12.13, owner's remark R4) ----------
// What has left the active practice: patients who left and consultations archived on their own. Everything can be read
// without unarchiving, nothing can be changed; either a patient OR a consultation can be restored. Light brown look
// (set by route()), Jarvis hidden (it has no access). #/archives, #/archives/p/<id>, #/archives/c/<id>.
async function viewArchives(main, sous, id) {
  const couleurs = api("/couleurs").then((t) => t.archives).catch(() => null); // without them, the page stays readable
  main.append(h("div", { class: "bandeau-archives", role: "note" },
    h("span", {}, "🗄️ " + tr("archives.lecture_seule")),
    h("button", { class: "btn ghost small", type: "button", onclick: () => { location.hash = "#/"; } },
      tr("archives.quitter"))));
  document.body.append(robotZikaron()); // outside the page (like Jarvis): always at the bottom of the screen
  if (sous === "p") await archivePatient(main, +id);
  else if (sous === "c") await viewConsultation(main, +id, false, true);
  else {
    const a = await api("/archives");
    const msg = h("p", { class: "msg", role: "status" });
    // Filter without accents or capitals, on what is written on screen (name, reason, dates).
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
      resultats.hidden = !mots.length; // the archives list only shows once something is typed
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

// Zikaron (step 12.14): the archives agent, at the top of their home page. It searches, reads and opens; to restore, it
// suggests and only the doctor's “Confirm” click calls the usual route. The conversation survives navigation within the
// archives and is erased when leaving them (`route()`).
const zikaronEtat = { echanges: [], resultats: [], ouvert: false };
const NOTES_ZIKARON = {
  restaure: (element) => `Restauration de « ${element} » confirmée par le médecin : sorti des archives.`,
  conserve: (element) => `Restauration de « ${element} » refusée par le médecin : resté aux archives.`,
};

// Zikaron (step 16.3): floating robot at the bottom right of every archives page, a different head from Jarvis and no
// link with it. A click opens / closes its window; the open state survives navigation between the archives pages.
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
    // Answer in the direction of the interface's language (12.15b: a Latin name at the start no longer flips it).
    fil.append(h("div", { class: "zikaron-bulle " + role, dir: role === "user" ? "auto" : sensDe(langue),
      lang: role === "user" ? null : langue },
      role === "ai" ? richText(texte) : texte)); // only Zikaron is formatted; the doctor's text stays raw
  };
  // Items found by the last search: taken from the tool's result (server), never from the AI's text.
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
    })));  // small screen: the window closes to show the opened page
  };
  const noter = (role, texte, affiche = texte) => {
    zikaronEtat.echanges.push({ role, content: texte, affiche }); // content: for Zikaron; affiche: on screen
    bulle(role === "user" ? "user" : "ai", affiche);
  };
  // Suggested restore: nothing changes without the doctor's click (`restore` routes, logged).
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
        if (type === "patient") loadPatients(); // the record comes back into the patients menu
        route(); // the item leaves the archives list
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
      // Page asked of Zikaron: address built by the server, checked again here (archives only).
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

// File of a patient who left, read-only: medical record, consultations (even archived on their own), PDF.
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
      // Contact details, ת״ז and health fund: the same lines as on the file (17.3), under the archiving date.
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

// Full export of a record as JSON (legal requests: right of access, portability, court): moved to the archives at the
// owner's request (12.6). Active OR archived patient.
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
      if (mien !== seq) return; // a more recent search was started in the meantime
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
