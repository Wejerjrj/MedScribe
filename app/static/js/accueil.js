"use strict";
// MedScribe — Accueil : rendez-vous du jour, tâches, date du jour.

// ---------- Accueil : les prochains rendez-vous (étape 9.2) ----------
// L'agenda suit le fuseau horaire de l'appareil du médecin : il est envoyé au serveur, qui calcule « aujourd'hui » /
// « demain » et renvoie les heures dans ce fuseau, avec leur décalage (« 2026-10-20T09:00:00+02:00 ») ; on lit donc
// l'heure et la date dans le texte. Les heures saisies partent en heure exacte (toISOString).
const FUSEAU_APPAREIL = Intl.DateTimeFormat().resolvedOptions().timeZone || "Europe/Paris";
const avecFuseau = (url) => url + (url.includes("?") ? "&" : "?") + "fuseau=" + encodeURIComponent(FUSEAU_APPAREIL);
const heureDe = (iso) => iso.slice(11, 16);
const jourDe = (iso) => iso.slice(0, 10);

function dansCombien(ms) {
  const min = Math.round(ms / 60000);
  if (min < 60) return tr("accueil.dans_minutes", { n: min });
  const hres = Math.floor(min / 60), reste = min % 60;
  return reste ? tr("accueil.dans_heures", { h: hres, min: String(reste).padStart(2, "0") })
    : tr("accueil.dans_heures_pile", { h: hres });
}

// Tâches et rappels (étape 10.9), à côté des rendez-vous : cochées, elles restent barrées jusqu'au lendemain.
// Étape 19.6 : chaque groupe de tâches en montre 5, le reste est replié (l'accueil reste calme avec 17 tâches).
const TACHES_VISIBLES = 5;

function groupeTaches(titre, liste, ligne, classe = "") {
  if (!liste.length) return null;
  const visibles = liste.slice(0, TACHES_VISIBLES), autres = liste.slice(TACHES_VISIBLES);
  return h("div", { class: "taches-groupe " + classe },
    h("h4", {}, `${titre} (${liste.length})`),
    h("ul", { class: "taches" }, visibles.map(ligne)),
    autres.length ? h("details", { class: "taches-autres" },
      h("summary", {}, tr("taches.voir_autres", { n: autres.length })),
      h("ul", { class: "taches" }, autres.map(ligne))) : null);
}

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
  // Groupes (19.6) : le jour est celui de l'appareil, le même que celui du serveur grâce à avecFuseau.
  const auj = new Date().toLocaleDateString("sv-SE");
  const aFaire = taches.filter((t) => !t.faite);
  const groupes = [
    groupeTaches(tr("taches.groupe_retard"), aFaire.filter((t) => t.en_retard), ligne, "retard"),
    groupeTaches(tr("taches.groupe_aujourdhui"), aFaire.filter((t) => !t.en_retard && t.echeance <= auj), ligne),
    groupeTaches(tr("taches.groupe_plus_tard"), aFaire.filter((t) => !t.en_retard && t.echeance > auj), ligne),
    groupeTaches(tr("taches.groupe_faites"), taches.filter((t) => t.faite), ligne, "faites"),
  ].filter(Boolean);
  return h("section", { class: "panel taches-panel" },
    h("div", { class: "rdv-tete" }, h("div", {}, h("h3", {}, tr("taches.titre")),
      h("p", { class: "who" }, restantes ? tr("taches.a_faire", { n: restantes }) : tr("taches.rien")))),
    taches.length ? groupes : h("p", { class: "who" }, tr("taches.aide")),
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
  const [p, taches, demandes] = await Promise.all([api(avecFuseau("/rdv/prochains")), api(avecFuseau("/taches")),
    api("/espace/demandes")]);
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
    ...[panneauDemandesAccueil(demandes)].filter(Boolean), // append(null) écrirait « null » dans la page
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
