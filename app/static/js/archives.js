"use strict";
// MedScribe — Espace « Archives » : lecture seule, restauration, Zikaron, export d'un dossier.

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
