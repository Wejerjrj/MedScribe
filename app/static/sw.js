"use strict";
// MedScribe — service worker du site installable (étape 18.7a). Il ne garde AUCUNE donnée : l'API, l'audio, les PDF
// et les écrans passent toujours par le réseau, sans lui. Seule une page « hors ligne » (sans rien de personnel) est
// préparée à l'installation, pour la montrer quand l'application s'ouvre sans réseau au lieu d'une page d'erreur.

const VERSION = "medscribe-hors-ligne-1"; // à changer quand la page hors ligne change
const PAGE_HORS_LIGNE = "/static/hors-ligne.html";
const FICHIERS = [PAGE_HORS_LIGNE, "/static/hors-ligne.css", "/static/icones/icone-192.png"];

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
    // Feuille de style et icône de la page hors ligne quand le réseau manque ; tout le reste : le navigateur seul.
    if (FICHIERS.includes(new URL(requete.url).pathname)) {
      ev.respondWith(fetch(requete).catch(() => caches.match(requete)));
    }
    return;
  }
  ev.respondWith(fetch(requete).catch(() => caches.match(PAGE_HORS_LIGNE)));
});
