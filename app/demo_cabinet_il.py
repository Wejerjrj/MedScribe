"""Cabinet de démo israélien (étape 12.15c) : une médecin de famille à Tel-Aviv, en activité depuis 18 mois, interface
et comptes-rendus en hébreu. Données 100 % fictives (noms, ת״ז, téléphones, adresses).

Le seul cabinet de démo depuis l'étape 13.3 (le cabinet parisien, dont il reprenait les cas, est supprimé). ת״ז
valide et caisse maladie pour chaque patient, portables +972 (un fixe de Tel-Aviv, un ancien numéro sans indicatif, un
numéro français : SMS refusé hors du pays du cabinet), noms du registre israélien des médicaments en lettres latines
(comme le demande le prompt d'un cabinet israélien), consultations parlées en hébreu, arabe, russe, anglais et
français (compte-rendu toujours en hébreu), pas de consultation le vendredi ni le samedi (chabbat).
Ici, seulement les données : le remplissage est `app/demo_cabinet.remplir(db)`.
"""

from datetime import date, datetime, timedelta

from app.i18n import t

MEDECIN = {"full_name": "נועה ברק", "specialty": "רפואת המשפחה", "numero_licence": "34567",
           "adresse_cabinet": "שדרות רוטשילד 45", "code_postal": "6688312", "ville": "תל אביב-יפו",
           "telephone": "+97235661234", "langue": "he",
           "prompt_personnalise": "סיכומים תמציתיים במשפטים קצרים. קיצורים מקובלים מותרים (COPD, AF, LDL)."}

