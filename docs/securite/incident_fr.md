# Incident de sécurité et fuite de données — procédure (étape 14.6)

À garder imprimée. À faire relire par l'avocat (✋) : les délais et les destinataires ci-dessous sont à confirmer.

## 1. Comment on s'en aperçoit

MedScribe surveille toutes les 15 minutes (`app/alertes.py`) et envoie un message à `ALERT_WEBHOOK_URL` (à régler : un
canal que le propriétaire lit sur son téléphone) :

| Alerte | Ce que ça veut dire | Premier réflexe |
|---|---|---|
| `acces_massif` | un médecin a ouvert 30 dossiers différents ou plus en 15 min | appeler le médecin : est-ce lui ? sinon, fermer ses sessions (changer son mot de passe) |
| `connexions_echouees` | 20 connexions échouées ou plus en 15 min | attaque par devinette : les comptes se verrouillent d'eux-mêmes ; vérifier qu'aucune connexion réussie ne suit (journal des accès) |
| `journal_altere` | le journal des accès ne se relit plus | **incident grave** : quelqu'un a touché à la base ; couper l'accès, garder une copie de la base telle quelle, passer au §2 |
| `rafale_courriels` | la boîte MedScribe d'un médecin a reçu 100 e-mails ou plus (gardés ou refusés) en 15 min (16.5g) | inondation : les limites refusent déjà le surplus ; repérer l'expéditeur (écran « Messagerie », journal) et le faire bloquer chez le fournisseur d'e-mails |
| `envois_massifs` | un médecin a envoyé 50 e-mails ou plus en 15 min (16.5g) | compte peut-être volé (pourriel, fuite par e-mail) : appeler le médecin ; si ce n'est pas lui, fermer ses sessions (changer son mot de passe) |
| `essais_liens` | 15 numéros d'identité faux ou plus en 15 min sur les liens vers des PDF, tous liens confondus (16.5g) | quelqu'un essaie d'ouvrir des documents : chaque lien se bloque après 5 essais ; regarder quels liens (journal des accès, action `lien_echec`) et prévenir les médecins concernés |
| `rafale_demandes_rdv` | 30 demandes de rendez-vous ou plus en 15 min sur la page publique d'un médecin (16.7d) | quelqu'un inonde la page ou bloque les créneaux : les limites par téléphone et par adresse IP freinent déjà ; si cela dure, éteindre la page ou changer son lien (Réglages) et prévenir le médecin |

Autres signes : un médecin dit avoir vu un patient qui n'est pas le sien, un poste volé, un e-mail suspect, une panne
qu'on ne s'explique pas. Dans le doute, traiter comme un incident.

## 2. Les 5 premières heures

1. **Noter l'heure** et qui a découvert quoi (un cahier d'incident : date, heure, faits, qui, décisions).
2. **Contenir** : changer `SECRET_KEY` (ferme toutes les sessions), bloquer le compte concerné, couper l'accès réseau
   de la machine touchée. Ne rien effacer : les journaux servent à comprendre.
3. **Comprendre** : `python -m app.audit` (le journal est-il intact ?), journal des accès du médecin (`/api/audit`),
   dernières sauvegardes (`python -m app.sauvegarde controler FICHIER`).
4. **Décider si des données de santé ont pu être vues, copiées ou perdues.** Si oui : §3.
5. **Remettre en marche** seulement quand la cause est comprise et fermée ; si la clé de chiffrement est en cause :
   `docs/securite/cles_fr.md` (rotation).

## 3. Qui prévenir (à confirmer par l'avocat)

- **L'Autorité de protection de la vie privée** (רשות הגנת הפרטיות) : un incident de sécurité grave touchant une base
  de données à niveau de sécurité moyen ou élevé doit lui être signalé **sans délai** (règlements de 2017 sur la sécurité
  des données). Les données de santé sont du niveau « élevé » dans notre carte des données.
- **Les médecins clients** (ils sont les « détenteurs » de leurs bases, MedScribe leur sert de sous-traitant, voir 14.7)
  : tout de suite, avec ce qu'on sait. Ce sont eux qui, selon l'avocat, préviennent les patients et le ministère de la
  Santé.
- **Les patients** : si le risque pour eux est réel, par le médecin, avec l'avis de l'avocat.
- **L'assurance cyber** (✋ à souscrire) : souvent obligée de prévenir dans un délai court.
- La police (plainte) si l'attaque est criminelle.

Message type aux médecins (à adapter) : *« Le [date] à [heure] nous avons détecté [fait]. Données concernées : [liste].
Données non concernées : [liste]. Ce que nous avons fait : [mesures]. Ce que nous vous recommandons : [mesures]. Contact
direct : [téléphone]. »* Dire ce qu'on sait ET ce qu'on ignore ; ne rien promettre qu'on ne peut pas tenir.

## 4. Après

Rapport écrit (cause, durée, données, mesures), correction (test qui échoue puis correctif, comme pour toute faille),
point avec l'avocat, mise à jour de cette page.

## 5. S'entraîner

- Chaque trimestre : `python -m app.alertes exercice` (accès en masse simulé, vérifie qu'une alerte part et que le
  canal d'alerte la reçoit, ne laisse aucune trace dans le journal).
- Chaque trimestre aussi : restaurer une sauvegarde (`python -m app.sauvegarde controler FICHIER`) et relire ce document
  à voix haute avec les personnes concernées ; noter ce qui manque.
