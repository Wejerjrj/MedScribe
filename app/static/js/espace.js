"use strict";
// Espace patient, côté médecin (étape 17.9e) : inviter le patient, voir son état, fermer son accès, changer son adresse,
// lire ses messages et ce que Jarvis lui a expliqué. Page de la fiche : #/p/<id>/espace.

// Ce que le serveur renvoie quand un canal est impossible : la CLÉ du texte (« serveur.sms_sans_accord »...). Chaque clé est
// écrite en toutes lettres (les traductions ne se calculent jamais).
function raisonCanal(cle) {
  const raisons = {
    "serveur.sms_sans_accord": () => tr("serveur.sms_sans_accord"),
    "serveur.sms_numero_invalide": () => tr("serveur.sms_numero_invalide"),
    "serveur.courriel_sans_adresse": () => tr("serveur.courriel_sans_adresse"),
    "serveur.courriel_sans_accord": () => tr("serveur.courriel_sans_accord"),
    "serveur.pas_d_adresse": () => tr("serveur.pas_d_adresse"),
  };
  return raisons[cle] ? raisons[cle]() : tr("espacemed.raison_inconnue");
}

function statutEspace(e) {
  const noms = {
    invite: tr("espacemed.statut_invite"), actif: tr("espacemed.statut_actif"),
    bloque: tr("espacemed.statut_bloque"), revoque: tr("espacemed.statut_revoque"),
  };
  return e.statut ? noms[e.statut] : tr("espacemed.statut_jamais");
}

function panneauAccesPatient(p, e, apres) {
  const msg = h("p", { class: "msg", role: "status" });
  const jamais = !e.statut;
  const fermable = e.statut && e.statut !== "revoque";
  const faire = async (chemin, corps, ok) => {
    try {
      await api(`/patients/${p.id}/espace/${chemin}`, { method: "POST", json: corps });
      flash(msg, ok, "ok");
      await apres();
    } catch (err) { flash(msg, err.message, "err"); }
  };
  const bouton = (canal, libelle) => {
    const raison = e.canaux[canal];
    const b = h("button", { class: "btn" + (jamais ? "" : " ghost"), type: "button", id: "espace-" + canal, disabled: !!raison || !p.numero_identite,
      onclick: () => faire("invitation", { canal }, tr("espacemed.invitation_ok")) }, libelle);
    return h("div", { class: "espace-canal" }, b, raison ? h("p", { class: "who" }, tr("espacemed.indisponible", { raison: raisonCanal(raison) })) : null);
  };
  const adresse = e.lien ? h("input", { type: "text", id: "espace-adresse", readOnly: true, dir: "ltr", value: e.lien }) : null;
  const copier = e.lien ? h("button", { class: "btn ghost small", type: "button", onclick: async () => {
    try { await navigator.clipboard.writeText(e.lien); flash(msg, tr("espacemed.copie"), "ok"); } catch { adresse.select(); }
  } }, tr("espacemed.copier")) : null;
  return h("section", { class: "panel" },
    h("h3", {}, tr("espacemed.titre")),
    h("p", { class: "who" }, tr("espacemed.intro")),
    h("p", {}, h("span", { class: "tag " + (e.statut || "") }, statutEspace(e))),
    e.invite_le ? h("p", { class: "who" }, tr("espacemed.invite_le", { date: fmtDate(e.invite_le),
      canal: e.invite_canal === "email" ? tr("espacemed.par_email") : tr("espacemed.par_sms") })) : null,
    e.statut ? h("p", { class: "who" }, e.connexions ? tr("espacemed.connexions", { n: e.connexions, date: fmtDate(e.derniere_connexion) })
      : tr("espacemed.statut_invite")) : null,
    !p.numero_identite ? h("p", { class: "msg err", role: "note" }, tr("serveur.espace_sans_identite")) : null,
    h("div", { class: "row" }, bouton("sms", jamais ? tr("espacemed.inviter_sms") : tr("espacemed.renvoyer_sms")),
      bouton("email", jamais ? tr("espacemed.inviter_email") : tr("espacemed.renvoyer_email"))),
    e.statut === "revoque" || e.statut === "bloque" ? h("p", { class: "who" }, tr("espacemed.rouvre_aide")) : null,
    e.lien ? [h("label", { for: "espace-adresse" }, tr("espacemed.adresse")), h("div", { class: "row" }, adresse, copier),
      h("p", { class: "who" }, tr("espacemed.adresse_aide"))] : null,
    h("div", { class: "row" },
      fermable ? h("button", { class: "btn danger small", type: "button", id: "espace-fermer", onclick: () => {
        if (confirm(tr("espacemed.fermer_confirmer"))) faire("revoquer", undefined, tr("espacemed.ferme_ok"));
      } }, tr("espacemed.fermer")) : null,
      e.statut && e.statut !== "revoque" ? h("button", { class: "btn ghost small", type: "button", id: "espace-nouveau-lien", onclick: () => {
        if (confirm(tr("espacemed.nouveau_lien_confirmer"))) faire("nouveau-lien", { canal: e.invite_canal || "sms" }, tr("espacemed.nouveau_lien_ok"));
      } }, tr("espacemed.nouveau_lien")) : null),
    msg);
}

