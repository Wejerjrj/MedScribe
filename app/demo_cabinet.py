"""Démo complète d'un cabinet de médecine générale en activité depuis 18 mois (étape 12.1, demande du propriétaire :
« comme si c'est un docteur qui utilise l'application depuis longtemps »). Données 100 % fictives.

Deux cabinets (étape 12.15c) : celui-ci, parisien (les tests, le PDF de vente en français), et un cabinet israélien en
hébreu (`app/demo_cabinet_il.py` : la démo, les PDF de vente en hébreu et en anglais), remplis par la même fonction
`remplir(db, pays)`. Ce qui les distingue est rassemblé dans un `Cabinet`.

Utilisée par `python -m tools.demo` (base séparée `demo.db`, IA simulée), jamais par la vraie base. Tout est daté par
rapport au moment du remplissage : l'agenda est toujours celui de la semaine en cours. `remplir` ne fait rien si le
compte de démo existe déjà (remise à zéro : `python -m tools.demo --reset`).

La petite démo de `app/demo.py` reste celle de l'aperçu de l'interface (`tools/apercu_ui.py`) et de la démo publique.
"""

import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from io import BytesIO
from zoneinfo import ZoneInfo

from reportlab.pdfgen import canvas
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import consentement, fichiers, rappels, resultats, sms
from app import demo_cabinet_il as israel
from app import pays as pays_cabinet
from app.config import get_settings
from app.demo import DEMO_EMAIL
from app.i18n import t
from app.llm import PROMPT_VERSION
from app.models import Consultation, Doctor, Patient, RendezVous, Tache
from app.pdf import _affichage, _fonts
from app.routers import agenda
from app.security import hash_password

MEDECIN = {"full_name": "Hélène Vasseur", "specialty": "Médecine générale", "rpps": "10002345678",
           "adresse_cabinet": "12 rue des Lilas", "code_postal": "75011", "ville": "Paris", "telephone": "+33143000000",
           "prompt_personnalise": "Comptes-rendus concis, phrases courtes. Abréviations courantes acceptées (HTA, "
                                  "BPCO, FA)."}

