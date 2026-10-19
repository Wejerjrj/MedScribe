"""PDF du cabinet : compte-rendu, ordonnance, documents de Jarvis, consentement.

Étape 11.8g-3 : titres et mentions dans la langue du médecin (mêmes dictionnaires que l'interface, `app.i18n`).
Hébreu et arabe : ReportLab écrit de gauche à droite ; chaque paragraphe prend donc le sens de sa première lettre
(comme dir="auto" dans le navigateur : un compte-rendu rédigé en français reste de gauche à droite dans un PDF en
hébreu). Pour un paragraphe de droite à gauche, les lignes sont découpées ICI dans l'ordre de lecture, puis chaque ligne
est remise dans l'ordre d'affichage (python-bidi) et alignée à droite ; l'arabe est d'abord « relié » (arabic-reshaper).
Découper après avoir retourné le texte mettrait la fin du paragraphe sur la première ligne.
"""

import re
import unicodedata
from datetime import datetime
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING
from xml.sax.saxutils import escape

import arabic_reshaper
from bidi import get_display
from bidi.mirror import MIRRORED
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import HRFlowable, Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer

from app import telephones
from app.config import FUSEAU
from app.i18n import t
from app.langues import DROITE_A_GAUCHE, VIRGULE_DECIMALE
from app.models import Consultation, Doctor, Patient

if TYPE_CHECKING:  # app.consentement importe ce module
    from app.consentement import Texte

INK = colors.HexColor("#12263A")
# DejaVu Sans, fournie avec l'application (app/polices, licence libre) : latin, cyrillique, hébreu, arabe — le même rendu
# partout. Avant 11.8g-3, la police du système (absente sous Windows : repli sur Helvetica, sans hébreu ni arabe).
_FONT_DIRS = (str(Path(__file__).parent / "polices"), "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu",
              "/Library/Fonts", "C:/Windows/Fonts")
MARGE = 2.2 * cm
LARGEUR_TEXTE = A4[0] - 2 * MARGE
# Format des dates : celui de chaque langue (le russe utilise des points).
FORMAT_DATE = {"ru": "%d.%m.%Y"}
# Donnée insérée dans une phrase (téléphone, adresse, nom, date...) : isolée (U+2068 … U+2069) pour garder son propre
# sens. Sans cela, dans une ligne en hébreu, « +33 1 23 45 67 89 » sortait « 89 67 45 23 1 33+ » et « 1 rue de
# l'Exemple » « rue de l'Exemple 1 » (vérifié avec python-bidi). Retirés avant l'écriture : la police n'a pas de dessin
# pour eux. Écrits avec chr() : un caractère invisible dans le code serait illisible à la relecture.
_ISOLEMENT = (chr(0x2068), chr(0x2069))
_MARQUES_DE_SENS = {chr(c) for c in (0x200E, 0x200F, 0x2066, 0x2067, 0x2068, 0x2069)}


def _iso(valeur) -> str:
    return _ISOLEMENT[0] + str(valeur) + _ISOLEMENT[1]


def _sans_marques(texte: str) -> str:
    return "".join(c for c in texte if c not in _MARQUES_DE_SENS)


@lru_cache
def _fonts() -> tuple[str, str]:
    """(normal, gras). DejaVu Sans ; repli sur Helvetica (latin uniquement) si elle est introuvable."""
    for d in _FONT_DIRS:
        reg, bold = Path(d) / "DejaVuSans.ttf", Path(d) / "DejaVuSans-Bold.ttf"
        if reg.is_file() and bold.is_file():
            try:
                pdfmetrics.registerFont(TTFont("DejaVuSans", str(reg)))
                pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", str(bold)))
                return "DejaVuSans", "DejaVuSans-Bold"
            except Exception:  # police illisible : on se rabat sur Helvetica
                continue
    return "Helvetica", "Helvetica-Bold"


def _date(d: datetime, langue: str) -> str:
    return d.strftime(FORMAT_DATE.get(langue, "%d/%m/%Y"))


