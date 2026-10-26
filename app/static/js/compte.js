"use strict";
// MedScribe — Mon compte : profil professionnel, signature, préférences de rédaction, mot de passe.

// Informations professionnelles du médecin (en-tête des PDF, documents de Jarvis) : inscription et « Mon compte ».
function champsProfil(d) {
  const input = (props, valeur) => h("input", { type: "text", value: valeur || "", ...props });
  const inputs = {
    full_name: input({ autocomplete: "name", required: true, maxLength: 120 }, d.full_name),
    specialty: input({ required: true, maxLength: 80 }, d.specialty || tr("profil.specialite_defaut")),
    adresse_cabinet: input({ autocomplete: "street-address", required: true, maxLength: 300 }, d.adresse_cabinet),
    // Code postal israélien (מיקוד) : 7 chiffres.
    code_postal: input({ autocomplete: "postal-code", inputMode: "numeric", required: true, pattern: "[0-9]{7}",
      maxLength: 7, title: tr("profil.code_postal_aide") }, d.code_postal),
    ville: input({ autocomplete: "address-level2", required: true, maxLength: 100 }, d.ville),
    // Licence du ministère de la Santé (מ.ר., étape 12.9) : seul identifiant du médecin (13.5b).
    numero_licence: input({ pattern: "([0-9]{1,2}-)?[0-9]{4,7}", maxLength: 10, title: tr("profil.licence_aide") },
      d.numero_licence),
  };
  const tel = champTelephone("pf-tel", d.telephone_infos, d.telephone, { required: true });
  const valeurs = () => ({
    ...Object.fromEntries(Object.entries(inputs).map(([k, el]) => [k, el.value.trim() || null])), ...tel.valeurs() });
  const champs = h("div", {},
    h("div", { class: "grid2" }, field(tr("profil.nom"), inputs.full_name, "pf-nom"),
      field(tr("profil.specialite"), inputs.specialty, "pf-spec")),
    field(tr("profil.adresse"), inputs.adresse_cabinet, "pf-adresse"),
    h("div", { class: "grid2" }, field(tr("profil.code_postal"), inputs.code_postal, "pf-cp"),
      field(tr("profil.ville"), inputs.ville, "pf-ville")),
    h("div", {}, h("label", { for: "pf-tel" }, tr("profil.telephone")), tel.el),
    field(tr("profil.licence"), inputs.numero_licence, "pf-licence"));
  return { champs, valeurs };
}

function profilPanel() {
  const profil = champsProfil(me);
  const msg = h("p", { class: "msg", role: "alert" });
  return h("section", { class: "panel", id: "profil" },
    h("h3", {}, tr("compte.profil_titre")),
    h("p", { class: "who" }, tr("compte.profil_aide")),
    h("form", { onsubmit: async (e) => {
      e.preventDefault();
      try {
        me = await api("/auth/profil", { method: "PUT", json: profil.valeurs() });
        carteMedecin(); // nom et spécialité du menu du compte
        flash(msg, tr("compte.profil_enregistre"), "ok");
      } catch (err) { flash(msg, err.message, "err"); }
    } }, profil.champs, msg, h("button", { class: "btn", type: "submit" }, tr("compte.profil_enregistrer"))));
}

