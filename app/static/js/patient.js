"use strict";
// MedScribe — Patient record: form, file, photo, history, consent, new consultation.

// ---------- Patient record (step 7.2) ----------
// The record is PERMANENT (identity, allergies, history, long-term treatments, measurements); the consultation only
// keeps the day itself. A single form for creating and editing. A function (not a fixed list): the labels follow the
// language chosen after the page has loaded.
const sexes = () => [["", "—"], ["F", tr("sexe.femme")], ["M", tr("sexe.homme")]];
const GROUPES = ["", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"];

// Israeli health funds (קופות חולים, step 12.9), in the interface's language.
const CAISSES_MALADIE = ["clalit", "maccabi", "meuhedet", "leumit"];
function nomCaisse(code) {
  return { clalit: tr("caisse.clalit"), maccabi: tr("caisse.maccabi"), meuhedet: tr("caisse.meuhedet"),
    leumit: tr("caisse.leumit") }[code] || code;
}

// New record opened from an appointment booked online (16.7d): last name, first name, phone and e-mail given by the
// patient on the public page. The text message / e-mail consents are NOT ticked: they only agreed for this appointment.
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
    // E-mail address (16.5b): left to right even in Hebrew / Arabic; checked and lower-cased by the server.
    email: h("input", { type: "email", maxLength: 254, dir: "ltr", autocomplete: "off", value: p.email || "" }),
    allergies: zone(tr("dossier.allergies_exemple"), p.allergies),
    antecedents: zone(tr("dossier.antecedents_exemple"), p.antecedents),
    traitements_fond: zone(tr("dossier.traitements_exemple"), p.traitements_fond),
    poids_kg: nombre({ min: 0.5, max: 500, step: 0.1 }, p.poids_kg),
    taille_cm: nombre({ min: 20, max: 260, step: 1 }, p.taille_cm),
    groupe_sanguin: choix(GROUPES.map((g) => [g, g || "—"]), p.groupe_sanguin),
  };
  const tel = champTelephone("p-tel", p.telephone_infos, p.telephone);
  // Messages to the patient (step 11.11): consent collected from them; language of their messages (empty = mine).
  const sms = h("input", { type: "checkbox", id: "p-sms", checked: Boolean(p.sms_accepte) });
  const emailAccord = h("input", { type: "checkbox", id: "p-email-accord", checked: Boolean(p.email_accepte) });
  const langueMessages = choix([["", tr("dossier.langue_messages_moi", { langue: nomLangue(langue) })],
    ...LANGUES.map(([code]) => [code, nomLangue(code)])], p.langue_messages || "");
  const valeurs = () => ({ ...Object.fromEntries(Object.entries(f).map(([k, el]) => {
    const v = el.value.trim();
    return [k, !v ? null : el.type === "number" ? Number(v) : v];
  })), ...tel.valeurs(), sms_accepte: sms.checked, email_accepte: emailAccord.checked,
  langue_messages: langueMessages.value || null });
  // The patient's identifiers (step 12.9): ת״ז and health fund, always shown (13.5c: no more French NIR).
  const identifiants = [h("div", { class: "grid2" },
    field(tr("dossier.tz"), f.numero_identite, "p-tz"), field(tr("dossier.caisse"), f.caisse_maladie, "p-caisse"))];
  const msg = h("p", { class: "msg", role: "alert" });
  const retour = patient ? "#/p/" + patient.id : "#/";
  // “Back” only for an existing record. Never “patient && h(...)” here: append() would write “null”.
  main.append(
    ...(patient ? [h("button", { class: "lien-retour", type: "button", onclick: () => { location.hash = retour; } }, tr("dossier.retour"))] : []),
    enTete(patient ? tr("dossier.titre_modifier", { patient: isoler(`${p.prenom} ${p.nom.toUpperCase()}`) }) : tr("dossier.titre_nouveau"),
      tr("dossier.sous_titre")),
    h("form", { class: "panel", onsubmit: async (e) => {
      e.preventDefault();
      try {
        const r = await api(patient ? "/patients/" + patient.id : "/patients",
          { method: patient ? "PUT" : "POST", json: valeurs() });
        if (!patient && rdvARattacher) { // the appointment of this “new patient” follows their record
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

// “Monday 19 October” (inside a sentence: without a capital in French).
const jourLisible = (iso) => new Date(jourDe(iso) + "T00:00:00")
  .toLocaleDateString(formatLocal(), { weekday: "long", day: "numeric", month: "long" });

// Patient file tidied up (step 17.3, owner's request: “messy”, “lots of lines that are useless”): no more
// “appointments” block (the calendar is enough); an empty field is not shown (no more “not filled in”).

// Permanent medical record in tiles (17.3c). Identity, ת״ז, health fund and contact details are in the header. Empty
// record: nothing at all (“Edit the record” is in the header).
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

// Header of the file (17.3b): age and sex, then contact details (text message / e-mail consents as a small ✓ mark),
// then ת״ז and health fund. Nothing is written for what is missing.
function identitePatient(p) {
  const sexe = { F: tr("sexe.femme"), M: tr("sexe.homme") }[p.sexe];
  // Readable phone (+972 50-765-4321); old number without a calling code (before 11.5): as is, flagged.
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

// The patient's photo (17.3e): the header's badge. Without a photo, a click opens the file picker (or the phone's
// camera); with one, a window shows it large with “Change” and “Delete”. Cropped and re-encoded by the server,
// encrypted in the database.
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
    }).catch(() => {}); // no photo shown: the initials are enough
  }
  return [bouton, fichier];
}

// History of consultations and messages sent (17.3d): one button each to its own page.
function liensFiche(p, messages, espace) {
  const lien = (cible, id, texte, n) => h("a", { class: "lien-fiche", id, href: `#/p/${p.id}/${cible}` },
    h("span", {}, texte), h("span", { class: "compte" }, String(n)), h("span", { class: "fleche", "aria-hidden": "true" }, "›"));
  return h("nav", { class: "liens-fiche" },
    lien("historique", "voir-historique", tr("patient.historique"), p.consultations.length),
    lien("messages", "voir-messages", tr("messages.titre"), messages.length),
    // Patient space (17.9e): only if the site has turned it on; the number = their messages still to handle.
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
          // Live listening cut (13.1c2): neither “AI analysis” nor “Error”; it waits for a resume.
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

// Allergies banner (read first by the doctor). Old records had allergies mixed with the history: we invite the doctor
// to file them (automatic sorting refused: a mistake on an allergy is serious). The word is searched in the 6 languages
// (the record is written in the doctor's language): allergie, alergia, аллергия, אלרגיה, حساسية.
const MOT_ALLERGIE = /allerg|alerg|аллерг|אלרג|حساسي/i;
function bandeauAllergies(p) {
  if (p.allergies) return h("div", { class: "allergies", role: "note" }, tr("patient.allergies", { allergies: isoler(p.allergies) }));
  if (MOT_ALLERGIE.test(p.antecedents || "")) return h("div", { class: "note", role: "note" }, tr("patient.allergies_a_ranger"));
  return null; // nothing noted: nothing written (17.3f, no more “not filled in”)
}

// Consent (step 7.8): the patient writes their full name themselves, as it appears in the record (“first last” or "last
// first"). Capitals and extra spaces are allowed; accents and hyphens must be identical.
const normNom = (s) => String(s || "").trim().replace(/\s+/g, " ").toLocaleLowerCase("fr");
function consentementValide(saisie, p) {
  const s = normNom(saisie);
  return s !== "" && [`${p.prenom} ${p.nom}`, `${p.nom} ${p.prenom}`].some((n) => normNom(n) === s);
}
// Sentence read by the patient before writing their name (steps 11.2, 12.11): the legal text of the practice's COUNTRY
// (Hebrew in Israel, French in France), whatever the interface's language. Given by the server (`/api/config`,
// app/consentement.py): the same as in the PDF, never copied here. ⚠️ PROVISIONAL text, to be checked by a lawyer
// (6.3d).
function phraseConsentement() {
  const texte = config.consentement || { phrase: "", langue: "he" }; // Israeli text, the only one (13.5c)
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
  // Under “Start recording” (step 11.2): one sentence, and the patient writes their name under it. Shared by the three
  // ways of creating the consultation (recording, audio file, text).
  const phrase = phraseConsentement();
  const consentBloc = h("div", { class: "consent" },
    h("p", { class: "consent-texte", id: "consent-texte",
      lang: phrase.langue, dir: sensDe(phrase.langue) }, phrase.phrase),
    h("label", { for: "consent" }, tr("patient.consent_nom")), consent, consentEtat);
  const consentOk = () => consentementValide(consent.value, p);
  const MANQUE = tr("patient.consent_manque"); // compared with the message shown: the same text, in every language
  let pending = null;
  const go = h("button", { class: "btn", type: "button", disabled: true }, tr("patient.generer"));
  const refresh = () => {
    const ok = consentOk();
    go.disabled = !(ok && pending);
    consentEtat.textContent = !consent.value.trim() ? ""
      : ok ? tr("patient.consent_ok") : tr("patient.consent_pas_identique", { attendu: isoler(attendu) });
    // Consultation ready but no consent: we say why the button stays greyed out.
    if (pending && !ok) flash(msg, MANQUE);
    else if (msg.textContent === MANQUE) flash(msg, "");
  };
  consent.addEventListener("input", refresh);
  const setPending = (v) => { pending = v; refresh(); };
  // Step 11.4: when the recording starts, the server files the consent PDF in the record BEFORE the microphone opens;
  // reused if we start again without changing the name; its id goes with the audio.
  let consentementPdf = null; // { id, nom }
  const recueillirConsentement = async () => {
    if (consentementPdf && consentementPdf.nom === consent.value) return true;
    try {
      const f = await api(avecFuseau(`/patients/${id}/consentements`), { method: "POST", json: { consentement: consent.value } });
      consentementPdf = { id: f.id, nom: consent.value };
      return true;
    } catch (e) { flash(msg, e.message, "err"); return false; }
  };
  // Live listening (step 13.1b2): the consultation is created on the “Start” click, with the consent collected.
  const demarrerDirect = async () => {
    try {
      const c = await api(avecFuseau(`/patients/${id}/consultations/direct`), { method: "POST", json: {
        consentement: consent.value,
        consentement_id: consentementPdf && consentementPdf.nom === consent.value ? consentementPdf.id : null } });
      consentementPdf = null; // attached to this consultation: the next recording will collect a new one
      return c;
    } catch (e) { flash(msg, e.message, "err"); return null; }
  };
  // Draft “in progress”: polled until the AI is done, then opened if the doctor stayed on the file.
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
  // “Generate the report” button: only for the recording (the consent too).
  const ligneGo = h("div", { class: "row", style: "margin-top:.6rem" }, go);
  // Continuous recording (17.5): the file reopened during the listening of THIS patient takes back the same panel,
  // plugged into this page; otherwise a new panel.
  const enCours = enregistrementGlobal && enregistrementGlobal.patientId === id && enregistrementGlobal.pane
    ? enregistrementGlobal : null;
  const liensRec = { onAudio: (blob, ext) => setPending(blob ? { kind: "audio", blob, name: "consultation." + ext, enregistre: true } : null),
    consentOk, avantEnregistrement: recueillirConsentement, qui: { patientId: id, nom: attendu } };
  const directRec = { demarrer: demarrerDirect, fini: finDirect };
  if (enCours) enCours.pane.rebrancher({ liens: liensRec, direct: directRec });
  const panes = {
    rec: enCours ? enCours.pane
      : recorderPane(liensRec.onAudio, liensRec.consentOk, liensRec.avantEnregistrement, directRec, liensRec.qui),
    // Step 12.4: “Audio file” and “Text” removed at the owner's request. “Manual”: nothing is recorded, the doctor
    // writes it themselves. Step 17.4: no more “why” question or PDF of the reason.
    manuel: h("div", { class: "manuel" }, commencer, msgManuel),
  };
  const labels = { rec: tr("patient.onglet_enregistrer"), manuel: tr("patient.onglet_manuel") };
  const tabs = h("div", { class: "tabs", role: "tablist" });
  const show = (key) => {
    // No “Manual” tab during a listening: it would cut the recording (17.5).
    if (key !== "rec" && panes.rec.actif()) { flash(msg, tr("enreg.deja_en_cours"), "err"); return; }
    setPending(null);
    if (key !== "rec") panes.rec.reset();
    for (const [k, el] of Object.entries(panes)) el.hidden = k !== key;
    consentBloc.hidden = key === "manuel"; // without recording: nothing to consent to or generate
    ligneGo.hidden = key === "manuel" || panes.rec.direct; // live listening: “Finish” starts the writing
    tabs.querySelectorAll("button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.k === key)));
  };
  for (const k of Object.keys(panes)) tabs.append(h("button", { type: "button", role: "tab", "data-k": k, onclick: () => show(k) }, labels[k]));

  const stillHere = () => location.hash === "#/p/" + id;
  go.addEventListener("click", async () => {
    go.disabled = true; flash(msg, tr("patient.analyse"));
    try {
      let c;
      const fd = new FormData(); fd.append("audio", pending.blob, pending.name);
      fd.append("consentement", consent.value); // checked and logged by the server (step 7.9)
      // Consent PDF collected at the start of the recording (otherwise, the server creates one now).
      if (pending.enregistre && consentementPdf && consentementPdf.nom === consent.value) {
        fd.append("consentement_id", consentementPdf.id);
      }
      c = await api(avecFuseau(`/patients/${id}/consultations/audio`), { method: "POST", form: fd });
      await attendreBrouillon(c);
    } catch (err) {
      // The consent may have been attached to a failed attempt: a new try will get a new one from the server.
      consentementPdf = null;
      if (stillHere()) { flash(msg, err.message, "err"); refresh(); }
    }
  });

  // Header of the file (step 8.1, tidied in 17.3): photo, identity, allergies and all the actions in the same place;
  // below, two columns: the consultation (what is being done now) on the left, the permanent record on the right. Live
  // listening cut (13.1c2): “Resume”, “Finish” or “Restart”, at the top of “New consultation”.
  const bandeaux = await bandeauxDirect(p, panes.rec, finDirect, enCours && enCours.pane.cid());

  main.append(
    h("div", { class: "fiche-tete" },
      photoPatient(p, msg),
      h("div", { class: "fiche-id" },
        h("h1", {}, `${p.prenom} ${p.nom.toUpperCase()}`),
        identitePatient(p)),
      h("div", { class: "row fiche-actions" },
        h("button", { class: "btn small", onclick: () => { location.hash = "#/edit/" + id; } }, tr("patient.modifier_dossier")),
        // Medical summary to hand to the patient (step 12.6); the full export (JSON) will go into the Archives.
        h("button", { class: "btn ghost small", onclick: async () => {
          try { await ouvrirPdf(`/patients/${id}/resume-medical`, `resume_medical_${id}.pdf`); }
          catch (e) { flash(msg, e.message, "err"); }
        } }, tr("patient.resume_medical")),
        // 19.4: “Delete” put in a “⋯” menu, away from “Edit” (a finger slipping on a phone).
        h("details", { class: "plus-actions" },
          h("summary", { class: "btn ghost small", "aria-label": tr("patient.plus_actions"), title: tr("patient.plus_actions") }, "⋯"),
          h("div", { class: "plus-menu" },
            h("button", { class: "btn danger small", type: "button", onclick: async () => {
              if (!confirm(tr("patient.supprimer_confirmation"))) return;
              try { await api("/patients/" + id, { method: "DELETE" }); await loadPatients(); location.hash = "#/"; }
              catch (e) { flash(msg, e.message, "err"); }
            } }, tr("patient.supprimer_dossier")))))),
    // No allergy noted: nothing (append() would write “null” for a missing element).
    ...[bandeauAllergies(p)].filter(Boolean),
    h("div", { class: "fiche" },
      h("div", {},
        h("section", { class: "panel" }, h("h3", {}, tr("patient.nouvelle_consultation")),
          bandeaux, tabs, panes.rec, panes.manuel, consentBloc, ligneGo, msg),
        documentsPatient(p, docs)),
      h("div", { class: "fiche-droite" }, liensFiche(p, messages, espace), resumeDossier(p))));
  main.releaseMic = () => { if (!panes.rec.actif()) panes.rec.reset(); };
  show("rec");
  // “Start the consultation” (from an appointment): we land on the consent, ready to begin. The address becomes the
  // file's again (the rest of the page compares the address with “#/p/<id>”).
  if (location.hash === `#/p/${id}/consultation`) {
    history.replaceState(null, "", `#/p/${id}`);
    setTimeout(() => { consent.closest(".panel").scrollIntoView({ block: "start" }); consent.focus(); }, 0);
  }
  return id;
}