# ---------- Les patients et leur histoire ----------
# Consultation : (il y a N jours, motif, symptômes, diagnostic, [(médicament, posologie)], examens, recommandations,
#                 ce que dit le patient, complément éventuel (N jours après, texte)).
PATIENTS = [
    {"nom": "Martin", "prenom": "Élise", "sexe": "F", "naissance": date(1958, 3, 14), "tel": "+33612345601",
     "adresse": "8 rue des Tilleuls, 75011 Paris", "allergies": "Pénicilline (urticaire en 2015)",
     "antecedents": "Diabète de type 2 (2012) ; hypertension artérielle",
     "traitements": "Metformine 1000 mg matin et soir ; Amlodipine 10 mg le matin", "poids": 78, "taille": 162,
     "groupe": "A+", "sms": True,
     "consultations": [
         (520, "Contrôle du diabète et renouvellement", ["Fatigue"], "Diabète de type 2 équilibré",
          [("Metformine 1000 mg", "1 comprimé matin et soir, 3 mois")], ["HbA1c", "Créatinine"],
          "Marche 30 minutes par jour.", "Je viens pour mon renouvellement, je suis un peu fatiguée en ce moment.",
          (10, "HbA1c reçue : 7,1 %. Objectif atteint.")),
         (410, "Toux et fièvre depuis trois jours", ["Toux", "Fièvre", "Fatigue"], "Bronchite aiguë",
          [("Paracétamol 1 g", "1 comprimé 3 fois par jour pendant 5 jours")], [], "Repos, bien s'hydrater.",
          "Je tousse depuis trois jours et j'ai de la fièvre le soir.", None),
         (330, "Contrôle de la tension", ["Céphalées matinales"], "HTA insuffisamment contrôlée",
          [("Amlodipine 10 mg", "1 comprimé le matin")], ["Ionogramme sanguin"], "Réduire le sel.",
          "J'ai souvent mal à la tête le matin, et ma tension à la pharmacie était à 16.", None),
         (200, "Renouvellement", [], "Diabète et HTA équilibrés",
          [("Metformine 1000 mg", "1 comprimé matin et soir, 3 mois"), ("Amlodipine 10 mg", "1 comprimé le matin")],
          ["HbA1c", "Bilan lipidique"], "", "Tout va bien, je viens pour mes médicaments.", None),
         (90, "Douleur du genou droit", ["Douleur du genou droit"], "Gonarthrose probable",
          [("Paracétamol 1 g", "1 comprimé jusqu'à 3 fois par jour si douleur")], ["Radiographie du genou droit"],
          "Garder une activité physique douce.", "J'ai mal au genou droit quand je monte les escaliers.",
          (20, "Radiographie : pincement fémoro-tibial interne, gonarthrose confirmée.")),
         (12, "Contrôle du diabète", ["Soif"], "Diabète à surveiller",
          [("Metformine 1000 mg", "1 comprimé matin et soir, 3 mois")], ["HbA1c", "Glycémie à jeun"],
          "Revoir l'alimentation, limiter les sucres rapides.", "J'ai souvent soif ces derniers temps.", None),
     ]},
    {"nom": "Bernard", "prenom": "Louis", "sexe": "M", "naissance": date(1946, 7, 2), "tel": "+33612345602",
     "adresse": "3 avenue Parmentier, 75011 Paris",
     "antecedents": "BPCO (ancien fumeur, 40 paquets-années) ; fibrillation atriale",
     "traitements": "Apixaban 5 mg matin et soir ; Tiotropium 18 µg une inhalation le matin", "poids": 70,
     "taille": 175, "sms": True,
     "consultations": [
         (480, "Essoufflement à l'effort", ["Essoufflement", "Toux grasse"], "Exacerbation de BPCO",
          [("Amoxicilline 1 g", "1 comprimé matin et soir pendant 7 jours"),
           ("Prednisolone 20 mg", "2 comprimés le matin pendant 5 jours")], [], "Consulter si fièvre ou aggravation.",
          "Je suis essoufflé dès que je marche un peu, et je crache plus que d'habitude.", None),
         (300, "Palpitations", ["Palpitations"], "Fibrillation atriale connue, fréquence contrôlée", [],
          ["ECG", "Ionogramme sanguin"], "", "J'ai senti mon cœur s'emballer deux fois cette semaine.", None),
         (150, "Vaccination contre la grippe et renouvellement", [], "Vaccination faite",
          [("Apixaban 5 mg", "1 comprimé matin et soir, 3 mois")], [], "", "Je viens pour le vaccin.", None),
         (40, "Toux persistante depuis un mois", ["Toux"], "Toux chronique chez un patient BPCO",
          [], ["Radiographie thoracique"], "Arrêt complet du tabac maintenu, bravo.",
          "Je tousse depuis un mois, surtout le matin.", None),
     ]},
    {"nom": "Dubois", "prenom": "Camille", "sexe": "F", "naissance": date(1991, 11, 23), "tel": "+33612345603",
     "adresse": "17 rue Oberkampf, 75011 Paris", "allergies": "Arachide (œdème de Quincke en 2019)",
     "antecedents": "Asthme depuis l'enfance", "traitements": "Salbutamol 100 µg 2 bouffées si gêne",
     "poids": 58, "taille": 165, "groupe": "O+", "sms": True,
     "consultations": [
         (400, "Crise d'asthme après l'effort", ["Sifflements", "Essoufflement"], "Asthme partiellement contrôlé",
          [("Budésonide/formotérol 200/6 µg", "1 inhalation matin et soir")], ["Explorations fonctionnelles respiratoires"],
          "Toujours avoir son salbutamol sur soi.", "J'ai eu une crise en courant, j'ai dû prendre ma Ventoline trois fois.",
          None),
         (220, "Mal de gorge et fièvre", ["Mal de gorge", "Fièvre"], "Angine virale (test rapide négatif)",
          [("Paracétamol 1 g", "1 comprimé 3 fois par jour si fièvre")], [], "",
          "J'ai très mal à la gorge depuis hier, avec de la fièvre.", None),
         (60, "Renouvellement du stylo d'adrénaline", [], "Allergie à l'arachide, trousse d'urgence à jour",
          [("Adrénaline 0,3 mg stylo auto-injecteur", "1 injection en cas de réaction grave, 2 stylos")], [], "",
          "Mon stylo d'adrénaline arrive à expiration.", None),
     ]},
    {"nom": "Thomas", "prenom": "Hugo", "sexe": "M", "naissance": date(2016, 5, 9), "tel": "+33612345604",
     "adresse": "5 rue de la Roquette, 75011 Paris", "antecedents": "Otites à répétition (2019-2021)", "poids": 31,
     "taille": 138, "sms": True,
     "consultations": [
         (380, "Fièvre et douleur à l'oreille", ["Fièvre", "Douleur de l'oreille gauche"], "Otite moyenne aiguë gauche",
          [("Amoxicilline 500 mg/5 ml", "1 dose-poids matin et soir pendant 8 jours")], [], "",
          "Il a de la fièvre depuis hier soir et il se tient l'oreille.", None),
         (120, "Certificat pour le football", [], "Examen normal, pas de contre-indication", [], [], "",
          "On a besoin d'un certificat pour son club de foot.", None),
         (25, "Toux la nuit", ["Toux nocturne", "Nez qui coule"], "Rhinopharyngite",
          [("Sérum physiologique", "Lavages de nez 3 fois par jour")], [], "Surélever la tête du lit.",
          "Il tousse beaucoup la nuit depuis quatre jours.", None),
     ]},
    {"nom": "Robert", "prenom": "Nathalie", "sexe": "F", "naissance": date(1972, 2, 17), "tel": "+33612345605",
     "adresse": "42 boulevard Voltaire, 75011 Paris", "antecedents": "Hypothyroïdie (Hashimoto, 2018)",
     "traitements": "Lévothyroxine 88 µg le matin à jeun", "poids": 69, "taille": 168, "sms": True,
     "consultations": [
         (360, "Fatigue et prise de poids", ["Fatigue", "Prise de poids"], "Hypothyroïdie à réévaluer",
          [], ["TSH"], "", "Je suis épuisée et j'ai pris quatre kilos sans raison.",
          (6, "TSH reçue : 5,8 mUI/L. Lévothyroxine augmentée à 88 µg.")),
         (180, "Contrôle de la thyroïde", [], "Hypothyroïdie équilibrée",
          [("Lévothyroxine 88 µg", "1 comprimé le matin à jeun, 6 mois")], [], "",
          "Je me sens beaucoup mieux depuis l'augmentation.", None),
         (20, "Contrôle de la TSH", ["Palpitations"], "Hypothyroïdie traitée, palpitations à explorer", [],
          ["TSH", "T4 libre"], "", "J'ai des palpitations depuis quelques jours.", None),
     ]},
    {"nom": "Petit", "prenom": "Julien", "sexe": "M", "naissance": date(1985, 9, 30), "tel": "+33612345606",
     "adresse": "9 rue Saint-Maur, 75011 Paris", "antecedents": "Lombalgies chroniques", "poids": 82, "taille": 181,
     "sms": False,
     "consultations": [
         (450, "Douleur du bas du dos après un déménagement", ["Lombalgie"], "Lombalgie commune aiguë",
          [("Ibuprofène 400 mg", "1 comprimé 3 fois par jour pendant 5 jours, au repas")], [],
          "Rester actif, éviter le repos au lit.", "J'ai porté des cartons et depuis j'ai très mal au bas du dos.", None),
         (250, "Entorse de la cheville gauche au football", ["Douleur de la cheville", "Gonflement"],
          "Entorse bénigne de la cheville gauche", [("Paracétamol 1 g", "1 comprimé jusqu'à 3 fois par jour")], [],
          "Glace, repos, chevillère 3 semaines.", "Je me suis tordu la cheville au foot dimanche.", None),
         (70, "Lombalgie qui revient", ["Lombalgie"], "Lombalgie chronique",
          [], ["Kinésithérapie (10 séances)"], "Programme d'exercices à la maison.",
          "Le mal de dos revient tous les mois.", None),
     ]},
    {"nom": "Durand", "prenom": "Sarah", "sexe": "F", "naissance": date(1979, 4, 11), "tel": "+972541234567",
     "adresse": "21 rue Amelot, 75011 Paris", "allergies": "Aspirine (crise d'asthme)",
     "antecedents": "Migraines avec aura", "traitements": "Sumatriptan 50 mg en cas de crise", "sms": True,
     "langue": "he",
     "consultations": [
         (340, "Migraines plus fréquentes", ["Céphalées", "Troubles visuels"], "Migraine avec aura",
          [("Sumatriptan 50 mg", "1 comprimé au début de la crise, 2 par jour au plus")], [],
          "Tenir un agenda des crises.", "יש לי מיגרנות כמעט כל שבוע, עם הבזקי אור לפני.", None),
         (100, "Renouvellement", [], "Migraine stable",
          [("Sumatriptan 50 mg", "1 comprimé au début de la crise, 6 mois")], [], "",
          "Je viens pour renouveler mon traitement.", None),
     ]},
    {"nom": "Leroy", "prenom": "Michel", "sexe": "M", "naissance": date(1952, 12, 1), "tel": "+33612345608",
     "adresse": "30 rue de Charonne, 75011 Paris", "antecedents": "Hypercholestérolémie ; gonarthrose bilatérale",
     "traitements": "Atorvastatine 20 mg le soir", "poids": 85, "taille": 172, "groupe": "B+", "sms": True,
     "consultations": [
         (500, "Renouvellement", [], "Hypercholestérolémie traitée",
          [("Atorvastatine 20 mg", "1 comprimé le soir, 6 mois")], ["Bilan lipidique"], "", "Je viens pour ma statine.",
          (12, "LDL reçu : 1,02 g/L, objectif atteint.")),
         (270, "Douleurs des deux genoux", ["Douleurs des genoux"], "Gonarthrose bilatérale",
          [("Paracétamol 1 g", "1 comprimé jusqu'à 3 fois par jour")], [], "Perte de poids conseillée.",
          "Mes genoux me font de plus en plus mal.", None),
         (50, "Renouvellement", [], "Hypercholestérolémie traitée",
          [("Atorvastatine 20 mg", "1 comprimé le soir, 6 mois")], [], "", "Renouvellement, tout va bien.", None),
     ]},
    {"nom": "Moreau", "prenom": "Inès", "sexe": "F", "naissance": date(2003, 6, 18), "tel": "+33612345609",
     "adresse": "6 passage Thiéré, 75011 Paris", "allergies": "Acariens", "sms": True,
     "consultations": [
         (300, "Nez qui coule et éternuements", ["Rhinorrhée", "Éternuements"], "Rhinite allergique",
          [("Desloratadine 5 mg", "1 comprimé par jour pendant 1 mois")], [], "Housses anti-acariens.",
          "J'éternue tout le temps et j'ai le nez qui coule le matin.", None),
         (45, "Consultation de contraception", [], "Contraception orale, pas de contre-indication",
          [("Lévonorgestrel/éthinylestradiol 100/20 µg", "1 comprimé par jour, 21 jours sur 28")], [], "",
          "Je voudrais commencer une pilule.", None),
     ]},
    {"nom": "Simon", "prenom": "Karim", "sexe": "M", "naissance": date(1968, 8, 25), "tel": "+33612345610",
     "adresse": "11 rue Popincourt, 75011 Paris", "antecedents": "Hypertension artérielle",
     "traitements": "Ramipril 5 mg le matin", "poids": 90, "taille": 178, "sms": True, "langue": "ar",
     "consultations": [
         (420, "Découverte d'une tension élevée", ["Céphalées"], "Hypertension artérielle",
          [("Ramipril 2,5 mg", "1 comprimé le matin")], ["Ionogramme sanguin", "Créatinine"],
          "Automesure tensionnelle à domicile.", "La pharmacie m'a dit que ma tension était haute.", None),
         (210, "Contrôle de la tension", [], "HTA insuffisamment contrôlée",
          [("Ramipril 5 mg", "1 comprimé le matin")], [], "", "Mes mesures à la maison sont autour de 15.", None),
         (30, "Contrôle", [], "HTA équilibrée", [("Ramipril 5 mg", "1 comprimé le matin, 6 mois")], [], "",
          "Tout va bien, mes chiffres sont bons.", None),
     ]},
    {"nom": "Laurent", "prenom": "Chloé", "sexe": "F", "naissance": date(1996, 1, 7), "tel": "+33612345611",
     "adresse": "2 rue Keller, 75011 Paris", "antecedents": "Trouble anxieux généralisé", "sms": False,
     "consultations": [
         (260, "Anxiété et troubles du sommeil", ["Anxiété", "Insomnie"], "Trouble anxieux généralisé",
          [], ["Psychothérapie (TCC)"], "Hygiène du sommeil, activité physique.",
          "Je n'arrive plus à dormir, je suis tout le temps stressée.", None),
         (80, "Suivi de l'anxiété", [], "Amélioration sous psychothérapie", [], [], "",
          "Ça va mieux depuis que je vois la psychologue.", None),
     ]},
    {"nom": "Lefebvre", "prenom": "André", "sexe": "M", "naissance": date(1938, 10, 19), "tel": "+33143567890",
     "adresse": "14 rue Godefroy-Cavaignac, 75011 Paris",
     "antecedents": "Insuffisance cardiaque (FEVG 40 %) ; hypertension artérielle",
     "traitements": "Furosémide 40 mg le matin ; Bisoprolol 2,5 mg le matin", "poids": 74, "taille": 170,
     "groupe": "O-", "medecin_traitant": "Moi-même", "sms": True,
     "consultations": [
         (460, "Jambes gonflées", ["Œdèmes des chevilles", "Essoufflement"], "Décompensation cardiaque débutante",
          [("Furosémide 40 mg", "1 comprimé le matin")], ["BNP", "Ionogramme sanguin"], "Se peser chaque matin.",
          "Mes chevilles gonflent et je suis essoufflé la nuit.", None),
         (360, "Contrôle", [], "Insuffisance cardiaque stabilisée", [], ["Échographie cardiaque"], "",
          "Je me sens mieux, je respire mieux.", None),
         (240, "Vertiges", ["Vertiges"], "Hypotension orthostatique", [], ["Ionogramme sanguin"],
          "Se lever doucement.", "J'ai la tête qui tourne quand je me lève.", None),
         (130, "Renouvellement", [], "Insuffisance cardiaque stable",
          [("Furosémide 40 mg", "1 comprimé le matin, 3 mois"), ("Bisoprolol 2,5 mg", "1 comprimé le matin, 3 mois")],
          [], "", "Je viens pour mes médicaments.", None),
         (15, "Essoufflement en montant les escaliers", ["Essoufflement"], "Insuffisance cardiaque, à réévaluer",
          [], ["BNP"], "Avis cardiologique demandé.", "Je suis plus essoufflé qu'avant dans les escaliers.", None),
     ]},
    {"nom": "Michel", "prenom": "Léa", "sexe": "F", "naissance": date(2019, 3, 2), "tel": "+33612345613",
     "adresse": "25 rue de la Folie-Méricourt, 75011 Paris", "poids": 18, "taille": 108, "sms": True,
     "consultations": [
         (200, "Boutons et fièvre", ["Éruption", "Fièvre"], "Varicelle",
          [("Paracétamol 2,4 %", "1 dose-poids jusqu'à 4 fois par jour")], [], "Éviction de la crèche.",
          "Elle a des boutons partout depuis ce matin.", None),
         (10, "Fièvre depuis deux jours", ["Fièvre"], "Fièvre isolée, examen rassurant",
          [("Paracétamol 2,4 %", "1 dose-poids jusqu'à 4 fois par jour")], [], "Reconsulter si fièvre plus de 3 jours.",
          "Elle a de la fièvre depuis deux jours mais elle joue bien.", None),
     ]},
    {"nom": "Garcia", "prenom": "Antonio", "sexe": "M", "naissance": date(1975, 5, 27), "tel": "+33612345614",
     "adresse": "19 rue de la Fontaine-au-Roi, 75011 Paris", "antecedents": "Goutte",
     "traitements": "Allopurinol 100 mg le soir", "poids": 95, "taille": 176, "sms": True, "langue": "es",
     "consultations": [
         (380, "Gros orteil rouge et douloureux", ["Douleur du gros orteil", "Rougeur"], "Crise de goutte",
          [("Colchicine 1 mg", "1 comprimé par jour pendant 7 jours")], ["Uricémie"], "Boire 2 litres d'eau par jour.",
          "J'ai le gros orteil gonflé, je ne peux plus mettre de chaussure.", None),
         (140, "Contrôle de l'acide urique", [], "Goutte, traitement de fond débuté",
          [("Allopurinol 100 mg", "1 comprimé le soir")], ["Uricémie"], "", "Je n'ai pas refait de crise.", None),
     ]},
    {"nom": "David", "prenom": "Irina", "sexe": "F", "naissance": date(1983, 12, 12), "tel": "+33612345615",
     "adresse": "7 rue Moret, 75011 Paris", "antecedents": "Anémie par carence en fer (2025)", "sms": True,
     "langue": "ru",
     "consultations": [
         (310, "Grande fatigue", ["Fatigue", "Essoufflement"], "Anémie probable",
          [], ["NFS", "Ferritine"], "", "Je suis épuisée et essoufflée depuis un mois.",
          (5, "Ferritine 9 µg/L : carence en fer confirmée. Fer prescrit par téléphone.")),
         (120, "Contrôle après traitement par le fer", [], "Anémie corrigée", [], ["NFS", "Ferritine"], "",
          "J'ai retrouvé de l'énergie.", None),
     ]},
    {"nom": "Bertrand", "prenom": "Paul", "sexe": "M", "naissance": date(1990, 2, 20), "tel": "0698765432",
     "adresse": "", "sms": False,
     "consultations": [
         (30, "Premier rendez-vous : bilan de santé", [], "Examen clinique normal", [], ["Bilan lipidique",
          "Glycémie à jeun"], "", "Je viens d'emménager dans le quartier et je cherche un médecin traitant.", None),
     ]},
    {"nom": "Fournier", "prenom": "Lucas", "sexe": "M", "naissance": date(2001, 7, 15), "tel": "+33612345617",
     "adresse": "4 cité Popincourt, 75011 Paris", "sms": True,
     "consultations": [
         (60, "Entorse de la cheville droite", ["Douleur de la cheville", "Gonflement"],
          "Entorse de la cheville droite", [("Ibuprofène 400 mg", "1 comprimé 3 fois par jour pendant 3 jours")], [],
          "Chevillère, glace.", "Je me suis tordu la cheville en descendant l'escalier.", None),
     ]},
]
# Patiente partie du cabinet : archivée (dossier conservé), visible dans Réglages → Archives (étape 12.13).
ARCHIVEE = {"nom": "Roux", "prenom": "Jeanne", "sexe": "F", "naissance": date(1930, 1, 5), "tel": "+33612345618",
            "adresse": "1 rue du Chemin-Vert, 75011 Paris", "sms": False,
            "consultations": [
                (540, "Chute à domicile", ["Douleur de la hanche"], "Contusion de la hanche", [], ["Radiographie du bassin"],
                 "Téléalarme conseillée.", "Je suis tombée dans ma cuisine.", None),
                (400, "Renouvellement", [], "État stable", [], [], "", "Je viens pour mon ordonnance.", None),
            ]}
