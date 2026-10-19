# Whisper : comparaison des modèles

Même son (voix de synthèse de Windows, paquets WebM de 30 s, vraie chaîne du serveur), sur ce PC. Mots mal entendus : moyenne pondérée par le nombre de mots dits. Temps réel : ✅ si AUCUN tour n'a dépassé 30 s (sinon les paquets s'accumulent pendant la consultation).

| Modèle | Scénarios | Son | Whisper / durée du son | Tour le plus long | Mots mal entendus | Retard sur le direct (max · à la fin) | Faits entendus mot pour mot | Chiffres perdus · en trop | Médicaments de la liste bien écrits · écrits sans être dits | Alphabet jamais parlé |
|---|---|---|---|---|---|---|---|---|---|---|
| deepdml/faster-whisper-large-v3-turbo-ct2 + hébreu ivrit-ai/whisper-large-v3-turbo-ct2 + langue faster-whisper-base | 8 | 99 min | 0.83 | 98 s ❌ | 8 % | 169 s · 106 s | 74/152 | 33 · 1 | 16/19 · 1 | aucun |
| deepdml/faster-whisper-large-v3-turbo-ct2 | 7 | 34 min | 0.63 | 34 s ❌ | 16 % | 34 s · 34 s | 37/93 | 20 · 1 | 6/13 · 0 | aucun |
| ivrit-ai/whisper-large-v3-turbo-ct2 | 7 | 34 min | 0.78 | 175 s ❌ | 33 % | 207 s · 190 s | 32/93 | 28 · 1 | 6/13 · 0 | arabe, anglais |
| small + langue faster-whisper-base | 7 | 34 min | 0.45 | 27 s ✅ | 20 % | 27 s · 24 s | 23/93 | 38 · 6 | 6/13 · 0 | aucun |
| small | 7 | 34 min | 0.39 | 68 s ❌ | 21 % | 68 s · 13 s | 21/93 | 36 · 9 | 4/13 · 0 | russe-hebreu |
| deepdml/faster-whisper-large-v3-turbo-ct2 + hébreu ivrit-ai/whisper-large-v3-turbo-ct2 + langue faster-whisper-base (13.1f1e2 : sans liste de mots ni garde-fou) | 7 | 34 min | 0.83 | 84 s ❌ | 11 % | 111 s · 55 s | 41/93 | 25 · 1 | 7/13 · 0 | aucun |

Mots mal entendus, scénario par scénario (et le tour le plus long) :

| Modèle | hebreu-simple | russe-hebreu | pieges | compte-fr-he | arabe | anglais | coupure-reprise | hebreu-1h |
|---|---|---|---|---|---|---|---|---|
| deepdml/faster-whisper-large-v3-turbo-ct2 + hébreu ivrit-ai/whisper-large-v3-turbo-ct2 + langue faster-whisper-base | 4 % · 43 s | 10 % · 39 s | 11 % · 37 s | 11 % · 37 s | 26 % · 33 s | 1 % · 31 s | 10 % · 25 s | 6 % · 98 s |
| deepdml/faster-whisper-large-v3-turbo-ct2 | 10 % · 32 s | 40 % · 34 s | 13 % · 34 s | 15 % · 34 s | 24 % · 32 s | 1 % · 27 s | 12 % · 19 s | — |
| ivrit-ai/whisper-large-v3-turbo-ct2 | 5 % · 35 s | 38 % · 33 s | 13 % · 33 s | 12 % · 38 s | 100 % · 175 s | 44 % · 30 s | 10 % · 33 s | — |
| small + langue faster-whisper-base | 18 % · 23 s | 22 % · 20 s | 19 % · 27 s | 27 % · 24 s | 36 % · 18 s | 4 % · 17 s | 23 % · 21 s | — |
| small | 18 % · 14 s | 31 % · 48 s | 18 % · 68 s | 25 % · 50 s | 35 % · 24 s | 4 % · 11 s | 24 % · 10 s | — |
| deepdml/faster-whisper-large-v3-turbo-ct2 + hébreu ivrit-ai/whisper-large-v3-turbo-ct2 + langue faster-whisper-base (13.1f1e2 : sans liste de mots ni garde-fou) | 6 % · 48 s | 11 % · 48 s | 13 % · 32 s | 12 % · 36 s | 26 % · 48 s | 3 % · 84 s | 11 % · 28 s | — |