# Consultation : (il y a N jours, motif, symptômes, diagnostic, [(médicament, posologie)], examens, recommandations,
#                 ce que dit le patient, complément éventuel (N jours après, texte)). « parle » : langue du patient
#                 quand il parle en lettres latines (anglais, français).
PATIENTS = [
    {"nom": "כהן", "prenom": "מרים", "sexe": "F", "naissance": date(1958, 3, 14), "tel": "+972547654501",
     "tz": "208660241", "caisse": "clalit", "adresse": "רחוב דיזנגוף 120, תל אביב", "allergies": "פניצילין (סרפדת ב-2015)",
     "antecedents": "סוכרת סוג 2 (2012); יתר לחץ דם",
     "traitements": "Glucophage 850 mg בוקר וערב; Norvasc 10 mg בבוקר", "poids": 78, "taille": 162,
     "groupe": "A+", "sms": True, "email": "miriam.cohen@example.com",
     "consultations": [
         (520, "ביקורת סוכרת וחידוש מרשמים", ["עייפות"], "סוכרת סוג 2 מאוזנת",
          [("Glucophage 850 mg", "טבליה בוקר וערב, ל-3 חודשים")], ["HbA1c", "קריאטינין"],
          "הליכה של 30 דקות ביום.", "באתי לחדש את התרופות, אני קצת עייפה בזמן האחרון.",
          (10, "HbA1c התקבל: 7.1%. היעד הושג.")),
         (410, "שיעול וחום מזה שלושה ימים", ["שיעול", "חום", "עייפות"], "ברונכיטיס חריפה",
          [("Acamol 500 mg", "2 טבליות עד 3 פעמים ביום, 5 ימים")], [], "מנוחה ושתייה מרובה.",
          "אני משתעלת כבר שלושה ימים ויש לי חום בערב.", None),
         (330, "ביקורת לחץ דם", ["כאבי ראש בבוקר"], "יתר לחץ דם לא מאוזן",
          [("Norvasc 10 mg", "טבליה בבוקר")], ["אלקטרוליטים בדם"], "להפחית מלח.",
          "כואב לי הראש הרבה בבוקר, ובבית המרקחת מדדו לי 160.", None),
         (200, "חידוש מרשמים", [], "סוכרת ויתר לחץ דם מאוזנים",
          [("Glucophage 850 mg", "טבליה בוקר וערב, ל-3 חודשים"), ("Norvasc 10 mg", "טבליה בבוקר")],
          ["HbA1c", "פרופיל שומנים"], "", "הכול בסדר, באתי בשביל התרופות.", None),
         (90, "כאב בברך ימין", ["כאב בברך ימין"], "חשד לשחיקת סחוס בברך",
          [("Acamol 500 mg", "2 טבליות עד 3 פעמים ביום בעת כאב")], ["צילום ברך ימין"],
          "להמשיך בפעילות גופנית מתונה.", "כואבת לי הברך הימנית כשאני עולה במדרגות.",
          (20, "צילום: היצרות של המרווח הפנימי, שחיקת סחוס אושרה.")),
         (12, "ביקורת סוכרת", ["צמא"], "סוכרת למעקב",
          [("Glucophage 850 mg", "טבליה בוקר וערב, ל-3 חודשים")], ["HbA1c", "סוכר בצום"],
          "לשפר את התזונה ולהפחית סוכרים פשוטים.", "אני צמאה הרבה בזמן האחרון.", None),
     ]},
    {"nom": "לוי", "prenom": "אברהם", "sexe": "M", "naissance": date(1946, 7, 2), "tel": "+972527654502",
     "tz": "150616589", "caisse": "maccabi", "adresse": "רחוב בן יהודה 40, תל אביב",
     "antecedents": "מחלת ריאות חסימתית כרונית (מעשן לשעבר, 40 שנות קופסה); פרפור פרוזדורים",
     "traitements": "Eliquis 5 mg בוקר וערב; Spiriva שאיפה אחת בבוקר", "poids": 70, "taille": 175, "sms": True,
     "consultations": [
         (480, "קוצר נשימה במאמץ", ["קוצר נשימה", "שיעול עם ליחה"], "החמרה של מחלת ריאות חסימתית",
          [("Augmentin 875 mg", "טבליה בוקר וערב, 7 ימים"), ("Prednisone 20 mg", "2 טבליות בבוקר, 5 ימים")], [],
          "לפנות שוב אם מופיע חום או החמרה.", "אני מתנשף כבר אחרי הליכה קצרה, ויש לי יותר ליחה מהרגיל.", None),
         (300, "דפיקות לב", ["דפיקות לב"], "פרפור פרוזדורים ידוע, קצב מאוזן", [], ["אק״ג", "אלקטרוליטים בדם"], "",
          "הרגשתי פעמיים השבוע שהלב שלי דוהר.", None),
         (150, "חיסון שפעת וחידוש מרשם", [], "החיסון ניתן",
          [("Eliquis 5 mg", "טבליה בוקר וערב, ל-3 חודשים")], [], "", "באתי בשביל החיסון.", None),
         (40, "שיעול ממושך מזה חודש", ["שיעול"], "שיעול כרוני אצל חולה במחלת ריאות חסימתית", [], ["צילום חזה"],
          "להמשיך להימנע לגמרי מעישון, כל הכבוד.", "אני משתעל כבר חודש, בעיקר בבוקר.", None),
     ]},
    {"nom": "מזרחי", "prenom": "נועה", "sexe": "F", "naissance": date(1991, 11, 23), "tel": "+972507654503",
     "tz": "232480780", "caisse": "maccabi", "adresse": "רחוב שינקין 17, תל אביב",
     "allergies": "בוטנים (בצקת אנגיואדמה ב-2019)", "antecedents": "אסתמה מילדות",
     "traitements": "Ventolin 2 שאיפות בעת הצורך", "poids": 58, "taille": 165, "groupe": "O+", "sms": True,
     "consultations": [
         (400, "התקף אסתמה אחרי מאמץ", ["צפצופים", "קוצר נשימה"], "אסתמה בשליטה חלקית",
          [("Symbicort", "שאיפה אחת בוקר וערב")], ["תפקודי ריאות"], "לשאת תמיד את ה-Ventolin.",
          "היה לי התקף כשרצתי, הייתי צריכה לקחת Ventolin שלוש פעמים.", None),
         (220, "כאב גרון וחום", ["כאב גרון", "חום"], "דלקת גרון נגיפית (משטח מהיר שלילי)",
          [("Acamol 500 mg", "2 טבליות עד 3 פעמים ביום בעת חום")], [], "",
          "כואב לי מאוד הגרון מאתמול, ויש לי חום.", None),
         (60, "חידוש מזרק אפינפרין", [], "אלרגיה לבוטנים, ערכת החירום מעודכנת",
          [("Epipen 0.3 mg", "הזרקה אחת בתגובה קשה, 2 מזרקים")], [], "", "התוקף של מזרק האפיפן שלי עומד לפוג.", None),
     ]},
    {"nom": "פרץ", "prenom": "יונתן", "sexe": "M", "naissance": date(2016, 5, 9), "tel": "+972547654504",
     "tz": "318417367", "caisse": "meuhedet", "adresse": "רחוב אבן גבירול 88, תל אביב",
     "antecedents": "דלקות אוזניים חוזרות (2019-2021)", "poids": 31, "taille": 138, "sms": True,
     "consultations": [
         (380, "חום וכאב אוזן", ["חום", "כאב באוזן שמאל"], "דלקת אוזן תיכונה חריפה משמאל",
          [("Moxypen 250 mg/5 ml", "מינון לפי משקל, בוקר וערב, 8 ימים")], [], "",
          "יש לו חום מאתמול בערב והוא מחזיק את האוזן.", None),
         (120, "אישור רפואי לחוג כדורגל", [], "בדיקה תקינה, אין מניעה", [], [], "",
          "אנחנו צריכים אישור בשביל קבוצת הכדורגל.", None),
         (25, "שיעול בלילה", ["שיעול לילי", "נזלת"], "הצטננות", [], [],
          "שטיפות אף במי מלח 3 פעמים ביום, להגביה את ראש המיטה.", "הוא משתעל הרבה בלילה כבר ארבעה ימים.", None),
     ]},
    {"nom": "אוחיון", "prenom": "רחל", "sexe": "F", "naissance": date(1972, 2, 17), "tel": "+972527654505",
     "tz": "116202235", "caisse": "clalit", "adresse": "רחוב הנביאים 12, תל אביב",
     "antecedents": "תת-פעילות של בלוטת התריס (השימוטו, 2018)", "traitements": "Euthyrox 88 mcg בבוקר על קיבה ריקה",
     "poids": 69, "taille": 168, "sms": True,
     "consultations": [
         (360, "עייפות ועלייה במשקל", ["עייפות", "עלייה במשקל"], "תת-פעילות של בלוטת התריס, להערכה מחדש",
          [], ["TSH"], "", "אני מותשת ועליתי ארבעה קילו בלי סיבה.",
          (6, "TSH התקבל: 5.8 mIU/L. המינון של Euthyrox הועלה ל-88 mcg.")),
         (180, "ביקורת בלוטת התריס", [], "תת-פעילות מאוזנת",
          [("Euthyrox 88 mcg", "טבליה בבוקר על קיבה ריקה, ל-6 חודשים")], [], "",
          "אני מרגישה הרבה יותר טוב מאז שהמינון הועלה.", None),
         (20, "ביקורת TSH", ["דפיקות לב"], "תת-פעילות מטופלת, דפיקות לב לבירור", [], ["TSH", "T4 חופשי"], "",
          "יש לי דפיקות לב כבר כמה ימים.", None),
     ]},
    {"nom": "ביטון", "prenom": "יוסף", "sexe": "M", "naissance": date(1985, 9, 30), "tel": "+972547654506",
     "tz": "124305582", "caisse": "clalit", "adresse": "רחוב הרצל 30, תל אביב", "antecedents": "כאבי גב תחתון כרוניים",
     "poids": 82, "taille": 181, "sms": False,
     "consultations": [
         (450, "כאב גב תחתון אחרי מעבר דירה", ["כאב גב תחתון"], "כאב גב תחתון חריף",
          [("Advil 400 mg", "טבליה 3 פעמים ביום עם האוכל, 5 ימים")], [],
          "להישאר בתנועה ולא לשכב במיטה.", "סחבתי ארגזים ומאז כואב לי מאוד הגב התחתון.", None),
         (250, "נקע בקרסול שמאל בכדורגל", ["כאב בקרסול", "נפיחות"], "נקע קל בקרסול שמאל",
          [("Acamol 500 mg", "2 טבליות עד 3 פעמים ביום")], [], "קרח, מנוחה, מגן קרסול ל-3 שבועות.",
          "נקעתי את הקרסול בכדורגל ביום שישי.", None),
         (70, "כאב גב שחוזר", ["כאב גב תחתון"], "כאב גב תחתון כרוני", [], ["פיזיותרפיה (10 טיפולים)"],
          "תוכנית תרגילים בבית.", "הכאב בגב חוזר כל חודש.", None),
     ]},
    {"nom": "גרין", "prenom": "שרה", "sexe": "F", "naissance": date(1979, 4, 11), "tel": "+972507654507",
     "tz": "375573920", "caisse": "maccabi", "adresse": "רחוב ארלוזורוב 21, תל אביב",
     "allergies": "אספירין (התקף אסתמה)", "antecedents": "מיגרנות עם הילה", "traitements": "Imitrex 50 mg בעת התקף",
     "sms": True, "langue": "en", "parle": "en",
     "consultations": [
         (340, "מיגרנות תכופות יותר", ["כאבי ראש", "הפרעות ראייה"], "מיגרנה עם הילה",
          [("Imitrex 50 mg", "טבליה בתחילת ההתקף, עד 2 ביום")], [], "לנהל יומן התקפים.",
          "I get migraines almost every week, with flashes of light just before.", None),
         (100, "חידוש מרשם", [], "מיגרנה יציבה",
          [("Imitrex 50 mg", "טבליה בתחילת ההתקף, ל-6 חודשים")], [], "", "I'm here to renew my prescription.", None),
     ]},
    {"nom": "שפירא", "prenom": "משה", "sexe": "M", "naissance": date(1952, 12, 1), "tel": "+972527654508",
     "tz": "279812168", "caisse": "clalit", "adresse": "רחוב פנקס 30, תל אביב",
     "antecedents": "כולסטרול גבוה; שחיקת סחוס בשתי הברכיים", "traitements": "Lipitor 20 mg בערב",
     "poids": 85, "taille": 172, "groupe": "B+", "sms": True,
     "consultations": [
         (500, "חידוש מרשם", [], "כולסטרול גבוה מטופל",
          [("Lipitor 20 mg", "טבליה בערב, ל-6 חודשים")], ["פרופיל שומנים"], "", "באתי בשביל הסטטין.",
          (12, "LDL התקבל: 98 mg/dL, היעד הושג.")),
         (270, "כאבים בשתי הברכיים", ["כאבי ברכיים"], "שחיקת סחוס בשתי הברכיים",
          [("Acamol 500 mg", "2 טבליות עד 3 פעמים ביום")], [], "מומלץ לרדת במשקל.",
          "הברכיים כואבות לי יותר ויותר.", None),
         (50, "חידוש מרשם", [], "כולסטרול גבוה מטופל",
          [("Lipitor 20 mg", "טבליה בערב, ל-6 חודשים")], [], "", "חידוש מרשם, הכול בסדר.", None),
     ]},
    {"nom": "אזולאי", "prenom": "שירה", "sexe": "F", "naissance": date(2003, 6, 18), "tel": "+972547654509",
     "tz": "131584807", "caisse": "maccabi", "adresse": "רחוב לבונטין 6, תל אביב", "allergies": "קרדית אבק הבית",
     "sms": True,
     "consultations": [
         (300, "נזלת והתעטשויות", ["נזלת", "התעטשויות"], "נזלת אלרגית",
          [("Telfast 120 mg", "טבליה ביום, חודש")], [], "כיסויים נגד קרדית למצעים.",
          "אני מתעטשת כל הזמן ויש לי נזלת בבוקר.", None),
         (45, "ייעוץ לגבי אמצעי מניעה", [], "גלולה למניעת היריון, אין התוויית נגד",
          [("Microgynon", "טבליה ביום, 21 ימים מתוך 28")], [], "", "אני רוצה להתחיל לקחת גלולה.", None),
     ]},
    {"nom": "ח'טיב", "prenom": "כרים", "sexe": "M", "naissance": date(1968, 8, 25), "tel": "+972527654510",
     "tz": "222704835", "caisse": "clalit", "adresse": "שדרות ירושלים 15, יפו", "antecedents": "יתר לחץ דם",
     "traitements": "Tritace 5 mg בבוקר", "poids": 90, "taille": 178, "sms": True, "langue": "ar",
     "consultations": [
         (420, "גילוי של לחץ דם גבוה", ["כאבי ראש"], "יתר לחץ דם",
          [("Tritace 2.5 mg", "טבליה בבוקר")], ["אלקטרוליטים בדם", "קריאטינין"], "מדידות לחץ דם בבית.",
          "قالوا لي في الصيدلية إن ضغطي مرتفع.", None),
         (210, "ביקורת לחץ דם", [], "יתר לחץ דם לא מאוזן",
          [("Tritace 5 mg", "טבליה בבוקר")], [], "", "القياسات في البيت حوالي 150.", None),
         (30, "ביקורת", [], "יתר לחץ דם מאוזן", [("Tritace 5 mg", "טבליה בבוקר, ל-6 חודשים")], [], "",
          "كل شيء بخير، الأرقام جيدة.", None),
     ]},
    {"nom": "גבאי", "prenom": "מאיה", "sexe": "F", "naissance": date(1996, 1, 7), "tel": "+972547654511",
     "tz": "295551204", "caisse": "leumit", "adresse": "רחוב קינג ג'ורג' 2, תל אביב",
     "antecedents": "הפרעת חרדה כללית", "sms": False,
     "consultations": [
         (260, "חרדה והפרעות שינה", ["חרדה", "נדודי שינה"], "הפרעת חרדה כללית", [], ["טיפול פסיכולוגי (CBT)"],
          "היגיינת שינה ופעילות גופנית.", "אני לא מצליחה לישון, אני כל הזמן לחוצה.", None),
         (80, "מעקב חרדה", [], "שיפור תחת טיפול פסיכולוגי", [], [], "",
          "יותר טוב מאז שאני הולכת לפסיכולוגית.", None),
     ]},
    {"nom": "פרידמן", "prenom": "יעקב", "sexe": "M", "naissance": date(1938, 10, 19), "tel": "+97235271234",
     "tz": "119461200", "caisse": "maccabi", "adresse": "רחוב גורדון 14, תל אביב",
     "antecedents": "אי-ספיקת לב (מקטע פליטה 40%); יתר לחץ דם",
     "traitements": "Fusid 40 mg בבוקר; Concor 2.5 mg בבוקר", "poids": 74, "taille": 170,
     "groupe": "O-", "medecin_traitant": "ד״ר נועה ברק", "sms": True,
     "consultations": [
         (460, "נפיחות ברגליים", ["בצקות בקרסוליים", "קוצר נשימה"], "תחילה של אי-ספיקת לב לא מאוזנת",
          [("Fusid 40 mg", "טבליה בבוקר")], ["BNP", "אלקטרוליטים בדם"], "להישקל כל בוקר.",
          "הקרסוליים שלי מתנפחים ואני מתנשף בלילה.", None),
         (360, "ביקורת", [], "אי-ספיקת לב מאוזנת", [], ["אקו לב"], "",
          "אני מרגיש יותר טוב, נושם יותר טוב.", None),
         (240, "סחרחורות", ["סחרחורת"], "ירידת לחץ דם בעמידה", [], ["אלקטרוליטים בדם"],
          "לקום לאט.", "מסתובב לי הראש כשאני קם.", None),
         (130, "חידוש מרשמים", [], "אי-ספיקת לב יציבה",
          [("Fusid 40 mg", "טבליה בבוקר, ל-3 חודשים"), ("Concor 2.5 mg", "טבליה בבוקר, ל-3 חודשים")],
          [], "", "באתי בשביל התרופות.", None),
         (15, "קוצר נשימה בעלייה במדרגות", ["קוצר נשימה"], "אי-ספיקת לב, להערכה מחדש", [], ["BNP"],
          "הופנה לקרדיולוגית.", "אני מתנשף במדרגות יותר מבעבר.", None),
     ]},
    {"nom": "דהן", "prenom": "ליה", "sexe": "F", "naissance": date(2019, 3, 2), "tel": "+972507654513",
     "tz": "270267172", "caisse": "meuhedet", "adresse": "רחוב פלורנטין 25, תל אביב", "poids": 18, "taille": 108,
     "sms": True,
     "consultations": [
         (200, "פריחה וחום", ["פריחה", "חום"], "אבעבועות רוח",
          [("Acamoli", "מינון לפי משקל, עד 4 פעמים ביום")], [], "להישאר בבית, לא ללכת לגן.",
          "יש לה פריחה בכל הגוף מהבוקר.", None),
         (10, "חום מזה יומיים", ["חום"], "חום בלי מקור ברור, בדיקה מרגיעה",
          [("Acamoli", "מינון לפי משקל, עד 4 פעמים ביום")], [], "לחזור אם החום נמשך יותר מ-3 ימים.",
          "יש לה חום כבר יומיים אבל היא משחקת יפה.", None),
     ]},
    {"nom": "אטיאס", "prenom": "דניאל", "sexe": "M", "naissance": date(1975, 5, 27), "tel": "+33612345614",
     "tz": "172040750", "caisse": "leumit", "adresse": "רחוב הירקון 200, תל אביב", "antecedents": "גאוט",
     "traitements": "Allopurinol 100 mg בערב", "poids": 95, "taille": 176, "sms": True, "langue": "fr", "parle": "fr",
     "consultations": [
         (380, "בוהן גדולה אדומה וכואבת", ["כאב בבוהן הגדולה", "אודם"], "התקף גאוט",
          [("Colchicine 0.5 mg", "טבליה פעמיים ביום, 7 ימים")], ["חומצה אורית"], "לשתות 2 ליטר מים ביום.",
          "J'ai le gros orteil gonflé, je ne peux plus mettre de chaussure.", None),
         (140, "ביקורת חומצה אורית", [], "גאוט, הוחל טיפול מונע",
          [("Allopurinol 100 mg", "טבליה בערב")], ["חומצה אורית"], "", "Je n'ai pas refait de crise.", None),
     ]},
    {"nom": "קוגן", "prenom": "אירינה", "sexe": "F", "naissance": date(1983, 12, 12), "tel": "+972547654515",
     "tz": "112581459", "caisse": "maccabi", "adresse": "רחוב בוגרשוב 7, תל אביב",
     "antecedents": "אנמיה מחוסר ברזל (2025)", "sms": True, "langue": "ru",
     "consultations": [
         (310, "עייפות קשה", ["עייפות", "קוצר נשימה"], "חשד לאנמיה", [], ["ספירת דם", "פריטין"], "",
          "Я очень устала и задыхаюсь уже месяц.",
          (5, "פריטין 9 ng/mL: חוסר ברזל אושר. ברזל נרשם בשיחת טלפון.")),
         (120, "ביקורת אחרי טיפול בברזל", [], "האנמיה תוקנה", [], ["ספירת דם", "פריטין"], "",
          "Ко мне вернулась энергия.", None),
     ]},
    {"nom": "רוזן", "prenom": "עומר", "sexe": "M", "naissance": date(1990, 2, 20), "tel": "0547654516",
     "tz": "128839107", "caisse": "clalit", "adresse": "", "sms": False,
     "consultations": [
         (30, "ביקור ראשון: בדיקה כללית", [], "בדיקה גופנית תקינה", [], ["פרופיל שומנים", "סוכר בצום"], "",
          "עברתי לגור בשכונה ואני מחפש רופא משפחה.", None),
     ]},
    {"nom": "אלון", "prenom": "גיא", "sexe": "M", "naissance": date(2001, 7, 15), "tel": "+972527654517",
     "tz": "245507348", "caisse": "clalit", "adresse": "רחוב מאז\"ה 4, תל אביב", "sms": True,
     "consultations": [
         (60, "נקע בקרסול ימין", ["כאב בקרסול", "נפיחות"], "נקע בקרסול ימין",
          [("Advil 400 mg", "טבליה 3 פעמים ביום, 3 ימים")], [], "מגן קרסול, קרח.",
          "נקעתי את הקרסול כשירדתי במדרגות.", None),
     ]},
]
# Patiente partie du cabinet : archivée (dossier conservé), visible dans Réglages → Archives (étape 12.13).
ARCHIVEE = {"nom": "ברגר", "prenom": "חנה", "sexe": "F", "naissance": date(1930, 1, 5), "tel": "+972547654518",
            "tz": "240315291", "caisse": "meuhedet", "adresse": "רחוב ביאליק 1, תל אביב", "sms": False,
            "consultations": [
                (540, "נפילה בבית", ["כאב בירך"], "חבלה בירך", [], ["צילום אגן"], "מומלץ לחצן מצוקה.",
                 "נפלתי במטבח.", None),
                (400, "חידוש מרשמים", [], "מצב יציב", [], [], "", "באתי בשביל המרשם.", None),
            ]}