# Brouillons à terminer : (patient, il y a N jours, motif, ce que dit le patient).
BROUILLONS = [("Leroy", 0, "Douleur de l'épaule droite", "J'ai mal à l'épaule droite depuis une semaine."),
              ("Michel", 1, "Toux", "Elle tousse depuis hier soir.")]
# Agenda : (dans N jours, heure, minute, patient ou « nom libre », durée, motif). Jamais deux en même temps.
AGENDA = [
    (-6, 9, 0, "Leroy", 20, "Renouvellement"), (-6, 10, 0, "Simon", 20, "Contrôle de la tension"),
    (-5, 9, 30, "Fournier", 20, "Contrôle de l'entorse"), (-4, 11, 0, "Robert", 20, "Résultats de TSH"),
    (-3, 14, 0, "Garcia", 20, None), (-1, 9, 0, "Dubois", 20, "Renouvellement"),
    (0, 8, 30, "Lefebvre", 30, "Essoufflement"), (0, 9, 0, "Michel", 20, "Toux"),
    (0, 9, 30, "Leroy", 20, "Douleur de l'épaule"), (0, 10, 0, "Martin", 20, "Résultats de prise de sang"),
    (0, 10, 30, "M. Olivier Garnier (nouveau patient)", 30, "Première consultation"),
    (0, 11, 20, "Dubois", 20, "Certificat"), (0, 14, 0, "Robert", 20, "Contrôle de la thyroïde"),
    (0, 14, 30, "Simon", 20, None), (0, 15, 0, "Thomas", 20, "Vaccin"), (0, 16, 0, "Garcia", 20, "Goutte"),
    (0, 17, 0, "David", 20, "Contrôle"),
    (1, 9, 0, "Durand", 20, "Migraines"), (1, 9, 30, "Bernard", 20, "Résultats de la radio"),
    (1, 10, 0, "Lefebvre", 20, "Contrôle"), (1, 11, 0, "Moreau", 20, None), (1, 15, 0, "Petit", 20, "Lombalgie"),
    (2, 9, 0, "Fournier", 20, None), (2, 10, 0, "Mme Sophie Lambert (nouvelle patiente)", 30, "Première consultation"),
    (2, 14, 30, "Laurent", 30, "Suivi"), (3, 9, 30, "Martin", 20, "Contrôle diabète"),
    (3, 11, 0, "Bertrand", 20, "Résultats du bilan"), (4, 10, 0, "Thomas", 20, "Certificat de sport"),
    (6, 9, 0, "Simon", 20, "Contrôle"), (8, 14, 0, "Robert", 20, "Contrôle TSH"),
]
# Tâches : (patient ou None, texte, échéance dans N jours, faite il y a N jours ou None).
TACHES = [
    ("Robert", "Rappeler Mme Robert pour ses résultats de TSH", 0, None),
    ("Bernard", "Renouveler l'ordonnance d'apixaban de M. Bernard", -2, None),  # en retard
    ("Lefebvre", "Envoyer le courrier au cardiologue pour M. Lefebvre", 2, None),
    (None, "Commander des abaisse-langues et des gants", 3, None),
    ("Thomas", "Préparer le certificat de sport de Hugo", 6, None),
    ("Martin", "Vérifier la radio du genou de Mme Martin", -60, 58),
    ("Simon", "Appeler le laboratoire pour les résultats de M. Simon", 0, 0),
]
# Consultation sans enregistrement (étape 12.4) : (patient, il y a N jours, heure, raison, notes du médecin, motif,
# symptômes, diagnostic). Une patiente anxieuse a refusé d'être enregistrée.
MANUELLE = ("Laurent", 150, 11, "refus",
            "Patiente stressée par son travail, sommeil toujours difficile. Préfère ne pas être enregistrée.",
            "Suivi de l'anxiété", ["Insomnie"], "Trouble anxieux généralisé, amélioration partielle")
