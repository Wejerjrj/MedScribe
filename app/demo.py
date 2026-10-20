"""Données 100 % synthétiques pour la démo publique (`DEMO_MODE`). Aucun vrai patient.

Étape 13.3 (produit vendu en Israël seulement) : un cabinet israélien, en hébreu, comme celui que crée l'inscription.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import pays
from app.config import get_settings
from app.llm import PROMPT_VERSION
from app.models import Consultation, Doctor, Patient, utcnow
from app.security import hash_password

DEMO_EMAIL = "demo@medscribe.dev"


def seed_demo(db: Session) -> None:
    if db.scalar(select(Doctor).where(Doctor.email == DEMO_EMAIL)):
        return
    doc = Doctor(
        email=DEMO_EMAIL,
        password_hash=hash_password(get_settings().demo_password),
        full_name="הדגמה MedScribe",
        specialty="רפואת המשפחה",
        numero_licence="00000",
        adresse_cabinet="כיכר ההדגמה 1",
        code_postal="6100000",
        ville="תל אביב-יפו",
        telephone="+97237654300",
        langue="he",
    )
    pays.appliquer(doc, "IL")
    db.add(doc)
    db.flush()
    p1 = Patient(
        doctor_id=doc.id,
        nom="דוגמה",
        prenom="שירה",
        telephone="+972547654300",
        adresse="רחוב הדוגמה 1, תל אביב",
        sexe="F",
        allergies="פניצילין (פריחה בעור)",
        antecedents="אסתמה קלה",
        traitements_fond="Ventolin לפי הצורך",
        poids_kg=62,
        taille_cm=168,
    )
    p2 = Patient(doctor_id=doc.id, nom="בדוי", prenom="יונתן")
    db.add_all([p1, p2])
    db.flush()
    db.add(Consultation(
        patient_id=p1.id,
        source="texte",
        status="validated",
        validated_at=utcnow(),
        transcription=(
            "שלום, אני משתעלת כבר שלושה ימים ויש לי קצת חום. "
            "נראה שמדובר בברונכיטיס ויראלית, אני רושמת לך Acamol 500 mg, שתי טבליות שלוש פעמים ביום."
        ),
        compte_rendu={
            "motif_consultation": "שיעול מזה שלושה ימים עם חום",
            "symptomes": ["שיעול", "חום"],
            "diagnostic_presume": "ברונכיטיס ויראלית אפשרית",
        },
        ordonnance={
            "medicaments": [{"nom": "Acamol 500 mg", "posologie": "2 טבליות 3 פעמים ביום"}],
            "examens_a_realiser": [],
            "recommandations_generales": "מנוחה ושתייה מרובה.",
        },
        warnings=[],
        model="demo",
        prompt_version=PROMPT_VERSION,
        langue_source="he",
    ))
    db.commit()
