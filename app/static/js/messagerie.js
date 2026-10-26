"use strict";
// MedScribe — Messagerie : boîte MedScribe du médecin, lecture, rattachement, réponse, pièces jointes.

// ---------- Messagerie (étape 16.5d) ----------
// Boîte MedScribe du médecin : à gauche les dossiers et la liste, à droite l'e-mail ouvert (sur téléphone, l'un ou
// l'autre). Tout ce qui vient d'un expéditeur s'affiche en texte (jamais en HTML) et garde son propre sens d'écriture
// (dir="auto") ; les adresses restent de gauche à droite.
const DOSSIERS_MESSAGERIE = ["recus", "non_lus", "patients", "inconnus", "indesirables", "envoyes"];
const ETIQUETTES_DOSSIER = {
  recus: () => tr("messagerie.dossier_recus"), non_lus: () => tr("messagerie.dossier_non_lus"),
  patients: () => tr("messagerie.dossier_patients"), inconnus: () => tr("messagerie.dossier_inconnus"),
  indesirables: () => tr("messagerie.dossier_indesirables"), envoyes: () => tr("messagerie.dossier_envoyes"),
};
let messageMessagerie = null; // confirmation à montrer après le rechargement de l'écran : { texte, genre }

function texteAlerteCourriel(a) {
  if (a.code === "expediteur_non_verifie") return tr("messagerie.alerte_expediteur_non_verifie");
  if (a.code === "texte_coupe") return tr("messagerie.alerte_texte_coupe");
  if (a.code === "pieces_non_analysees") return tr("messagerie.alerte_pieces_non_analysees");
  if (a.code === "trop_de_pieces") return tr("messagerie.alerte_trop_de_pieces");
  if (a.code === "piece_refusee") return tr("messagerie.alerte_piece_refusee", { nom: a.nom || "" });
  return null;
}

// Pastille du menu : nombre d'e-mails non lus (cachée à zéro). Un confort : une erreur ne dérange pas.
async function majPastilleMessagerie() {
  const pastille = document.getElementById("pastille-messagerie");
  if (!pastille) return;
  try {
    const n = (await api("/messagerie?dossier=non_lus&limite=1")).compteurs.non_lus;
    pastille.textContent = n > 99 ? "99+" : String(n);
    pastille.hidden = n === 0;
  } catch { /* rien */ }
}

// « De : Nom (adresse) » : le nom suit son propre sens d'écriture, l'adresse reste de gauche à droite, même dans une
// phrase en hébreu ou en arabe. `modele` contient #NOM# à la place du nom.
function ligneAdresse(modele, nom, adresse) {
  const [avant, apres] = modele.split("#NOM#");
  return h("span", {}, avant, nom ? [h("bdi", {}, nom), " ("] : null, h("bdi", { dir: "ltr" }, adresse), nom ? ")" : null, apres);
}

const nomPatientCourriel = (p) => `${p.nom.toUpperCase()} ${p.prenom}`;