# Consultation corrigée après validation (étape 12.5) : (patient, début du motif, médicament corrigé, raison).
CORRECTION = ("Petit", "Douleur du bas du dos",
              {"nom": "Ibuprofène 200 mg", "posologie": "1 comprimé 3 fois par jour pendant 5 jours, au repas"},
              "L'IA a entendu 400 mg au lieu de 200 mg.")
# Message de résultats envoyé au patient (étape 11.13) : (patient, examen, ce que le médecin aimerait).
RESULTATS = ("Martin", "prise de sang", "vous revoir pour adapter votre traitement")
# Ce que dit le médecin dans la transcription.
DIALOGUE = {"accueil": "— Bonjour {civilite} {nom}, qu'est-ce qui vous amène ?",
            "diagnostic": "Je pense qu'il s'agit de : {diagnostic}.", "examen": "Je vais vous examiner.",
            "prescription": " Je vous prescris {prescription}."}


def _pdf(lignes: list[str]) -> bytes:
    """PDF d'un document reçu : une ligne de droite à gauche (hébreu) est écrite à droite, dans l'ordre d'affichage,
    avec la police qui a l'hébreu ; les autres comme un laboratoire français (Helvetica, à gauche)."""
    tampon = BytesIO()
    page = canvas.Canvas(tampon)
    for i, ligne in enumerate(lignes):
        if any(unicodedata.bidirectional(c) in ("R", "AL") for c in ligne):
            page.setFont(_fonts()[0], 12)
            page.drawRightString(535, 770 - 18 * i, _affichage(ligne, "R"))
        else:
            page.setFont("Helvetica", 12)
            page.drawString(60, 770 - 18 * i, ligne)
    page.save()
    return tampon.getvalue()