def _de_droite_a_gauche(texte: str, defaut: bool) -> bool:
    """Sens d'un paragraphe : celui de sa première lettre (hébreu, arabe : droite à gauche) ; sans lettre, celui du
    document. Comme la règle Unicode, les données isolées (_iso) ne comptent pas : « Médecine générale — מס׳ RPPS… »
    dans un PDF en hébreu reste une ligne de droite à gauche."""
    profondeur = 0
    for c in texte:
        sens = unicodedata.bidirectional(c)
        if sens in ("LRI", "RLI", "FSI"):
            profondeur += 1
        elif sens == "PDI":
            profondeur = max(profondeur - 1, 0)
        elif profondeur == 0 and sens in ("R", "AL"):
            return True
        elif profondeur == 0 and sens == "L":
            return False
    return defaut


def _isolements_par_ligne(lignes: list[str]) -> list[str]:
    """Une donnée isolée (_iso) coupée en fin de ligne est refermée sur cette ligne et rouverte sur la suivante
    (étape 12.6) : sinon la suite, seule sur sa ligne, prenait le sens du paragraphe (« )comprimé le matin »)."""
    resultat, ouverts = [], 0
    for ligne in lignes:
        debut = ouverts
        for c in ligne:
            if c == _ISOLEMENT[0]:
                ouverts += 1
            elif c == _ISOLEMENT[1] and ouverts:
                ouverts -= 1
        resultat.append(_ISOLEMENT[0] * debut + ligne + _ISOLEMENT[1] * ouverts)
    return resultat


def _lignes_bidi(texte: str, style, base: str) -> list[str]:
    """Lignes d'un paragraphe à remettre en ordre d'affichage (base « R » : de droite à gauche ; « L » : de gauche à
    droite contenant de l'hébreu ou de l'arabe, étape 12.6), découpées dans l'ordre de lecture à la largeur de la page,
    puis remises dans l'ordre d'affichage."""
    largeur = LARGEUR_TEXTE * 0.98  # petite marge : ReportLab ne doit jamais recouper une ligne

    # arabic_reshaper retire les signes de voyelles arabes (« أيضًا » → « أيضا ») : usage courant de l'arabe imprimé,
    # rares dans un texte médical ; ReportLab ne saurait pas les placer au-dessus de leur lettre.
    def mesure(s: str) -> float:
        return pdfmetrics.stringWidth(arabic_reshaper.reshape(s), style.fontName, style.fontSize)

    lignes = []
    for morceau in texte.split("\n"):
        ligne = ""
        for mot in morceau.split(" "):
            essai = f"{ligne} {mot}" if ligne else mot
            if ligne and mesure(essai) > largeur:
                lignes.append(ligne)
                ligne = mot
            else:
                ligne = essai
        lignes.append(ligne)
    return [_sans_marques(_affichage(arabic_reshaper.reshape(ligne), base)) for ligne in _isolements_par_ligne(lignes)]


# Signes « miroirs » (( ) [ ] { } < > « »..., table de python-bidi) : dans un passage de droite à gauche, ils
# s'affichent retournés (règle L4 de l'algorithme Unicode). C'est d'habitude le travail du moteur d'affichage ;
# python-bidi 0.6 (Rust) ne le fait pas, ReportLab non plus : « א (ב) ג » sortait « )ב( » dans tous les PDF en hébreu
# et en arabe (défaut vu à l'étape 12.11, corrigé en 12.11b). L'ancienne version en Python de python-bidi, qui les
# retourne, ne connaît pas les isolements (_iso) : inutilisable.
_NIVEAU = re.compile(r"Level\(\s*(\d+),?\s*\)")
_FIN_DE_LIGNE = {chr(c) for c in (0x2066, 0x2067, 0x2068, 0x2069)}  # isolements : comme les blancs (règle L1)


def _niveaux_bidi(ligne: str, base: str) -> list[int] | None:
    """Niveau de chaque caractère (impair : de droite à gauche), lu dans le détail du calcul de python-bidi
    (`debug=True` : un niveau par octet UTF-8). None si ce détail n'a pas la forme attendue."""
    detail = get_display(ligne, base_dir=base, debug=True)
    debut = detail.find("levels: [")
    fin = detail.find("]", debut)
    if debut < 0 or fin < 0:
        return None
    par_octet = [int(n) for n in _NIVEAU.findall(detail, debut, fin)]
    niveaux, octet = [], 0
    for c in ligne:
        if octet >= len(par_octet):
            return None
        niveaux.append(par_octet[octet])
        octet += len(c.encode())
    return niveaux if octet == len(par_octet) else None


