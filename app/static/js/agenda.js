"use strict";
// MedScribe — Month calendar and appointment window.

// ---------- Calendar: the month view (step 9.3) ----------
// Address: #/agenda/YYYY-MM/YYYY-MM-DD (month shown, day chosen): a reload keeps the view.
// The days are those of the doctor's device (same time zone as the server thanks to avecFuseau).
const cleJour = (d) => d.toLocaleDateString("sv-SE"); // « 2026-10-20 »
// First day of the week (step 11.8b): Sunday in Israel (Hebrew), Monday elsewhere (France, Maghreb...).
// getDay(): 0 = Sunday. Position of a day in the week shown: 0 to 6.
const premierJourSemaine = () => (langue === "he" ? 0 : 1);
const rangDansSemaine = (d) => (d.getDay() - premierJourSemaine() + 7) % 7;

// “Monday 19 October” (without “Today”: in the calendar, the date is what counts).
const libelleCase = (d) => majuscule(d.toLocaleDateString(formatLocal(), { weekday: "long", day: "numeric", month: "long" }));

// Step 19.5: calendar badge = appointments booked online, upcoming, not yet seen.
async function majPastilleAgenda() {
  await majPastille("pastille-agenda", async () => (await api(avecFuseau("/rdv/nouveaux"))).nombre);
}