# Brouillons à terminer : (patient, il y a N jours, motif, ce que dit le patient).
BROUILLONS = [("שפירא", 0, "כאב בכתף ימין", "כואבת לי הכתף הימנית כבר שבוע."),
              ("דהן", 1, "שיעול", "היא משתעלת מאתמול בערב.")]
# Agenda : (dans N jours, heure, minute, patient ou « nom libre », durée, motif). Jamais deux en même temps.
AGENDA = [
    (-6, 9, 0, "שפירא", 20, "חידוש מרשם"), (-6, 10, 0, "ח'טיב", 20, "ביקורת לחץ דם"),
    (-5, 9, 30, "אלון", 20, "ביקורת אחרי הנקע"), (-4, 11, 0, "אוחיון", 20, "תוצאות TSH"),
    (-3, 14, 0, "אטיאס", 20, None), (-1, 9, 0, "מזרחי", 20, "חידוש מרשם"),
    (0, 8, 30, "פרידמן", 30, "קוצר נשימה"), (0, 9, 0, "דהן", 20, "שיעול"),
    (0, 9, 30, "שפירא", 20, "כאב בכתף"), (0, 10, 0, "כהן", 20, "תוצאות בדיקות דם"),
    (0, 10, 30, "מר עידו נחום (מטופל חדש)", 30, "ביקור ראשון"),
    (0, 11, 20, "מזרחי", 20, "אישור רפואי"), (0, 14, 0, "אוחיון", 20, "ביקורת בלוטת התריס"),
    (0, 14, 30, "ח'טיב", 20, None), (0, 15, 0, "פרץ", 20, "חיסון"), (0, 16, 0, "אטיאס", 20, "גאוט"),
    (0, 17, 0, "קוגן", 20, "ביקורת"),
    (1, 9, 0, "גרין", 20, "מיגרנות"), (1, 9, 30, "לוי", 20, "תוצאות הצילום"),
    (1, 10, 0, "פרידמן", 20, "ביקורת"), (1, 11, 0, "אזולאי", 20, None), (1, 15, 0, "ביטון", 20, "כאב גב"),
    (2, 9, 0, "אלון", 20, None), (2, 10, 0, "גב' טל אדלר (מטופלת חדשה)", 30, "ביקור ראשון"),
    (2, 14, 30, "גבאי", 30, "מעקב"), (3, 9, 30, "כהן", 20, "ביקורת סוכרת"),
    (3, 11, 0, "רוזן", 20, "תוצאות הבדיקות"), (4, 10, 0, "פרץ", 20, "אישור לחוג ספורט"),
    (6, 9, 0, "ח'טיב", 20, "ביקורת"), (8, 14, 0, "אוחיון", 20, "ביקורת TSH"),
]
# Tâches : (patient ou None, texte, échéance dans N jours, faite il y a N jours ou None).
TACHES = [
    ("אוחיון", "להתקשר לגב' אוחיון בעניין תוצאות ה-TSH", 0, None),
    ("לוי", "לחדש את המרשם של Eliquis למר לוי", -2, None),  # en retard
    ("פרידמן", "לשלוח מכתב לקרדיולוגית בעניין מר פרידמן", 2, None),
    (None, "להזמין מקלות לבדיקת גרון וכפפות", 3, None),
    ("פרץ", "להכין אישור ספורט ליונתן", 6, None),
    ("כהן", "לבדוק את צילום הברך של גב' כהן", -60, 58),
    ("ח'טיב", "להתקשר למעבדה בעניין התוצאות של מר ח'טיב", 0, 0),
]
# Consultation sans enregistrement (étapes 12.4 et 17.4) : (patient, il y a N jours, heure, notes du médecin, motif,
# symptômes, diagnostic).
MANUELLE = ("גבאי", 150, 11, "המטופלת לחוצה מהעבודה, השינה עדיין קשה. מעדיפה שלא להקליט את הביקור.",
            "מעקב חרדה", ["נדודי שינה"], "הפרעת חרדה כללית, שיפור חלקי")