def _ordre_affichage(ligne: str, niveaux: list[int], base: str) -> list[int]:
    """Positions des caractères dans l'ordre d'affichage (règles L1 et L2) : blancs et isolements de fin de ligne
    au niveau du paragraphe, puis chaque suite de niveau ≥ n retournée, du plus haut niveau au plus bas impair."""
    niveaux = list(niveaux)
    for i in reversed(range(len(ligne))):
        if not (ligne[i].isspace() or ligne[i] in _FIN_DE_LIGNE):
            break
        niveaux[i] = 1 if base == "R" else 0
    ordre = list(range(len(ligne)))
    impairs = [n for n in niveaux if n % 2]
    if not impairs:
        return ordre
    for niveau in range(max(niveaux), min(impairs) - 1, -1):
        i = 0
        while i < len(ordre):
            if niveaux[i] < niveau:
                i += 1
                continue
            j = i
            while j < len(ordre) and niveaux[j] >= niveau:
                j += 1
            ordre[i:j], niveaux[i:j] = ordre[i:j][::-1], niveaux[i:j][::-1]
            i = j
    return ordre


def _affichage(ligne: str, base: str) -> str:
    """Ligne dans l'ordre d'affichage (python-bidi), signes miroirs retournés là où le texte va de droite à gauche.
    Garde-fou : si les niveaux lus ne redonnent pas exactement l'ordre de la bibliothèque (version changée), la
    ligne garde l'affichage de la bibliothèque, sans miroir, plutôt que d'être mélangée."""
    visuel = get_display(ligne, base_dir=base)
    niveaux = _niveaux_bidi(ligne, base)
    if niveaux is None:
        return visuel
    ordre = _ordre_affichage(ligne, niveaux, base)
    if "".join(ligne[i] for i in ordre) != visuel:
        return visuel
    return "".join(MIRRORED.get(ligne[i], ligne[i]) if niveaux[i] % 2 else ligne[i] for i in ordre)


def _p(text: str, style) -> Paragraph:
    text = text or ""
    rtl = _de_droite_a_gauche(text, getattr(style, "rtl", False))
    if not rtl and not any(unicodedata.bidirectional(c) in ("R", "AL") for c in text):
        return Paragraph(escape(_sans_marques(text)).replace("\n", "<br/>"),
                         ParagraphStyle("ltr", parent=style, alignment=TA_LEFT))
    lignes = _lignes_bidi(text, style, "R" if rtl else "L")
    return Paragraph("<br/>".join(escape(ligne) for ligne in lignes),
                     ParagraphStyle("rtl" if rtl else "ltr", parent=style, alignment=TA_RIGHT if rtl else TA_LEFT))


def _styles(langue: str = "fr") -> dict:
    regular, bold = _fonts()
    body = ParagraphStyle("body", parent=getSampleStyleSheet()["Normal"], fontName=regular, fontSize=10.5, leading=15,
                          textColor=INK)
    st = {
        "body": body,
        "small": ParagraphStyle("small", parent=body, fontSize=8.5, leading=11, textColor=colors.HexColor("#5B6B7A")),
        "h1": ParagraphStyle("h1", parent=body, fontName=bold, fontSize=15, leading=19),
        "h2": ParagraphStyle("h2", parent=body, fontName=bold, fontSize=11.5, spaceBefore=12, spaceAfter=3),
    }
    for style in st.values():
        style.rtl = langue in DROITE_A_GAUCHE  # sens par défaut d'un paragraphe sans lettre (date seule...)
    st["langue"] = langue
    return st