async function viewAgenda(main) {
  const [, , moisTexte, jourTexte] = location.hash.split("/");
  const auj = cleJour(new Date());
  const [an, mois] = /^\d{4}-\d{2}$/.test(moisTexte || "") ? moisTexte.split("-").map(Number)
    : [new Date().getFullYear(), new Date().getMonth() + 1];
  const premier = new Date(an, mois - 1, 1);
  // Grid from the start of the week of the 1st to the end of the week of the month's last day (5 or 6 weeks).
  const debut = new Date(an, mois - 1, 1 - rangDansSemaine(premier));
  const dernier = new Date(an, mois, 0);
  const fin = new Date(an, mois - 1, dernier.getDate() + 6 - rangDansSemaine(dernier));
  const [rdvs, nouveaux] = await Promise.all([api(avecFuseau(`/rdv?debut=${cleJour(debut)}&fin=${cleJour(fin)}`)),
    api(avecFuseau("/rdv/nouveaux"))]);
  const parJour = {};
  for (const r of rdvs) (parJour[jourDe(r.debut)] = parJour[jourDe(r.debut)] || []).push(r);

  const cleMois = (a, m) => `${a}-${String(m).padStart(2, "0")}`;
  const moisVoisin = (decalage) => { const d = new Date(an, mois - 1 + decalage, 1); return cleMois(d.getFullYear(), d.getMonth() + 1); };
  const dansLeMois = (cle) => cle.startsWith(cleMois(an, mois));
  const choisi = /^\d{4}-\d{2}-\d{2}$/.test(jourTexte || "") ? jourTexte : (dansLeMois(auj) ? auj : cleJour(premier));
  const aller = (m, j) => { location.hash = `#/agenda/${m}` + (j ? "/" + j : ""); };
  const titre = premier.toLocaleDateString(formatLocal(), { month: "long", year: "numeric" });
  // Column headers: the first 7 days of the grid, abbreviated by the browser (“Lun”, “Mon”, “יום ב׳”).
  const entetes = Array.from({ length: 7 }, (_, i) => majuscule(
    new Date(debut.getFullYear(), debut.getMonth(), debut.getDate() + i)
      .toLocaleDateString(formatLocal(), { weekday: "short" }).replace(/\.$/, "")));

  const cases = [];
  for (let d = new Date(debut); d <= fin; d = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1)) {
    const cle = cleJour(d), liste = parJour[cle] || [];
    cases.push(h("button", { type: "button", role: "gridcell",
      class: ["jour", dansLeMois(cle) ? "" : "hors-mois", cle === auj ? "aujourdhui" : "", cle === choisi ? "choisi" : ""].join(" ").trim(),
      "aria-label": liste.length ? tr("agenda.jour_aria", { jour: libelleCase(d), nombre: tr("accueil.nombre_rdv",
        { n: liste.length }) }) : libelleCase(d),
      onclick: () => aller(cle.slice(0, 7), cle) },
      h("span", { class: "jour-num" }, String(d.getDate())),
      liste.length ? h("span", { class: "jour-point", "aria-hidden": "true" }, String(liste.length)) : null,
      // dir=“auto”: the badge takes the direction of its content. Otherwise, in Hebrew, a name in Latin letters that is
      // too long is cut at the start (“…ouveau patient)” instead of “M. Leroy (n…”): seen on the screenshots.
      h("span", { class: "jour-rdv" }, liste.slice(0, 3).map((r) => h("span", { class: "puce-rdv", dir: "auto" },
        h("b", {}, heureDe(r.debut)), " " + r.patient)),
        liste.length > 3 ? h("span", { class: "puce-plus" }, tr("agenda.autres", { n: liste.length - 3 })) : null)));
  }

  // The chosen day: its appointments, to add / edit / cancel.
  const duJour = parJour[choisi] || [];
  const dateChoisie = new Date(choisi + "T00:00:00");
  const jourLong = libelleCase(dateChoisie);
  const ligne = (r) => h("li", {},
    h("span", { class: "j-heure" }, h("strong", {}, heureDe(r.debut)), h("span", {}, tr("commun.minutes", { n: r.duree_minutes }))),
    h("button", { class: "j-patient", type: "button", title: r.patient_id ? tr("commun.ouvrir_dossier") : tr("commun.modifier"),
      onclick: () => { if (r.patient_id) location.hash = "#/p/" + r.patient_id; else fenetreRdv(r); } },
      h("strong", {}, isoler(r.patient)), h("span", {}, r.motif ? isoler(r.motif) : tr("accueil.sans_motif")),
      r.patient_id == null ? h("span", { class: "badge" }, tr("rdv.nouveau_patient")) : null,
      r.en_ligne ? h("span", { class: "badge en-ligne", title: tr("rdv.en_ligne_aide") }, "🌐 " + tr("rdv.en_ligne")) : null,
      r.nouveau ? h("span", { class: "badge nouveau" }, tr("rdv.nouveau")) : null),
    h("button", { class: "btn ghost small", type: "button", onclick: () => fenetreRdv(r) }, tr("commun.modifier")));

  // 19.5: the appointments booked online not yet seen, at the top (even if they fall in another month), then marked as
  // seen.
  const bandeauNouveaux = nouveaux.rendez_vous.length ? h("section", { class: "panel nouveaux-rdv", role: "status" },
    h("h3", {}, "🌐 " + tr("rdv.nouveaux_titre", { n: nouveaux.nombre })),
    h("ul", {}, nouveaux.rendez_vous.map((r) => h("li", {},
      h("button", { class: "lien", type: "button", onclick: () => aller(jourDe(r.debut).slice(0, 7), jourDe(r.debut)) },
        h("span", { class: "badge nouveau" }, tr("rdv.nouveau")), " ", libelleJour(jourDe(r.debut)), " · ",
        heureDe(r.debut), " · ", isoler(r.patient)))))) : null;
  if (nouveaux.nombre) api("/rdv/nouveaux/vus", { method: "POST" }).then(majPastilleAgenda).catch(() => {});

  main.append(
    enTete(tr("agenda.titre"), null,
      h("button", { class: "btn ghost small", type: "button", onclick: () => aller(cleJour(new Date()).slice(0, 7), auj) },
        libelleJour(auj)),
      h("button", { class: "btn", type: "button", onclick: () => fenetreRdv(null, { jour: choisi }) }, tr("accueil.ajouter_rdv"))),
    ...[bandeauNouveaux].filter(Boolean), // append() would write “null”
    h("section", { class: "panel calendrier" },
      h("div", { class: "cal-tete" },
        // ‹ and › flip by themselves in Hebrew and Arabic (“mirrored” characters): “previous” points to the right.
        h("button", { class: "btn ghost small", type: "button", "aria-label": tr("agenda.mois_precedent"),
          onclick: () => aller(moisVoisin(-1)) }, "‹"),
        h("h2", { "aria-live": "polite" }, majuscule(titre)),
        h("button", { class: "btn ghost small", type: "button", "aria-label": tr("agenda.mois_suivant"),
          onclick: () => aller(moisVoisin(1)) }, "›")),
      h("div", { class: "cal-grille", role: "grid", "aria-label": tr("agenda.grille") },
        entetes.map((j) => h("span", { class: "cal-entete", role: "columnheader" }, j)), cases)),
    h("section", { class: "panel jour-detail" },
      h("div", { class: "rdv-tete" },
        h("div", {}, h("h3", {}, jourLong),
          h("p", { class: "who" }, duJour.length ? tr("accueil.nombre_rdv", { n: duJour.length }) : tr("agenda.aucun"))),
        h("button", { class: "btn ghost small", type: "button", onclick: () => fenetreRdv(null, { jour: choisi }) },
          tr("agenda.ajouter_jour"))),
      duJour.length ? h("ul", { class: "jour-liste" }, duJour.map(ligne)) : null));
}

