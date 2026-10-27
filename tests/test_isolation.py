"""Étape 14.3d : isolation entre médecins, vérifiée sur TOUTES les routes qui prennent un identifiant.

Le médecin A a de tout : patient, consultations (brouillon, validée, écoute en direct, archivée), consentement,
document reçu, rendez-vous, tâche, patient archivé. Le médecin B essaie chaque route avec les identifiants de A :
il reçoit la MÊME réponse qu'avec un identifiant qui n'existe pas (404 et même code : rien ne révèle qu'il existe),
et A, juste après, réussit la même requête (contre-épreuve : le 404 de B vient bien de l'isolation, pas d'une
requête mal formée ; et B n'a rien modifié ni effacé). Une nouvelle route avec un identifiant fait échouer
`test_every_route_with_an_identifier_is_checked` tant qu'elle n'est pas ajoutée à `ROUTES`.

Les identifiants passés dans le CORPS d'une requête (rendez-vous, tâche, consentement, document, Jarvis) et ceux que
Jarvis ou Zikaron donnent à leurs outils sont vérifiés de la même façon."""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.database import SessionLocal
from app.main import app
from app.models import DemandePatient, LienDocument, Patient
from tests.conftest import AUDIO, CONSENTEMENT, TEXTE, make_doctor, text_reply
from tests.test_courriels import choisir, entrant, piece, recevoir, tous
from tests.test_documents_recus import depose, pdf, sortie
from tests.test_ecoute_directe import webm, whisper  # noqa: F401 (fixture des paquets de l'écoute en direct)
from tests.test_jarvis import appel_outil, tour_outils, tour_texte
from tests.test_photo import image

INEXISTANT = 999_999
NOM_A = "Dupont"  # patient de la fixture `patient` (Jean Dupont, ת״ז 039337423)
TZ_A = "039337423"


def jour_ouvre(depuis: int) -> date:
    """Un jour ouvert du cabinet (ni vendredi ni samedi) dans `depuis` jours au moins."""
    d = date.today() + timedelta(days=depuis)
    while d.weekday() in (4, 5):
        d += timedelta(days=1)
    return d


