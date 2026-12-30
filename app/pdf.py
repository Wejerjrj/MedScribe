"""PDFs of the practice: report, prescription, Jarvis's documents, consent.

Step 11.8g-3: headings and notices in the doctor's language (the same dictionaries as the interface, `app.i18n`).
Hebrew and Arabic: ReportLab writes from left to right; so each paragraph takes the direction of its first letter (like
dir="auto" in the browser: a report written in French stays left to right in a Hebrew PDF). For a right-to-left paragraph,
the lines are split HERE in reading order, then each line is put back in display order (python-bidi) and right-aligned;
Arabic is first "joined" (arabic-reshaper).
Splitting after reversing the text would put the end of the paragraph on the first line.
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
# DejaVu Sans, shipped with the application (app/polices, free licence): Latin, Cyrillic, Hebrew, Arabic — the same rendering
# everywhere. Before 11.8g-3, the system font (missing on Windows: fallback to Helvetica, without Hebrew or Arabic).
_FONT_DIRS = (str(Path(__file__).parent / "polices"), "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu",
              "/Library/Fonts", "C:/Windows/Fonts")
MARGE = 2.2 * cm
LARGEUR_TEXTE = A4[0] - 2 * MARGE
# Date format: that of each language (Russian uses dots).
FORMAT_DATE = {"ru": "%d.%m.%Y"}
# Data inserted into a sentence (phone, address, name, date...): isolated (U+2068 … U+2069) to keep its own direction.
# Without this, in a Hebrew line, "+33 1 23 45 67 89" came out as "89 67 45 23 1 33+" and "1 rue de l'Exemple" as "rue de
# l'Exemple 1" (checked with python-bidi). Removed before writing: the font has no glyph for them. Written with chr(): an
# invisible character in the code would be unreadable when reviewing it.
_ISOLEMENT = (chr(0x2068), chr(0x2069))
_MARQUES_DE_SENS = {chr(c) for c in (0x200E, 0x200F, 0x2066, 0x2067, 0x2068, 0x2069)}


def _iso(valeur) -> str:
    return _ISOLEMENT[0] + str(valeur) + _ISOLEMENT[1]


def _sans_marques(texte: str) -> str:
    return "".join(c for c in texte if c not in _MARQUES_DE_SENS)


@lru_cache
def _fonts() -> tuple[str, str]:
    """(regular, bold). DejaVu Sans; falls back to Helvetica (Latin only) if it cannot be found."""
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
    """Direction of a paragraph: that of its first letter (Hebrew, Arabic: right to left); without a letter, that of the
    document. As in the Unicode rule, isolated data (_iso) does not count: "Médecine générale — מס׳ RPPS…" in a Hebrew
    PDF stays a right-to-left line."""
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
    """An isolated piece of data (_iso) cut at the end of a line is closed on that line and reopened on the next (step
    12.6): otherwise the rest, alone on its line, took the paragraph's direction (")comprimé le matin")."""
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
    """Lines of a paragraph to put back in display order (base "R": right to left; "L": left to right containing Hebrew or
    Arabic, step 12.6), split in reading order at the page width, then put back in display order."""
    largeur = LARGEUR_TEXTE * 0.98  # small margin: ReportLab must never re-split a line

    # arabic_reshaper removes Arabic vowel signs ("أيضًا" → "أيضا"): the common usage of printed Arabic, rare in a medical
    # text; ReportLab would not know how to place them above their letter.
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


# "Mirrored" signs (( ) [ ] { } < > « »..., python-bidi's table): in a right-to-left passage, they are displayed flipped
# (rule L4 of the Unicode algorithm). This is usually the display engine's job; python-bidi 0.6 (Rust) does not do it, nor
# does ReportLab: "א (ב) ג" came out as ")ב(" in every Hebrew and Arabic PDF (defect seen in step 12.11, fixed in 12.11b).
# The old Python version of python-bidi, which flips them, does not know isolates (_iso): unusable.
_NIVEAU = re.compile(r"Level\(\s*(\d+),?\s*\)")
_FIN_DE_LIGNE = {chr(c) for c in (0x2066, 0x2067, 0x2068, 0x2069)}  # isolates: like whitespace (rule L1)


def _niveaux_bidi(ligne: str, base: str) -> list[int] | None:
    """Level of each character (odd: right to left), read from the details of python-bidi's computation (`debug=True`: one
    level per UTF-8 byte). None if these details do not have the expected shape."""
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
    """Positions of the characters in display order (rules L1 and L2): trailing whitespace and isolates at the paragraph
    level, then each run of level ≥ n reversed, from the highest level down to the lowest odd one."""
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
    """Line in display order (python-bidi), mirrored signs flipped where the text goes from right to left.
    Safeguard: if the levels read do not give back exactly the library's order (version changed), the line keeps the
    library's display, without mirroring, rather than being scrambled."""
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
        style.rtl = langue in DROITE_A_GAUCHE  # default direction of a paragraph without a letter (a date alone...)
    st["langue"] = langue
    return st