async function viewMessagerie(main) {
  const [, , dossierTexte, idTexte] = location.hash.split("/");
  const dossier = DOSSIERS_MESSAGERIE.includes(dossierTexte) ? dossierTexte : "recus";
  const ouvert = /^\d+$/.test(idTexte || "") ? +idTexte : null;
  const aller = (d, id) => { location.hash = "#/messagerie/" + d + (id ? "/" + id : ""); };
  // L'e-mail ouvert d'abord : l'ouvrir le marque lu, et les compteurs de la liste doivent déjà le savoir.
  let detail = null, erreurDetail = null;
  if (ouvert !== null) { try { detail = await api("/messagerie/" + ouvert); } catch (e) { erreurDetail = e; } }
  const [liste, adresse] = await Promise.all([api(`/messagerie?dossier=${dossier}&limite=50`), api("/messagerie/adresse")]);

  const nombres = { non_lus: liste.compteurs.non_lus, inconnus: liste.compteurs.inconnus, indesirables: liste.compteurs.indesirables };
  const onglets = h("div", { class: "tabs", role: "tablist", "aria-label": tr("messagerie.dossiers") },
    DOSSIERS_MESSAGERIE.map((d) => h("button", { type: "button", role: "tab", "aria-selected": String(d === dossier),
      onclick: () => aller(d) }, ETIQUETTES_DOSSIER[d](), nombres[d] ? h("span", { class: "nombre-dossier" }, nombres[d]) : null)));

  const ligne = (c) => {
    const envoye = c.sens === "envoye";
    const qui = envoye ? tr("messagerie.destinataire_ligne", { nom: c.destinataire || "" }) : (c.expediteur_nom || c.expediteur);
    return h("li", {}, h("button", { type: "button", class: "courriel-ligne" + (c.lu ? "" : " non-lu"),
      "aria-current": c.id === ouvert ? "true" : null, onclick: () => aller(dossier, c.id) },
      h("span", { class: "courriel-haut" }, h("span", { class: "courriel-qui", dir: "auto" }, qui),
        h("span", { class: "courriel-date" }, fmtDate(c.recu_le))),
      h("span", { class: "courriel-sujet", dir: "auto" }, (c.nb_pieces ? "📎 " : "") + (c.sujet || tr("messagerie.sans_objet"))),
      h("span", { class: "courriel-extrait", dir: "auto" }, c.extrait),
      c.patient ? h("span", { class: "badge" }, nomPatientCourriel(c.patient)) : null,
      envoye && c.envoi === "echec" ? h("span", { class: "badge envoi-echec" }, tr("envoi.etat_echec")) : null,
      c.lu ? null : h("span", { class: "visuel-cache" }, tr("messagerie.non_lu"))));
  };
  const items = h("ul", { class: "courriel-liste", "aria-label": tr("messagerie.liste") }, liste.courriels.map(ligne));
  const voirPlus = h("button", { class: "btn ghost small", type: "button", hidden: liste.total <= liste.courriels.length,
    onclick: async () => {
      const suite = await api(`/messagerie?dossier=${dossier}&limite=50&decalage=${items.children.length}`);
      items.append(...suite.courriels.map(ligne));
      voirPlus.hidden = items.children.length >= suite.total;
    } }, tr("messagerie.plus"));
  const vide = liste.courriels.length ? null : h("p", { class: "who" }, adresse.adresse ? tr("messagerie.vide")
    : [tr("messagerie.vide_adresse") + " ", h("a", { href: "#/reglages" }, tr("messagerie.choisir_adresse"))]);

  const volet = h("section", { class: "panel courriel-volet", "aria-live": "polite" });
  if (ouvert !== null) { // aucun message ouvert : la liste suffit (17.7b, plus de « Choisissez un message »)
    if (detail) afficherCourriel(volet, detail, dossier);
    else volet.append(h("p", { class: "msg err", role: "alert" }, erreurDetail.message));
  }
  // h() ignore les éléments absents (null) : un append() du navigateur écrirait « null » à l'écran.
  main.append(h("div", {}, enTete(tr("messagerie.page_titre"), adresse.adresse || tr("messagerie.aucune")),
    adresse.simulation || adresse.envoi_simulation ? h("p", { class: "who" }, [adresse.simulation ? tr("messagerie.simulation") : "",
      adresse.envoi_simulation ? tr("messagerie.simulation_envoi") : ""].filter(Boolean).join(" ")) : null,
    h("div", { class: "messagerie" + (ouvert === null ? "" : " ouvert") },
      h("div", { class: "messagerie-liste" }, onglets, vide, items, voirPlus), volet)));
}

