from datetime import datetime
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

from app import telephones
from app.config import FUSEAU
from app.models import Consultation, Doctor, Patient

INK = colors.HexColor("#12263A")
_FONT_DIRS = ("/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu", "/Library/Fonts", "C:/Windows/Fonts")


@lru_cache
def _fonts() -> tuple[str, str]:
    """(normal, gras). DejaVu Sans gère accents, cyrillique, grec... ; repli sur Helvetica (latin uniquement)."""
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


def _p(text: str, style) -> Paragraph:
    return Paragraph(escape(text or "").replace("\n", "<br/>"), style)


def _styles() -> dict:
    regular, bold = _fonts()
    body = ParagraphStyle("body", parent=getSampleStyleSheet()["Normal"], fontName=regular, fontSize=10.5, leading=15,
                          textColor=INK)
    return {
        "body": body,
        "small": ParagraphStyle("small", parent=body, fontSize=8.5, leading=11, textColor=colors.HexColor("#5B6B7A")),
        "h1": ParagraphStyle("h1", parent=body, fontName=bold, fontSize=15, leading=19),
        "h2": ParagraphStyle("h2", parent=body, fontName=bold, fontSize=11.5, spaceBefore=12, spaceAfter=3),
    }


def _entete(st: dict, doctor: Doctor, patient: Patient | None, when: str) -> list:
    """En-tête du cabinet (profil du médecin, étape 7.4) puis patient et date. Champs absents (anciens comptes) omis."""
    identifiants = [doctor.specialty, doctor.rpps and f"RPPS {doctor.rpps}",
                    doctor.numero_am and f"N° AM {doctor.numero_am}"]
    adresse = (f"{doctor.adresse_cabinet}, {doctor.code_postal} {doctor.ville}"
               if doctor.adresse_cabinet and doctor.code_postal and doctor.ville else None)
    cabinet = [adresse, doctor.telephone and f"Tél. {telephones.affiche(doctor.telephone)}"]
    story = [
        _p(f"Dr {doctor.full_name}", st["h1"]),
        _p(" — ".join(filter(None, identifiants)), st["small"]),
        *([_p(" — ".join(filter(None, cabinet)), st["small"])] if any(cabinet) else []),
        HRFlowable(width="100%", thickness=1, color=INK, spaceBefore=6, spaceAfter=10),
    ]
    if patient is not None:
        naissance = patient.date_naissance.strftime("%d/%m/%Y") if patient.date_naissance else "non renseignée"
        story.append(_p(f"Patient : {patient.nom.upper()} {patient.prenom}   |   Né(e) le : {naissance}   |   Le {when}",
                        st["body"]))
    return [*story, Spacer(1, 14)]


def _signature(st: dict, mention: str) -> list:
    return [Spacer(1, 20), _p("Signature et cachet du praticien :", st["body"]), Spacer(1, 50),
            HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#B8C2CC")),
            _p(f"{mention} Généré le {datetime.now(FUSEAU).strftime('%d/%m/%Y')}.", st["small"])]


def _construire(story: list, titre: str) -> bytes:
    buf = BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=2.2 * cm, rightMargin=2.2 * cm,
                      topMargin=2 * cm, bottomMargin=2 * cm, title=titre).build(story)
    return buf.getvalue()