def _entete(st: dict, doctor: Doctor, patient: Patient | None, when: str) -> list:
    """En-tête du cabinet (profil du médecin, étape 7.4) puis patient et date. Champs absents (anciens comptes) omis."""
    langue = st["langue"]
    # Identifiants du pays du cabinet (étape 12.9) : licence en Israël, RPPS et n° AM en France.
    if doctor.pays == "IL":
        identifiants = [doctor.specialty and _iso(doctor.specialty),
                        doctor.numero_licence and t("pdf.licence", langue, numero=_iso(doctor.numero_licence))]
    else:
        identifiants = [doctor.specialty and _iso(doctor.specialty),
                        doctor.rpps and t("pdf.rpps", langue, numero=_iso(doctor.rpps)),
                        doctor.numero_am and t("pdf.am", langue, numero=_iso(doctor.numero_am))]
    adresse = (_iso(f"{doctor.adresse_cabinet}, {doctor.code_postal} {doctor.ville}")
               if doctor.adresse_cabinet and doctor.code_postal and doctor.ville else None)
    cabinet = [adresse, doctor.telephone and t("pdf.tel", langue, numero=_iso(telephones.affiche(doctor.telephone)))]
    story = [
        _p(t("medecin.titre", langue, nom=_iso(doctor.full_name)), st["h1"]),
        _p(" — ".join(filter(None, identifiants)), st["small"]),
        *([_p(" — ".join(filter(None, cabinet)), st["small"])] if any(cabinet) else []),
        HRFlowable(width="100%", thickness=1, color=INK, spaceBefore=6, spaceAfter=10),
    ]
    if patient is not None:
        naissance = (_date(patient.date_naissance, langue) if patient.date_naissance
                     else t("pdf.naissance_inconnue", langue))
        story.append(_p(t("pdf.patient", langue, patient=_iso(f"{patient.nom.upper()} {patient.prenom}"),
                          naissance=_iso(naissance), date=_iso(when)), st["body"]))
        caisse = {"clalit": t("caisse.clalit", langue), "maccabi": t("caisse.maccabi", langue),
                  "meuhedet": t("caisse.meuhedet", langue), "leumit": t("caisse.leumit", langue)}
        israel = [patient.numero_identite and t("pdf.tz", langue, numero=_iso(patient.numero_identite)),
                  caisse.get(patient.caisse_maladie)]  # étape 12.9 : ת״ז et קופת חולים
        if any(israel):
            story.append(_p(" — ".join(filter(None, israel)), st["small"]))
    return [*story, Spacer(1, 14)]


SIGNATURE_LARGEUR, SIGNATURE_HAUTEUR = 6 * cm, 1.8 * cm


def _signature(st: dict, mention: str, doctor: Doctor) -> list:
    """Zone de signature. Signature enregistrée (étape 12.7, PNG transparent) : apposée comme un tampon, du côté où
    commence la ligne ; sinon l'espace pour signer à la main. Le bloc ne se coupe jamais entre deux pages."""
    langue = st["langue"]
    if doctor.signature:
        largeur, hauteur = ImageReader(BytesIO(doctor.signature)).getSize()
        echelle = min(SIGNATURE_LARGEUR / largeur, SIGNATURE_HAUTEUR / hauteur)
        zone = [Spacer(1, 3), Image(BytesIO(doctor.signature), width=largeur * echelle, height=hauteur * echelle,
                                    hAlign="RIGHT" if langue in DROITE_A_GAUCHE else "LEFT"), Spacer(1, 3)]
    else:
        zone = [Spacer(1, 50)]
    return [Spacer(1, 20), KeepTogether([
        _p(t("pdf.signature", langue), st["body"]), *zone,
        HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#B8C2CC")),
        _p(mention + " " + t("pdf.genere_le", langue, date=_iso(_date(datetime.now(FUSEAU), langue))),
           st["small"])])]


def _construire(story: list, titre: str) -> bytes:
    buf = BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=MARGE, rightMargin=MARGE,
                      topMargin=2 * cm, bottomMargin=2 * cm, title=titre).build(story)
    return buf.getvalue()


