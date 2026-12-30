"""Rich demo (step 18.2): lots of data everywhere, to judge the site "full" before the video.

Added by `python -m tools.demo --riche` to the base demo practice (`app/demo_cabinet.py`), only once: ~50 more patients
(Israeli names, valid Israeli IDs, health funds, allergies, history, drawn photos — no real person), several consultations
each over 18 months, a calendar filled over five weeks, bookings made online, tasks, results text messages, a full mailbox,
archived patients. Fixed random draws (`random.Random`): the same demo every time. The tests and the preview keep the base
demo (small, fast, counted exactly).
"""

import base64
import random
from datetime import UTC, datetime, time, timedelta
from io import BytesIO

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import courriels, photos, prise_rdv, resultats, sms, telephones
from app.config import FUSEAU, get_settings
from app.database import en_utc
from app.demo import DEMO_EMAIL
from app.demo_cabinet import _consultation, _pdf
from app.demo_cabinet_il import JOURS_FERMES
from app.models import AdresseMessagerie, Courriel, Doctor, Patient, RendezVous, Tache

ALIAS = "dr.barak"  # MedScribe address created by the rich demo only: it is already there (filled only once)

PRENOMS_F = ["נועה", "מאיה", "תמר", "יעל", "שירה", "אביגיל", "רונית", "אורית", "מיכל", "דנה", "הילה", "ליאת", "אסתר",
             "רחל", "סיגל", "ענבל", "נור", "לינה", "סמאר", "ריהאם", "אולגה", "סבטלנה", "יוליה", "איירין"]
PRENOMS_M = ["יוסף", "דוד", "אריאל", "איתי", "עומר", "נועם", "אבי", "משה", "יונתן", "רועי", "גיל", "עידו", "אמיר",
             "שלמה", "חיים", "מוחמד", "אחמד", "סאמר", "כרים", "דמיטרי", "סרגיי", "אלכסנדר", "מקסים", "בוריס"]
NOMS = ["לוי", "מזרחי", "פרץ", "ביטון", "דהן", "אברהם", "פרידמן", "אזולאי", "מלכה", "חדד", "גבאי", "שמעוני", "אוחנה",
        "סויסה", "בן דוד", "קליין", "רוזנברג", "גולדשטיין", "נחום", "יוסף", "עמר", "שושן", "בן חיים", "טל", "גרין",
        "חורי", "עבאס", "נסאר", "סלאמה", "איבנוב", "פטרוב", "קוזלוב", "סמירנוב", "וולקוב", "כץ", "שטרן", "ברק", "אלמוג"]
RUES = ["הרצל", "ז'בוטינסקי", "בן יהודה", "אלנבי", "ויצמן", "בגין", "הנביאים", "יפו", "העצמאות", "הגפן", "הזית", "האלון"]
VILLES = ["תל אביב-יפו", "רמת גן", "גבעתיים", "חולון", "בת ים", "פתח תקווה", "בני ברק", "הרצליה", "רמת השרון"]
CAISSES = ["clalit", "maccabi", "meuhedet", "leumit"]
ALLERGIES = ["פניצילין", "סולפה", "אספירין", "אגוזים", "לטקס", "דבורים", "יוד"]
ANTECEDENTS = ["יתר לחץ דם", "סוכרת סוג 2", "אסתמה", "תת-פעילות של בלוטת התריס", "כולסטרול גבוה", "מיגרנה",
               "דלקת פרקים", "פרפור פרוזדורים", "ניתוח תוספתן (2010)", "דיכאון בעבר"]
TRAITEMENTS = {"יתר לחץ דם": "Norvasc 10 mg בבוקר", "סוכרת סוג 2": "Glucophage 850 mg בוקר וערב",
               "אסתמה": "Symbicort לפי הצורך", "תת-פעילות של בלוטת התריס": "Euthyrox 88 mcg בבוקר",
               "כולסטרול גבוה": "Lipitor 20 mg בערב", "פרפור פרוזדורים": "Eliquis 5 mg פעמיים ביום"}
GROUPES = ["A+", "O+", "B+", "AB+", "A-", "O-"]
ANTECEDENTS_ENFANT = ["אסתמה", "נזלת אלרגית", "דלקות אוזניים חוזרות"]