// “Appointment” window: creation (rdv = null) or editing / cancellation. The patient is a patient of the practice
// (searched by name) or a person without a record (free-text name).
function fenetreRdv(rdv, { jour = null, patient = null } = {}) {
  const prochainQuart = () => {
    const d = new Date(Date.now() + 15 * 60000);
    return `${String(d.getHours()).padStart(2, "0")}:${String(Math.floor(d.getMinutes() / 15) * 15).padStart(2, "0")}`;
  };
  const aujourdHui = new Date().toLocaleDateString("sv-SE"); // YYYY-MM-DD in the browser's time zone
  let choisi = rdv && rdv.patient_id ? { id: rdv.patient_id, nom: rdv.patient } : patient;
  const sansDossier = h("input", { type: "checkbox", id: "rdv-nouveau", checked: Boolean(rdv && rdv.patient_id == null) });
  const recherche = h("input", { type: "search", id: "rdv-patient", placeholder: tr("rdv.nom_patient"), autocomplete: "off" });
  const suggestions = h("ul", { class: "suggestions", role: "listbox" });
  const puce = h("div", { class: "puce-patient" });
  const nomLibre = h("input", { type: "text", id: "rdv-nom", maxLength: 120, value: rdv && rdv.patient_id == null ? rdv.patient : "",
    placeholder: tr("rdv.nom_exemple") });
  const date = h("input", { type: "date", id: "rdv-date", required: true,
    value: rdv ? jourDe(rdv.debut) : (jour || aujourdHui) });
  const heure = h("input", { type: "time", id: "rdv-heure", required: true, step: 300, value: rdv ? heureDe(rdv.debut) : prochainQuart() });
  const duree = choix([10, 15, 20, 30, 45, 60, 90].map((m) => [String(m), tr("commun.minutes", { n: m })]), String(rdv ? rdv.duree_minutes : 20));
  const motif = h("input", { type: "text", id: "rdv-motif", maxLength: 300, value: (rdv && rdv.motif) || "",
    placeholder: tr("rdv.motif_exemple") });
  const msg = h("p", { class: "msg", role: "alert" });
  const dialog = h("dialog", { class: "fenetre", "aria-labelledby": "rdv-titre" });

  const dessinerPatient = () => {
    const libre = sansDossier.checked;
    nomLibre.parentElement.hidden = !libre;
    recherche.parentElement.hidden = libre || Boolean(choisi);
    puce.hidden = libre || !choisi;
    puce.replaceChildren(...(choisi ? [h("span", {}, choisi.nom), h("button", { type: "button", "aria-label": tr("rdv.changer_patient"),
      onclick: () => { choisi = null; dessinerPatient(); recherche.focus(); } }, "✕")] : []));
  };
  let minuterie = null;
  recherche.addEventListener("input", () => {
    clearTimeout(minuterie);
    minuterie = setTimeout(async () => {
      const q = recherche.value.trim();
      if (!q) { suggestions.replaceChildren(); return; }
      try {
        const res = await api("/patients?q=" + encodeURIComponent(q));
        suggestions.replaceChildren(...(res.length ? res.slice(0, 8).map((x) => h("li", {},
          h("button", { type: "button", onclick: () => {
            choisi = { id: x.id, nom: `${x.prenom} ${x.nom.toUpperCase()}` };
            recherche.value = ""; suggestions.replaceChildren(); dessinerPatient();
          } }, `${x.nom.toUpperCase()} ${x.prenom}`, x.date_naissance ? h("span", { class: "who" }, " · " + age(x.date_naissance)) : null)))
          : [h("li", { class: "who" }, tr("rdv.aucun_patient"))]));
      } catch (e) { flash(msg, e.message, "err"); }
    }, 250);
  });
  sansDossier.addEventListener("change", dessinerPatient);

  const fermer = () => { dialog.close(); dialog.remove(); };
  const apres = async () => { fermer(); route(); };
  dialog.addEventListener("cancel", (e) => { e.preventDefault(); fermer(); }); // Escape key

  dialog.append(h("form", { onsubmit: async (e) => {
    e.preventDefault();
    const libre = sansDossier.checked;
    if (!libre && !choisi) { flash(msg, tr("rdv.choisir_patient"), "err"); return; }
    const corps = { debut: new Date(`${date.value}T${heure.value}`).toISOString(), // local time → exact instant
      duree_minutes: Number(duree.value), motif: motif.value.trim() || null,
      patient_id: libre ? null : choisi.id, nom_libre: libre ? nomLibre.value.trim() || null : null };
    try { await api(avecFuseau(rdv ? "/rdv/" + rdv.id : "/rdv"), { method: rdv ? "PUT" : "POST", json: corps }); await apres(); }
    catch (err) { flash(msg, err.message, "err"); }
  } },
  h("h2", { id: "rdv-titre" }, rdv ? tr("rdv.titre_modifier") : tr("rdv.titre_nouveau")),
  rdv && h("div", { class: "row fenetre-liens" }, rdv.patient_id != null
    ? [h("button", { class: "btn ghost small", type: "button", onclick: () => { location.hash = "#/p/" + rdv.patient_id; } },
        tr("commun.ouvrir_dossier")),
       h("button", { class: "btn small", type: "button",
         onclick: () => { location.hash = `#/p/${rdv.patient_id}/consultation`; } }, tr("rdv.demarrer_consultation")),
       // Step 16.5e2: confirmation to the patient by e-mail (e-mail consent required; no medical information).
       new Date(rdv.debut) > new Date() && h("button", { class: "btn ghost small", type: "button", id: "rdv-confirmer",
         onclick: async (ev) => {
           const bouton = ev.currentTarget;
           bouton.disabled = true;
           try {
             const a = annonceEnvoi((await api(`/rdv/${rdv.id}/confirmation`, { method: "POST" })).envoi,
               tr("envoi.confirmation_envoyee"));
             flash(msg, a.texte, a.genre);
           } catch (err) { flash(msg, err.message, "err"); }
           bouton.disabled = false;
         } }, "✉️ " + tr("envoi.confirmer_rdv"))]
    : [h("button", { class: "btn small", type: "button", onclick: () => { rdvARattacher = rdv; location.hash = "#/new"; } },
        tr("rdv.creer_dossier"))]),
  // Step 16.7d: booked by the patient on the public page: their contact details, to reach them.
  rdv && rdv.en_ligne && h("p", { class: "note-rdv", role: "note" }, "🌐 " + tr("rdv.en_ligne_aide"),
    rdv.contact_telephone ? [h("br"), "📞 ", h("bdi", { dir: "ltr" }, rdv.contact_telephone)] : null,
    rdv.contact_email ? [h("br"), "✉️ ", h("bdi", { dir: "ltr" }, rdv.contact_email)] : null),
  h("div", { class: "row" }, sansDossier, h("label", { for: "rdv-nouveau", style: "margin:0" }, tr("rdv.sans_dossier"))),
  field(tr("rdv.patient"), recherche, "rdv-patient"), suggestions, puce,
  field(tr("rdv.nom_personne"), nomLibre, "rdv-nom"),
  h("div", { class: "grid3" }, field(tr("rdv.date"), date, "rdv-date"), field(tr("rdv.heure"), heure, "rdv-heure"),
    field(tr("rdv.duree"), duree, "rdv-duree")),
  field(tr("rdv.motif"), motif, "rdv-motif"),
  msg,
  h("div", { class: "row fenetre-actions" },
    h("button", { class: "btn", type: "submit" }, rdv ? tr("commun.enregistrer") : tr("rdv.ajouter")),
    h("button", { class: "btn ghost", type: "button", onclick: fermer }, tr("commun.fermer")),
    rdv && h("button", { class: "btn danger", type: "button", style: "margin-inline-start:auto", onclick: async () => {
      if (!confirm(tr("rdv.annuler_confirmation", { patient: isoler(rdv.patient), heure: heureDe(rdv.debut) }))) return;
      try { await api("/rdv/" + rdv.id, { method: "DELETE" }); await apres(); } catch (err) { flash(msg, err.message, "err"); }
    } }, tr("rdv.annuler")))));
  document.body.append(dialog);
  dessinerPatient();
  dialog.showModal();
  (sansDossier.checked ? nomLibre : choisi ? date : recherche).focus();
}