@pytest.fixture
def monde(client, auth, patient, fake_llm, claude, whisper):  # noqa: F811
    """Tout ce que possède le médecin A (`auth`) ; `b` = en-têtes du médecin B."""
    def texte(pid, consentement=CONSENTEMENT, valider=False):
        r = client.post(f"/api/patients/{pid}/consultations/text", json={**TEXTE, "consentement": consentement},
                        headers=auth)
        assert r.status_code == 201, r.text
        if valider:
            assert client.post(f"/api/consultations/{r.json()['id']}/validate", headers=auth).status_code == 200
        return r.json()["id"]

    P = patient["id"]
    with SessionLocal() as db:
        p = db.get(Patient, P)
        p.sms_accepte, p.sms_accepte_le = True, datetime.now(UTC)
        db.commit()
    ids = {"P": P, "D": texte(P), "C": texte(P, valider=True)}
    ca = texte(P, valider=True)
    assert client.delete(f"/api/consultations/{ca}", headers=auth).json() == {"resultat": "archive"}
    ids["CA"] = ca
    r = client.post(f"/api/patients/{P}/consultations/direct", json={"consentement": CONSENTEMENT}, headers=auth)
    assert r.status_code == 201, r.text
    ids["L"] = r.json()["id"]
    r = client.post(f"/api/patients/{P}/consentements", json={"consentement": CONSENTEMENT}, headers=auth)
    assert r.status_code == 201, r.text
    ids["F"] = r.json()["id"]
    ids["G"] = depose(client, auth, patient, claude)["id"]
    r = client.post("/api/rdv", json={"debut": f"{jour_ouvre(3)}T09:00:00+03:00", "patient_id": P}, headers=auth)
    assert r.status_code == 201, r.text
    ids["R"] = r.json()["id"]
    r = client.post("/api/taches", json={"texte": "Rappeler", "echeance": str(jour_ouvre(1)), "patient_id": P},
                    headers=auth)
    assert r.status_code == 201, r.text
    ids["T"] = r.json()["id"]
    # Patient archivé (consultation validée : archivé, pas effacé) et son consentement.
    r = client.post("/api/patients", json={"nom": "Durand", "prenom": "Marie"}, headers=auth)
    pa = r.json()["id"]
    texte(pa, "Marie Durand", valider=True)
    r = client.post(f"/api/patients/{pa}/consentements", json={"consentement": "Marie Durand"}, headers=auth)
    ids["FA"] = r.json()["id"]
    assert client.delete(f"/api/patients/{pa}", headers=auth).json() == {"resultat": "archive"}
    ids["PA"] = pa
    # Boîte MedScribe (16.5d) : un e-mail avec un PDF, rattaché au patient de A.
    assert choisir(client, auth, "dr.cohen").status_code == 200
    assert recevoir(entrant(pieces_jointes=[piece("bilan.pdf", pdf())])).livres == 1
    ids["M"] = tous()[0].id
    r = client.put(f"/api/messagerie/{ids['M']}/patient", json={"patient_id": P}, headers=auth)
    assert r.status_code == 200, r.text
    ids["PJ"] = r.json()["pieces"][0]["id"]
    # Lien vers le PDF d'une consultation de A (16.5e3), posé directement (le patient n'a pas d'adresse e-mail).
    with SessionLocal() as db:
        lien = LienDocument(doctor_id=db.get(Patient, P).doctor_id, patient_id=P, consultation_id=ids["C"], genre="cr",
                            jeton_empreinte="0" * 64, expire_le=datetime.now(UTC) + timedelta(days=14))
        db.add(lien)
        db.commit()
        ids["LD"] = lien.id
    ids["E"] = client.post("/api/export/cabinet", headers=auth).json()["id"]  # export du cabinet de A (19.7)
    with SessionLocal() as db:  # demande d'un patient de A à son médecin (17.9b), posée directement
        demande = DemandePatient(doctor_id=db.get(Patient, P).doctor_id, patient_id=P, genre="question", texte="Question")
        db.add(demande)
        db.commit()
        ids["DP"] = demande.id
    return {"ids": ids, "a": auth, "b": make_doctor(client, "autre@example.com"), "claude": claude}


def _consultation(client, m, cle):
    c = client.get(f"/api/consultations/{m['ids'][cle]}", headers=m["a"]).json()
    return {"compte_rendu": c["compte_rendu"], "ordonnance": c["ordonnance"]}


def _avec_photo(client, m) -> dict:
    """Contre-épreuve des routes photo (17.3e) : le patient de A a une photo (sinon GET répondrait 404 à A aussi)."""
    client.put(f"/api/patients/{m['ids']['P']}/photo", files={"photo": ("p.png", image(), "image/png")}, headers=m["a"])
    return {}


def _document(client, m):
    return client.get(f"/api/documents/{m['ids']['G']}", headers=m["a"]).json()["analyse"]