def _mesures(alea: random.Random, age: int) -> tuple[int | None, int | None]:
    """Weight and height plausible for the age (a 4-year-old is not 1.90 m tall)."""
    if age < 16:
        taille = 85 + age * 6 + alea.randint(-5, 5)
        return round((taille / 100) ** 2 * alea.uniform(14.5, 19)), taille
    taille = alea.randint(152, 192)
    return round((taille / 100) ** 2 * alea.uniform(19, 31)), taille

# (reason, symptoms, diagnosis, [(drug from the registry, dosage)], tests, recommendations, what the patient says)
MOTIFS = [
    ("כאב גרון וחום", ["כאב גרון", "חום 38.5"], "דלקת גרון ויראלית", [("Acamol 500 mg", "2 טבליות עד 4 פעמים ביום")],
     [], "מנוחה, שתייה מרובה.", "כואב לי הגרון כבר יומיים ויש לי חום."),
    ("שיעול ממושך", ["שיעול", "ליחה"], "ברונכיטיס חריפה", [("Augmentin 875 mg", "טבליה פעמיים ביום, 7 ימים")],
     ["צילום חזה"], "להפסיק לעשן.", "אני משתעל כבר שבועיים, בעיקר בלילה."),
    ("ביקורת לחץ דם", ["ללא תלונות"], "יתר לחץ דם מאוזן", [("Norvasc 10 mg", "טבליה בבוקר")], ["קריאטינין", "אשלגן"],
     "פחות מלח, הליכה יומית.", "באתי לבדיקת לחץ דם וחידוש מרשם."),
    ("ביקורת סוכרת", ["עייפות"], "סוכרת סוג 2 מאוזנת", [("Glucophage 850 mg", "טבליה בוקר וערב")], ["HbA1c"],
     "תזונה דלת סוכר.", "אני מרגיש קצת עייף, באתי לבדיקות."),
    ("כאב גב תחתון", ["כאב גב", "הגבלה בתנועה"], "מתיחת שרירי הגב", [("Advil 400 mg", "טבליה עד 3 פעמים ביום עם אוכל")],
     [], "פיזיותרפיה, להימנע מהרמת משאות.", "הרמתי ארגז וכואב לי הגב מאז."),
    ("כאב ראש חוזר", ["כאב ראש", "רגישות לאור"], "מיגרנה", [("Imitrex 50 mg", "בתחילת התקף, עד 2 ביום")], [],
     "יומן כאבי ראש.", "יש לי כאבי ראש חזקים פעם בשבוע."),
    ("נזלת ועיטושים", ["נזלת", "עיטושים", "גרד בעיניים"], "נזלת אלרגית", [("Telfast 120 mg", "טבליה ביום")], [],
     "להימנע מאבקה.", "כל אביב זה מתחיל, עיטושים בלי סוף."),
    ("צרבת", ["צרבת", "כאב בבטן העליונה"], "ריפלוקס", [], ["בדיקת הליקובקטר"], "ארוחות קטנות, לא לאכול לפני השינה.",
     "יש לי צרבת אחרי כל ארוחה."),
    ("כאב בברך", ["כאב בברך", "נפיחות קלה"], "דלקת מפרקים ניוונית בברך", [("Advil 400 mg", "לפי הצורך")],
     ["צילום ברך"], "ירידה במשקל, שחייה.", "הברך כואבת לי בעלייה במדרגות."),
    ("עייפות", ["עייפות", "חולשה"], "חשד לאנמיה", [], ["ספירת דם", "פריטין", "TSH"], "", "אני עייפה כל הזמן, גם אחרי שינה."),
    ("חידוש מרשמים", ["ללא תלונות"], "מעקב מחלות כרוניות", [("Lipitor 20 mg", "טבליה בערב")], ["פרופיל שומנים"],
     "", "באתי לחדש את התרופות."),
    ("דלקת בדרכי השתן", ["צריבה במתן שתן", "תכיפות"], "דלקת בשלפוחית", [("Moxypen 250 mg/5 ml", "לפי משקל, 5 ימים")],
     ["תרבית שתן"], "שתייה מרובה.", "שורף לי כשאני משתינה."),
    ("פריחה בעור", ["פריחה מגרדת"], "דרמטיטיס מגע", [], [], "להימנע מהחומר המגרה.",
     "יש לי פריחה על הידיים מאז שהחלפתי סבון."),
    ("ביקורת אסתמה", ["קוצר נשימה במאמץ"], "אסתמה מאוזנת חלקית", [("Symbicort", "2 שאיפות פעמיים ביום")],
     ["תפקודי ריאות"], "", "קשה לי לנשום כשאני רץ."),
    ("כאב בטן", ["כאב בטן", "שלשול"], "גסטרואנטריטיס", [], [], "שתייה מרובה, אוכל קל.", "יש לי שלשול ובחילה מאתמול."),
    ("סחרחורת", ["סחרחורת בקימה"], "תת-לחץ דם תנוחתי", [], ["אק\"ג", "ספירת דם"], "לקום לאט, לשתות יותר.",
     "מסתובב לי הראש כשאני קם מהמיטה."),
    ("ביקורת בלוטת התריס", ["ללא תלונות"], "תת-פעילות של בלוטת התריס מאוזנת", [("Euthyrox 88 mcg", "טבליה בבוקר בצום")],
     ["TSH"], "", "באתי לבדיקה של בלוטת התריס."),
    ("כאב באוזן", ["כאב באוזן", "חום"], "דלקת אוזן תיכונה", [("Augmentin 875 mg", "טבליה פעמיים ביום, 7 ימים")], [],
     "", "כואבת לי האוזן מאתמול בלילה."),
]
MOTIFS_RDV = ["ביקורת", "חידוש מרשם", "תוצאות בדיקות", "כאב גב", "ביקורת לחץ דם", "חיסון שפעת", "אישור לעבודה",
              "ייעוץ", "ביקורת סוכרת", "כאב גרון"]
