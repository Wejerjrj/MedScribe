"""Étape 16.2b : import des patients depuis un CSV (n'importe quel ancien logiciel, décision 16.1) : aperçu sans rien
écrire, colonnes reconnues par leur titre (français, anglais, hébreu), doublons signalés, colonnes et valeurs sans place
dans MedScribe montrées au médecin AVANT la confirmation ; puis import. Fichier exemple téléchargeable."""

import csv
import io
import zipfile

import pytest

from app.database import SessionLocal
from app.models import AuditLog, Patient
from tests.conftest import make_doctor
from tests.interface import source_js

APERCU = "/api/import/patients/apercu"
IMPORT = "/api/import/patients"


def fichier(texte: str | bytes, nom: str = "patients.csv"):
    brut = texte.encode("utf-8") if isinstance(texte, str) else texte
    return {"fichier": (nom, brut, "text/csv")}


def apercu(client, auth, texte, **kw):
    return client.post(APERCU, files=fichier(texte, **kw), headers=auth)


def noms_en_base(email="doc@example.com") -> list[str]:
    with SessionLocal() as db:
        return sorted(f"{p.nom} {p.prenom}" for p in db.query(Patient).all())


CSV_FR = ("Nom;Prénom;Date de naissance;Sexe;Téléphone;Allergies;Remarques\n"
          "Cohen;Noa;12/03/1985;F;050-765-4321;Pénicilline;VIP\n"
          "Levi;Avi;1990-07-01;M;;;\n")


def test_preview_recognises_columns_and_writes_nothing(client, auth):
    r = apercu(client, auth, CSV_FR)
    assert r.status_code == 200, r.text
    a = r.json()
    assert (a["total"], a["importables"], a["doublons"], a["invalides"]) == (2, 2, 0, 0)
    assert {c["champ"] for c in a["colonnes_reconnues"]} == {"nom", "prenom", "date_naissance", "sexe", "telephone",
                                                              "allergies"}
    assert a["colonnes_ignorees"] == ["Remarques"]  # sans place dans MedScribe : montrée au médecin
    assert [e["nom"] for e in a["exemples"]] == ["Cohen", "Levi"]
    assert noms_en_base() == []  # l'aperçu n'écrit RIEN


def test_import_creates_the_patients_with_their_data(client, auth):
    r = client.post(IMPORT, files=fichier(CSV_FR), headers=auth)
    assert r.status_code == 200 and r.json() == {"crees": 2, "doublons_ignores": 0, "invalides": 0}
    liste = {p["nom"]: p for p in client.get("/api/patients", headers=auth).json()}
    assert set(liste) == {"Cohen", "Levi"}
    noa = client.get(f"/api/patients/{liste['Cohen']['id']}", headers=auth).json()
    assert noa["date_naissance"] == "1985-03-12" and noa["sexe"] == "F" and noa["allergies"] == "Pénicilline"
    assert noa["telephone"] == "+972507654321"
    with SessionLocal() as db:
        assert db.query(AuditLog).filter(AuditLog.action == "import_patients").count() == 1


@pytest.mark.parametrize("entetes,ligne", [
    ("Last name,First name,Date of birth,Gender,Phone", "Cohen,Noa,1985-03-12,female,0507654321"),
    ("שם משפחה,שם פרטי,תאריך לידה,מין,טלפון,אלרגיות", "כהן,נועה,12.03.1985,נקבה,050-765-4321,פניצילין"),
    ("NOM,PRENOM,NAISSANCE,SEXE,TEL", "Cohen,Noa,12-03-1985,Femme,050 765 4321"),
])
def test_columns_are_recognised_in_french_english_and_hebrew(client, auth, entetes, ligne):
    a = apercu(client, auth, entetes + "\n" + ligne + "\n").json()
    assert a["importables"] == 1 and a["colonnes_ignorees"] == []
    assert client.post(IMPORT, files=fichier(entetes + "\n" + ligne + "\n"), headers=auth).json()["crees"] == 1
    p = client.get("/api/patients", headers=auth).json()[0]
    assert p["sexe"] == "F" and p["date_naissance"] == "1985-03-12"


def test_hebrew_excel_file_in_windows_1255_is_read(client, auth):
    brut = "שם משפחה,שם פרטי\nכהן,נועה\n".encode("cp1255")
    assert apercu(client, auth, brut).json()["exemples"][0]["nom"] == "כהן"