# Consultation corrigée après validation (étape 12.5) : (patient, début du motif, médicament corrigé, raison).
CORRECTION = ("ביטון", "כאב גב תחתון אחרי",
              {"nom": "Advil 200 mg", "posologie": "טבליה 3 פעמים ביום עם האוכל, 5 ימים"},
              "הבינה המלאכותית שמעה 400 mg במקום 200 mg.")
# Message de résultats envoyé au patient (étape 11.13) : (patient, examen, ce que le médecin aimerait).
# Espace patient (17.9e) : l'espace de cette patiente est déjà ouvert dans la démo (adresse `/patient/<lien>`, ת״ז du
# dossier, le code s'affiche à l'écran en démo) ; elle a déjà écrit au cabinet et posé une question à Jarvis.
ESPACE = {"nom": "כהן", "lien": "demo-espace-0001",
          "demande": ("question", "ordonnance", "שלום דוקטור, המרשם לתרופות הסוכרת שלי מסתיים בשבוע הבא. אפשר לחדש אותו?"),
          "echange": ("למה משמשת התרופה Glucophage שאני לוקחת?",
                      "Glucophage היא התרופה לסוכרת שרשומה בתיק שלך, ואת נוטלת אותה בבוקר ובערב כפי שהרופאה קבעה. "
                      "אם יש לך שאלה על המינון או על המשך הטיפול, כדאי לשאול את הרופאה.")}