// Signature du médecin (étape 12.7) : dessinée dans le cadre (souris, doigt, stylet) ou prise en photo sur une feuille
// blanche ; le serveur ne garde que l'encre (app/signatures.py) et l'appose sur ses PDF. `apres` : appelée après un
// enregistrement (page qui suit l'inscription).
function panneauSignature(apres) {
  const msg = h("p", { class: "msg", role: "alert" });
  const actuelle = h("div", { class: "signature-actuelle" });
  // Signature déjà enregistrée : elle est montrée, et le cadre de dessin n'apparaît qu'au clic sur « Changer ».
  const montrer = async () => {
    let image = null;
    try { image = me.a_signature ? (await api("/auth/signature")).signature : null; } catch { image = null; }
    editeur.hidden = Boolean(image);
    const changer = h("button", { class: "btn ghost small", type: "button", onclick: () => { editeur.hidden = false; changer.hidden = true; } },
      tr("signature.changer"));
    actuelle.replaceChildren(image
      ? h("div", {}, h("p", { class: "who" }, tr("signature.actuelle")),
          h("img", { class: "signature-image", src: image, alt: tr("signature.titre") }),
          h("div", { class: "row" }, changer,
            h("button", { class: "btn ghost small", type: "button", onclick: async () => {
              try { me = await api("/auth/signature", { method: "DELETE" }); await montrer(); flash(msg, tr("signature.supprimee"), "ok"); }
              catch (e) { flash(msg, e.message, "err"); }
            } }, tr("signature.supprimer"))))
      : h("p", { class: "who" }, tr("signature.aucune")));
  };

  // Cadre de dessin : 900 x 300 points, affiché à la largeur de l'écran ; les positions sont ramenées à ces points.
  const toile = h("canvas", { class: "signature-toile", width: 900, height: 300, role: "img", "aria-label": tr("signature.zone") });
  const ctx = toile.getContext("2d");
  let trace = false, crayon = null;
  const point = (e) => {
    const r = toile.getBoundingClientRect();
    return [(e.clientX - r.left) * toile.width / r.width, (e.clientY - r.top) * toile.height / r.height];
  };
  toile.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    toile.setPointerCapture(e.pointerId);
    crayon = e.pointerId; trace = true;
    Object.assign(ctx, { lineWidth: 5, lineCap: "round", lineJoin: "round", strokeStyle: getComputedStyle(toile).color });
    const [x, y] = point(e);
    ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + 0.1, y); ctx.stroke(); // un simple point (accent, i) se voit
  });
  toile.addEventListener("pointermove", (e) => {
    if (e.pointerId !== crayon) return;
    const fins = (e.getCoalescedEvents && e.getCoalescedEvents()) || []; // tous les points du geste : trait lisse
    for (const ev of fins.length ? fins : [e]) { const [x, y] = point(ev); ctx.lineTo(x, y); }
    ctx.stroke();
    const [x, y] = point(e);
    ctx.beginPath(); ctx.moveTo(x, y);
  });
  const lever = (e) => { if (e.pointerId === crayon) crayon = null; };
  toile.addEventListener("pointerup", lever);
  toile.addEventListener("pointercancel", lever);
  const effacer = () => { ctx.clearRect(0, 0, toile.width, toile.height); trace = false; };

  const envoyer = async (image, nom) => {
    if (image.size > 5 * 1024 * 1024) { flash(msg, tr("compte.photo_lourde"), "err"); return; }
    const fd = new FormData(); fd.append("signature", image, nom);
    try {
      me = await api("/auth/signature", { method: "PUT", form: fd });
      effacer(); await montrer();
      flash(msg, tr("signature.enregistree"), "ok");
      if (apres) apres();
    } catch (e) { flash(msg, e.message, "err"); }
  };
  const fichier = h("input", { type: "file", accept: "image/jpeg,image/png,image/webp", hidden: true });
  fichier.addEventListener("change", () => { const f = fichier.files[0]; fichier.value = ""; if (f) envoyer(f, f.name); });

  const editeur = h("div", { class: "signature-editeur" },
    h("p", { class: "who" }, tr("signature.aide")),
    toile,
    h("div", { class: "row" },
      h("button", { class: "btn", type: "button", onclick: () => {
        if (!trace) { flash(msg, tr("signature.vide_dessin"), "err"); return; }
        toile.toBlob((image) => envoyer(image, "signature.png"), "image/png");
      } }, tr("signature.enregistrer")),
      h("button", { class: "btn ghost", type: "button", onclick: () => { effacer(); flash(msg, ""); } }, tr("signature.effacer")),
      h("button", { class: "btn ghost", type: "button", onclick: () => fichier.click() }, tr("signature.photo")),
      fichier),
    h("p", { class: "who" }, tr("signature.photo_aide")));
  montrer();
  return h("section", { class: "panel", id: "signature" },
    h("h3", {}, tr("signature.panneau")),
    actuelle, editeur,
    h("p", { class: "who" }, tr("signature.securite")),
    msg);
}

// Page qui suit l'inscription (étape 12.7) : la signature est demandée tout de suite, « Plus tard » possible.
function viewSignature(main) {
  const suite = h("button", { class: "btn ghost", type: "button", onclick: () => { location.hash = "#/"; } }, tr("signature.plus_tard"));
  main.append(enTete(tr("signature.titre"), tr("signature.sous_titre")),
    panneauSignature(() => { suite.textContent = tr("signature.continuer"); suite.className = "btn"; }),
    h("div", { class: "row" }, suite),
    h("p", { class: "who" }, tr("signature.plus_tard_aide")));
}