def test_tab_and_semicolon_delimiters_and_utf8_bom(client, auth):
    for sep in (";", "\t", ","):
        texte = "﻿" + sep.join(["nom", "prenom"]) + "\n" + sep.join(["Cohen", "Noa"]) + "\n"
        assert apercu(client, auth, texte).json()["importables"] == 1, repr(sep)


def test_values_without_a_place_are_listed_not_silently_lost(client, auth):
    """Sexe inconnu, ת״ז invalide, caisse inconnue : la ligne est importée SANS la valeur, qui est montrée au médecin."""
    texte = "nom,prenom,sexe,numero_identite,caisse_maladie,poids_kg\nCohen,Noa,autre,123,Kupat X,abc\n"
    a = apercu(client, auth, texte).json()
    assert a["importables"] == 1 and a["invalides"] == 0
    perdus = {(v["ligne"], v["champ"]): v["valeur"] for v in a["valeurs_non_reprises"]}
    assert perdus == {(2, "sexe"): "autre", (2, "numero_identite"): "123", (2, "caisse_maladie"): "Kupat X",
                      (2, "poids_kg"): "abc"}
    client.post(IMPORT, files=fichier(texte), headers=auth)
    p = client.get("/api/patients", headers=auth).json()[0]
    assert p["nom"] == "Cohen"


def test_rows_without_a_name_are_invalid_and_skipped(client, auth):
    texte = "nom,prenom\nCohen,Noa\n,Avi\nLevi,\n"
    a = apercu(client, auth, texte).json()
    assert (a["total"], a["importables"], a["invalides"]) == (3, 1, 2)
    assert [(x["ligne"], x["raison"]) for x in a["lignes_invalides"]] == [(3, "nom_manquant"), (4, "prenom_manquant")]
    assert client.post(IMPORT, files=fichier(texte), headers=auth).json() == {"crees": 1, "doublons_ignores": 0,
                                                                              "invalides": 2}


def test_duplicates_of_existing_patients_and_inside_the_file_are_not_created(client, auth, patient):
    texte = ("nom,prenom,date_naissance\n"
             "dupont,JEAN,\n"           # existant (casse sans importance, date inconnue)
             "Cohen,Noa,1985-03-12\nCohen,Noa,1985-03-12\n"  # deux fois dans le fichier
             "Cohen,Noa,1999-01-01\n")  # même nom, autre naissance : homonyme, importé
    a = apercu(client, auth, texte).json()
    assert (a["importables"], a["doublons"]) == (2, 2)
    assert {d["motif"] for d in a["doublons_liste"]} == {"existant", "fichier"}
    assert client.post(IMPORT, files=fichier(texte), headers=auth).json() == {"crees": 2, "doublons_ignores": 2,
                                                                              "invalides": 0}
    assert noms_en_base() == ["Cohen Noa", "Cohen Noa", "Dupont Jean"]


def test_an_archived_patient_counts_as_existing(client, auth, patient, fake_llm):
    from tests.test_archives import archiver_patient, consultation
    consultation(client, auth, patient["id"])
    archiver_patient(client, auth, patient["id"])
    assert apercu(client, auth, "nom,prenom\nDupont,Jean\n").json()["doublons"] == 1


def test_import_is_private_to_the_doctor(client, auth, patient):
    autre = make_doctor(client, "autre@example.com")
    assert apercu(client, autre, "nom,prenom\nDupont,Jean\n").json()["doublons"] == 0  # pas SON patient
    client.post(IMPORT, files=fichier("nom,prenom\nDupont,Jean\n"), headers=autre)
    assert [p["nom"] for p in client.get("/api/patients", headers=autre).json()] == ["Dupont"]
    assert len(client.get("/api/patients", headers=auth).json()) == 1  # le premier médecin n'a rien reçu


@pytest.mark.parametrize("contenu,code", [
    ("", "serveur.import_vide"),
    ("nom\nCohen\n", "serveur.import_colonnes"),            # pas de prénom
    ("telephone,allergies\n050,x\n", "serveur.import_colonnes"),
    (b"\xff\xfe\x00\x00 not text \x81\x8d\x8f\x90\x9d", "serveur.import_illisible"),
])
def test_unusable_files_are_refused_with_a_clear_message(client, auth, contenu, code):
    for url in (APERCU, IMPORT):
        r = client.post(url, files=fichier(contenu), headers=auth)
        assert r.status_code == 422 and r.json()["code"] == code, (url, r.text)
    assert noms_en_base() == []


