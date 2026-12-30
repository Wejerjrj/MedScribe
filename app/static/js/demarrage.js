"use strict";
// MedScribe — Start-up: configuration, language, resumed session or login screen. Loaded last.

// ---------- Start-up ----------

async function boot() {
  try { config = await (await fetch("/api/config")).json(); } catch { config = {}; }
  await appliquerLangue(langueDeLAppareil()); // before any text is shown
  const reset = /^#\/reinitialiser\/([\w-]+)$/.exec(location.hash); // “forgotten password” link received by e-mail
  if (reset) { renderReset(reset[1]); return; }
  if (token) {
    try {
      me = await api("/auth/me");
      await appliquerLangue(me.langue); // the account's language wins over the device's
      renderShell();
      return;
    } catch { token = null; sessionStorage.removeItem("ms_token"); }
  }
  renderAuth();
}
boot();
// Installable site (18.7a): the service worker keeps no data (only the “offline” page); if it does not install, the
// site works as before.
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
// Notification tapped while MedScribe is already open (18.7g): we go to the wanted screen without reloading the page.
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.addEventListener("message", (ev) => {
    if (!ev.data || ev.data.medscribe !== "ouvrir" || !token) return;
    const voulu = new URL(ev.data.lien, location.origin);
    if (voulu.origin === location.origin) location.hash = voulu.hash || "#/";
  });
}