# (méthode, chemin de la route, identifiants de A à y mettre, corps de la requête)
ROUTES = [
    ("GET", "/api/rdv/patient/{patient_id}", {"patient_id": "P"}, None),
    ("PUT", "/api/rdv/{rid}", {"rid": "R"},
     lambda c, m: {"json": {"debut": f"{jour_ouvre(4)}T10:00:00+03:00", "nom_libre": "M. Levi"}}),
    ("DELETE", "/api/rdv/{rid}", {"rid": "R"}, None),
    # 16.5e2 : contre-épreuve = 409 (le patient de A n'a pas d'adresse e-mail), jamais 404.
    ("POST", "/api/rdv/{rid}/confirmation", {"rid": "R"}, None),
    ("GET", "/api/archives/patients/{patient_id}", {"patient_id": "PA"}, None),
    ("GET", "/api/archives/consultations/{cid}", {"cid": "CA"}, None),
    ("GET", "/api/archives/consultations/{cid}/pdf", {"cid": "CA"}, None),
    ("GET", "/api/archives/fichiers/{fichier_id}", {"fichier_id": "FA"}, None),
    ("POST", "/api/patients/{patient_id}/consultations/text", {"patient_id": "P"}, lambda c, m: {"json": TEXTE}),
    ("POST", "/api/patients/{patient_id}/consultations/manuelle", {"patient_id": "P"}, None),
    ("POST", "/api/patients/{patient_id}/consentements", {"patient_id": "P"},
     lambda c, m: {"json": {"consentement": CONSENTEMENT}}),
    ("POST", "/api/patients/{patient_id}/consultations/audio", {"patient_id": "P"},
     lambda c, m: {"data": AUDIO, "files": {"audio": ("c.webm", b"\x1a\x45\xdf\xa3" + b"0" * 2000, "audio/webm")}}),
    ("POST", "/api/patients/{patient_id}/consultations/direct", {"patient_id": "P"},
     lambda c, m: {"json": {"consentement": CONSENTEMENT}}),
    ("POST", "/api/consultations/{cid}/direct/paquets", {"cid": "L"},
     lambda c, m: {"data": {"segment": 0, "numero": 0, "duree_ms": 1000},
                   "files": {"paquet": ("p.webm", webm([1]), "audio/webm")}}),
    ("POST", "/api/consultations/{cid}/direct/reprise", {"cid": "L"}, None),
    ("POST", "/api/consultations/{cid}/direct/fin", {"cid": "L"}, lambda c, m: {"json": {"segment": 0, "paquets": 0}}),
    ("GET", "/api/consultations/{cid}", {"cid": "C"}, None),
    ("PATCH", "/api/consultations/{cid}", {"cid": "D"}, lambda c, m: {"json": _consultation(c, m, "D")}),
    ("POST", "/api/consultations/{cid}/modification", {"cid": "C"},
     lambda c, m: {"json": {**_consultation(c, m, "C"), "raison": "correction"}}),
    ("POST", "/api/consultations/{cid}/validate", {"cid": "D"}, None),
    ("POST", "/api/consultations/{cid}/complements", {"cid": "C"}, lambda c, m: {"json": {"texte": "Bilan normal"}}),
    ("POST", "/api/consultations/{cid}/renouveler", {"cid": "C"}, None),
    ("GET", "/api/consultations/{cid}/envoi-possible", {"cid": "C"}, None),
    ("GET", "/api/export/cabinet/{eid}", {"eid": "E"}, None),
    ("GET", "/api/export/cabinet/{eid}/zip", {"eid": "E"}, None),
    ("GET", "/api/consultations/{cid}/pdf", {"cid": "C"}, None),
    # 16.5e3 : lien sécurisé vers le PDF (contre-épreuve de l'envoi = 409 : pas d'accord e-mail).
    ("POST", "/api/consultations/{cid}/envoi-courriel", {"cid": "C"}, lambda c, m: {"json": {"kind": "cr"}}),
    ("GET", "/api/consultations/{cid}/liens", {"cid": "C"}, None),
    ("POST", "/api/liens/{lid}/revoquer", {"lid": "LD"}, None),
    # 17.9a : espace patient (éteint dans ce test : contre-épreuve = 200 ou 409, jamais 404).
    ("GET", "/api/patients/{pid}/espace", {"pid": "P"}, None),
    ("POST", "/api/patients/{pid}/espace/invitation", {"pid": "P"}, lambda c, m: {"json": {"canal": "sms"}}),
    ("POST", "/api/patients/{pid}/espace/revoquer", {"pid": "P"}, None),
    ("POST", "/api/patients/{pid}/espace/nouveau-lien", {"pid": "P"}, None),
    ("GET", "/api/patients/{pid}/espace/demandes", {"pid": "P"}, None),
    ("GET", "/api/patients/{pid}/espace/echanges", {"pid": "P"}, None),
    ("POST", "/api/demandes-patient/{did}/lue", {"did": "DP"}, None),
    ("POST", "/api/demandes-patient/{did}/traitee", {"did": "DP"}, None),
    ("DELETE", "/api/consultations/{cid}", {"cid": "D"}, None),
    ("POST", "/api/consultations/{cid}/restore", {"cid": "CA"}, None),
    ("GET", "/api/patients/{patient_id}/documents", {"patient_id": "P"}, None),
    ("POST", "/api/patients/{patient_id}/documents", {"patient_id": "P"},
     lambda c, m: {"files": {"fichier": ("bilan.pdf", pdf(), "application/pdf")}}),
    ("GET", "/api/documents/{document_id}", {"document_id": "G"}, None),
    ("PUT", "/api/documents/{document_id}", {"document_id": "G"}, lambda c, m: {"json": _document(c, m)}),
    ("POST", "/api/documents/{document_id}/valider", {"document_id": "G"}, None),
    ("DELETE", "/api/documents/{document_id}", {"document_id": "G"}, None),
    ("GET", "/api/patients/{patient_id}/fichiers", {"patient_id": "P"}, None),
    ("GET", "/api/fichiers/{fichier_id}", {"fichier_id": "F"}, None),
    ("POST", "/api/patients/{patient_id}/messages/resultats/apercu", {"patient_id": "P"},
     lambda c, m: {"json": {"examen": "prise de sang", "appreciation": "bons", "conseil": ""}}),
    ("POST", "/api/patients/{patient_id}/messages/resultats", {"patient_id": "P"},
     lambda c, m: {"json": {"texte": "Vos résultats sont bons."}}),
    ("GET", "/api/patients/{patient_id}", {"patient_id": "P"}, None),
    ("GET", "/api/patients/{patient_id}/resume-medical", {"patient_id": "P"}, None),
    ("GET", "/api/patients/{patient_id}/export", {"patient_id": "P"}, None),
    ("PATCH", "/api/patients/{patient_id}/dossier", {"patient_id": "P"},
     lambda c, m: {"json": {"champ": "allergies", "valeur": "Pénicilline"}}),
    ("PUT", "/api/patients/{patient_id}", {"patient_id": "P"}, lambda c, m: {"json": {"nom": "Dupont", "prenom": "Jean"}}),
    ("DELETE", "/api/patients/{patient_id}", {"patient_id": "P"}, None),
    ("GET", "/api/patients/{patient_id}/messages", {"patient_id": "P"}, None),
    ("PUT", "/api/patients/{patient_id}/photo", {"patient_id": "P"},
     lambda c, m: {"files": {"photo": ("p.png", image(), "image/png")}}),
    ("GET", "/api/patients/{patient_id}/photo", {"patient_id": "P"}, _avec_photo),
    ("DELETE", "/api/patients/{patient_id}/photo", {"patient_id": "P"}, _avec_photo),
    ("POST", "/api/patients/{patient_id}/restore", {"patient_id": "PA"}, None),
    ("GET", "/api/messagerie/{courriel_id}", {"courriel_id": "M"}, None),
    ("POST", "/api/messagerie/{courriel_id}/non-lu", {"courriel_id": "M"}, None),
    ("PUT", "/api/messagerie/{courriel_id}/patient", {"courriel_id": "M"},
     lambda c, m: {"json": {"patient_id": m["ids"]["P"]}}),
    ("POST", "/api/messagerie/{courriel_id}/reponse", {"courriel_id": "M"}, lambda c, m: {"json": {"texte": "Bonjour"}}),
    ("GET", "/api/messagerie/{courriel_id}/pieces/{piece_id}", {"courriel_id": "M", "piece_id": "PJ"}, None),
    ("POST", "/api/messagerie/{courriel_id}/pieces/{piece_id}/document", {"courriel_id": "M", "piece_id": "PJ"}, None),
    ("PATCH", "/api/taches/{tid}", {"tid": "T"}, lambda c, m: {"json": {"faite": True}}),
    ("DELETE", "/api/taches/{tid}", {"tid": "T"}, None),
]