function afficherCourriel(volet, c, dossier) {
  const retour = () => { location.hash = "#/messagerie/" + dossier; };
  const msg = h("p", { class: "msg", role: "status" });
  if (messageMessagerie) { flash(msg, messageMessagerie.texte, messageMessagerie.genre); messageMessagerie = null; }
  const recharger = (texte) => { if (texte) messageMessagerie = { texte, genre: "ok" }; route(); };
  const envoye = c.sens === "envoye";

  // Rattachement : un patient reconnu à son adresse, un choix dans une famille, ou une recherche.
  const rattacher = async (patient) => {
    try {
      await api(`/messagerie/${c.id}/patient`, { method: "PUT", json: { patient_id: patient ? patient.id : null } });
      recharger(patient ? tr("messagerie.rattache", { nom: nomPatientCourriel(patient) }) : tr("messagerie.detache"));
    } catch (e) { flash(msg, e.message, "err"); }
  };
  const resultats = h("ul", { class: "courriel-patients" });
  const proposer = (patients) => resultats.replaceChildren(...(patients.length ? patients.map((p) => h("li", {},
    h("button", { type: "button", class: "btn ghost small", onclick: () => rattacher(p) },
      tr("messagerie.rattacher_a", { nom: nomPatientCourriel(p) })))) : [h("li", { class: "who" }, tr("messagerie.aucun_patient_trouve"))]));
  if (c.patients_possibles.length) proposer(c.patients_possibles);
  let recherche = 0;
  const champ = h("input", { type: "search", "aria-label": tr("messagerie.chercher"), placeholder: tr("messagerie.chercher"),
    oninput: async () => {
      const mien = ++recherche;
      if (!champ.value.trim()) { resultats.replaceChildren(); return; }
      try {
        const patients = await api("/patients?limit=8&q=" + encodeURIComponent(champ.value.trim()));
        if (mien === recherche) proposer(patients);
      } catch (e) { flash(msg, e.message, "err"); }
    } });
  const ligneAlerte = (texte) => h("p", { class: "alerte-courriel", role: "note" }, texte);
  const alertes = c.alertes.map(texteAlerteCourriel).filter(Boolean).map(ligneAlerte);
  if (c.indesirable) alertes.unshift(ligneAlerte(tr("messagerie.indesirable")));

  const blocPatient = envoye ? null : h("div", { class: "courriel-patient" },
    c.patient
      ? h("p", {}, tr("messagerie.patient_ligne", { nom: nomPatientCourriel(c.patient) }), " ",
        h("button", { type: "button", class: "btn small", onclick: () => { location.hash = "#/p/" + c.patient.id; } }, tr("messagerie.ouvrir_dossier")), " ",
        h("button", { type: "button", class: "btn ghost small", onclick: () => rattacher(null) }, tr("messagerie.detacher")))
      : h("p", { class: "who" }, tr("messagerie.sans_patient")),
    c.indesirable ? null : h("details", { class: "courriel-rattacher", open: !c.patient && c.patients_possibles.length > 0 },
      h("summary", {}, tr("messagerie.rattacher_titre")),
      c.patients_possibles.length > 1 ? h("p", { class: "who" }, tr("messagerie.famille")) : null, champ, resultats));

  // Pièces jointes : téléchargées ; un PDF d'un e-mail rattaché peut devenir un document reçu (relu par le médecin).
  const blocPieces = c.pieces.length ? h("div", { class: "courriel-pieces" }, h("h3", {}, tr("messagerie.pieces")),
    h("ul", {}, c.pieces.map((p) => {
      const etat = h("span", { class: "who" });
      const verser = h("button", { type: "button", class: "btn ghost small", onclick: async () => {
        verser.disabled = true;
        flash(msg, tr("messagerie.vers_documents_en_cours"));
        try {
          await api(`/messagerie/${c.id}/pieces/${p.id}/document`, { method: "POST" });
          recharger(tr("messagerie.vers_documents_fait", { nom: nomPatientCourriel(c.patient) }));
        } catch (e) { verser.disabled = false; flash(msg, e.message, "err"); }
      } }, tr("messagerie.vers_documents"));
      if (p.fichier_id) etat.textContent = tr("messagerie.deja_ajoutee");
      else if (p.type_mime !== "application/pdf") etat.textContent = tr("messagerie.piece_image");
      else if (!c.patient) etat.textContent = tr("messagerie.piece_sans_patient");
      return h("li", {}, h("span", { class: "piece-nom", dir: "auto" }, "📎 " + p.nom),
        h("span", { class: "who" }, " " + tr("messagerie.taille", { ko: Math.max(1, Math.round(p.taille / 1024)).toLocaleString(formatLocal()) })), " ",
        h("button", { type: "button", class: "btn ghost small", onclick: async () => {
          try { download(await api(`/messagerie/${c.id}/pieces/${p.id}`, { blob: true }), p.nom); }
          catch (e) { flash(msg, e.message, "err"); }
        } }, tr("messagerie.telecharger")),
        !p.fichier_id && p.type_mime === "application/pdf" && c.patient ? [" ", verser] : null, etat.textContent ? [" ", etat] : null);
    }))) : null;

  // Réponse en texte, à l'expéditeur vérifié seulement.
  const peutRepondre = !envoye && c.expediteur_verifie && !c.indesirable;
  const texteReponse = h("textarea", { rows: 5, maxLength: 10000, dir: "auto", id: "texte-reponse", required: true });
  const formReponse = peutRepondre ? h("form", { class: "courriel-reponse", onsubmit: async (e) => {
    e.preventDefault();
    try {
      const r = await api(`/messagerie/${c.id}/reponse`, { method: "POST", json: { texte: texteReponse.value } });
      messageMessagerie = annonceEnvoi(r.envoi, tr("messagerie.reponse_envoyee"));
      route();
    } catch (err) { flash(msg, err.message, "err"); }
  } }, h("label", { for: "texte-reponse" }, tr("messagerie.reponse_label")), texteReponse,
    h("p", { class: "who" }, tr("messagerie.reponse_note")),
    h("button", { class: "btn", type: "submit" }, tr("messagerie.envoyer"))) : null;

  const reponses = c.reponses.length ? h("div", { class: "courriel-reponses" }, h("h3", {}, tr("messagerie.reponses_titre")),
    c.reponses.map((r) => h("article", { class: "courriel-envoye" },
      h("p", { class: "who" + (r.envoi === "echec" ? " envoi-echec" : "") },
        tr("messagerie.vous") + " · " + fmtDate(r.recu_le) + " · " + etatEnvoi(r.envoi)),
      h("p", { class: "courriel-texte", dir: "auto" }, r.extrait)))) : null;

  volet.replaceChildren(h("div", {},
    h("button", { type: "button", class: "btn ghost small messagerie-retour", onclick: retour }, tr("messagerie.retour")),
    h("h2", { class: "courriel-titre", dir: "auto" }, c.sujet || tr("messagerie.sans_objet")),
    h("p", { class: "who courriel-meta" },
      envoye ? ligneAdresse(tr("messagerie.destinataire_ligne", { nom: "#NOM#" }), null, c.destinataire || "")
        : ligneAdresse(tr("messagerie.expediteur_ligne", { nom: "#NOM#" }), c.expediteur_nom, c.expediteur),
      " · ", fmtDate(c.recu_le),
      envoye ? h("span", { class: c.envoi === "echec" ? "envoi-echec" : null },
        " · " + [genreEnvoi(c.genre), etatEnvoi(c.envoi)].filter(Boolean).join(" · ")) : null),
    alertes, blocPatient,
    h("div", { class: "courriel-texte", dir: "auto" }, c.texte),
    blocPieces, reponses,
    peutRepondre ? formReponse : (envoye ? null : h("p", { class: "who" }, tr("messagerie.pas_de_reponse"))),
    envoye ? null : h("button", { type: "button", class: "btn ghost small", onclick: async () => {
      try { await api(`/messagerie/${c.id}/non-lu`, { method: "POST" }); retour(); } catch (e) { flash(msg, e.message, "err"); }
    } }, tr("messagerie.marquer_non_lu")),
    msg));
}