RESULTATS = ("כהן", "בדיקות הדם", "לראות אותך כדי להתאים את הטיפול")
# Ce que dit le médecin dans la transcription (elle parle hébreu, quelle que soit la langue du patient).
DIALOGUE = {"accueil": "— שלום {prenom}, מה מביא אותך היום?", "diagnostic": "נראה שמדובר ב{diagnostic}.",
            "examen": "נעשה בדיקה.", "prescription": " אני רושמת לך {prescription}."}
NON_SPECIFIE = "לא צוין"  # diagnostic d'un brouillon
JOURS_FERMES = (4, 5)  # lundi = 0 : pas de consultation ni de rendez-vous le vendredi et le samedi (sauf aujourd'hui)
LANGUE_LATINE = "en"  # langue d'un patient qui parle en lettres latines, sauf « parle » dans son dossier

# Examen clinique (13.1f2b) : motif → (constatations dites par la médecin, poids mesuré ou None).
EXAMENS_CLINIQUES = {
    "ביקורת סוכרת וחידוש מרשמים": (["לחץ דם 130/80", "כפות רגליים: תחושה תקינה, ללא פצעים"], 72),
    "שיעול וחום מזה שלושה ימים": (["חום 38.2", "חרחורים קלים בשני בסיסי הריאות", "גרון מעט אדום"], None),
}


