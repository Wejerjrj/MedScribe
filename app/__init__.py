"""MedScribe (module map: docs/architecture.md). Step 14.3f: logs without medical data (exception messages, address
parameters), for every process that imports the application (API, worker, tools)."""

from app.journaux import proteger

proteger()
