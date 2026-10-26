# MedScribe — essai complet de A à Z (étape 18.3, nuit du 26 au 27/10/2026)

Pour toi (le propriétaire) : ce qui a été essayé, ce qui marche, ce qui a été corrigé, comment le vérifier toi-même, et
ce que j'améliorerais pour que le produit soit le meilleur. Sert aussi de base au grand résumé des fonctionnalités (17.10).

## 1. Comment l'essai a été fait

- **Un robot pilote le vrai site dans Chrome**, comme un médecin : il clique, tape, enregistre avec un faux micro,
  télécharge les PDF. Sur une **copie jetable de la démo riche en hébreu** (63 patients, ~250 consultations, agenda de
  5 semaines, e-mails) : rien de réel, et ta démo n'est pas touchée.
- **IA simulée** pour tout l'essai (gratuit). Puis **un petit essai avec la vraie IA** (Haiku, le modèle le moins cher),
  avec ton accord de la nuit : 3 messages à Jarvis et 1 compte-rendu. **Coût réel : ≈ 0,004 $.**
- **Vrai Whisper** (la transcription, sur ton PC, gratuit) : 4,5 min de son en hébreu passées par toute la chaîne d'écoute.
- **Charge réaliste** : 2 068 patients (un médecin de famille israélien en a ~2 000).
- **Les tests automatiques** : 2 822 tests, tous verts avant les corrections (et après).