def _entete(st: dict, doctor: Doctor, patient: Patient | None, when: str) -> list:
    """Header of the practice (the doctor's profile, step 7.4), then patient and date. Missing fields (old accounts) are
    left out."""
    langue = st["langue"]
    # Ministry of Health licence (step 12.9), the only identifier since 13.5b (no more RPPS or AM number).
    identifiants = [doctor.specialty and _iso(doctor.specialty),
                    doctor.numero_licence and t("pdf.licence", langue, numero=_iso(doctor.numero_licence))]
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
                  caisse.get(patient.caisse_maladie)]  # step 12.9: ת״ז and קופת חולים
        if any(israel):
            story.append(_p(" — ".join(filter(None, israel)), st["small"]))
    return [*story, Spacer(1, 14)]


SIGNATURE_LARGEUR, SIGNATURE_HAUTEUR = 6 * cm, 1.8 * cm


def _signature(st: dict, mention: str, doctor: Doctor) -> list:
    """Signature area. Saved signature (step 12.7, transparent PNG): placed like a stamp, on the side where the line
    starts; otherwise the space to sign by hand. The block is never split between two pages."""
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
    """Date, time and time zone of the doctor's device, and their name: data inserted into the sentences of the consent."""
    fuseau = getattr(moment.tzinfo, "key", None) or str(moment.tzinfo)
    return {"date": _iso(_date(moment, langue)), "heure": _iso(f"{moment:%H:%M}"), "fuseau": _iso(fuseau),
            "medecin": _iso(doctor.full_name)}


def _modifie(st: dict, c) -> list:
    """"Changed on …" under the heading of a consultation corrected after validation (step 12.5)."""
    quand = getattr(c, "modifiee_le", None)
    return [_p(t("pdf.modifie_le", st["langue"], date=_iso(_date(quand, st["langue"]))), st["small"])] if quand else []


def render_pdf(kind: str, doctor: Doctor, patient: Patient, c: Consultation) -> bytes:
    """kind = 'cr' (report, record) or 'ordonnance' (given to the patient). Language: the doctor's."""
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
        if cr.get("historique_medical"):  # report from before step 7.2: printed as it was validated
            story += [_p(t("pdf.antecedents", langue), h2), _p(cr["historique_medical"], body)]
        story.append(_p(t("pdf.symptomes", langue), h2))
        story += [_p(f"• {s}", body) for s in cr["symptomes"]] or [_p(t("pdf.non_specifie", langue), body)]
        # Clinical examination (13.1f2b): missing from earlier reports, so no empty section for them.
        mesures = cr.get("mesures") or {}
        examen = [f"• {s}" for s in cr.get("examen_clinique") or []] + [
            t(cle, langue, **{var: f"{v:g}"})
            for cle, var, v in (("pdf.poids", "poids", mesures.get("poids_kg")),
                                ("pdf.taille", "taille", mesures.get("taille_cm"))) if isinstance(v, int | float)]
        if examen:
            story += [_p(t("pdf.examen_clinique", langue), h2), *(_p(x, body) for x in examen)]
        story += [_p(t("pdf.diagnostic", langue), h2), _p(cr["diagnostic_presume"], body)]
        # Dated additions after validation: after it, without touching the validated text (not on the prescription, already
        # handed over).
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
    # Consultation without recording (step 12.4): written by the doctor, the PDF does not mention AI.
    mention = "pdf.mention_manuel" if getattr(c, "source", None) == "manuel" else "pdf.mention_ia"
    story += _signature(st, t(mention, langue), doctor)
    return _construire(story, f"{kind} {patient.nom}")


def render_document(doctor: Doctor, patient: Patient | None, titre: str, contenu: str) -> bytes:
    """Certificate, letter... written by Jarvis, then reviewed (and possibly corrected) by the doctor.

    The text already contains "I, the undersigned..." and "Done in ..., on ..." (Jarvis's instruction): the PDF only adds the
    practice header, the patient and the signature area.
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
    """Medical summary to hand to the patient (step 12.6): permanent record, the last 5 validated consultations, the
    latest validated received documents. Headings in the patient's language (that of their messages, otherwise the
    doctor's); the content stays as the doctor wrote and validated it."""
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
    """Consent to recording (step 11.4): the sentence read on screen, the information given to the patient, then the
    collection (the name typed by the patient themselves, date and time of the doctor's device with its time zone).

    In the language of the legal text of the practice's COUNTRY (step 12.11: Hebrew in Israel, French in France), whatever
    the doctor's language: the patient is the one who reads it. Draft text, to be approved by a lawyer."""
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