def test_too_big_or_too_many_rows_are_refused(client, auth):
    lignes = "nom,prenom\n" + "A,B\n" * 2001
    r = apercu(client, auth, lignes)
    assert r.status_code == 413 and r.json()["code"] == "serveur.import_trop_de_lignes"
    gros = "nom,prenom\n" + "x" * (3 * 1024 * 1024)
    r = apercu(client, auth, gros)
    assert r.status_code == 413 and r.json()["code"] == "serveur.import_trop_gros"


def test_a_zip_or_pdf_is_not_a_csv(client, auth):
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        z.writestr("a.txt", "x")
    for brut in (tampon.getvalue(), b"%PDF-1.4 ..."):
        r = apercu(client, auth, brut)
        assert r.status_code == 422, r.text


def test_formula_guard_of_the_export_is_removed_on_the_way_back(client, auth):
    """L'export protège « =… » par une apostrophe (16.2a) ; l'import la retire pour retrouver la valeur d'origine."""
    texte = "nom,prenom,allergies\n'=Cohen,Noa,'@x\n"
    client.post(IMPORT, files=fichier(texte), headers=auth)
    p = client.get("/api/patients", headers=auth).json()[0]
    assert p["nom"] == "=Cohen"
    assert client.get(f"/api/patients/{p['id']}", headers=auth).json()["allergies"] == "@x"


def test_the_cabinet_export_csv_can_be_imported_by_another_doctor(client, auth):
    client.post("/api/patients", json={"nom": "כהן", "prenom": "Noémie", "sexe": "F", "allergies": "Pénicilline",
                                       "date_naissance": "1985-03-12", "poids_kg": 61.5}, headers=auth)
    from tests.test_export_cabinet import telecharger
    z = zipfile.ZipFile(io.BytesIO(telecharger(client, auth).content))
    autre = make_doctor(client, "autre@example.com")
    r = client.post(IMPORT, files=fichier(z.read("patients.csv")), headers=autre)
    assert r.json()["crees"] == 1
    p = client.get("/api/patients", headers=autre).json()[0]
    detail = client.get(f"/api/patients/{p['id']}", headers=autre).json()
    assert (detail["nom"], detail["prenom"], detail["allergies"], detail["poids_kg"]) == ("כהן", "Noémie", "Pénicilline",
                                                                                           61.5)


def test_example_file_is_valid_and_hebrew_friendly(client, auth):
    r = client.get("/api/import/patients/exemple.csv", headers=auth)
    assert r.status_code == 200 and "text/csv" in r.headers["content-type"] and "attachment" in r.headers["content-disposition"]
    assert r.content.startswith(b"\xef\xbb\xbf")
    lignes = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert len(lignes) >= 3
    a = apercu(client, auth, r.content).json()
    assert a["importables"] == len(lignes) and a["invalides"] == 0 and a["doublons"] == 0
    assert a["valeurs_non_reprises"] == [] and a["colonnes_ignorees"] == []


def test_import_needs_a_login(client):
    for url in (APERCU, IMPORT):
        assert client.post(url, files=fichier("nom,prenom\nA,B\n")).status_code == 401
    assert client.get("/api/import/patients/exemple.csv").status_code == 401


def test_settings_screen_has_the_import_flow_preview_before_confirmation():
    """Réglages → « Mes données » : fichier → aperçu (rien d'écrit) → confirmation ; exemple téléchargeable."""
    from tests.test_frontend import _fonction
    source = source_js()
    assert "panneauImport()" in _fonction(source, "function panneauDonnees(")
    corps = _fonction(source, "function panneauImport(")
    assert corps.index('"/import/patients/apercu"') < corps.index('"/import/patients"')
    assert '"/import/patients/exemple.csv"' in corps and "parcoursImport(" in corps
    parcours = _fonction(source, "function parcoursImport(")  # parcours commun aux deux imports (18.5d)
    assert "FormData" in parcours and "confirmer.hidden = true" in parcours
    assert parcours.index("envoi(apercu)") < parcours.index("envoi(importer)")
    assert "confirmer.disabled = true" in parcours  # pas d'import sans aperçu
    assert 'tr("donnees.import_ignorees"' in corps and 'tr("donnees.import_non_reprises"' in corps
