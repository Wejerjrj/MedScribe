"""MedScribe (plan des modules : docs/architecture.md). Étape 14.3f : journaux sans donnée médicale (messages
d'exception, paramètres d'adresse), pour tout processus qui importe l'application (API, worker, outils)."""

from app.journaux import proteger

proteger()