def documents(maintenant: datetime) -> list[dict]:
    """Documents reçus : le PDF (en-tête en hébreu, résultats en lettres latines comme dans les laboratoires
    israéliens) et ce que l'IA y a lu (valeurs telles qu'écrites)."""
    def jour(n: int) -> date:
        return (maintenant - timedelta(days=n)).date()

    bilan = [("HbA1c", "7.8", "%", "4.0 - 6.0"), ("Glucose (fasting)", "142", "mg/dL", "70 - 100"),
             ("Creatinine", "0.82", "mg/dL", "0.50 - 1.10"), ("LDL Cholesterol", "118", "mg/dL", "< 100")]
    tsh = [("TSH", "0.21", "mIU/L", "0.40 - 4.00"), ("Free T4", "21.4", "pmol/L", "12.0 - 22.0")]

    def resultats_lus(lignes):
        return [{"nom": n, "valeur": v, "unite": u, "normes": r, "ligne": f"{n} {v} {u} ({r})"} for n, v, u, r in lignes]

    return [
        {"patient": "כהן", "nom": "bdikot_dam_cohen.pdf", "il_y_a": 8, "statut": "valide",
         "pdf": ["מעבדת הפארק - מעבדה רפואית", "שם המטופלת: כהן מרים, ת״ז 208660241",
                 f"תאריך הדגימה: {jour(8):%d/%m/%Y}", *[f"{n} {v} {u} ({r})" for n, v, u, r in bilan]],
         "analyse": {"type_document": "biologie", "titre": "בדיקות דם (מעקב סוכרת)", "date_document": jour(8).isoformat(),
                     "emetteur": "מעבדת הפארק", "patient_nom": "כהן מרים", "resultats": resultats_lus(bilan),
                     "conclusion": "", "langue_document": "he",
                     "resume": "בדיקות מעקב סוכרת: HbA1c, סוכר בצום, קריאטינין ו-LDL."}},
        {"patient": "לוי", "nom": "tsilum_haze_levi.pdf", "il_y_a": 30, "statut": "valide",
         "pdf": ["מכון הדימות רוטשילד", "שם המטופל: לוי אברהם", f"צילום חזה מתאריך {jour(30):%d/%m/%Y}",
                 "הפניה: שיעול ממושך אצל חולה במחלת ריאות חסימתית.",
                 "סיכום: ריאות מנופחות כמתאים למחלה חסימתית. ללא תסנין."],
         "analyse": {"type_document": "imagerie", "titre": "צילום חזה", "date_document": jour(30).isoformat(),
                     "emetteur": "מכון הדימות רוטשילד", "patient_nom": "לוי אברהם", "resultats": [],
                     "conclusion": "ריאות מנופחות כמתאים למחלה חסימתית. ללא תסנין.", "langue_document": "he",
                     "resume": "צילום חזה בשל שיעול ממושך: ריאות מנופחות בגלל המחלה החסימתית, ללא תסנין."}},
        {"patient": "פרידמן", "nom": "michtav_kardiologit_friedman.pdf", "il_y_a": 9, "statut": "valide",
         "pdf": ["ד״ר דנה שגיא - קרדיולוגית - רחוב אבן גבירול 50, תל אביב", f"תל אביב, {jour(9):%d/%m/%Y}",
                 "לכבוד ד״ר נועה ברק,", "בדקתי את מר פרידמן יעקב בשל קוצר נשימה במאמץ.",
                 "אקו לב: EF 38%, יציב. BNP 420 pg/mL.",
                 "אני מציעה להעלות את Concor ל-5 mg. ביקורת בעוד 3 חודשים.", "בברכה."],
         "analyse": {"type_document": "courrier", "titre": "מכתב מהקרדיולוגית", "date_document": jour(9).isoformat(),
                     "emetteur": "ד״ר דנה שגיא, קרדיולוגית", "patient_nom": "פרידמן יעקב",
                     "resultats": [{"nom": "EF", "valeur": "38", "unite": "%", "normes": "",
                                    "ligne": "אקו לב: EF 38%, יציב."},
                                   {"nom": "BNP", "valeur": "420", "unite": "pg/mL", "normes": "",
                                    "ligne": "BNP 420 pg/mL."}],
                     "conclusion": "", "langue_document": "he",
                     "resume": "אי-ספיקת לב יציבה (EF 38%); הקרדיולוגית מציעה להעלות את Concor ל-5 mg "
                               "ולראות את המטופל שוב בעוד 3 חודשים."}},
        {"patient": "אוחיון", "nom": "bdikat_tiroid_ohayon.pdf", "il_y_a": 2, "statut": "a_relire",
         "pdf": ["מעבדת הפארק - מעבדה רפואית", "שם המטופלת: אוחיון רחל, ת״ז 116202235",
                 f"תאריך הדגימה: {jour(2):%d/%m/%Y}", *[f"{n} {v} {u} ({r})" for n, v, u, r in tsh]],
         "analyse": {"type_document": "biologie", "titre": "בדיקת בלוטת התריס", "date_document": jour(2).isoformat(),
                     "emetteur": "מעבדת הפארק", "patient_nom": "אוחיון רחל", "resultats": resultats_lus(tsh),
                     "conclusion": "", "langue_document": "he", "resume": "בדיקת בלוטת התריס: TSH ו-T4 חופשי."},
         "alertes": [t("serveur.document_normes_introuvables", "he", nom="Free T4", normes="12.0 - 22.0")]},
    ]