def render_pdf(kind: str, doctor: Doctor, patient: Patient, c: Consultation) -> bytes:
    """kind = 'cr' (compte-rendu, dossier) ou 'ordonnance' (remis au patient)."""
    st = _styles()
    body, h1, h2 = st["body"], st["h1"], st["h2"]
    when = (c.validated_at or c.created_at).strftime("%d/%m/%Y")
    story = _entete(st, doctor, patient, when)

    cr, od = c.compte_rendu, c.ordonnance
    if kind == "cr":
        story.append(_p("Compte-rendu de consultation", h1))
        story += [_p("Motif", h2), _p(cr["motif_consultation"], body)]
        if cr.get("historique_medical"):  # compte-rendu d'avant l'étape 7.2 : imprimé tel qu'il a été validé
            story += [_p("Antécédents", h2), _p(cr["historique_medical"], body)]
        story.append(_p("Symptômes", h2))
        story += [_p(f"• {s}", body) for s in cr["symptomes"]] or [_p("Non spécifié", body)]
        story += [_p("Diagnostic présumé", h2), _p(cr["diagnostic_presume"], body)]
        # Ajouts datés après validation : à la suite, sans toucher au texte validé (pas sur l'ordonnance, déjà remise).
        if c.complements:
            story.append(_p("Compléments ajoutés après validation", h2))
            story += [_p(f"Le {datetime.fromisoformat(x['date']).strftime('%d/%m/%Y')} : {x['texte']}", body)
                      for x in c.complements]
    else:
        story.append(_p("Ordonnance", h1))
        story.append(_p("Médicaments", h2))
        lignes = [_p(f"• {m['nom']} — {m['posologie']}", body) for m in od["medicaments"]]
        story += lignes or [_p("Aucun traitement.", body)]
        if od["examens_a_realiser"]:
            story.append(_p("Examens à réaliser", h2))
            story += [_p(f"• {e}", body) for e in od["examens_a_realiser"]]
        if od["recommandations_generales"]:
            story += [_p("Recommandations", h2), _p(od["recommandations_generales"], body)]

    story += [Spacer(1, 30), _p(f"Fait à {doctor.ville}, le {when}" if doctor.ville else f"Le {when}", body)]
    story += _signature(st, "Document rédigé avec l'assistance d'une IA, relu et validé par le praticien. "
                            "Ne remplace pas une ordonnance officielle signée.")
    return _construire(story, f"{kind} {patient.nom}")


def render_document(doctor: Doctor, patient: Patient | None, titre: str, contenu: str) -> bytes:
    """Certificat, courrier... rédigé par Jarvis puis relu (et éventuellement corrigé) par le médecin.

    Le texte contient déjà « Je soussigné(e)... » et « Fait à ..., le ... » (consigne de Jarvis) : le PDF ajoute
    seulement l'en-tête du cabinet, le patient et la zone de signature.
    """
    st = _styles()
    story = _entete(st, doctor, patient, datetime.now(FUSEAU).strftime("%d/%m/%Y"))
    story += [_p(titre, st["h1"]), Spacer(1, 8), _p(contenu, st["body"])]
    story += _signature(st, "Document rédigé avec l'assistance d'une IA, relu par le praticien avant signature.")
    return _construire(story, titre)


def render_consentement(doctor: Doctor, patient: Patient, phrase: str, details: tuple, nom_ecrit: str,
                        moment: datetime, version: str) -> bytes:
    """Consentement à l'enregistrement (étape 11.4) : la phrase lue à l'écran, les informations données au patient,
    puis le recueil (nom écrit par le patient lui-même, date et heure de l'appareil du médecin avec son fuseau)."""
    st = _styles()
    fuseau = getattr(moment.tzinfo, "key", None) or str(moment.tzinfo)
    story = _entete(st, doctor, patient, moment.strftime("%d/%m/%Y"))
    story += [_p("Consentement à l'enregistrement de la consultation et à son traitement par intelligence "
                 "artificielle", st["h1"]), Spacer(1, 8), _p(phrase, st["body"])]
    story.append(_p("Informations données au patient", st["h2"]))
    story += [_p(f"{titre} : {texte}", st["body"]) for titre, texte in details]
    story += [_p("Recueil du consentement", st["h2"]),
              _p(f"Nom complet écrit par le patient lui-même : « {nom_ecrit} »", st["body"]),
              _p(f"Recueilli le {moment:%d/%m/%Y} à {moment:%H:%M} (heure {fuseau}), sur le poste du "
                 f"Dr {doctor.full_name}, avant le début de l'enregistrement.", st["body"]),
              Spacer(1, 16), HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#B8C2CC")),
              _p(f"Texte {version} : modèle provisoire en attente de validation juridique. Le nom écrit par le "
                 "patient tient lieu de signature. Document généré par MedScribe.", st["small"])]
    return _construire(story, "Consentement")