def test_every_route_with_an_identifier_is_checked():
    # Schéma OpenAPI : toutes les routes de l'API (FastAPI 0.143 ne met plus celles des routeurs dans app.routes).
    # Les routes du PATIENT (/api/patient/...) s'ouvrent avec SA session, pas celle d'un médecin : leur isolation (un
    # patient n'atteint ni la consultation ni le fichier d'un autre, même 404 qu'un identifiant inconnu) est vérifiée dans
    # tests/test_espace_patient_dossier.py.
    routes = {(methode.upper(), chemin) for chemin, operations in app.openapi()["paths"].items()
              if "{" in chemin and not chemin.startswith("/api/patient/") for methode in operations}
    assert routes == {(m, p) for m, p, _, _ in ROUTES}


def _appel(client, methode, chemin, ids, headers, corps):
    return client.request(methode, chemin.format(**ids), headers=headers, **(corps or {}))


@pytest.mark.parametrize("methode, chemin, cles, corps", ROUTES, ids=[f"{m} {p}" for m, p, _, _ in ROUTES])
def test_other_doctor_gets_the_same_404_as_an_unknown_id(client, monde, methode, chemin, cles, corps):
    m = monde
    ids_a = {param: m["ids"][cle] for param, cle in cles.items()}
    args = corps(client, m) if corps else None
    if chemin.endswith(("/documents", "/document")) and methode == "POST":
        m["claude"].replies.append(text_reply(sortie()))  # contre-épreuve : le dépôt de A est lu par l'IA
    r_b = _appel(client, methode, chemin, ids_a, m["b"], args)
    r_inconnu = _appel(client, methode, chemin, dict.fromkeys(ids_a, INEXISTANT), m["b"], args)
    assert r_inconnu.status_code == 404, r_inconnu.text
    assert r_b.status_code == 404, r_b.text
    assert r_b.json() == r_inconnu.json()  # rien ne dit à B que l'identifiant existe
    assert NOM_A not in r_b.text and TZ_A not in r_b.text
    r_a = _appel(client, methode, chemin, ids_a, m["a"], args)
    validation = r_a.status_code == 422 and isinstance(r_a.json().get("detail"), list)
    assert r_a.status_code != 404 and not validation, f"contre-épreuve ratée : {r_a.status_code} {r_a.text[:300]}"