TACHES = ["להתקשר לגבי תוצאות הבדיקות", "לשלוח הפניה לקרדיולוג", "לחדש מרשם", "להכין סיכום לביטוח", "לבדוק צילום",
          "לקבוע ביקורת בעוד חודש", "לשלוח מכתב לרופא המומחה", "לבדוק תוצאות תרבית"]
COURRIELS = [
    ("שאלה על התרופה", "שלום דוקטור, האם אפשר לקחת את התרופה החדשה עם האוכל? תודה רבה."),
    ("בקשה לתור", "שלום, אשמח לקבוע תור בשבוע הבא, עדיף בבוקר."),
    ("תוצאות בדיקות דם", "שלום, קיבלתי את התוצאות במייל מהמעבדה. האם צריך לבוא לפגישה?"),
    ("אישור מחלה", "שלום דוקטור, אני צריכה אישור מחלה לעבודה על היומיים האחרונים."),
    ("תודה", "רציתי להודות לך על הטיפול המסור. אני מרגיש הרבה יותר טוב."),
    ("שאלה לגבי חיסון", "שלום, האם הבת שלי צריכה את חיסון השפעת השנה?"),
    ("שינוי מועד", "שלום, לא אוכל להגיע ביום שלישי. אפשר להעביר ליום רביעי?"),
    ("תופעת לוואי", "שלום, מאז שהתחלתי את התרופה יש לי קצת בחילה בבוקר. זה נורמלי?"),
]
COLLEGUES = [("ד\"ר רונן שגיא", "ronen.sagi@example.co.il", "מטופל משותף",
              "שלום נועה, ראיתי את המטופל שהפנית אליי. מצב הלב יציב, ממליץ להמשיך את הטיפול הנוכחי. בברכה, רונן."),
             ("מעבדת בריאות", "lab@example.co.il", "תוצאות זמינות", "תוצאות הבדיקות של המטופלים שלך זמינות באתר המעבדה.")]


def _tz(alea: random.Random) -> str:
    """A VALID Israeli ID number (check digit, see `schemas.tz_valide`), never that of a known real person: drawn at
    random."""
    debut = [alea.randint(0, 9) for _ in range(8)]
    total = sum(sum(divmod(c * (1 + i % 2), 10)) for i, c in enumerate(debut))
    return "".join(map(str, debut)) + str((10 - total % 10) % 10)