def _moment_du_poste(doctor: Doctor, moment: datetime, langue: str) -> dict:
    """Date, heure et fuseau de l'appareil du médecin, et son nom : données insérées dans les phrases du
    consentement et de la consultation sans enregistrement."""
    fuseau = getattr(moment.tzinfo, "key", None) or str(moment.tzinfo)
    return {"date": _iso(_date(moment, langue)), "heure": _iso(f"{moment:%H:%M}"), "fuseau": _iso(fuseau),
            "medecin": _iso(doctor.full_name)}


def render_sans_enregistrement(doctor: Doctor, patient: Patient, texte: "Texte", raison: str,
                               moment: datetime) -> bytes:
    """Consultation sans enregistrement (étape 12.4), rangée à la place du consentement : la VRAIE raison (refus du
    patient ou problème technique). Dans la langue du texte juridique du pays, comme le consentement (12.11)."""
    st, ecrit = _styles(texte.langue), texte.pdf
    quand = _moment_du_poste(doctor, moment, texte.langue)
    story = _entete(st, doctor, patient, _date(moment, texte.langue))
    story += [_p(ecrit["sans_titre"], st["h1"]), Spacer(1, 8),
              _p(ecrit["sans_raison"].format(medecin=quand["medecin"], pourquoi=ecrit[raison]), st["body"]),
              _p(ecrit["sans_audio"], st["body"]),
              _p(ecrit["sans_moment"].format(**quand), st["body"]),
              Spacer(1, 16), HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#B8C2CC")),
              _p(ecrit["sans_pied"], st["small"])]
    return _construire(story, ecrit["sans_titre"])


def _modifie(st: dict, c) -> list:
    """« Modifié le … » sous le titre d'une consultation corrigée après validation (étape 12.5)."""
    quand = getattr(c, "modifiee_le", None)
    return [_p(t("pdf.modifie_le", st["langue"], date=_iso(_date(quand, st["langue"]))), st["small"])] if quand else []


def render_pdf(kind: str, doctor: Doctor, patient: Patient, c: Consultation) -> bytes:
    """kind = 'cr' (compte-rendu, dossier) ou 'ordonnance' (remis au patient). Langue : celle du médecin."""
    langue = doctor.langue or "fr"
    st = _styles(langue)
    body, h1, h2 = st["body"], st["h1"], st["h2"]
    when = _date(c.validated_at or c.created_at, langue)
    story = _entete(st, doctor, patient, when)

    cr, od = c.compte_rendu, c.ordonnance
    if kind == "cr":
        story.append(_p(t("pdf.cr_titre", langue), h1))
        story += _modifie(st, c)
        story += [_p(t("pdf.motif", langue), h2), _p(cr["motif_consultation"], body)]
        if cr.get("historique_medical"):  # compte-rendu d'avant l'étape 7.2 : imprimé tel qu'il a été validé
            story += [_p(t("pdf.antecedents", langue), h2), _p(cr["historique_medical"], body)]
        story.append(_p(t("pdf.symptomes", langue), h2))
        story += [_p(f"• {s}", body) for s in cr["symptomes"]] or [_p(t("pdf.non_specifie", langue), body)]
        # Examen clinique (13.1f2b) : absent des comptes-rendus d'avant, donc pas de section vide pour eux.
        mesures = cr.get("mesures") or {}
        examen = [f"• {s}" for s in cr.get("examen_clinique") or []] + [
            t(cle, langue, **{var: f"{v:g}"})
            for cle, var, v in (("pdf.poids", "poids", mesures.get("poids_kg")),
                                ("pdf.taille", "taille", mesures.get("taille_cm"))) if isinstance(v, int | float)]
        if examen:
            story += [_p(t("pdf.examen_clinique", langue), h2), *(_p(x, body) for x in examen)]
        story += [_p(t("pdf.diagnostic", langue), h2), _p(cr["diagnostic_presume"], body)]
        # Ajouts datés après validation : à la suite, sans toucher au texte validé (pas sur l'ordonnance, déjà remise).
        if c.complements:
            story.append(_p(t("pdf.complements", langue), h2))
            story += [_p(t("pdf.complement", langue, date=_iso(_date(datetime.fromisoformat(x["date"]), langue)),
                           texte=_iso(x["texte"])), body) for x in c.complements]
    else:
        story.append(_p(t("pdf.ordonnance", langue), h1))
        story += _modifie(st, c)
        story.append(_p(t("pdf.medicaments", langue), h2))
        lignes = [_p(f"• {m['nom']} — {m['posologie']}", body) for m in od["medicaments"]]
        story += lignes or [_p(t("pdf.aucun_traitement", langue), body)]
        if od["examens_a_realiser"]:
            story.append(_p(t("pdf.examens", langue), h2))
            story += [_p(f"• {e}", body) for e in od["examens_a_realiser"]]
        if od["recommandations_generales"]:
            story += [_p(t("pdf.recommandations", langue), h2), _p(od["recommandations_generales"], body)]

    fait = (t("pdf.fait_a", langue, ville=_iso(doctor.ville), date=_iso(when)) if doctor.ville
            else t("pdf.le", langue, date=_iso(when)))
    story += [Spacer(1, 30), _p(fait, body)]
    # Consultation sans enregistrement (étape 12.4) : écrite par le médecin, le PDF ne parle pas d'IA.
    mention = "pdf.mention_manuel" if getattr(c, "source", None) == "manuel" else "pdf.mention_ia"
    story += _signature(st, t(mention, langue), doctor)
    return _construire(story, f"{kind} {patient.nom}")