# ---------- Identifiants dans le corps des requêtes ----------

def test_appointment_or_task_for_another_doctors_patient_is_refused(client, monde):
    m, P = monde, monde["ids"]["P"]
    r = client.post("/api/rdv", json={"debut": f"{jour_ouvre(5)}T09:00:00+03:00", "patient_id": P}, headers=m["b"])
    assert r.status_code == 404
    r = client.post("/api/rdv", json={"debut": f"{jour_ouvre(5)}T09:00:00+03:00", "nom_libre": "M. Levi"},
                    headers=m["b"])
    assert r.status_code == 201
    r = client.put(f"/api/rdv/{r.json()['id']}", json={"debut": f"{jour_ouvre(5)}T09:00:00+03:00", "patient_id": P},
                   headers=m["b"])
    assert r.status_code == 404
    r = client.post("/api/taches", json={"texte": "x", "echeance": str(jour_ouvre(1)), "patient_id": P}, headers=m["b"])
    assert r.status_code == 404
    assert all(NOM_A not in str(x) for x in client.get("/api/taches", headers=m["b"]).json())


def test_another_doctors_consent_or_document_cannot_be_used(client, monde):
    m = monde
    r = client.post("/api/patients", json={"nom": "Levi", "prenom": "Dan", "telephone": "054-412-3456",
                                           "telephone_pays": "IL", "sms_accepte": True}, headers=m["b"])
    pb = r.json()["id"]
    r = client.post(f"/api/patients/{pb}/consultations/direct",
                    json={"consentement": "Dan Levi", "consentement_id": m["ids"]["F"]}, headers=m["b"])
    assert r.status_code == 422
    r = client.post(f"/api/patients/{pb}/consultations/audio", data={"consentement": "Dan Levi",
                    "consentement_id": m["ids"]["F"]},
                    files={"audio": ("c.webm", b"\x1a\x45\xdf\xa3" + b"0" * 2000, "audio/webm")}, headers=m["b"])
    assert r.status_code == 422
    r = client.post(f"/api/patients/{pb}/messages/resultats", json={"texte": "Résultats bons.",
                    "document_id": m["ids"]["G"]}, headers=m["b"])
    assert r.status_code == 404