def _documents(maintenant: datetime) -> list[dict]:
    """Documents reçus : le PDF et ce que l'IA y a lu (valeurs telles qu'écrites)."""
    def jour(n: int) -> date:
        return (maintenant - timedelta(days=n)).date()

    bilan = [("Hémoglobine glyquée (HbA1c)", "7,8", "%", "4,0 - 6,0"), ("Glycémie à jeun", "1,32", "g/L", "0,70 - 1,10"),
             ("Créatinine", "8,9", "mg/L", "5,7 - 11,1"), ("Cholestérol LDL", "1,05", "g/L", "< 1,15")]
    tsh = [("TSH", "0,21", "mUI/L", "0,40 - 4,00"), ("T4 libre", "21,4", "pmol/L", "12,0 - 22,0")]

    def resultats_lus(lignes):
        return [{"nom": n, "valeur": v, "unite": u, "normes": r, "ligne": f"{n} {v} {u} ({r})"} for n, v, u, r in lignes]

    return [
        {"patient": "Martin", "nom": "bilan_sanguin_martin.pdf", "il_y_a": 8, "statut": "valide",
         "pdf": ["LABORATOIRE DU PARC - Biologie médicale", "Patient : MARTIN Élise - née le 14/03/1958",
                 f"Prélèvement du {jour(8):%d/%m/%Y}", *[f"{n} {v} {u} ({r})" for n, v, u, r in bilan]],
         "analyse": {"type_document": "biologie", "titre": "Bilan sanguin (diabète)", "date_document": jour(8).isoformat(),
                     "emetteur": "Laboratoire du Parc", "patient_nom": "MARTIN Élise", "resultats": resultats_lus(bilan),
                     "conclusion": "", "langue_document": "fr",
                     "resume": "Bilan de suivi du diabète : HbA1c, glycémie à jeun, créatinine et cholestérol LDL."}},
        {"patient": "Bernard", "nom": "radio_thorax_bernard.pdf", "il_y_a": 30, "statut": "valide",
         "pdf": ["CENTRE D'IMAGERIE VOLTAIRE", "Patient : M. BERNARD Louis",
                 f"Radiographie thoracique du {jour(30):%d/%m/%Y}",
                 "Indication : toux persistante chez un patient BPCO.",
                 "Conclusion : distension thoracique en rapport avec la BPCO. Pas de foyer."],
         "analyse": {"type_document": "imagerie", "titre": "Radiographie du thorax", "date_document": jour(30).isoformat(),
                     "emetteur": "Centre d'imagerie Voltaire", "patient_nom": "BERNARD Louis", "resultats": [],
                     "conclusion": "distension thoracique en rapport avec la BPCO. Pas de foyer.", "langue_document": "fr",
                     "resume": "Radiographie du thorax pour toux persistante : distension liée à la BPCO, pas de foyer."}},
        {"patient": "Lefebvre", "nom": "courrier_cardiologue_lefebvre.pdf", "il_y_a": 9, "statut": "valide",
         "pdf": ["Dr Nadia Benali - Cardiologue - 40 rue de la Roquette, 75011 Paris", f"Paris, le {jour(9):%d/%m/%Y}",
                 "Cher confrère,", "J'ai revu M. LEFEBVRE André pour un essoufflement d'effort.",
                 "Échographie : FEVG à 38 %, stable. BNP à 420 pg/mL.",
                 "Je propose d'augmenter le bisoprolol à 5 mg. A revoir dans 3 mois.", "Bien confraternellement."],
         "analyse": {"type_document": "courrier", "titre": "Courrier du cardiologue", "date_document": jour(9).isoformat(),
                     "emetteur": "Dr Nadia Benali, cardiologue", "patient_nom": "LEFEBVRE André",
                     "resultats": [{"nom": "FEVG", "valeur": "38", "unite": "%", "normes": "",
                                    "ligne": "Échographie : FEVG à 38 %, stable."},
                                   {"nom": "BNP", "valeur": "420", "unite": "pg/mL", "normes": "",
                                    "ligne": "BNP à 420 pg/mL."}],
                     "conclusion": "", "langue_document": "fr",
                     "resume": "Insuffisance cardiaque stable (FEVG 38 %) ; le cardiologue propose d'augmenter le "
                               "bisoprolol à 5 mg et de revoir le patient dans 3 mois."}},
        {"patient": "Robert", "nom": "bilan_thyroide_robert.pdf", "il_y_a": 2, "statut": "a_relire",
         "pdf": ["LABORATOIRE DU PARC - Biologie médicale", "Patient : ROBERT Nathalie - née le 17/02/1972",
                 f"Prélèvement du {jour(2):%d/%m/%Y}", *[f"{n} {v} {u} ({r})" for n, v, u, r in tsh]],
         "analyse": {"type_document": "biologie", "titre": "Bilan thyroïdien", "date_document": jour(2).isoformat(),
                     "emetteur": "Laboratoire du Parc", "patient_nom": "ROBERT Nathalie", "resultats": resultats_lus(tsh),
                     "conclusion": "", "langue_document": "fr", "resume": "Bilan thyroïdien : TSH et T4 libre."},
         "alertes": [t("serveur.document_normes_introuvables", "fr", nom="T4 libre", normes="12,0 - 22,0")]},
    ]