def _telephone(tire: str, alea: random.Random) -> str:
    """Random mobile number, kept only if it exists in Israel (18.3: ranges like 054-1… are not allocated, the page said
    "number to check"); otherwise drawn again with `alea`, separately, so as to change nothing in the rest of the demo."""
    while not telephones.decrire(tire):
        tire = f"+9725{alea.choice('02348')}{alea.randint(1000000, 9999999)}"
    return tire


# Lab results attached to two patients' e-mails (18.3: otherwise nothing to try "to the received documents" with).
BILANS = [["Tel Aviv Medical Lab - Complete Blood Count", "Hemoglobin 13.1 g/dL (12.0 - 16.0)",
           "WBC 7.2 K/uL (4.0 - 10.0)", "Platelets 251 K/uL (150 - 400)"],
          ["Tel Aviv Medical Lab - Lipid profile", "LDL cholesterol 142 mg/dL (< 130)", "HDL cholesterol 48 mg/dL (> 40)",
           "Triglycerides 160 mg/dL (< 150)"]]


def _photo(alea: random.Random) -> bytes:
    """DRAWN portrait (simple shapes, varied colours): never the photo of a real person."""
    from PIL import Image, ImageDraw

    fond = alea.choice(["#9cc3d5", "#c9e4c5", "#f6d6ad", "#d7c6e8", "#f2c4ce", "#bfd7ea"])
    peau = alea.choice(["#f1c27d", "#e0ac69", "#c68642", "#8d5524", "#ffdbac"])
    cheveux = alea.choice(["#2b1d0e", "#5a3825", "#a0522d", "#d4b483", "#888888", "#111111"])
    habit = alea.choice(["#3d5a80", "#ee6c4d", "#2a9d8f", "#6d597a", "#264653", "#e9c46a"])
    img = Image.new("RGB", (400, 400), fond)
    d = ImageDraw.Draw(img)
    d.ellipse((90, 300, 310, 520), fill=habit)
    d.ellipse((130, 80, 270, 230), fill=cheveux)
    d.ellipse((140, 110, 260, 260), fill=peau)
    d.ellipse((172, 165, 186, 179), fill="#333333")
    d.ellipse((214, 165, 228, 179), fill="#333333")
    d.arc((175, 190, 225, 225), 20, 160, fill="#8a4b3a", width=4)
    tampon = BytesIO()
    img.save(tampon, "PNG")
    return photos.normaliser(tampon.getvalue())


