"use strict";
// MedScribe — Démarrage : configuration, langue, session reprise ou écran de connexion. Chargé en dernier.

// ---------- Démarrage ----------

async function boot() {
  try { config = await (await fetch("/api/config")).json(); } catch { config = {}; }
  await appliquerLangue(langueDeLAppareil()); // avant tout texte affiché
  const reset = /^#\/reinitialiser\/([\w-]+)$/.exec(location.hash); // lien « mot de passe oublié » reçu par e-mail
  if (reset) { renderReset(reset[1]); return; }
  if (token) {
    try {
      me = await api("/auth/me");
      await appliquerLangue(me.langue); // la langue du compte l'emporte sur celle de l'appareil
      renderShell();
      return;
    } catch { token = null; sessionStorage.removeItem("ms_token"); }
  }
  renderAuth();
}
boot();
// Site installable (18.7a) : le service worker ne garde aucune donnée (seulement la page « hors ligne ») ; s'il ne
// s'installe pas, le site marche comme avant.
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
// Notification touchée alors que MedScribe est déjà ouvert (18.7g) : on va sur l'écran voulu sans recharger la page.
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.addEventListener("message", (ev) => {
    if (!ev.data || ev.data.medscribe !== "ouvrir" || !token) return;
    const voulu = new URL(ev.data.lien, location.origin);
    if (voulu.origin === location.origin) location.hash = voulu.hash || "#/";
  });
}