@dataclass(frozen=True)
class Cabinet:
    """Ce qui distingue un cabinet de démo d'un autre ; le remplissage (`remplir`) est commun."""
    pays: str
    medecin: dict
    patients: list[dict]
    archivee: dict
    brouillons: list[tuple]
    agenda: list[tuple]
    taches: list[tuple]
    documents: Callable[[datetime], list[dict]]
    manuelle: tuple
    correction: tuple
    resultats: tuple
    dialogue: dict
    non_specifie: str  # diagnostic d'un brouillon
    jours_fermes: tuple[int, ...]  # lundi = 0 : pas de consultation ni de rendez-vous ces jours-là (sauf aujourd'hui)
    langue_latine: str  # langue d'un patient qui parle en lettres latines, sauf « parle » dans son dossier
    diagnostic_minuscule: bool  # diagnostic écrit en minuscules dans la phrase du médecin (français)
    # Examen clinique (13.1f2b) : motif d'une consultation → (constatations, poids mesuré ou None).
    examens_cliniques: dict = field(default_factory=dict)

    @property
    def fuseau(self) -> ZoneInfo:
        return ZoneInfo(pays_cabinet.PAYS[self.pays]["fuseau"])


EXAMENS_CLINIQUES = {
    "Contrôle du diabète et renouvellement": (["Tension 130/80", "Pieds : sensibilité normale, pas de plaie"], 78),
    "Toux et fièvre depuis trois jours": (["Température 38,2", "Quelques râles bronchiques aux deux bases",
                                           "Gorge un peu rouge"], None),
}