// ---------- Mon compte : préférences de rédaction, mot de passe, double authentification ----------
async function preferencesPanel() {
  const { preferences } = await api("/auth/preferences");
  const zone = h("textarea", { rows: 6, maxLength: 2000, value: preferences,
    placeholder: tr("pref.exemples") });
  const compteur = h("span", { class: "who" });
  const majCompteur = () => { compteur.textContent = `${zone.value.length} / 2000`; };
  zone.addEventListener("input", majCompteur); majCompteur();
  const msg = h("p", { class: "msg", role: "alert" });
  return h("section", { class: "panel" },
    h("h3", {}, tr("pref.titre")),
    h("p", {}, tr("pref.aide")),
    h("form", { onsubmit: async (e) => {
      e.preventDefault();
      try {
        const r = await api("/auth/preferences", { method: "PUT", json: { preferences: zone.value } });
        zone.value = r.preferences; majCompteur();
        flash(msg, tr("pref.enregistrees"), "ok");
      } catch (err) { flash(msg, err.message, "err"); }
    } }, field(tr("pref.label"), zone, "pref-texte"), compteur, msg,
      h("button", { class: "btn", type: "submit" }, tr("pref.enregistrer"))));
}

function passwordPanel() {
  const actuel = h("input", { type: "password", autocomplete: "current-password", required: true });
  const nouveau = h("input", { type: "password", autocomplete: "new-password", required: true, minLength: 10 });
  const confirmation = h("input", { type: "password", autocomplete: "new-password", required: true, minLength: 10 });
  const msg = h("p", { class: "msg", role: "alert" });
  return h("section", { class: "panel" },
    h("h3", {}, tr("mdp.titre")),
    h("form", { onsubmit: async (e) => {
      e.preventDefault();
      if (nouveau.value !== confirmation.value) { flash(msg, tr("mdp.differents"), "err"); return; }
      try {
        const t = await api("/auth/password", { method: "POST",
          json: { current_password: actuel.value, new_password: nouveau.value } });
        token = t.access_token; sessionStorage.setItem("ms_token", token); // les autres sessions sont fermées
        actuel.value = nouveau.value = confirmation.value = "";
        flash(msg, tr("mdp.change"), "ok");
      } catch (err) { flash(msg, err.message, "err"); }
    } },
      field(tr("mdp.actuel"), actuel, "pw-actuel"),
      h("div", { class: "grid2" }, field(tr("mdp.nouveau"), nouveau, "pw-nouveau"),
        field(tr("mdp.confirmation"), confirmation, "pw-confirm")),
      msg,
      h("button", { class: "btn", type: "submit" }, tr("mdp.changer"))));
}

// En-tête de « Mon compte » : la photo du médecin en grand, en haut à gauche, et de quoi la changer.
function enteteCompte() {
  const msg = h("p", { class: "msg", role: "alert" });
  const fichier = h("input", { type: "file", accept: "image/jpeg,image/png,image/webp", hidden: true });
  const apres = async (r) => { me = r; await chargerPhoto(); carteMedecin(); route(); };
  fichier.addEventListener("change", async () => {
    const f = fichier.files[0];
    if (!f) return;
    if (f.size > 5 * 1024 * 1024) { flash(msg, tr("compte.photo_lourde"), "err"); return; }
    const fd = new FormData(); fd.append("photo", f);
    try { await apres(await api("/auth/photo", { method: "PUT", form: fd })); } catch (e) { flash(msg, e.message, "err"); }
  });
  return h("div", { class: "fiche-tete compte-tete" }, avatarMedecin("grand"),
    h("div", { class: "fiche-id" },
      h("h1", {}, tr("menu.mon_compte")),
      h("p", { class: "who" }, tr("medecin.titre", { nom: me.full_name }) + " · " + isoler(me.email)),
      h("div", { class: "row", style: "margin-top:.5rem" },
        h("button", { class: "btn ghost small", type: "button", onclick: () => fichier.click() },
          me.a_photo ? tr("compte.photo_changer") : tr("compte.photo_ajouter")),
        me.a_photo && h("button", { class: "btn ghost small", type: "button", onclick: async () => {
          try { await apres(await api("/auth/photo", { method: "DELETE" })); } catch (e) { flash(msg, e.message, "err"); }
        } }, tr("compte.photo_supprimer")),
        fichier),
      msg));
}

// « Mon compte » : qui je suis (photo, profil professionnel, signature). La sécurité, l'apparence, la langue et les
// archives sont dans les Réglages (étapes 11.6, 11.7, 12.13).
async function viewSecurity(main) {
  me = await api("/auth/me");
  main.append(enteteCompte(), profilPanel(), panneauSignature());
}
