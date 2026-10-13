"""Données 100 % synthétiques pour la démo publique. Aucun vrai patient."""

from sqlalchemy import select
from sqlalchemy.orm import Session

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
        full_name="Démo MedScribe",
        specialty="Médecine générale",
        rpps="00000000000",
        adresse_cabinet="1 place de la Démonstration",
        code_postal="75001",
        ville="Paris",
        telephone="01 00 00 00 00",
    )
    db.add(doc)
    db.flush()
    p1 = Patient(
        doctor_id=doc.id,
        nom="Exemple",
        prenom="Camille",
        telephone="06 00 00 00 00",
        adresse="1 rue de l'Exemple, 75000 Paris",
        sexe="F",
        allergies="Pénicilline (éruption cutanée)",
        antecedents="Asthme léger",
        traitements_fond="Salbutamol si besoin",
        poids_kg=62,
        taille_cm=168,
    )
    p2 = Patient(doctor_id=doc.id, nom="Fictif", prenom="Lucas")
    db.add_all([p1, p2])
    db.flush()
    db.add(Consultation(
        patient_id=p1.id,
        source="texte",
        status="validated",
        validated_at=utcnow(),
        transcription=(
            "Bonjour, je tousse depuis trois jours avec un peu de fièvre. "
            "C'est probablement une bronchite virale, je vous prescris du paracétamol 1 g trois fois par jour."
        ),
        compte_rendu={
            "motif_consultation": "Toux depuis trois jours avec fièvre",
            "symptomes": ["Toux", "Fièvre"],
            "diagnostic_presume": "Bronchite virale probable",
        },
        ordonnance={
            "medicaments": [{"nom": "Paracétamol 1 g", "posologie": "3 fois par jour"}],
            "examens_a_realiser": [],
            "recommandations_generales": "Repos, hydratation.",
        },
        warnings=[],
        model="demo",
        prompt_version=PROMPT_VERSION,
    ))
    db.commit()