CABINETS = {
    "FR": Cabinet("FR", MEDECIN, PATIENTS, ARCHIVEE, BROUILLONS, AGENDA, TACHES, _documents, MANUELLE, CORRECTION,
                  RESULTATS, DIALOGUE, "Non spécifié", jours_fermes=(6,), langue_latine="fr",
                  diagnostic_minuscule=True, examens_cliniques=EXAMENS_CLINIQUES),
    "IL": Cabinet("IL", israel.MEDECIN, israel.PATIENTS, israel.ARCHIVEE, israel.BROUILLONS, israel.AGENDA,
                  israel.TACHES, israel.documents, israel.MANUELLE, israel.CORRECTION, israel.RESULTATS,
                  israel.DIALOGUE, israel.NON_SPECIFIE, jours_fermes=(4, 5), langue_latine="en",
                  diagnostic_minuscule=False, examens_cliniques=israel.EXAMENS_CLINIQUES),  # vendredi, samedi
}


def remplir(db: Session, pays: str = "FR") -> None:
    """Crée le cabinet de démo de ce pays (une seule fois)."""
    if db.scalar(select(Doctor).where(Doctor.email == DEMO_EMAIL)):
        return
    cab = CABINETS[pays]
    fuseau = cab.fuseau
    maintenant = agenda.maintenant(fuseau)

    def instant(jours: int, heure: int, minute: int = 0, ouvre: bool = False) -> datetime:
        """Heure du cabinet, il y a `jours` jours (négatif : dans le futur), en UTC (comme en base). `ouvre` : un jour
        fermé devient le jour ouvert d'avant (passé) ou d'après (futur) ; aujourd'hui ne bouge jamais."""
        jour = maintenant.date() - timedelta(days=jours)
        while ouvre and jours != 0 and jour.weekday() in cab.jours_fermes:
            jour += timedelta(days=-1 if jours > 0 else 1)
        return datetime.combine(jour, time(heure, minute), fuseau).astimezone(UTC)

    doc = Doctor(email=DEMO_EMAIL, password_hash=hash_password(get_settings().demo_password), **cab.medecin,
                 created_at=instant(560, 8))
    pays_cabinet.appliquer(doc, pays)
    db.add(doc)
    db.flush()

    patients: dict[str, Patient] = {}
    for rang, d in enumerate([*cab.patients, cab.archivee]):
        premiere = max(c[0] for c in d["consultations"])
        p = Patient(doctor_id=doc.id, nom=d["nom"], prenom=d["prenom"], sexe=d["sexe"], date_naissance=d["naissance"],
                    telephone=d["tel"], adresse=d.get("adresse") or None, allergies=d.get("allergies"),
                    antecedents=d.get("antecedents"), traitements_fond=d.get("traitements"), poids_kg=d.get("poids"),
                    taille_cm=d.get("taille"), groupe_sanguin=d.get("groupe"), medecin_traitant=d.get("medecin_traitant"),
                    numero_identite=d.get("tz"), caisse_maladie=d.get("caisse"),
                    sms_accepte=d["sms"], sms_accepte_le=instant(premiere, 9) if d["sms"] else None,
                    langue_messages=d.get("langue"), created_at=instant(premiere + 1, 8))
        db.add(p)
        db.flush()
        patients[d["nom"]] = p
        for numero, (jours, motif, symptomes, diagnostic, medicaments, examens, reco, plainte, complement) in \
                enumerate(d["consultations"]):
            debut = instant(jours, 9 + (rang + numero * 3) % 8, 20 * ((rang + numero) % 3), ouvre=True)
            _consultation(db, cab, doc, p, debut, motif, symptomes, diagnostic, medicaments, examens, reco, plainte,
                          complement, langue=_langue_parlee(plainte, d.get("parle", cab.langue_latine)))
        if d is cab.archivee:
            p.archived_at = instant(100, 18)

    # Consultation sans enregistrement (étape 12.4) : le patient a refusé d'être enregistré.
    nom, jours, heure, raison, notes, motif, symptomes, diagnostic = cab.manuelle
    _manuelle(db, cab, doc, patients[nom], instant(jours, heure, ouvre=True), raison, notes, motif, symptomes, diagnostic)

    # Consultation corrigée après validation (étape 12.5) : l'IA avait mal entendu une dose.
    nom, debut_motif, corrige, raison = cab.correction
    fautive = next(c for c in db.query(Consultation).filter(Consultation.patient_id == patients[nom].id)
                   if c.compte_rendu["motif_consultation"].startswith(debut_motif))
    quand = fautive.validated_at + timedelta(days=2)
    fautive.versions = [{"remplacee_le": quand.isoformat(), "raison": raison, "compte_rendu": fautive.compte_rendu,
                         "ordonnance": fautive.ordonnance, "transcription": fautive.transcription}]
    fautive.ordonnance, fautive.modifiee_le = {**fautive.ordonnance, "medicaments": [corrige]}, quand

    # Consultation archivée à part (étape 12.13) : la plus ancienne de ce même patient, retirée de sa fiche il y a un
    # mois ; elle se lit dans les archives et se restaure seule.
    ancienne = min(db.query(Consultation).filter(Consultation.patient_id == patients[nom].id,
                                                 Consultation.id != fautive.id), key=lambda c: c.created_at)
    ancienne.archived_at = instant(30, 17)

    for nom, jours, motif, plainte in cab.brouillons:
        _consultation(db, cab, doc, patients[nom], instant(jours, 9, 35 if jours == 0 else 10), motif, [],
                      cab.non_specifie, [], [], "", plainte, None, statut="draft",
                      langue=_langue_parlee(plainte, cab.langue_latine))

    occupes: list[tuple[datetime, datetime]] = []
    for jours, heure, minute, qui, duree, motif in cab.agenda:
        p = patients.get(qui)
        debut = instant(-jours, heure, minute, ouvre=True)
        fin = debut + timedelta(minutes=duree)
        if any(debut < f and d < fin for d, f in occupes):
            continue  # jour fermé reporté sur un créneau déjà pris : jamais deux rendez-vous en même temps
        occupes.append((debut, fin))
        db.add(RendezVous(doctor_id=doc.id, patient_id=p.id if p else None, nom_libre=None if p else qui,
                          debut=debut, duree_minutes=duree, motif=motif, created_at=instant(max(-jours, 0) + 7, 18)))
    for nom, texte, echeance, faite in cab.taches:  # jamais un jour fermé non plus (étape 12.15d2)
        db.add(Tache(doctor_id=doc.id, patient_id=patients[nom].id if nom else None, texte=texte,
                     echeance=instant(-echeance, 12, ouvre=True).astimezone(fuseau).date(),
                     faite_le=instant(faite, 17, ouvre=True) if faite is not None else None,
                     created_at=instant(max(-echeance, 1), 8, ouvre=True)))
    db.flush()

    destinataire, examen, conseil = cab.resultats
    for d in cab.documents(maintenant):
        p = patients[d["patient"]]
        f = fichiers.enregistrer(db, doc.id, p, _pdf(d["pdf"]), d["nom"], "document")
        f.statut, f.analyse, f.alertes = d["statut"], d["analyse"], d.get("alertes", [])
        f.created_at, f.model, f.prompt_version = instant(d["il_y_a"] - 1, 12), "demo", "d1.1"
        if d["statut"] == "valide":
            f.valide_le = instant(d["il_y_a"] - 1, 13)
        if d["patient"] == destinataire:  # résultats annoncés au patient (étape 11.13), message lié au document
            texte = resultats.rediger(p, doc, examen, "a_revoir", conseil)
            m = sms.envoyer_sms(db, doc, p, texte, "resultats", document_id=f.id)
            m.created_at = instant(d["il_y_a"] - 1, 14)

    # Rappels déjà partis la veille des rendez-vous passés, puis ceux des prochaines 24 heures (étape 11.12).
    db.flush()
    for rdv in db.scalars(select(RendezVous).where(RendezVous.patient_id.is_not(None),
                                                   RendezVous.debut < maintenant.astimezone(UTC))):
        veille = rdv.debut - timedelta(hours=23)
        try:
            m = sms.envoyer_sms(db, doc, rdv.patient, rappels.texte_rappel(rdv, doc, rdv.patient, veille), "rappel_rdv")
        except sms.EnvoiRefuse:
            continue
        m.created_at, rdv.rappel_pour = veille, rdv.debut
    db.commit()
    rappels.envoyer_rappels(db, maintenant)


