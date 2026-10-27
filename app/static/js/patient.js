"use strict";
// MedScribe — Dossier du patient : formulaire, fiche, photo, historique, consentement, nouvelle consultation.

// ---------- Dossier patient (étape 7.2) ----------
// Le dossier est PERMANENT (identité, allergies, antécédents, traitements de fond, mesures) ; la consultation ne
// garde que le jour même. Un seul formulaire pour la création et la modification.
// Fonction (pas une liste fixe) : les libellés suivent la langue choisie après le chargement de la page.
const sexes = () => [["", "—"], ["F", tr("sexe.femme")], ["M", tr("sexe.homme")]];
const GROUPES = ["", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"];

// Caisses maladie israéliennes (קופות חולים, étape 12.9), dans la langue de l'interface.
const CAISSES_MALADIE = ["clalit", "maccabi", "meuhedet", "leumit"];
function nomCaisse(code) {
  return { clalit: tr("caisse.clalit"), maccabi: tr("caisse.maccabi"), meuhedet: tr("caisse.meuhedet"),
    leumit: tr("caisse.leumit") }[code] || code;
}

// Nouveau dossier ouvert depuis un rendez-vous pris en ligne (16.7d) : nom, prénom, téléphone et e-mail donnés par le
// patient sur la page publique. Les accords aux SMS / e-mails ne sont PAS cochés : il n'a accepté que pour ce rendez-vous.
function depuisRdvEnLigne(rv) {
  if (!rv || !rv.en_ligne) return {};
  const [prenom, ...nom] = rv.patient.split(" ");
  return { prenom, nom: nom.join(" "), email: rv.contact_email || "", telephone: rv.contact_telephone_e164,
    telephone_infos: rv.contact_telephone_infos };
}

function formulairePatient(main, patient) {
  const p = patient || depuisRdvEnLigne(rdvARattacher);
  const texte = (props, valeur) => h("input", { type: "text", value: valeur || "", ...props });
  const zone = (placeholder, valeur) => h("textarea", { rows: 2, maxLength: 4000, placeholder, value: valeur || "" });
  const nombre = (props, valeur) => h("input", { type: "number", inputMode: "decimal", value: valeur == null ? "" : valeur, ...props });
  const f = {
    nom: texte({ required: true, maxLength: 100 }, p.nom),
    prenom: texte({ required: true, maxLength: 100 }, p.prenom),
    date_naissance: h("input", { type: "date", value: p.date_naissance || "" }),
    sexe: choix(sexes(), p.sexe),
    numero_identite: texte({ maxLength: 12, inputMode: "numeric", title: tr("dossier.tz_aide") }, p.numero_identite),
    caisse_maladie: choix([["", tr("dossier.caisse_vide")], ...CAISSES_MALADIE.map((code) => [code, nomCaisse(code)])],
      p.caisse_maladie),
    medecin_traitant: texte({ maxLength: 200 }, p.medecin_traitant),
    adresse: texte({ maxLength: 300 }, p.adresse),
    // Adresse e-mail (16.5b) : de gauche à droite même en hébreu / arabe ; vérifiée et mise en minuscules par le serveur.
    email: h("input", { type: "email", maxLength: 254, dir: "ltr", autocomplete: "off", value: p.email || "" }),
    allergies: zone(tr("dossier.allergies_exemple"), p.allergies),
    antecedents: zone(tr("dossier.antecedents_exemple"), p.antecedents),
    traitements_fond: zone(tr("dossier.traitements_exemple"), p.traitements_fond),
    poids_kg: nombre({ min: 0.5, max: 500, step: 0.1 }, p.poids_kg),
    taille_cm: nombre({ min: 20, max: 260, step: 1 }, p.taille_cm),
    groupe_sanguin: choix(GROUPES.map((g) => [g, g || "—"]), p.groupe_sanguin),
  };
  const tel = champTelephone("p-tel", p.telephone_infos, p.telephone);
  // Messages au patient (étape 11.11) : accord recueilli auprès de lui ; langue de ses messages (vide = la mienne).
  const sms = h("input", { type: "checkbox", id: "p-sms", checked: Boolean(p.sms_accepte) });
  const emailAccord = h("input", { type: "checkbox", id: "p-email-accord", checked: Boolean(p.email_accepte) });
  const langueMessages = choix([["", tr("dossier.langue_messages_moi", { langue: nomLangue(langue) })],
    ...LANGUES.map(([code]) => [code, nomLangue(code)])], p.langue_messages || "");
  const valeurs = () => ({ ...Object.fromEntries(Object.entries(f).map(([k, el]) => {
    const v = el.value.trim();
    return [k, !v ? null : el.type === "number" ? Number(v) : v];
  })), ...tel.valeurs(), sms_accepte: sms.checked, email_accepte: emailAccord.checked,
  langue_messages: langueMessages.value || null });
  // Identifiants du patient (étape 12.9) : ת״ז et caisse maladie, toujours affichés (13.5c : plus de NIR français).
  const identifiants = [h("div", { class: "grid2" },
    field(tr("dossier.tz"), f.numero_identite, "p-tz"), field(tr("dossier.caisse"), f.caisse_maladie, "p-caisse"))];
  const msg = h("p", { class: "msg", role: "alert" });
  const retour = patient ? "#/p/" + patient.id : "#/";
  // « Retour » seulement pour un dossier existant. Jamais « patient && h(...) » ici : append() écrirait « null ».
  main.append(
    ...(patient ? [h("button", { class: "lien-retour", type: "button", onclick: () => { location.hash = retour; } }, tr("dossier.retour"))] : []),
    enTete(patient ? tr("dossier.titre_modifier", { patient: isoler(`${p.prenom} ${p.nom.toUpperCase()}`) }) : tr("dossier.titre_nouveau"),
      tr("dossier.sous_titre")),
    h("form", { class: "panel", onsubmit: async (e) => {
      e.preventDefault();
      try {
        const r = await api(patient ? "/patients/" + patient.id : "/patients",
          { method: patient ? "PUT" : "POST", json: valeurs() });
        if (!patient && rdvARattacher) { // le rendez-vous de ce « nouveau patient » suit son dossier
          const rv = rdvARattacher;
          await api(avecFuseau("/rdv/" + rv.id), { method: "PUT",
            json: { debut: rv.debut, duree_minutes: rv.duree_minutes, motif: rv.motif, patient_id: r.id } });
          rdvARattacher = null;
        }
        await loadPatients(); location.hash = "#/p/" + r.id;
      } catch (err) { flash(msg, err.message, "err"); }
    } },
    !patient && rdvARattacher && h("p", { class: "note-rdv", role: "note" }, tr("dossier.rdv_rattache",
      { jour: jourLisible(rdvARattacher.debut), heure: heureDe(rdvARattacher.debut), patient: isoler(rdvARattacher.patient) })),
    h("h3", {}, tr("dossier.identite")),
    h("div", { class: "grid2" }, field(tr("dossier.nom"), f.nom, "p-nom"), field(tr("dossier.prenom"), f.prenom, "p-prenom")),
    h("div", { class: "grid2" }, field(tr("dossier.naissance"), f.date_naissance, "p-dn"),
      field(tr("dossier.sexe"), f.sexe, "p-sexe")),
    ...identifiants,
    h("div", { class: "grid2" }, h("div", {}, h("label", { for: "p-tel" }, tr("dossier.telephone")), tel.el),
      field(tr("dossier.medecin_traitant"), f.medecin_traitant, "p-mt")),
    field(tr("dossier.adresse"), f.adresse, "p-adresse"),
    field(tr("dossier.email"), f.email, "p-email"),
    h("h3", { style: "margin-top:1.25rem" }, tr("dossier.messages_titre")),
    h("div", { class: "case-a-cocher" }, sms, h("label", { for: "p-sms" }, tr("dossier.sms_accepte"))),
    h("div", { class: "case-a-cocher" }, emailAccord, h("label", { for: "p-email-accord" }, tr("dossier.email_accepte"))),
    h("p", { class: "who" }, tr("dossier.sms_aide")),
    field(tr("dossier.langue_messages"), langueMessages, "p-langue-messages"),
    h("h3", { style: "margin-top:1.25rem" }, tr("dossier.medical")),
    field(tr("dossier.allergies"), f.allergies, "p-allergies"),
    field(tr("dossier.antecedents"), f.antecedents, "p-antecedents"),
    field(tr("dossier.traitements"), f.traitements_fond, "p-ttt"),
    h("div", { class: "grid3" }, field(tr("dossier.poids"), f.poids_kg, "p-poids"),
      field(tr("dossier.taille"), f.taille_cm, "p-taille"), field(tr("dossier.groupe"), f.groupe_sanguin, "p-groupe")),
    msg,
    h("button", { class: "btn", type: "submit" }, patient ? tr("dossier.enregistrer") : tr("dossier.creer"))));
}

function viewNewPatient(main) { formulairePatient(main, null); }

function viewEditPatient(main, patient) { formulairePatient(main, patient); }

// « lundi 19 octobre » (dans une phrase : sans majuscule).
const jourLisible = (iso) => new Date(jourDe(iso) + "T00:00:00")
  .toLocaleDateString(formatLocal(), { weekday: "long", day: "numeric", month: "long" });

// Fiche du patient rangée (étape 17.3, demande du propriétaire : « en désordre », « plein de lignes qui ne servent à
// rien ») : plus de bloc « rendez-vous » (l'agenda suffit) ; une case vide ne s'affiche pas (plus de « non renseigné »).

// Dossier médical permanent en cases (17.3c). Identité, ת״ז, caisse et coordonnées sont dans l'en-tête. Dossier vide :
// rien du tout (« Modifier le dossier » est dans l'en-tête).
function resumeDossier(p) {
  const imc = p.poids_kg && p.taille_cm ? (p.poids_kg / (p.taille_cm / 100) ** 2).toFixed(1) : null;
  const cases = [
    [tr("dossier.antecedents"), p.antecedents, true], [tr("dossier.traitements"), p.traitements_fond, true],
    [tr("dossier.poids_taille"), [p.poids_kg && tr("dossier.kg", { n: p.poids_kg }),
      p.taille_cm && tr("dossier.cm", { n: p.taille_cm }), imc && tr("dossier.imc", { n: imc })].filter(Boolean).join(" · ")],
    [tr("dossier.groupe"), p.groupe_sanguin], [tr("dossier.medecin_traitant"), p.medecin_traitant],
  ].filter(([, v]) => v);
  if (!cases.length) return null;
  return h("section", { class: "panel dossier-panel" }, h("h3", {}, tr("dossier.medical")),
    h("div", { class: "dossier-cases" }, cases.map(([titre, valeur, large]) =>
      h("div", { class: "dossier-case" + (large ? " large" : "") }, h("h4", {}, titre), h("p", {}, isoler(valeur))))));
}

// En-tête de la fiche (17.3b) : âge et sexe, puis coordonnées (accords SMS / e-mail en petite marque ✓), puis ת״ז et
// caisse. Rien n'est écrit pour ce qui manque.
function identitePatient(p) {
  const sexe = { F: tr("sexe.femme"), M: tr("sexe.homme") }[p.sexe];
  // Téléphone lisible (+972 50-765-4321) ; ancien numéro sans indicatif (avant 11.5) : tel quel, signalé.
  const telephone = p.telephone && (p.telephone_infos ? isoler(p.telephone_infos.affiche)
    : tr("patient.tel_a_verifier", { numero: isoler(p.telephone) }));
  const accord = (texte, titre) => h("span", { class: "accord-ok", title: titre }, `${texte} ✓`);
  const ligne = (...morceaux) => {
    const vrais = morceaux.filter(Boolean);
    return vrais.length ? h("p", { class: "fiche-ligne" }, vrais.flatMap((m, i) => (i ? [" · ", m] : [m]))) : null;
  };
  return [
    ligne(p.date_naissance && tr("patient.age_naissance", { age: age(p.date_naissance), date: fmtDay(p.date_naissance) }), sexe),
    ligne(telephone && h("span", {}, telephone, p.sms_accepte ? [" ", accord(tr("dossier.sms"), tr("dossier.sms_oui",
      { date: fmtJourInstant(p.sms_accepte_le), langue: nomLangue(p.langue_messages || langue) }))] : null),
    p.email && h("span", { dir: "ltr" }, isoler(p.email), p.email_accepte ? [" ", accord(tr("dossier.emails"),
      tr("dossier.email_oui", { date: fmtJourInstant(p.email_accepte_le) }))] : null),
    p.adresse && isoler(p.adresse)),
    ligne(p.numero_identite && `${tr("dossier.tz")} ${isoler(p.numero_identite)}`,
      p.caisse_maladie && nomCaisse(p.caisse_maladie)),
  ];
}

// Photo du patient (17.3e) : la pastille de l'en-tête. Sans photo, un clic ouvre le choix du fichier (ou l'appareil
// photo du téléphone) ; avec, une fenêtre la montre en grand avec « Changer » et « Supprimer ». Recadrée et ré-encodée
// par le serveur, chiffrée en base.
function photoPatient(p, msg) {
  const fichier = h("input", { type: "file", accept: "image/jpeg,image/png,image/webp", hidden: true });
  fichier.addEventListener("change", async () => {
    const f = fichier.files[0];
    fichier.value = "";
    if (!f) return;
    if (f.size > 5 * 1024 * 1024) { flash(msg, tr("compte.photo_lourde"), "err"); return; }
    const fd = new FormData(); fd.append("photo", f);
    try { await api(`/patients/${p.id}/photo`, { method: "PUT", form: fd }); route(); }
    catch (e) { flash(msg, e.message, "err"); }
  });
  const pastille = h("span", { class: "avatar grand " + classeAvatar(p.id), "aria-hidden": "true" }, initiales(p));
  let image = null;
  const fenetre = () => {
    const dialog = h("dialog", { class: "fenetre fenetre-photo", "aria-label": `${p.prenom} ${p.nom.toUpperCase()}` });
    const fermer = () => { dialog.close(); dialog.remove(); };
    dialog.addEventListener("cancel", (e) => { e.preventDefault(); fermer(); });
    const msgFenetre = h("p", { class: "msg", role: "alert" });
    dialog.append(h("img", { class: "photo-grande", src: image, alt: "" }), msgFenetre,
      h("div", { class: "row fenetre-actions" },
        h("button", { class: "btn", type: "button", onclick: () => { fermer(); fichier.click(); } }, tr("compte.photo_changer")),
        h("button", { class: "btn danger", type: "button", onclick: async () => {
          try { await api(`/patients/${p.id}/photo`, { method: "DELETE" }); fermer(); route(); }
          catch (e) { flash(msgFenetre, e.message, "err"); }
        } }, tr("compte.photo_supprimer")),
        h("button", { class: "btn ghost", type: "button", onclick: fermer }, tr("commun.fermer"))));
    document.body.append(dialog);
    dialog.showModal();
  };
  const bouton = h("button", { type: "button", class: "photo-patient", id: "photo-patient",
    "aria-label": p.a_photo ? tr("patient.photo_voir") : tr("compte.photo_ajouter"),
    onclick: () => (p.a_photo && image ? fenetre() : fichier.click()) },
  pastille, h("span", { class: "photo-badge", "aria-hidden": "true" }, "📷"));
  if (p.a_photo) {
    api(`/patients/${p.id}/photo`).then((r) => {
      image = r.photo;
      pastille.replaceWith(h("img", { class: "avatar grand photo", src: image, alt: "" }));
    }).catch(() => {}); // pas de photo affichée : les initiales suffisent
  }
  return [bouton, fichier];
}

// Historique des consultations et messages envoyés (17.3d) : un bouton chacun vers sa propre page.
function liensFiche(p, messages, espace) {
  const lien = (cible, id, texte, n) => h("a", { class: "lien-fiche", id, href: `#/p/${p.id}/${cible}` },
    h("span", {}, texte), h("span", { class: "compte" }, String(n)), h("span", { class: "fleche", "aria-hidden": "true" }, "›"));
  return h("nav", { class: "liens-fiche" },
    lien("historique", "voir-historique", tr("patient.historique"), p.consultations.length),
    lien("messages", "voir-messages", tr("messages.titre"), messages.length),
    // Espace patient (17.9e) : seulement si le site l'a allumé ; le nombre = ses messages encore à traiter.
    espace && espace.actif ? lien("espace", "voir-espace", tr("espacemed.lien"), espace.demandes_a_traiter) : null);
}

const retourFiche = (id) => h("a", { class: "btn ghost small", href: "#/p/" + id }, tr("patient.retour_fiche"));

function listeConsultations(p) {
  const STATUTS = { validated: tr("statut.valide"), processing: tr("statut.analyse"), error: tr("statut.erreur"),
    draft: tr("statut.brouillon") };
  return p.consultations.length
    ? h("ul", { class: "clist" }, p.consultations.map((c) => h("li", {},
        h("button", { onclick: () => { location.hash = "#/c/" + c.id; } },
          h("span", { class: "c-ligne" }, h("span", { class: "c-date" }, fmtDate(c.created_at)),
            h("span", {}, c.motif ? isoler(c.motif) : c.en_direct ? tr("patient.a_reprendre")
              : c.status === "processing" ? tr("patient.generation") : tr("accueil.sans_motif"))),
          // Écoute en direct coupée (13.1c2) : ni « Analyse IA » ni « Erreur » ; elle attend une reprise.
          h("span", { class: "tag " + (c.en_direct ? "processing" : c.status) },
            c.en_direct ? tr("statut.interrompue") : STATUTS[c.status] || c.status)))))
    : h("p", { class: "who" }, tr("patient.aucune_consultation"));
}

async function viewHistoriquePatient(main, id) {
  const p = await api("/patients/" + id);
  main.append(enTete(tr("patient.historique"), `${p.prenom} ${p.nom.toUpperCase()}`, retourFiche(id)),
    h("section", { class: "panel" }, listeConsultations(p)));
  return id;
}

async function viewMessagesPatient(main, id) {
  const [p, messages] = await Promise.all([api("/patients/" + id), api(`/patients/${id}/messages`)]);
  main.append(enTete(tr("messages.titre"), `${p.prenom} ${p.nom.toUpperCase()}`, retourFiche(id)),
    messagesPatient(p, messages));
  return id;
}

// Bandeau des allergies (lu en premier par le médecin). Les anciens dossiers avaient les allergies mêlées aux
// antécédents : on invite à les ranger (tri automatique refusé : une erreur sur une allergie est grave). Le mot est
// cherché dans les 6 langues (le dossier est écrit dans la langue du médecin) : allergie, alergia, аллергия, אלרגיה,
// حساسية.
const MOT_ALLERGIE = /allerg|alerg|аллерг|אלרג|حساسي/i;
function bandeauAllergies(p) {
  if (p.allergies) return h("div", { class: "allergies", role: "note" }, tr("patient.allergies", { allergies: isoler(p.allergies) }));
  if (MOT_ALLERGIE.test(p.antecedents || "")) return h("div", { class: "note", role: "note" }, tr("patient.allergies_a_ranger"));
  return null; // rien de noté : rien d'écrit (17.3f, plus de « non renseigné »)
}

// Consentement (étape 7.8) : le patient écrit lui-même son nom complet, tel qu'il figure au dossier (« prénom nom »
// ou « nom prénom »). Majuscules et espaces en trop sont tolérés ; accents et traits d'union doivent être identiques.
const normNom = (s) => String(s || "").trim().replace(/\s+/g, " ").toLocaleLowerCase("fr");
function consentementValide(saisie, p) {
  const s = normNom(saisie);
  return s !== "" && [`${p.prenom} ${p.nom}`, `${p.nom} ${p.prenom}`].some((n) => normNom(n) === s);
}
// Phrase lue par le patient avant d'écrire son nom (étapes 11.2, 12.11) : le texte juridique du PAYS du cabinet
// (hébreu en Israël, français en France), quelle que soit la langue de l'interface. Donnée par le serveur
// (`/api/config`, app/consentement.py) : la même que dans le PDF, jamais recopiée ici. ⚠️ Texte PROVISOIRE, à
// faire valider par un avocat (6.3d).
function phraseConsentement() {
  const texte = config.consentement || { phrase: "", langue: "he" }; // texte israélien, le seul (13.5c)
  return { langue: texte.langue, phrase: texte.phrase.replace("{medecin}", isoler(me.full_name)) };
}

async function viewPatient(main, id) {
  const [p, docs, messages, espace] = await Promise.all([api("/patients/" + id), api(`/patients/${id}/documents`),
    api(`/patients/${id}/messages`), api(`/patients/${id}/espace`)]);
  const msg = h("p", { class: "msg", role: "status" });
  const attendu = `${p.prenom} ${p.nom.toUpperCase()}`;
  const consent = h("input", { type: "text", id: "consent", autocomplete: "off", spellcheck: false, maxLength: 210,
    placeholder: tr("patient.consent_exemple"), "aria-describedby": "consent-texte" });
  const consentEtat = h("p", { class: "who", role: "status" });
  // Sous « Démarrer l'enregistrement » (étape 11.2) : une phrase, et le patient écrit son nom dessous. Commun aux trois
  // façons de créer la consultation (enregistrement, fichier audio, texte).
  const phrase = phraseConsentement();
  const consentBloc = h("div", { class: "consent" },
    h("p", { class: "consent-texte", id: "consent-texte",
      lang: phrase.langue, dir: sensDe(phrase.langue) }, phrase.phrase),
    h("label", { for: "consent" }, tr("patient.consent_nom")), consent, consentEtat);
  const consentOk = () => consentementValide(consent.value, p);
  const MANQUE = tr("patient.consent_manque"); // comparé au message affiché : le même texte, dans toutes les langues
  let pending = null;
  const go = h("button", { class: "btn", type: "button", disabled: true }, tr("patient.generer"));
  const refresh = () => {
    const ok = consentOk();
    go.disabled = !(ok && pending);
    consentEtat.textContent = !consent.value.trim() ? ""
      : ok ? tr("patient.consent_ok") : tr("patient.consent_pas_identique", { attendu: isoler(attendu) });
    // Consultation prête mais pas de consentement : on dit pourquoi le bouton reste grisé.
    if (pending && !ok) flash(msg, MANQUE);
    else if (msg.textContent === MANQUE) flash(msg, "");
  };
  consent.addEventListener("input", refresh);
  const setPending = (v) => { pending = v; refresh(); };
  // Étape 11.4 : au démarrage de l'enregistrement, le serveur range le PDF de consentement dans le dossier AVANT
  // l'ouverture du micro ; réutilisé si l'on recommence sans changer le nom ; son id part avec l'audio.
  let consentementPdf = null; // { id, nom }
  const recueillirConsentement = async () => {
    if (consentementPdf && consentementPdf.nom === consent.value) return true;
    try {
      const f = await api(avecFuseau(`/patients/${id}/consentements`), { method: "POST", json: { consentement: consent.value } });
      consentementPdf = { id: f.id, nom: consent.value };
      return true;
    } catch (e) { flash(msg, e.message, "err"); return false; }
  };
  // Écoute en direct (étape 13.1b2) : la consultation naît au clic « Démarrer », avec le consentement recueilli.
  const demarrerDirect = async () => {
    try {
      const c = await api(avecFuseau(`/patients/${id}/consultations/direct`), { method: "POST", json: {
        consentement: consent.value,
        consentement_id: consentementPdf && consentementPdf.nom === consent.value ? consentementPdf.id : null } });
      consentementPdf = null; // rattaché à cette consultation : le prochain enregistrement en recueillera un neuf
      return c;
    } catch (e) { flash(msg, e.message, "err"); return null; }
  };
  // Brouillon « en cours » : interrogé jusqu'à la fin de l'IA, puis ouvert si le médecin est resté sur la fiche.
  const attendreBrouillon = async (c) => {
    while (c.status === "processing") {
      await new Promise((r) => setTimeout(r, 2500));
      if (!stillHere()) return;
      c = await api(`/consultations/${c.id}`);
    }
    if (c.status === "error") throw new Error((c.warnings && c.warnings[0]) || tr("patient.audio_echec"));
    if (stillHere()) location.hash = "#/c/" + c.id;
  };
  const finDirect = async (c) => {
    flash(msg, tr("enreg.redaction"));
    try { await attendreBrouillon(c); } catch (err) { if (stillHere()) flash(msg, err.message, "err"); }
  };

  const msgManuel = h("p", { class: "msg", role: "alert" });
  const commencer = h("button", { class: "btn", type: "button", onclick: async () => {
    commencer.disabled = true;
    try {
      const c = await api(`/patients/${id}/consultations/manuelle`, { method: "POST" });
      location.hash = "#/c/" + c.id;
    } catch (e) { flash(msgManuel, e.message, "err"); commencer.disabled = false; }
  } }, tr("patient.manuel_commencer"));
  // Bouton « Générer le compte-rendu » : seulement pour l'enregistrement (le consentement aussi).
  const ligneGo = h("div", { class: "row", style: "margin-top:.6rem" }, go);
  // Enregistrement continu (17.5) : la fiche rouverte pendant l'écoute de CE patient reprend le même panneau, rebranché
  // sur cette page ; sinon un panneau neuf.
  const enCours = enregistrementGlobal && enregistrementGlobal.patientId === id && enregistrementGlobal.pane
    ? enregistrementGlobal : null;
  const liensRec = { onAudio: (blob, ext) => setPending(blob ? { kind: "audio", blob, name: "consultation." + ext, enregistre: true } : null),
    consentOk, avantEnregistrement: recueillirConsentement, qui: { patientId: id, nom: attendu } };
  const directRec = { demarrer: demarrerDirect, fini: finDirect };
  if (enCours) enCours.pane.rebrancher({ liens: liensRec, direct: directRec });
  const panes = {
    rec: enCours ? enCours.pane
      : recorderPane(liensRec.onAudio, liensRec.consentOk, liensRec.avantEnregistrement, directRec, liensRec.qui),
    // Étape 12.4 : « Fichier audio » et « Texte » retirés à la demande du propriétaire. « Manuel » : rien n'est
    // enregistré, le médecin rédige lui-même. Étape 17.4 : plus de question « pourquoi » ni de PDF de la raison.
    manuel: h("div", { class: "manuel" }, commencer, msgManuel),
  };
  const labels = { rec: tr("patient.onglet_enregistrer"), manuel: tr("patient.onglet_manuel") };
  const tabs = h("div", { class: "tabs", role: "tablist" });
  const show = (key) => {
    // Pas d'onglet « Manuel » pendant une écoute : il couperait l'enregistrement (17.5).
    if (key !== "rec" && panes.rec.actif()) { flash(msg, tr("enreg.deja_en_cours"), "err"); return; }
    setPending(null);
    if (key !== "rec") panes.rec.reset();
    for (const [k, el] of Object.entries(panes)) el.hidden = k !== key;
    consentBloc.hidden = key === "manuel"; // sans enregistrement : rien à consentir ni à générer
    ligneGo.hidden = key === "manuel" || panes.rec.direct; // écoute en direct : « Terminer » lance la rédaction
    tabs.querySelectorAll("button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.k === key)));
  };
  for (const k of Object.keys(panes)) tabs.append(h("button", { type: "button", role: "tab", "data-k": k, onclick: () => show(k) }, labels[k]));

  const stillHere = () => location.hash === "#/p/" + id;
  go.addEventListener("click", async () => {
    go.disabled = true; flash(msg, tr("patient.analyse"));
    try {
      let c;
      const fd = new FormData(); fd.append("audio", pending.blob, pending.name);
      fd.append("consentement", consent.value); // vérifié et journalisé par le serveur (étape 7.9)
      // PDF de consentement recueilli au démarrage de l'enregistrement (sinon, le serveur en crée un maintenant).
      if (pending.enregistre && consentementPdf && consentementPdf.nom === consent.value) {
        fd.append("consentement_id", consentementPdf.id);
      }
      c = await api(avecFuseau(`/patients/${id}/consultations/audio`), { method: "POST", form: fd });
      await attendreBrouillon(c);
    } catch (err) {
      // Le consentement a pu être rattaché à une tentative en erreur : un nouvel essai en recevra un neuf du serveur.
      consentementPdf = null;
      if (stillHere()) { flash(msg, err.message, "err"); refresh(); }
    }
  });

  // En-tête de la fiche (étape 8.1, rangé en 17.3) : photo, identité, allergies et toutes les actions au même endroit ;
  // en dessous, deux colonnes : la consultation (ce qu'on fait maintenant) à gauche, le dossier permanent à droite.
  // Écoute en direct coupée (13.1c2) : « Reprendre », « Terminer » ou « Relancer », en tête de « Nouvelle consultation ».
  const bandeaux = await bandeauxDirect(p, panes.rec, finDirect, enCours && enCours.pane.cid());

  main.append(
    h("div", { class: "fiche-tete" },
      photoPatient(p, msg),
      h("div", { class: "fiche-id" },
        h("h1", {}, `${p.prenom} ${p.nom.toUpperCase()}`),
        identitePatient(p)),
      h("div", { class: "row fiche-actions" },
        h("button", { class: "btn small", onclick: () => { location.hash = "#/edit/" + id; } }, tr("patient.modifier_dossier")),
        // Résumé médical à remettre au patient (étape 12.6) ; l'export complet (JSON) ira dans les Archives.
        h("button", { class: "btn ghost small", onclick: async () => {
          try { await ouvrirPdf(`/patients/${id}/resume-medical`, `resume_medical_${id}.pdf`); }
          catch (e) { flash(msg, e.message, "err"); }
        } }, tr("patient.resume_medical")),
        // 19.4 : « Supprimer » rangé dans un menu « ⋯ », loin de « Modifier » (un doigt de travers sur téléphone).
        h("details", { class: "plus-actions" },
          h("summary", { class: "btn ghost small", "aria-label": tr("patient.plus_actions"), title: tr("patient.plus_actions") }, "⋯"),
          h("div", { class: "plus-menu" },
            h("button", { class: "btn danger small", type: "button", onclick: async () => {
              if (!confirm(tr("patient.supprimer_confirmation"))) return;
              try { await api("/patients/" + id, { method: "DELETE" }); await loadPatients(); location.hash = "#/"; }
              catch (e) { flash(msg, e.message, "err"); }
            } }, tr("patient.supprimer_dossier")))))),
    // Aucune allergie notée : rien (append() écrirait « null » pour un élément absent).
    ...[bandeauAllergies(p)].filter(Boolean),
    h("div", { class: "fiche" },
      h("div", {},
        h("section", { class: "panel" }, h("h3", {}, tr("patient.nouvelle_consultation")),
          bandeaux, tabs, panes.rec, panes.manuel, consentBloc, ligneGo, msg),
        documentsPatient(p, docs)),
      h("div", { class: "fiche-droite" }, liensFiche(p, messages, espace), resumeDossier(p))));
  main.releaseMic = () => { if (!panes.rec.actif()) panes.rec.reset(); };
  show("rec");
  // « Démarrer la consultation » (depuis un rendez-vous) : on arrive sur le consentement, prêt à commencer. L'adresse
  // redevient celle de la fiche (le reste de la page compare l'adresse à « #/p/<id> »).
  if (location.hash === `#/p/${id}/consultation`) {
    history.replaceState(null, "", `#/p/${id}`);
    setTimeout(() => { consent.closest(".panel").scrollIntoView({ block: "start" }); consent.focus(); }, 0);
  }
  return id;
}