def render_document(doctor: Doctor, patient: Patient | None, titre: str, contenu: str) -> bytes:
    """Certificat, courrier... rédigé par Jarvis puis relu (et éventuellement corrigé) par le médecin.

    Le texte contient déjà « Je soussigné(e)... » et « Fait à ..., le ... » (consigne de Jarvis) : le PDF ajoute
    seulement l'en-tête du cabinet, le patient et la zone de signature.
    """
    langue = doctor.langue or "fr"
    st = _styles(langue)
    story = _entete(st, doctor, patient, _date(datetime.now(FUSEAU), langue))
    story += [_p(titre, st["h1"]), Spacer(1, 8), _p(contenu, st["body"])]
    story += _signature(st, t("pdf.mention_document", langue), doctor)
    return _construire(story, titre)


CONSULTATIONS_RESUME = 5
DOCUMENTS_RESUME = 3


def _nombre(x: float, langue: str) -> str:
    texte = f"{x:g}"
    return texte.replace(".", ",") if langue in VIRGULE_DECIMALE else texte


def render_resume(doctor: Doctor, patient: Patient) -> bytes:
    """Résumé médical à remettre au patient (étape 12.6) : dossier permanent, 5 dernières consultations validées,
    derniers documents reçus validés. Titres dans la langue du patient (celle de ses messages, sinon celle du médecin) ;
    le contenu reste tel que le médecin l'a écrit et validé."""
    langue = patient.langue_messages or doctor.langue or "fr"
    st = _styles(langue)
    body, h2, small = st["body"], st["h2"], st["small"]
    aujourd_hui = _date(datetime.now(FUSEAU), langue)
    story = _entete(st, doctor, patient, aujourd_hui)
    story += [_p(t("pdf.resume_titre", langue), st["h1"]), Spacer(1, 4)]

    sexe = {"F": t("sexe.femme", langue), "M": t("sexe.homme", langue)}.get(patient.sexe)
    identite = [sexe,
                patient.groupe_sanguin and t("pdf.groupe_sanguin", langue, groupe=_iso(patient.groupe_sanguin)),
                patient.poids_kg and t("pdf.poids", langue, poids=_iso(_nombre(patient.poids_kg, langue))),
                patient.taille_cm and t("pdf.taille", langue, taille=_iso(_nombre(patient.taille_cm, langue))),
                patient.medecin_traitant and t("pdf.medecin_traitant", langue, nom=_iso(patient.medecin_traitant))]
    if any(identite):
        story.append(_p(" — ".join(filter(None, identite)), body))
    for titre, valeur in (("pdf.allergies", patient.allergies), ("pdf.antecedents", patient.antecedents),
                          ("pdf.traitements", patient.traitements_fond)):
        story += [_p(t(titre, langue), h2), _p(valeur or t("pdf.non_renseigne", langue), body)]

    story.append(_p(t("pdf.dernieres_consultations", langue), h2))
    validees = sorted((c for c in patient.consultations if c.status == "validated" and c.archived_at is None),
                      key=lambda c: c.validated_at or c.created_at, reverse=True)[:CONSULTATIONS_RESUME]
    for c in validees:
        cr, od = c.compte_rendu or {}, c.ordonnance or {}
        story.append(_p(f"{_date(c.validated_at or c.created_at, langue)} — {cr.get('motif_consultation', '')}",
                        ParagraphStyle("bold", parent=body, fontName=_fonts()[1])))
        if cr.get("diagnostic_presume"):
            story.append(_p(t("pdf.diagnostic_ligne", langue, diagnostic=_iso(cr["diagnostic_presume"])), body))
        medicaments = ", ".join(f"{m['nom']} ({m['posologie']})" for m in od.get("medicaments", []))
        if medicaments:
            story.append(_p(t("pdf.traitement_ligne", langue, medicaments=_iso(medicaments)), body))
        story.append(Spacer(1, 4))
    if not validees:
        story.append(_p(t("pdf.aucune_consultation", langue), body))

    story.append(_p(t("pdf.derniers_resultats", langue), h2))
    documents = sorted((f for f in patient.fichiers if f.categorie == "document" and f.statut == "valide"),
                       key=lambda f: f.valide_le or f.created_at, reverse=True)[:DOCUMENTS_RESUME]
    for f in documents:
        analyse = f.analyse or {}
        quand = analyse.get("date_document")
        entete = " — ".join(filter(None, [analyse.get("titre") or f.nom,
                                          quand and _date(datetime.fromisoformat(str(quand)), langue)]))
        story.append(_p(entete, ParagraphStyle("bold", parent=body, fontName=_fonts()[1])))
        if analyse.get("emetteur"):
            story.append(_p(analyse["emetteur"], small))
        for r in analyse.get("resultats", []):
            valeur = _iso(" ".join(filter(None, [r["valeur"], r.get("unite")])))
            normes = " (" + t("pdf.normes", langue, normes=_iso(r["normes"])) + ")" if r.get("normes") else ""
            story.append(_p(f"• {r['nom']} : {valeur}{normes}", body))
        if analyse.get("conclusion"):
            story.append(_p(t("pdf.conclusion", langue, texte=_iso(analyse["conclusion"])), body))
        story.append(Spacer(1, 4))
    if not documents:
        story.append(_p(t("pdf.aucun_resultat", langue), body))

    story += _signature(st, t("pdf.mention_resume", langue), doctor)
    return _construire(story, t("pdf.resume_titre", langue))


