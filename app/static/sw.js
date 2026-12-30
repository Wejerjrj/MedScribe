"use strict";
// MedScribe — service worker of the installable site (step 18.7a). It keeps NO data: the API, the audio, the PDFs and
// the screens always go through the network, without it. Only an “offline” page (with nothing personal) is prepared at
// installation, to show it when the application opens without a network instead of an error page.

const VERSION = "medscribe-hors-ligne-1"; // to be changed when the offline page changes
const PAGE_HORS_LIGNE = "/static/hors-ligne.html";
const FICHIERS = [PAGE_HORS_LIGNE, "/static/hors-ligne.css", "/static/icones/icone-192.png"];
const ICONE = FICHIERS[2];

self.addEventListener("install", (ev) => {
  ev.waitUntil(caches.open(VERSION).then((cache) => cache.addAll(FICHIERS)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (ev) => {
  ev.waitUntil(caches.keys()
    .then((noms) => Promise.all(noms.filter((nom) => nom !== VERSION).map((nom) => caches.delete(nom))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (ev) => {
  const requete = ev.request;
  if (requete.mode !== "navigate") {
    // Stylesheet and icon of the offline page when the network is missing; everything else: the browser alone.
    if (FICHIERS.includes(new URL(requete.url).pathname)) {
      ev.respondWith(fetch(requete).catch(() => caches.match(requete)));
    }
    return;
  }
  ev.respondWith(fetch(requete).catch(() => caches.match(PAGE_HORS_LIGNE)));
});

// Notifications (step 18.7g): the text comes from the server and never contains a name or medical data (app/push.py).
// Tapping the notification opens MedScribe on the indicated screen, without reloading a page already open (a recording
// in progress would go on).
self.addEventListener("push", (ev) => {
  let m = {};
  try { m = ev.data ? ev.data.json() : {}; } catch { m = {}; }
  ev.waitUntil(self.registration.showNotification(m.titre || "MedScribe",
    { body: m.texte || "", icon: ICONE, badge: ICONE, tag: m.lien || "medscribe", data: { lien: m.lien || "/" } }));
});

self.addEventListener("notificationclick", (ev) => {
  ev.notification.close();
  const voulu = new URL((ev.notification.data && ev.notification.data.lien) || "/", self.location.origin);
  const lien = voulu.origin === self.location.origin ? voulu.href : self.location.origin + "/"; // never another site
  ev.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((fenetres) => {
    const ouverte = fenetres.find((f) => new URL(f.url).origin === self.location.origin);
    if (!ouverte) return self.clients.openWindow(lien);
    ouverte.postMessage({ medscribe: "ouvrir", lien });
    return ouverte.focus();
  }));
});
