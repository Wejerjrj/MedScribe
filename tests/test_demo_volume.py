"""Étape 18.2 : la démo riche (`python -m tools.demo --riche`) remplit tout le site, en hébreu, sans jamais casser la
démo de base (tests et aperçu) ni inventer une vraie personne (photos dessinées, ת״ז tirées au hasard mais valides)."""

from datetime import timedelta
from itertools import pairwise

from sqlalchemy import func, select

from app import demo_cabinet, demo_volume
from app.database import SessionLocal
from app.models import AdresseMessagerie, Consultation, Courriel, Message, PageRendezVous, Patient, RendezVous, Tache
from app.schemas import tz_valide
from tests.test_demo_cabinet import cabinet  # noqa: F401 (fixture : démo de base remplie et médecin connecté)


def compter(modele, *conditions) -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(modele).where(*conditions))


def test_rich_demo_fills_every_screen(cabinet):  # noqa: F811
    avant = compter(Patient)
    with SessionLocal() as db:
        assert demo_volume.remplir_volume(db) is True
    assert compter(Patient) >= avant + 50
    assert compter(Consultation) >= 150
    assert compter(Patient, Patient.archived_at.is_not(None)) >= 5
    assert compter(RendezVous, RendezVous.source == "en_ligne") == 3
    assert compter(PageRendezVous, PageRendezVous.active.is_(True)) == 1
    assert compter(Tache) >= 20 and compter(Message, Message.type == "resultats") >= 5
    assert compter(Courriel) >= 18 and compter(AdresseMessagerie, AdresseMessagerie.active.is_(True)) == 1
    assert compter(Patient, Patient.a_photo) >= 10
    with SessionLocal() as db:
        tz = [p.numero_identite for p in db.scalars(select(Patient)) if p.numero_identite]
        assert all(tz_valide(n) for n in tz) and len(set(tz)) == len(tz)
        rdvs = sorted(db.scalars(select(RendezVous)), key=lambda r: r.debut)
        assert all(a.debut + timedelta(minutes=a.duree_minutes) <= b.debut for a, b in pairwise(rdvs))


def test_rich_demo_is_added_once_and_keeps_screens_working(client, cabinet):  # noqa: F811
    with SessionLocal() as db:
        demo_volume.remplir_volume(db)
        demo_cabinet.remplir(db)
    nombre = compter(Patient)
    with SessionLocal() as db:
        assert demo_volume.remplir_volume(db) is False
    assert compter(Patient) == nombre
    patients = client.get("/api/patients?limit=200", headers=cabinet).json()
    assert len(patients) >= 50
    avec_photo = next(p for p in patients if client.get(f"/api/patients/{p['id']}", headers=cabinet).json()["a_photo"])
    assert client.get(f"/api/patients/{avec_photo['id']}/photo", headers=cabinet).status_code == 200
    assert client.get("/api/messagerie?dossier=recus", headers=cabinet).status_code == 200


def test_rich_demo_is_plausible(cabinet):  # noqa: F811
    """Défauts vus sur les captures de la démo riche : une enfant de 4 ans de 1,90 m ; tous les e-mails « reçus à
    l'instant »."""
    from datetime import date

    from app.models import Doctor

    with SessionLocal() as db:
        demo_volume.remplir_volume(db)
        for p in db.scalars(select(Patient).where(Patient.taille_cm.is_not(None))):
            if p.date_naissance and (date.today() - p.date_naissance).days < 16 * 365:
                assert p.taille_cm < 185, (p.date_naissance, p.taille_cm)
        doc = db.scalar(select(Doctor))
        jours = {c.recu_le.date() for c in db.scalars(select(Courriel).where(Courriel.doctor_id == doc.id))}
        assert len(jours) >= 5


def test_rich_demo_phones_exist_and_some_emails_carry_a_pdf(cabinet):  # noqa: F811
    """Défauts trouvés par l'essai complet (18.3) : 14 portables tirés au hasard dans des tranches qui n'existent pas en
    Israël (fiche « numéro à vérifier ») ; aucun e-mail avec pièce jointe (rien pour essayer « documents reçus »)."""
    from app import telephones
    from app.models import PieceJointeCourriel

    with SessionLocal() as db:
        avant = {p.id for p in db.scalars(select(Patient))}
        demo_volume.remplir_volume(db)
        ajoutes = [p for p in db.scalars(select(Patient)) if p.id not in avant]
        assert ajoutes and all(telephones.decrire(p.telephone) for p in ajoutes), \
            [p.telephone for p in ajoutes if not telephones.decrire(p.telephone)]
        pieces = list(db.scalars(select(PieceJointeCourriel)))
        assert len(pieces) >= 2 and all(x.contenu[:4] == b"%PDF" for x in pieces)
        assert all(x.courriel.patient_id for x in pieces)  # rattachés : « vers les documents reçus » possible
