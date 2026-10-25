// Page publique du lien vers un document (étape 16.5e3) : le patient tape son ת״ז, le PDF se télécharge.
// Sans dépendance, jamais d'insertion de HTML (tout passe par h() / textContent), rien de gardé dans le navigateur.
"use strict";

(function () {
  const LANGUES = ["fr", "en", "he", "ar", "ru", "es"];
  const DROITE_A_GAUCHE = ["he", "ar"];
  const jeton = decodeURIComponent(location.pathname.split("/").filter(Boolean).pop() || "");
  const racine = document.getElementById("page");
  let textes = {};
  let langue = "he";
  let etat = null;

  function tr(cle, vars = {}) {
    let texte = textes[cle];
    if (texte == null) return cle;
    if (typeof texte === "object") texte = texte[new Intl.PluralRules(langue).select(vars.n)] || texte.other;
    return texte.replace(/\{(\w+)\}/g, (tout, nom) => (nom in vars ? String(vars[nom]) : tout));
  }

  function h(tag, attrs = {}, ...enfants) {
    const el = document.createElement(tag);
    for (const [nom, valeur] of Object.entries(attrs)) {
      if (nom === "onclick" || nom === "onsubmit") el.addEventListener(nom.slice(2), valeur);
      else if (valeur !== false && valeur != null) el.setAttribute(nom, valeur === true ? "" : String(valeur));
    }
    for (const enfant of enfants.flat()) {
      if (enfant != null && enfant !== false) el.append(enfant instanceof Node ? enfant : document.createTextNode(String(enfant)));
    }
    return el;
  }

  async function choisirLangue(code) {
    langue = LANGUES.includes(code) ? code : "he";
    try {
      const r = await fetch(`/static/langues/${langue}.json`);
      textes = r.ok ? await r.json() : {};
    } catch (_e) {
      textes = {};
    }
    document.documentElement.lang = langue;
    document.documentElement.dir = DROITE_A_GAUCHE.includes(langue) ? "rtl" : "ltr";
    document.title = tr("lien.titre") + " · MedScribe";
  }

  function dateLisible(iso) {
    try {
      return new Intl.DateTimeFormat(langue, { day: "numeric", month: "long", year: "numeric" }).format(new Date(iso));
    } catch (_e) {
      return iso.slice(0, 10);
    }
  }

  function afficher(...enfants) {
    // replaceChildren() écrirait « null » pour un élément absent : on ne garde que les vrais.
    racine.replaceChildren(h("p", { class: "marque" }, "MedScribe"), ...enfants.filter((e) => e != null && e !== false));
  }

  function message(texte, genre) {
    return h("p", { class: "message " + genre, role: genre === "erreur" ? "alert" : "status" }, texte);
  }

  function ferme(code) {
    const textesFermes = {
      expire: tr("lien.expire"), bloque: tr("lien.bloque"), revoque: tr("lien.revoque"),
      inconnu: tr("lien.inconnu"), trop: tr("lien.trop"), erreur: tr("lien.erreur"),
    };
    afficher(h("h1", {}, tr("lien.titre")), message(textesFermes[code] || textesFermes.erreur, "erreur"));
  }

  function telecharger(blob) {
    const url = URL.createObjectURL(blob);
    const lienPdf = h("a", { class: "bouton", href: url, download: tr("lien.nom_fichier") }, tr("lien.enregistrer"));
    afficher(h("h1", {}, tr("lien.titre")),
      message(tr("lien.telecharge", { date: dateLisible(etat.expire_le) }), "reussi"), lienPdf,
      h("p", { class: "doux" }, tr("lien.confidentiel")));
    lienPdf.click();
  }

  function formulaire(avertissement) {
    const champ = h("input", {
      id: "numero", name: "numero", inputmode: "numeric", autocomplete: "off", maxlength: "12", required: true,
      "aria-describedby": "consigne",
    });
    const bouton = h("button", { type: "submit" }, tr("lien.ouvrir"));
    const form = h("form", { novalidate: true, onsubmit: (e) => { e.preventDefault(); ouvrir(champ, bouton); } },
      h("label", { for: "numero" }, tr("lien.numero")), champ, bouton);
    afficher(h("h1", {}, tr("lien.titre")), h("p", {}, tr("lien.intro", { medecin: etat.medecin })),
      h("p", { id: "consigne" }, tr("lien.consigne")), form, avertissement || null,
      h("p", { class: "doux" }, tr("lien.confidentiel")));
    champ.focus();
  }

  async function ouvrir(champ, bouton) {
    const numero = champ.value.trim();
    if (!numero) { champ.focus(); return; }
    bouton.disabled = true;
    bouton.textContent = tr("lien.ouverture");
    let r;
    try {
      r = await fetch(`/api/public/document/${encodeURIComponent(jeton)}`, {
        method: "POST", headers: { "Content-Type": "application/json" }, cache: "no-store",
        body: JSON.stringify({ numero_identite: numero }),
      });
    } catch (_e) {
      formulaire(message(tr("lien.erreur"), "erreur"));
      return;
    }
    if (r.ok) { telecharger(await r.blob()); return; }
    if (r.status === 429) { ferme("trop"); return; }
    let corps = {};
    try { corps = await r.json(); } catch (_e) { /* réponse vide */ }
    if (r.status === 403) {
      etat = { ...etat, ...corps };
      formulaire(message(tr("lien.faux", { n: corps.essais_restants }), "erreur"));
    } else if (r.status === 410) {
      ferme(corps.etat);
    } else {
      formulaire(message(tr("lien.erreur"), "erreur"));
    }
  }

  async function demarrer() {
    const prefere = (navigator.language || "he").slice(0, 2).toLowerCase();
    let r;
    try {
      r = await fetch(`/api/public/document/${encodeURIComponent(jeton)}`, { cache: "no-store" });
    } catch (_e) {
      await choisirLangue(prefere);
      ferme("erreur");
      return;
    }
    if (!r.ok) {
      await choisirLangue(prefere);
      ferme(r.status === 404 ? "inconnu" : r.status === 429 ? "trop" : "erreur");
      return;
    }
    etat = await r.json();
    await choisirLangue(etat.langue);
    if (etat.etat === "valide") formulaire();
    else ferme(etat.etat);
  }

  demarrer();
})();
