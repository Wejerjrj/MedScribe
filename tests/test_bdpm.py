"""Mise à jour de la liste des médicaments depuis la BDPM : extraction, et surtout refus des fichiers suspects."""

import pytest

from app.data import maj_bdpm
from app.routers.medicaments import est_medicament_valide


def ligne(nom: str, statut: str = "Autorisation active") -> str:
    """Une ligne au format CIS_bdpm.txt (12 colonnes séparées par des tabulations)."""
    return "\t".join(["60000000", nom, "comprimé", "orale", statut, "Procédure nationale", "Commercialisée",
                      "01/01/2000", "", "", " LABO", "Non"])


def fichier(*lignes: str) -> bytes:
    return "\r\n".join(lignes).encode("cp1252")  # encodage et fins de ligne du fichier officiel


@pytest.fixture
def peu_exigeant(monkeypatch):
    monkeypatch.setattr(maj_bdpm, "MINIMUM_NOMS", 1)


def test_keeps_active_marketing_authorisations_only(peu_exigeant):
    noms = maj_bdpm.extraire_noms(fichier(
        ligne("DOLIPRANE 1000 mg, comprimé"),
        ligne("DOLIPRANE 1000 mg, gélule"),  # même nom, autre forme : une seule entrée
        ligne("MÉDIATOR 150 mg, comprimé enrobé", "Autorisation retirée"),  # retiré : doit déclencher une alerte
        ligne("ANCIEN 10 mg, comprimé", "Autorisation abrogée"),
        ligne("SUSPENDU 5 mg, comprimé", "Autorisation suspendue"),
    ))
    assert noms == ["DOLIPRANE 1000 mg"]


def test_html_error_page_is_refused():
    with pytest.raises(maj_bdpm.FichierInvalide, match="HTML"):
        maj_bdpm.extraire_noms(b"<!doctype html><html><body>404</body></html>")


def test_wrong_format_is_refused(peu_exigeant):
    with pytest.raises(maj_bdpm.FichierInvalide, match="colonnes"):
        maj_bdpm.extraire_noms(fichier(ligne("DOLIPRANE 1000 mg, comprimé"), "texte\tquelconque"))


def test_truncated_file_is_refused():
    with pytest.raises(maj_bdpm.FichierInvalide, match="attendus"):
        maj_bdpm.extraire_noms(fichier(ligne("DOLIPRANE 1000 mg, comprimé")))


def test_refused_file_leaves_the_list_untouched(tmp_path, monkeypatch, capsys):
    avant = maj_bdpm.CIBLE.read_bytes()
    faux = tmp_path / "CIS_bdpm.txt"
    faux.write_bytes(b"<html>erreur</html>")
    assert maj_bdpm.main(["--fichier", str(faux)]) == 1
    assert maj_bdpm.CIBLE.read_bytes() == avant and "refusé" in capsys.readouterr().err


def test_written_list_has_a_traceability_header(tmp_path):
    cible = tmp_path / "medicaments.txt"
    maj_bdpm.ecrire(["DOLIPRANE 1000 mg", "PARACETAMOL ARROW 500 mg"], cible)
    lignes = cible.read_text(encoding="utf-8").splitlines()
    assert lignes[0].startswith("# Source : BDPM") and lignes[-1] == "PARACETAMOL ARROW 500 mg"


def test_current_list_comes_from_the_bdpm_and_header_is_not_a_drug():
    entete = maj_bdpm.CIBLE.read_text(encoding="utf-8").splitlines()[0]
    assert entete.startswith("# Source : BDPM")
    assert not est_medicament_valide("Source") and not est_medicament_valide("Médicaments")