def test_jarvis_context_and_documents_for_another_doctors_patient_are_refused(client, monde):
    m = monde
    for corps in ({"patient_id": m["ids"]["P"]}, {"consultation_id": m["ids"]["C"]}):
        r = client.post("/api/copilot/chat", json={"message": "Résume", **corps}, headers=m["b"])
        assert r.status_code == 404 and NOM_A not in r.text
    assert m["claude"].requests == [] or all(NOM_A not in str(q["body"]) for q in m["claude"].requests[-2:])
    r = client.post("/api/copilot/document/pdf", json={"titre": "Certificat", "contenu": "Certifie.",
                                                         "patient_id": m["ids"]["P"]}, headers=m["b"])
    assert r.status_code == 404
    r = client.post("/api/documents/patients-probables", files={"fichier": ("b.pdf", pdf([f"Patient : Jean {NOM_A}"]),
                                                                           "application/pdf")}, headers=m["b"])
    assert r.status_code == 200 and r.json() == []


# ---------- Outils de Jarvis et de Zikaron ----------

def _outils(ids):
    P, C = ids["P"], ids["C"]
    jour = str(jour_ouvre(6))
    return {
        "creer_tache": {"texte": "Rappeler", "echeance": str(jour_ouvre(1)), "patient_id": P},
        "cocher_tache": {"tache_id": ids["T"], "faite": True},
        "creer_rdv": {"patient_id": P, "nom_libre": "", "date": jour, "heure": "11:00", "duree_minutes": 20,
                      "motif": ""},
        "lister_rdv": {"du": str(date.today()), "au": str(date.today() + timedelta(days=30)), "patient_id": P},
        "modifier_rdv": {"rdv_id": ids["R"], "date": jour, "heure": "12:00", "duree_minutes": 20, "motif": ""},
        "annuler_rdv": {"rdv_id": ids["R"]},
        "modifier_dossier": {"patient_id": P, "champ": "allergies", "operation": "ajouter", "valeur": "Pénicilline"},
        "ajouter_medicament": {"patient_id": P, "nom": "Acamol", "posologie": "500 mg trois fois par jour"},
        "resume_patient": {"patient_id": P},
        "ouvrir_page": {"cible": "consultation", "patient_id": P, "consultation_id": C, "date": ""},
        "ajouter_complement": {"patient_id": P, "consultation_id": C, "texte": "Bilan normal"},
        "renouveler_ordonnance": {"patient_id": P, "consultation_id": C},
        "retirer_medicament": {"patient_id": P, "nom": "Paracétamol 1 g"},
        "modifier_medicament": {"patient_id": P, "nom_actuel": "Paracétamol 1 g", "nouveau_nom": "Acamol",
                                "nouvelle_posologie": "500 mg trois fois par jour"},
        "modifier_examens": {"patient_id": P, "ajouter": ["NFS"], "retirer": []},
        "ecrire_recommandations": {"patient_id": P, "operation": "ajouter", "texte": "Boire beaucoup."},
        "ajouter_symptome": {"patient_id": P, "description": "Toux sèche"},
        "ajouter_examen_clinique": {"patient_id": P, "constatation": "Gorge rouge"},
        "modifier_diagnostic": {"patient_id": P, "nouveau_diagnostic": "Angine"},
        "consulter_historique": {"patient_id": P},
        "supprimer_patient": {"patient_id": P},
        "preparer_message_resultats": {"patient_id": P, "examen": "prise de sang", "appreciation": "bons",
                                       "conseil": "", "langue": "fr"},
        "rediger_document": {"titre_document": "Certificat", "contenu_redige": "Je certifie.", "patient_id": P},
        "lire_messagerie": {"patient_id": P, "dossier": "recus", "jours": 0},  # 16.5f
        "lire_consultation": {"consultation_id": C},  # 17.8
    }