def _langue_parlee(texte: str, latine: str) -> str:
    """Langue de ce que dit le patient, d'après son écriture ; en lettres latines : `latine`."""
    for c in texte:
        if 0x590 <= ord(c) <= 0x5FF:
            return "he"
        if 0x600 <= ord(c) <= 0x6FF:
            return "ar"
        if 0x400 <= ord(c) <= 0x4FF:
            return "ru"
    return latine


def _manuelle(db, cab, doc, p, debut, raison, notes, motif, symptomes, diagnostic) -> Consultation:
    """Consultation sans enregistrement (étape 12.4) : notes écrites par le médecin, PDF qui dit la vraie raison."""
    c = Consultation(patient_id=p.id, source="manuel", status="validated", created_at=debut,
                     validated_at=debut + timedelta(minutes=25), transcription=notes,
                     compte_rendu={"motif_consultation": motif, "symptomes": symptomes, "diagnostic_presume": diagnostic},
                     ordonnance={"medicaments": [], "examens_a_realiser": [], "recommandations_generales": ""},
                     warnings=[], model="", prompt_version="")
    db.add(c)
    db.flush()
    f = consentement.sans_enregistrement(db, doc, p, raison, debut.astimezone(cab.fuseau))
    f.created_at = debut
    consentement.lier(f, c)
    return c


def _consultation(db, cab, doc, p, debut, motif, symptomes, diagnostic, medicaments, examens, reco, plainte,
                  complement, statut="validated", langue="fr") -> Consultation:
    phrases = cab.dialogue
    examen, poids = cab.examens_cliniques.get(motif, ([], None))
    prescription = ", ".join(n for n, _ in medicaments)
    dit = diagnostic.lower() if cab.diagnostic_minuscule else diagnostic
    fin = (phrases["diagnostic"].format(diagnostic=dit) if statut == "validated" else phrases["examen"]) + \
        (phrases["prescription"].format(prescription=prescription) if prescription else "")
    accueil = phrases["accueil"].format(civilite="Madame" if p.sexe == "F" else "Monsieur", nom=p.nom, prenom=p.prenom)
    c = Consultation(
        patient_id=p.id, source="audio", status=statut, created_at=debut,
        validated_at=debut + timedelta(minutes=20) if statut == "validated" else None,
        transcription=f"{accueil}\n— {plainte}\n— {fin}",
        compte_rendu={"motif_consultation": motif, "symptomes": symptomes, "examen_clinique": list(examen),
                      "diagnostic_presume": diagnostic, "mesures": {"poids_kg": poids, "taille_cm": None}},
        ordonnance={"medicaments": [{"nom": n, "posologie": po} for n, po in medicaments],
                    "examens_a_realiser": list(examens), "recommandations_generales": reco},
        warnings=[], model="demo", prompt_version=PROMPT_VERSION, langue_source=langue,
        complements=[{"date": (debut + timedelta(days=complement[0])).isoformat(), "texte": complement[1]}]
        if complement else None)
    db.add(c)
    db.flush()
    f = consentement.recueillir(db, doc, p, f"{p.prenom} {p.nom}", debut.astimezone(cab.fuseau))
    f.created_at = debut
    consentement.lier(f, c)
    return c