def remplir_volume(db: Session) -> bool:
    """Adds the rich demo to the demo practice (already filled). False if it was already there."""
    doc = db.scalar(select(Doctor).where(Doctor.email == DEMO_EMAIL))
    if doc is None or db.scalar(select(AdresseMessagerie).where(AdresseMessagerie.alias == ALIAS)) is not None:
        return False
    alea = random.Random(2026)
    alea_tel = random.Random(183)  # separate: the other random draws of the demo stay the same
    from app.routers import agenda

    maintenant = agenda.maintenant(FUSEAU)

    def instant(jours: int, heure: int, minute: int = 0) -> datetime:
        jour = maintenant.date() - timedelta(days=jours)
        while jours != 0 and jour.weekday() in JOURS_FERMES:
            jour += timedelta(days=-1 if jours > 0 else 1)
        return datetime.combine(jour, time(heure, minute), FUSEAU).astimezone(UTC)

    nouveaux: list[Patient] = []
    tz_vus = set(db.scalars(select(Patient.numero_identite).where(Patient.doctor_id == doc.id)))
    for i in range(50):
        sexe = "F" if i % 2 == 0 else "M"
        prenom = alea.choice(PRENOMS_F if sexe == "F" else PRENOMS_M)
        nom = alea.choice(NOMS)
        tz = _tz(alea)
        while tz in tz_vus:
            tz = _tz(alea)
        tz_vus.add(tz)
        age = alea.randint(3, 15) if alea.random() < 0.15 else alea.randint(18, 88)
        antecedents = (alea.sample(ANTECEDENTS_ENFANT, alea.choice([0, 0, 1])) if age < 16
                       else alea.sample(ANTECEDENTS, alea.choice([0, 1, 1, 2])))
        poids, taille = _mesures(alea, age) if alea.random() < 0.8 else (None, None)
        traitements = "; ".join(TRAITEMENTS[a] for a in antecedents if a in TRAITEMENTS)
        premiere = alea.randint(60, 540)
        p = Patient(doctor_id=doc.id, nom=nom, prenom=prenom, sexe=sexe,
                    date_naissance=(maintenant - timedelta(days=age * 365 + alea.randint(0, 364))).date(),
                    telephone=_telephone(f"+9725{alea.choice('02348')}{alea.randint(1000000, 9999999)}", alea_tel),
                    adresse=f"רחוב {alea.choice(RUES)} {alea.randint(1, 140)}, {alea.choice(VILLES)}",
                    numero_identite=tz, caisse_maladie=alea.choice(CAISSES),
                    allergies=alea.choice(ALLERGIES) if alea.random() < 0.25 else None,
                    antecedents="; ".join(antecedents) or None, traitements_fond=traitements or None,
                    poids_kg=poids, taille_cm=taille,
                    groupe_sanguin=alea.choice(GROUPES) if alea.random() < 0.6 else None,
                    sms_accepte=alea.random() < 0.85, langue_messages="he",
                    email=f"patient{i + 1}@example.co.il" if alea.random() < 0.6 else None,
                    created_at=instant(premiere + 1, 8))
        p.sms_accepte_le = instant(premiere, 9) if p.sms_accepte else None
        p.email_accepte = bool(p.email)
        p.email_accepte_le = instant(premiere, 9) if p.email else None
        if alea.random() < 0.35:
            p.photo = _photo(alea)
        db.add(p)
        db.flush()
        nouveaux.append(p)
        jours = sorted(alea.sample(range(3, premiere), min(alea.randint(1, 7), premiere - 3)), reverse=True)
        for j in jours:
            motif, symptomes, diag, meds, examens, reco, plainte = alea.choice(MOTIFS)
            complement = (alea.randint(3, 12), "התוצאות התקבלו: תקינות.") if examens and alea.random() < 0.4 else None
            _consultation(db, doc, p, instant(j, alea.randint(8, 18), alea.choice([0, 20, 40])), motif, symptomes, diag,
                          meds, examens, reco, plainte, complement)

    # A few patients who left (archived) and two drafts of the day.
    for p in alea.sample(nouveaux, 4):
        p.archived_at = instant(alea.randint(10, 90), 18)
    actifs = [p for p in nouveaux if p.archived_at is None]
    for p in alea.sample(actifs, 2):
        motif, symptomes, diag, meds, examens, reco, plainte = alea.choice(MOTIFS)
        _consultation(db, doc, p, instant(0, 8, alea.choice([5, 25])), motif, [], "לא צוין", [], [], "", plainte, None,
                      statut="draft")

    # Calendar from 2 weeks ago to 3 weeks ahead, ~55% of the 20 min slots taken, without overlap.
    occupes = [(en_utc(r.debut), en_utc(r.debut) + timedelta(minutes=r.duree_minutes))
               for r in db.scalars(select(RendezVous).where(RendezVous.doctor_id == doc.id))]
    for jours in range(14, -22, -1):
        jour = maintenant.date() - timedelta(days=jours)
        if jour.weekday() in JOURS_FERMES:
            continue
        for debut_h, fin_h in ((8, 13), (16, 19)):
            t = datetime.combine(jour, time(debut_h), FUSEAU)
            while t + timedelta(minutes=20) <= datetime.combine(jour, time(fin_h), FUSEAU):
                debut, fin = t.astimezone(UTC), (t + timedelta(minutes=20)).astimezone(UTC)
                if alea.random() < 0.55 and not any(d < fin and f > debut for d, f in occupes):
                    occupes.append((debut, fin))
                    db.add(RendezVous(doctor_id=doc.id, patient_id=alea.choice(actifs).id, debut=debut,
                                      duree_minutes=20, motif=alea.choice(MOTIFS_RDV),
                                      created_at=debut - timedelta(days=alea.randint(1, 20))))
                t += timedelta(minutes=20)

    # Booking page turned on, and three appointments booked online by new patients (16.7).
    page = prise_rdv.page_de(db, doc)
    page.active = True
    libres = prise_rdv.creneaux_libres(db, page, doc, maintenant)
    for (prenom, nom, tel), debut in zip([("רון", "אשכנזי", "+972521112233"), ("לאה", "פישר", "+972533334455"),
                                          ("סמיר", "חלבי", "+972545556677")], libres[2::9], strict=False):
        db.add(RendezVous(doctor_id=doc.id, nom_libre=f"{prenom} {nom}", debut=debut.astimezone(UTC), duree_minutes=20,
                          source="en_ligne", contact_telephone=tel, created_at=instant(1, 21)))

    for k in range(16):
        db.add(Tache(doctor_id=doc.id, patient_id=alea.choice(actifs).id, texte=alea.choice(TACHES),
                     echeance=instant(-alea.randint(-5, 20), 12).astimezone(FUSEAU).date(),
                     faite_le=instant(alea.randint(1, 30), 17) if k % 4 == 0 else None,
                     created_at=instant(alea.randint(1, 40), 9)))

    # Results text messages sent by the doctor (simulated: no provider connected).
    for p in [p for p in actifs if p.sms_accepte][:8]:
        texte = resultats.rediger(p, doc, "בדיקות הדם", alea.choice(["bons", "a_revoir"]), "לקבוע ביקורת השבוע")
        try:
            m = sms.envoyer_sms(db, doc, p, texte, "resultats")
            m.created_at = instant(alea.randint(1, 60), 14)
        except sms.EnvoiRefuse:
            continue

    # MedScribe mailbox: the doctor's address, e-mails from patients (attached through their address) and from colleagues.
    for ancienne in db.scalars(select(AdresseMessagerie).where(AdresseMessagerie.doctor_id == doc.id)):
        ancienne.active = False  # only one active address per doctor
    adresse = AdresseMessagerie(doctor_id=doc.id, alias=ALIAS)
    db.add(adresse)
    db.flush()
    a = f"{adresse.alias}@{get_settings().messagerie_domaine}"
    ok = {"spf": "PASS", "dkim": "PASS", "dmarc": "PASS", "spam": "PASS", "virus": "PASS"}
    avec_email = [p for p in actifs if p.email]
    bilans = iter(BILANS)
    for n, (sujet, texte) in enumerate(COURRIELS * 2):
        p = avec_email[n % len(avec_email)]
        bilan = next(bilans, None) if sujet == "תוצאות בדיקות דם" else None
        pieces = [{"nom": "בדיקות_דם.pdf", "type_mime": "application/pdf",
                   "contenu_base64": base64.b64encode(_pdf(bilan)).decode()}] if bilan else []
        courriels.recevoir(db, courriels.CourrielEntrant.model_validate({
            "message_id": f"<demo-riche-{n}@example.co.il>", "destinataires": [a], "expediteur": p.email,
            "expediteur_nom": f"{p.prenom} {p.nom}", "sujet": sujet, "texte": texte, "verdicts": ok,
            "pieces_jointes": pieces}))
    for n, (nom, de, sujet, texte) in enumerate(COLLEGUES):
        courriels.recevoir(db, courriels.CourrielEntrant.model_validate({
            "message_id": f"<demo-riche-collegue-{n}@example.co.il>", "destinataires": [a], "expediteur": de,
            "expediteur_nom": nom, "sujet": sujet, "texte": texte, "verdicts": ok, "pieces_jointes": []}))
    db.flush()
    for n, courriel in enumerate(db.scalars(select(Courriel).where(Courriel.doctor_id == doc.id)
                                            .order_by(Courriel.id.desc()))):
        courriel.recu_le = instant(n // 2, 7 + (n * 5) % 12, (n * 17) % 60)
        courriel.lu_le = courriel.recu_le if n > 5 else None  # the 6 most recent stay unread
    db.commit()
    return True