| Partie | Résultat |
|---|---|
| Toutes les pages du site (accueil, agenda sur 6 mois et 14 jours, 6 dossiers de messagerie, 24 e-mails, réglages, compte, archives, les 63 fiches, leurs pages « historique », « messages », « modifier », ~250 consultations) | **526 pages × 2 largeurs** (grand écran 1440 px et téléphone 390 px) : **0 erreur JavaScript, 0 erreur du serveur, 0 débordement**, temps moyen **29 ms** par page (la plus lente : 155 ms) |
| Parcours du médecin (48, détaillés au §2) | **48 / 48 marchent** après les corrections |
| 2 068 patients | menu, recherche, accueil, messagerie : **10 à 26 ms** par écran |
| Vrai Whisper (hébreu, 4,5 min) | **4 % de mots mal entendus**, 3/3 médicaments justes, 0 chiffre inventé ; 3 chiffres écrits en lettres (« שלוש ימים ») ; plus lent que le direct sur ton portable (déjà prévu en phase 15, carte graphique) |
| Vraie IA (Haiku) | Jarvis 3/3 (rendez-vous, posologie, allergie en hébreu) ; compte-rendu 100 % (médicaments, symptômes, examens, rien d'inventé) |

## 2. Chaque fonction : résultat et comment la vérifier toi-même

Lance la démo (double-clic sur **« Lancer la démo.bat »**, puis http://localhost:8001, identifiants affichés sur la page).
✅ = essayé par le robot et marche. 👤 = ne peut être essayé que par toi (vrai micro, vrai téléphone, vrais envois).

### Connexion et compte
| Fonction | Résultat | Pour vérifier toi-même |
|---|---|---|
| Connexion | ✅ | Page de connexion → « התחברות » (identifiants déjà remplis en démo). |
| Mot de passe oublié | ✅ (e-mail simulé) | Déconnexion → « שכחת את הסיסמה? » → ton e-mail → message identique que le compte existe ou non. |
| Inscription d'un médecin | ✅ → page de signature | « יצירת חשבון » → profil complet → la page demande ta signature (« Plus tard » possible). |
| Double authentification | ✅ activée, reconnexion avec code, désactivée avec un code de secours | Réglages → « הפעלת אימות דו-שלבי » → scanner le QR avec Google Authenticator → code → garder les 10 codes. 👤 avec ton vrai téléphone. |
| Changer le mot de passe | ✅ | Réglages → bas de page → ancien + nouveau deux fois. |
| Déconnexion après 15 min sans rien toucher | ✅ (message clair) | Laisser l'onglet 15 min. |
| Profil, photo du médecin, signature dessinée | ✅ | Menu du compte → « החשבון שלי » → enregistrer le profil, ajouter une photo, dessiner la signature. |

### Patients
| Fonction | Résultat | Pour vérifier toi-même |
|---|---|---|
| Menu des patients, recherche | ✅ (corrigé en 18.3a, voir §3) | Taper « כהן » dans « חיפוש מטופל ». |
| Nouveau patient (ת״ז, caisse, +972, e-mail, accords SMS / e-mail, allergies…) | ✅ | « + מטופל חדש » → tout remplir → la fiche montre « +972 », « SMS ✓ », le bandeau rouge des allergies. |
| Modifier le dossier | ✅ | Fiche → « עריכת התיק ». |
| Photo du patient | ✅ | Clic sur la pastille 📷 de la fiche. |
| Résumé médical PDF pour le patient | ✅ (48 Ko) | Fiche → « סיכום רפואי (PDF) ». |
| Supprimer : archivé s'il a des consultations validées, sinon effacé | ✅ | Fiche → « מחיקה » ; le retrouver dans Réglages → Archives. |
| Archives : lire, restaurer ; Zikaron | ✅ (Zikaron simulé en démo) | Réglages → « 🗄️ כניסה לארכיון » → taper un nom → ouvrir → « שחזור התיק ». |

### Consultation
| Fonction | Résultat | Pour vérifier toi-même |
|---|---|---|
| Consentement (le patient tape son nom) | ✅ | Fiche → taper « prénom nom » sous la phrase en hébreu → « ✓ ההסכמה התקבלה ». |
| Enregistrement en direct → « Terminer » → brouillon | ✅ (faux micro) | « התחלת הקלטה » → parler → « סיום ». 👤 **avec ton vrai micro** (le robot n'a qu'un faux son). |
| Enregistrement qui continue en changeant de page (barre en haut) | ✅ | Pendant l'enregistrement, ouvrir l'agenda → barre « הקלטה פעילה » → « סיום » depuis la barre → « פתיחה ». |
| Corriger le brouillon, médicament du registre | ✅ (corrigé en 18.3b) | Taper « acamol » dans « חיפוש תרופה » → Entrée. Taper « Doliprane » : refusé, avec « Paracetamol ». |
| Valider (verrouillé) | ✅ | « נבדק — אישור » → plus rien ne se modifie. |
| PDF compte-rendu, ordonnance, consentement | ✅ (47–49 Ko) | Consultation validée → « PDF סיכום ביקור », « PDF מרשם », « הסכמה ». |
| Compléments datés | ✅ | Consultation validée → écrire → « הוספת התוספת ». |
| Correction après validation (ancienne version gardée) | ✅ | « עריכה » → raison → enregistrer → « היסטוריית שינויים (1) ». |
| Consultation manuelle (sans enregistrement) | ✅ | Fiche → onglet « ידני » → « התחלת הביקור ». |
| Envoyer le PDF au patient par lien sécurisé ; révoquer | ✅ (e-mail simulé) | Consultation validée → « שליחת הקישור למטופל » → la liste montre le lien → « ביטול ». 👤 vrai e-mail : quand le fournisseur sera branché (16.5h). |
| Page du patient : il tape son ת״ז → PDF ; 5 essais faux → lien bloqué | ✅ | (Lien reçu par e-mail : seulement avec un vrai fournisseur.) |

### Documents, messages, messagerie
| Fonction | Résultat | Pour vérifier toi-même |
|---|---|---|
| Déposer un PDF reçu (bilan) → relire → valider | ✅ (lecture par l'IA simulée en démo) | Fiche → « הוספת PDF ». |
| Prévenir le patient de ses résultats (SMS) | ✅ (simulé) | Document validé → « להודיע למטופל » → « הכנת ההודעה » → texte proposé → envoyer. 👤 vrai SMS : fournisseur à choisir (phase 11). |
| Pages « historique » et « messages envoyés » | ✅ | Fiche → les deux boutons à droite. |
| Messagerie : lire, rattacher / détacher un patient, répondre, non lu | ✅ (envoi simulé) | Menu ✉️. |
| Pièce jointe → téléchargée → « documents reçus » du patient | ✅ (ajouté à la démo riche en 18.3c) | E-mail « תוצאות בדיקות דם » → « הורדה » → « הוספה למסמכים שהתקבלו ». |

### Agenda, tâches, rendez-vous en ligne
| Fonction | Résultat | Pour vérifier toi-même |
|---|---|---|
| Ajouter, déplacer, annuler un rendez-vous ; chevauchement refusé | ✅ (« חופף לתור של 08:00… ») | Accueil → « + תור » ; agenda → un jour → « עריכה ». |
| Rendez-vous « sans dossier » → créer le dossier depuis le rendez-vous | ✅ (le rendez-vous suit le dossier) | Agenda → cocher « מטופל חדש (עדיין אין תיק) » → ouvrir → « פתיחת תיק ». |
| Tâches : ajouter, cocher, décocher, supprimer | ✅ (corrigé en 18.3d) | Accueil, colonne de gauche. |
| Page publique : allumer, lien, un patient choisit jour + heure, code à 6 chiffres → rendez-vous dans ton agenda (🌐) | ✅ | Réglages → « זימון תורים מקוון » → cocher → enregistrer → ouvrir le lien dans un autre onglet. En démo le code s'affiche à l'écran ; 👤 vrai SMS / e-mail plus tard. |

### Réglages et Jarvis
| Fonction | Résultat | Pour vérifier toi-même |
|---|---|---|
| Thème sombre / clair / automatique | ✅ | Réglages → « מראה ». |
| Couleur du site (arc-en-ciel) | ✅ | Réglages → glisser → « שמירה » → « הצבע המקורי ». |
| Les 6 langues (hébreu et arabe de droite à gauche) | ✅ aucune phrase non traduite | Réglages → langue. |
| Export du cabinet (ZIP) et son import (doublons reconnus) | ✅ (43 Mo, 11 s pour la démo riche) | Réglages → « 📦 ». |
| Import de patients depuis un fichier Excel (CSV) | ✅ | Réglages → « הורדת קובץ דוגמה » → le choisir dans « ייבוא מטופלים ». |
| Jarvis : message, dictée au micro, ⚙️ préférences | ✅ (simulé en démo) ; vraie IA : 3/3 | 🤖 en bas → écrire ; 🎤 ; ⚙️. 👤 avec la vraie IA : il faut lancer le site hors démo (coût par message ~0,03 $ sur Opus). |

### Ce que le robot ne peut pas essayer (à faire par toi, déjà dans ta liste ✋ de la ROADMAP)
Ton vrai micro (17.5), un vrai téléphone pour la 2FA, de vrais e-mails et SMS (fournisseurs pas encore choisis), Safari
sur iPhone, Docker, et surtout **un vrai médecin** qui l'utilise une journée.

## 3. Défauts trouvés et corrigés cette nuit (un commit chacun)

| # | Défaut | Ce que ça faisait au médecin | Correction |
|---|---|---|---|
| 18.3a | Le menu s'arrêtait à **100 patients** et affichait « מטופלים (100) » pour 2 000 | Les patients après le 100ᵉ (ordre alphabétique) n'apparaissaient que par la recherche, et le nombre était faux | Vrai total + « להציג עוד » (pages de 100, sans doublon) |
| 18.3b | « acamol » ou « Acamol 500 mg » tapé à la main → « התרופה לא נמצאה » | Il fallait cliquer exactement « ACAMOL » dans la liste ; taper vite était refusé. L'exemple du champ était « Doliprane », un médicament refusé en Israël | Le serveur juge le nom comme dans le brouillon ; « Doliprane » refusé avec sa molécule ; Entrée = ajouter ; exemple « Acamol » |
| 18.3c | Démo riche : 14 téléphones inexistants, aucun e-mail avec pièce jointe | « יש לבדוק את המדינה » sur des fiches de la démo ; impossible d'essayer « documents reçus » | Vrais numéros ; 2 bilans PDF joints |
| 18.3d | Nom du patient coupé en deux dans les tâches | « סמאר » en fin de ligne, « ביטון » dessous | Le nom passe à la ligne d'un bloc |

## 4. Ce que j'améliorerais pour que MedScribe soit le meilleur (classé par valeur pour le médecin)

Rien de cela n'est commencé : chaque idée deviendrait une étape de la ROADMAP **si tu le veux**. ✋ = un choix qui te
revient (produit, prix, droit).

**Valeur très haute — ce qui fait gagner du temps chaque jour**
1. **« Renouveler l'ordonnance » en un clic** (sur une consultation validée ou par Jarvis) : en médecine de famille en
   Israël, une grande partie des visites sont des renouvellements de traitement chronique. Une consultation manuelle
   pré-remplie avec les mêmes médicaments, à relire et valider.
2. **Mes médicaments fréquents** : les 20 que le médecin prescrit le plus, proposés en premier avec leur posologie
   habituelle (appris de SES ordonnances validées, rien d'inventé).
3. **Rôle « secrétaire »** ✋ : un second compte du cabinet qui gère l'agenda, les rendez-vous en ligne et la messagerie
   sans voir le contenu médical. Indispensable pour vendre à des cabinets de plus d'une personne.
4. **Ordonnance numérique des caisses (מרשם דיגיטלי)** ✋ : envoyer l'ordonnance directement au système de la caisse du
   patient plutôt qu'un PDF ; demande un accord avec les caisses (Clalit, Maccabi…). Énorme argument de vente, long à obtenir.

**Valeur haute — confort et confiance**
5. **Export du cabinet en arrière-plan** : aujourd'hui le ZIP se fabrique pendant la requête (11 s pour la démo ;
   pour 2 000 patients × 10 consultations, ~20 minutes : le navigateur ou le serveur couperait avant). À faire avant de
   vendre : fabrication par le worker, barre de progression, lien de téléchargement chiffré.
6. **Accueil plus calme quand il y a beaucoup de tâches** : 17 tâches allongent beaucoup l'accueil ; grouper « en
   retard / aujourd'hui / plus tard » et replier au-delà de 5.
7. **Notification d'un rendez-vous pris en ligne** (pastille comme la messagerie) : aujourd'hui le médecin ne le voit
   qu'en ouvrant l'agenda.
8. **Bouton « Supprimer » moins exposé sur la fiche** : il est à côté de « Modifier » ; le ranger dans un menu « ⋯ »
   (la suppression demande déjà une confirmation, mais un clic de trop reste possible sur téléphone).
9. **Proposer l'envoi au patient seulement s'il a donné son accord e-mail** (sinon expliquer pourquoi le bouton est gris).

**Valeur moyenne — pour la vente**
10. **Reçus / factures (קבלה, חשבונית)** ✋ pour les médecins privés (règles fiscales israéliennes).
11. **Tableau de bord** : consultations par semaine, patients nouveaux, rendez-vous en ligne pris, temps gagné.
12. **Raccourci clavier « chercher partout »** (Ctrl+K : patient, consultation, document).
13. **Espace patient (17.9)** et **application iOS (18.7)**, déjà prévus.

**Pour la vitesse du travail de développement (18.5)**
14. **Suite de tests 3 fois plus rapide** : chaque test recrée toute la base (~0,4 s × 2 822 tests ≈ 19 min des 25 min) ;
    créer la base une fois et vider les tables suffirait.

## 5. Coût de la nuit
Vraie IA : 3 messages à Jarvis (≈ 0,003 $) + 1 compte-rendu (≈ 0,001 $) sur Haiku = **≈ 0,004 $** (sur tes 0,10 $).
Tout le reste était gratuit (IA simulée, Whisper sur ton PC).