def render_consentement(doctor: Doctor, patient: Patient, texte: "Texte", nom_ecrit: str, moment: datetime) -> bytes:
    """Consentement à l'enregistrement (étape 11.4) : la phrase lue à l'écran, les informations données au patient,
    puis le recueil (nom écrit par le patient lui-même, date et heure de l'appareil du médecin avec son fuseau).

    Dans la langue du texte juridique du PAYS du cabinet (étape 12.11 : hébreu en Israël, français en France), quelle
    que soit la langue du médecin : c'est le patient qui le lit. Texte provisoire, à faire valider par un avocat."""
    st, ecrit = _styles(texte.langue), texte.pdf
    quand = _moment_du_poste(doctor, moment, texte.langue)
    story = _entete(st, doctor, patient, _date(moment, texte.langue))
    story += [_p(ecrit["titre"], st["h1"]), Spacer(1, 8),
              _p(texte.phrase.format(medecin=quand["medecin"]), st["body"]), _p(ecrit["informations"], st["h2"])]
    story += [_p(ecrit["detail"].format(titre=titre, texte=contenu), st["body"]) for titre, contenu in texte.details]
    story += [_p(ecrit["recueil"], st["h2"]),
              _p(ecrit["nom_ecrit"].format(nom=_iso(nom_ecrit)), st["body"]),
              _p(ecrit["recueilli"].format(**quand), st["body"]),
              Spacer(1, 16), HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#B8C2CC")),
              _p(ecrit["pied"].format(version=_iso(texte.version)), st["small"])]
    return _construire(story, ecrit["titre_court"])