function panneauDemandesPatient(demandes, apres) {
  const msg = h("p", { class: "msg", role: "status" });
  const GENRES = { modification: tr("espacemed.genre_modification"), question: tr("espacemed.genre_question"), autre: tr("espacemed.genre_autre") };
  const SECTIONS = {
    identite: tr("espacemed.section_identite"), dossier: tr("espacemed.section_dossier"),
    consultation: tr("espacemed.section_consultation"), ordonnance: tr("espacemed.section_ordonnance"),
    document: tr("espacemed.section_document"), rendez_vous: tr("espacemed.section_rendez_vous"), autre: tr("espacemed.section_autre"),
  };
  const STATUTS = { envoyee: tr("espacemed.demande_nouvelle"), lue: tr("espacemed.demande_lue"), traitee: tr("espacemed.demande_traitee") };
  const agir = async (d, action) => {
    try { await api(`/demandes-patient/${d.id}/${action}`, { method: "POST" }); await apres(); }
    catch (err) { flash(msg, err.message, "err"); }
  };
  return h("section", { class: "panel" }, h("h3", {}, tr("espacemed.demandes_titre")),
    demandes.length ? h("ul", { class: "espace-liste" }, demandes.map((d) => h("li", { class: "espace-demande " + d.statut },
      h("div", { class: "row" }, h("strong", {}, GENRES[d.genre] || d.genre), h("span", { class: "tag " + d.statut }, STATUTS[d.statut]),
        h("span", { class: "who" }, fmtDate(d.created_at))),
      d.section ? h("p", { class: "who" }, tr("espacemed.concerne", { section: SECTIONS[d.section] || d.section })) : null,
      h("p", { class: "espace-texte", dir: "auto" }, d.texte),
      d.statut === "traitee" ? null : h("div", { class: "row" },
        d.statut === "envoyee" ? h("button", { class: "btn ghost small", type: "button", onclick: () => agir(d, "lue") }, tr("espacemed.marquer_lue")) : null,
        h("button", { class: "btn small", type: "button", onclick: () => agir(d, "traitee") }, tr("espacemed.marquer_traitee")))))
    ) : h("p", { class: "who" }, tr("espacemed.demandes_vide")), msg);
}

function panneauEchangesPatient(echanges) {
  return h("section", { class: "panel" }, h("h3", {}, tr("espacemed.echanges_titre")),
    h("p", { class: "who" }, tr("espacemed.echanges_aide")),
    echanges.length ? h("ul", { class: "espace-liste" }, [...echanges].reverse().map((x) => h("li", { class: "espace-echange" },
      h("p", { class: "who" }, fmtDate(x.created_at)),
      h("p", { class: "espace-texte", dir: "auto" }, h("strong", {}, tr("espacemed.question") + " : "), x.question),
      h("p", { class: "espace-texte", dir: "auto" }, h("strong", {}, tr("espacemed.reponse") + " : "), x.reponse))))
      : h("p", { class: "who" }, tr("espacemed.echanges_vide")));
}

async function viewEspacePatient(main, id) {
  const [p, e, demandes, echanges] = await Promise.all([api("/patients/" + id), api(`/patients/${id}/espace`),
    api(`/patients/${id}/espace/demandes`), api(`/patients/${id}/espace/echanges`)]);
  const apres = () => route();
  main.append(enTete(tr("espacemed.titre"), `${p.prenom} ${p.nom.toUpperCase()}`, retourFiche(id)),
    ...(e.actif ? [panneauAccesPatient(p, e, apres), panneauDemandesPatient(demandes, apres), panneauEchangesPatient(echanges)]
      : [h("section", { class: "panel" }, h("p", { class: "who" }, tr("espacemed.eteint")))]));
  return id;
}

// Accueil : les messages de patients à traiter (sans leur texte : il se lit dans l'espace du patient).
function panneauDemandesAccueil(demandes) {
  if (!demandes.length) return null;
  const GENRES = { modification: tr("espacemed.genre_modification"), question: tr("espacemed.genre_question"), autre: tr("espacemed.genre_autre") };
  return h("section", { class: "panel demandes-accueil" }, h("h3", {}, tr("espacemed.accueil_titre")),
    h("ul", { class: "espace-liste" }, demandes.map((d) => h("li", {},
      h("button", { class: "frise-ouvrir", type: "button", onclick: () => { location.hash = `#/p/${d.patient_id}/espace`; } },
        h("span", { class: "frise-txt" }, h("strong", {}, isoler(d.patient)),
          h("span", {}, GENRES[d.genre] || d.genre, " · ", fmtDate(d.created_at))),
        d.lue ? null : h("span", { class: "badge suivant" }, tr("espacemed.demande_nouvelle")))))));
}