OUTILS_JARVIS = sorted(_outils(dict.fromkeys(("P", "C", "T", "R"), 1)))


def test_every_jarvis_tool_with_an_identifier_is_checked():
    from app import llm
    avec_id = {t["name"] for t in llm.JARVIS_TOOLS if any(k.endswith("_id") for k in t["input_schema"]["properties"])}
    assert avec_id == set(OUTILS_JARVIS)


def _jarvis(client, m, headers, outil, arguments):
    claude = m["claude"]
    avant = len(claude.requests)
    claude.replies[:] = [tour_outils(appel_outil(outil, **arguments)), tour_texte("Voilà.")]
    r = client.post("/api/copilot/chat", json={"message": "Fais-le"}, headers=headers)
    assert r.status_code == 200, r.text
    nouvelles = claude.requests[avant:]
    resultat = nouvelles[1]["body"]["messages"][-1]["content"][0] if len(nouvelles) > 1 else None
    return r.json(), resultat


@pytest.mark.parametrize("outil", OUTILS_JARVIS)
def test_jarvis_tool_refuses_another_doctors_identifiers(client, monde, outil):
    m = monde
    arguments = _outils(m["ids"])[outil]
    reponse, resultat = _jarvis(client, m, m["b"], outil, arguments)
    texte = str(reponse) + str(resultat)
    assert NOM_A not in texte and TZ_A not in texte, texte[:500]
    assert reponse.get("status") != "confirmation"  # jamais de « Confirmer » sur le patient d'un autre médecin
    assert resultat is not None and resultat.get("is_error"), texte[:500]
    # Contre-épreuve : les mêmes arguments marchent pour le médecin A.
    reponse, resultat = _jarvis(client, m, m["a"], outil, arguments)
    if resultat is None:  # tour fini par l'outil : carte « Confirmer », document ou message à relire
        assert reponse.get("status") in ("confirmation", "document", "message_resultats"), str(reponse)[:300]
    else:
        assert not resultat.get("is_error"), str(resultat)[:300]


ZIKARON = ["lire_archive", "ouvrir_archive", "proposer_restauration"]


@pytest.mark.parametrize("outil", ZIKARON)
@pytest.mark.parametrize("cible", ["patient", "consultation"])
def test_zikaron_tool_refuses_another_doctors_archives(client, monde, outil, cible):
    m = monde
    arguments = {"patient_id": m["ids"]["PA"]} if cible == "patient" else {"consultation_id": m["ids"]["CA"]}

    def demander(headers):
        claude = m["claude"]
        avant = len(claude.requests)
        claude.replies[:] = [tour_outils(appel_outil(outil, **arguments)), tour_texte("Voilà.")]
        r = client.post("/api/archives/zikaron", json={"message": "Cherche", "fuseau": "Asia/Jerusalem"},
                        headers=headers)
        assert r.status_code == 200, r.text
        nouvelles = claude.requests[avant:]
        return r.json(), nouvelles[1]["body"]["messages"][-1]["content"][0] if len(nouvelles) > 1 else None

    reponse, resultat = demander(m["b"])
    texte = str(reponse) + str(resultat)
    assert "Durand" not in texte and "Dupont" not in texte, texte[:500]
    assert resultat is not None and resultat.get("is_error"), texte[:500]
    reponse, resultat = demander(m["a"])
    if resultat is None:  # carte « Restaurer » : le tour finit là
        assert reponse.get("status") == "confirmation", str(reponse)[:300]
    else:
        assert not resultat.get("is_error"), str(resultat)[:300]
