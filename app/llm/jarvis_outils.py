"""Outils de Jarvis : leur description pour Claude (ordre fixe, cache), arguments revérifiés, résultat d'un outil."""

from dataclasses import dataclass


def _outil(nom: str, description: str, proprietes: dict) -> dict:
    """Outil strict : l'API garantit que les arguments de Claude respectent le schéma (types, champs obligatoires).
    Réservé à OUTILS_STRICTS (limites de l'API) : le mode strict est retiré des autres outils."""
    return {"name": nom, "description": description, "strict": True,
            "input_schema": {"type": "object", "properties": proprietes, "required": list(proprietes),
                             "additionalProperties": False}}


_PATIENT_ID = {"type": "integer",
               "description": "ID exact du patient, obtenu avec rechercher_patient_par_nom ou donné dans le contexte."}


_TEXTE_DIT = "Uniquement ce que le médecin a dit ; chaîne vide sinon."


# Outils de Jarvis.
JARVIS_TOOLS = [
    _outil("creer_patient",
           "Crée le dossier d'un nouveau patient. N'utilise QUE ce que le médecin a dit : n'invente jamais une date de "
           "naissance, une allergie, un antécédent ou un traitement, et ne déduis pas le sexe du prénom ; une "
           "information non donnée = chaîne vide. Si un patient du même nom existe déjà, l'outil ne crée rien : "
           "demande au médecin s'il s'agit de la même personne, et ne rappelle l'outil avec confirmer_homonyme=true "
           "qu'après sa confirmation explicite que c'est une autre personne.",
           {"nom": {"type": "string", "description": "Nom de famille."},
            "prenom": {"type": "string", "description": "Prénom."},
            "date_naissance": {"type": "string", "description": "Date de naissance AAAA-MM-JJ, chaîne vide si non dite."},
            "sexe": {"type": "string", "enum": ["F", "M", ""],
                     "description": "F ou M seulement si le médecin le dit en toutes lettres (« madame », « monsieur », "
                                    "« une femme », « sexe masculin »...). Le prénom et l'accord grammatical (« né » / "
                                    "« née ») ne suffisent PAS : un sexe erroné est plus grave qu'un champ vide. "
                                    "Chaîne vide sinon."},
            "allergies": {"type": "string", "description": _TEXTE_DIT},
            "antecedents": {"type": "string", "description": _TEXTE_DIT},
            "traitements_fond": {"type": "string", "description": "Traitements au long cours. " + _TEXTE_DIT},
            "confirmer_homonyme": {"type": "boolean",
                                   "description": "true uniquement après confirmation du médecin qu'un homonyme "
                                                  "existant est une autre personne ; false sinon."}}),
    _outil("rechercher_patient_par_nom",
           "Recherche un patient du médecin par nom ou prénom. Renvoie son ID et ses antécédents et allergies. "
           "À utiliser dès que le médecin désigne un patient par son nom.",
           {"recherche": {"type": "string", "description": "Nom ou prénom du patient (ex : 'Dupont', 'Alice')."}}),
    _outil("rechercher_patientele",
           "Recherche dans TOUTE la patientèle du médecin : « mes patients sous metformine », « allergiques à la "
           "pénicilline », « qui n'est pas venu depuis 6 mois », « qui a eu une radio du thorax ». Cherche dans les "
           "dossiers permanents, les consultations validées et les documents reçus validés (accents et majuscules "
           "ignorés) ; renvoie les patients trouvés et où le terme "
           "figure. Recherche textuelle : un mot court et distinctif marche le mieux (« metformine », « diabète », "
           "« pénicilline ») ; un médicament est aussi trouvé sous tout nom de même molécule (« metformine » trouve "
           "Metformin et Glucophage). Ne déduis jamais une maladie d'un traitement. Donne un terme, une durée, ou "
           "les deux.",
           {"terme": {"type": "string",
                      "description": "Mot à chercher (médicament, maladie, allergie...) ; chaîne vide pour ne "
                                     "chercher que par durée sans visite."},
            "champ": {"type": "string",
                      "enum": ["tout", "allergies", "antecedents", "traitements", "diagnostics", "documents"],
                      "description": "Où chercher : traitements = traitements de fond + médicaments prescrits ; "
                                     "diagnostics = diagnostics des consultations validées ; documents = bilans, "
                                     "radios et courriers reçus validés (titre, examens, conclusion, résumé) ; "
                                     "tout = partout."},
            "sans_visite_depuis_jours": {"type": "integer",
                                         "description": "Patients dont la dernière consultation validée date de plus "
                                                        "de N jours (6 mois = 180) ; 0 pour ne pas filtrer."}}),
    _outil("creer_tache",
           "Crée un rappel ou une tâche datée pour le médecin (« rappelle-moi de... », « pense à... »), affiché sur "
           "son accueil. L'échéance se calcule depuis la date du jour (« vendredi » = le prochain vendredi, « dans "
           "15 jours ») ; sans date dite : aujourd'hui.",
           {"texte": {"type": "string",
                      "description": "Ce qu'il faut faire, en une phrase courte avec les mots du médecin (« Rappeler "
                                     "pour ses résultats de prise de sang »)."},
            "echeance": {"type": "string", "description": "Date AAAA-MM-JJ."},
            "patient_id": {"type": "integer",
                           "description": "ID du patient concerné (rechercher_patient_par_nom ou contexte) ; 0 si "
                                          "aucun patient n'est cité."}}),
    _outil("lister_taches",
           "Tâches et rappels du médecin pas encore faits (« qu'est-ce que j'ai à faire aujourd'hui ? »), en retard "
           "compris, l'échéance la plus proche d'abord.",
           {"jusqu_au": {"type": "string",
                         "description": "Dernier jour inclus, AAAA-MM-JJ (la date du jour pour « aujourd'hui ») ; "
                                        "chaîne vide pour toutes les tâches à faire."}}),
    _outil("cocher_tache",
           "Marque une tâche comme faite (« c'est fait », « j'ai rappelé M. Dupont ») ou, avec faite=false, la remet "
           "à faire. Trouve d'abord son ID avec lister_taches.",
           {"tache_id": {"type": "integer", "description": "ID de la tâche, donné par lister_taches."},
            "faite": {"type": "boolean", "description": "true : faite ; false : à refaire."}}),
    _outil("creer_rdv",
           "Ajoute un rendez-vous à l'agenda du médecin (« donne un rendez-vous à Dupont jeudi à 10 h »). Date et heure "
           "se calculent depuis la date du jour, dans l'heure du médecin. Mêmes règles que l'agenda : un rendez-vous "
           "qui en chevauche un autre est refusé (propose alors un autre créneau au médecin, sans le créer).",
           {"patient_id": {"type": "integer",
                           "description": "ID du patient du cabinet (rechercher_patient_par_nom ou contexte) ; 0 pour "
                                          "une personne sans dossier."},
            "nom_libre": {"type": "string",
                          "description": "Nom d'une personne sans dossier (« M. Leroy (nouveau patient) ») ; chaîne "
                                         "vide si patient_id est donné."},
            "date": {"type": "string", "description": "AAAA-MM-JJ."},
            "heure": {"type": "string", "description": "HH:MM, heure du médecin."},
            "duree_minutes": {"type": "integer", "description": "Durée en minutes ; 0 = 20 minutes (par défaut)."},
            "motif": {"type": "string", "description": "Motif dit par le médecin ; chaîne vide sinon."}}),
    _outil("lister_rdv",
           "Rendez-vous de l'agenda sur une période (« qu'est-ce que j'ai demain ? », « cette semaine »), dans l'ordre, "
           "avec leur ID. Pour retrouver le rendez-vous d'un patient avant de le déplacer ou de l'annuler, donne son "
           "patient_id et une période large à partir d'aujourd'hui.",
           {"du": {"type": "string", "description": "Premier jour, AAAA-MM-JJ."},
            "au": {"type": "string", "description": "Dernier jour inclus, AAAA-MM-JJ (62 jours au plus après du)."},
            "patient_id": {"type": "integer", "description": "ID du patient pour ne voir que ses rendez-vous ; 0 "
                                                             "pour tous."}}),
    _outil("modifier_rdv",
           "Déplace un rendez-vous (« décale Mme Durand à 15 h ») ou change sa durée ou son motif. Trouve d'abord son "
           "ID avec lister_rdv. Ce qui n'est pas changé reste tel quel ; un chevauchement est refusé.",
           {"rdv_id": {"type": "integer", "description": "ID du rendez-vous, donné par lister_rdv."},
            "date": {"type": "string", "description": "Nouveau jour AAAA-MM-JJ ; chaîne vide = inchangé."},
            "heure": {"type": "string", "description": "Nouvelle heure HH:MM ; chaîne vide = inchangée."},
            "duree_minutes": {"type": "integer", "description": "Nouvelle durée ; 0 = inchangée."},
            "motif": {"type": "string", "description": "Nouveau motif ; chaîne vide = inchangé."}}),
    _outil("annuler_rdv",
           "Demande l'annulation d'un rendez-vous (trouve d'abord son ID avec lister_rdv). Rien n'est annulé par cet "
           "outil : l'interface demande elle-même la confirmation au médecin.",
           {"rdv_id": {"type": "integer", "description": "ID du rendez-vous, donné par lister_rdv."}}),
    _outil("modifier_dossier",
           "Met à jour le dossier permanent d'un patient. allergies / antecedents / traitements_fond : « ajouter » "
           "complète le texte sans rien effacer (à utiliser pour toute nouvelle information) ; « remplacer » (pour "
           "retirer, corriger ou effacer) n'est appliqué qu'après confirmation du médecin dans l'interface : donne "
           "alors le texte complet souhaité. poids_kg, taille_cm, groupe_sanguin, medecin_traitant, telephone, "
           "adresse : « remplacer » uniquement. telephone : toujours avec l'indicatif du pays (« +972 54 412 3456 », "
           "« +33 6 12 34 56 78 ») ; si le pays n'est pas certain, demande-le au médecin. N'enregistre que ce que le "
           "médecin a dit.",
           {"patient_id": _PATIENT_ID,
            "champ": {"type": "string", "enum": ["allergies", "antecedents", "traitements_fond", "poids_kg", "taille_cm",
                                                 "groupe_sanguin", "medecin_traitant", "telephone", "adresse"]},
            "operation": {"type": "string", "enum": ["ajouter", "remplacer"]},
            "valeur": {"type": "string",
                       "description": "Texte à ajouter, ou nouvelle valeur complète (poids en kg, taille en cm, groupe "
                                      "sanguin comme « O+ ») ; chaîne vide pour effacer."}}),
    _outil("ajouter_medicament",
           "Ajoute un médicament à l'ordonnance du brouillon en cours du patient. "
           "Vérifier d'abord ses antécédents et allergies.",
           {"patient_id": _PATIENT_ID,
            "nom": {"type": "string", "description": "Nom du médicament (ex : 'Acamol', 'Amoxicillin')."},
            "posologie": {"type": "string", "description": "Posologie exacte dictée par le médecin."}}),
    _outil("resume_patient",
           "Résumé d'un patient avant la consultation : identité, dossier permanent, 3 dernières consultations "
           "validées et leurs compléments, 3 derniers documents reçus validés, ce qui est en suspens (brouillon non "
           "validé, examens demandés, documents à relire, prochain rendez-vous). À utiliser pour « briefe-moi "
           "sur... », « résume-moi le dossier de... ».",
           {"patient_id": _PATIENT_ID}),
    _outil("ouvrir_page",
           "Affiche une page de l'application au médecin : son accueil, le dossier d'un patient, une consultation "
           "(la dernière du patient si consultation_id vaut 0), l'agenda (au jour demandé, ou au mois en cours), ou "
           "« Mon compte ». À utiliser quand le médecin demande d'ouvrir, d'afficher ou de montrer quelque chose.",
           {"cible": {"type": "string", "enum": ["accueil", "dossier", "consultation", "agenda", "compte"]},
            "patient_id": {"type": "integer", "description": "ID du patient (dossier, consultation) ; 0 sinon."},
            "consultation_id": {"type": "integer",
                                "description": "N° de la consultation (donné par consulter_historique) ; 0 pour la "
                                               "dernière consultation du patient, ou si la cible n'est pas une "
                                               "consultation."},
            "date": {"type": "string", "description": "Agenda : jour à afficher, AAAA-MM-JJ ; chaîne vide sinon."}}),
    _outil("ajouter_complement",
           "Ajoute un complément daté à une consultation VALIDÉE du patient (information apprise après coup : résultat "
           "d'examen, appel du patient...). Le compte-rendu validé n'est jamais modifié. Uniquement ce que le médecin "
           "a dit.",
           {"patient_id": _PATIENT_ID,
            "consultation_id": {"type": "integer",
                                "description": "N° de la consultation (donné par consulter_historique) ; 0 pour la "
                                               "dernière consultation validée du patient."},
            "texte": {"type": "string", "description": "Texte du complément."}}),
    _outil("renouveler_ordonnance",
           "Renouvelle l'ordonnance d'une consultation VALIDÉE du patient : crée un brouillon sans enregistrement avec "
           "les mêmes médicaments et posologies, que le médecin relit, corrige et valide lui-même, et l'affiche. À "
           "utiliser quand le médecin demande de renouveler une ordonnance ou un traitement.",
           {"patient_id": _PATIENT_ID,
            "consultation_id": {"type": "integer",
                                "description": "N° de la consultation à renouveler (donné par consulter_historique) ; "
                                               "0 pour la dernière consultation validée qui a des médicaments."}}),
    _outil("retirer_medicament",
           "Retire un médicament de l'ordonnance du brouillon en cours du patient.",
           {"patient_id": _PATIENT_ID,
            "nom": {"type": "string", "description": "Nom (ou début du nom) du médicament tel qu'il figure sur "
                                                     "l'ordonnance (ex : 'Acamol')."}}),
    _outil("modifier_medicament",
           "Change un médicament de l'ordonnance du brouillon : autre produit ou dosage (vérifier d'abord les allergies "
           "du patient) et/ou nouvelle posologie.",
           {"patient_id": _PATIENT_ID,
            "nom_actuel": {"type": "string", "description": "Nom (ou début du nom) du médicament sur l'ordonnance."},
            "nouveau_nom": {"type": "string", "description": "Nouveau médicament (ex : 'Acamol 500 mg') ; chaîne "
                                                             "vide si inchangé."},
            "nouvelle_posologie": {"type": "string", "description": "Posologie dictée par le médecin ; chaîne vide si "
                                                                    "inchangée."}}),
    _outil("modifier_examens",
           "Ajoute et/ou retire des examens à réaliser sur l'ordonnance du brouillon en cours du patient.",
           {"patient_id": _PATIENT_ID,
            "ajouter": {"type": "array", "items": {"type": "string"}, "description": "Examens à ajouter (ex : 'NFS')."},
            "retirer": {"type": "array", "items": {"type": "string"},
                        "description": "Examens à retirer, tels qu'ils figurent sur l'ordonnance."}}),
    _outil("ecrire_recommandations",
           "Écrit les recommandations générales de l'ordonnance du brouillon : « ajouter » complète le texte existant, "
           "« remplacer » le réécrit entièrement. Uniquement ce que le médecin a dit.",
           {"patient_id": _PATIENT_ID,
            "operation": {"type": "string", "enum": ["ajouter", "remplacer"]},
            "texte": {"type": "string", "description": "Texte des recommandations."}}),
    _outil("ajouter_symptome",
           "Ajoute un symptôme au compte-rendu du brouillon en cours du patient.",
           {"patient_id": _PATIENT_ID,
            "description": {"type": "string", "description": "Description du symptôme."}}),
    _outil("ajouter_examen_clinique",
           "Ajoute une constatation à l'examen clinique du brouillon en cours du patient (tension, pouls, saturation, "
           "auscultation, ECG fait au cabinet...), telle que le médecin l'a dite, valeurs comprises : jamais un "
           "chiffre qu'il n'a pas dit. Un symptôme raconté par le patient va dans ajouter_symptome.",
           {"patient_id": _PATIENT_ID,
            "constatation": {"type": "string", "description": "Une constatation, ex : 'Tension 150/85'."}}),
    _outil("modifier_diagnostic",
           "Remplace le diagnostic présumé du brouillon en cours du patient.",
           {"patient_id": _PATIENT_ID,
            "nouveau_diagnostic": {"type": "string", "description": "Texte complet du nouveau diagnostic."}}),
    _outil("consulter_historique",
           "Relit les consultations validées du patient (dates, motifs, symptômes, diagnostics, traitements, examens) "
           "et ses documents reçus validés (bilans, radios, courriers : valeurs et normes telles qu'écrites, "
           "conclusions) pour répondre à une question sur son passé médical.",
           {"patient_id": _PATIENT_ID}),
    _outil("lire_consultation",
           "Lit UNE consultation en entier : la transcription (ce qui a été dit, mot pour mot) ou, pour une "
           "consultation sans enregistrement, les notes du médecin ; puis le compte-rendu, l'ordonnance avec les "
           "recommandations, les compléments et les corrections. Pour « qu'a dit exactement le patient sur… », "
           "« relis-moi la consultation du 12 ». Le numéro vient de consulter_historique ou de resume_patient (n°…). "
           "Un brouillon pas encore validé est signalé : il peut contenir des erreurs de l'IA, dis-le au médecin.",
           {"consultation_id": {"type": "integer",
                                "description": "Numéro de la consultation (n°… dans consulter_historique ou "
                                               "resume_patient)."}}),
    _outil("supprimer_patient",
           "Demande la suppression définitive du dossier d'un patient. Rien n'est supprimé par cet outil : "
           "l'interface demande elle-même la confirmation au médecin.",
           {"patient_id": _PATIENT_ID}),
    _outil("preparer_message_resultats",
           "Prépare le SMS qui prévient un patient que ses résultats sont arrivés (prise de sang, radio...), à partir "
           "de modèles fixes : « vos résultats de <examen> sont bons » + le conseil du médecin, ou « nous avons bien "
           "reçu vos résultats de <examen>, le docteur aimerait <conseil> ». Rien n'est envoyé par cet outil : le "
           "médecin relit l'aperçu et l'envoie lui-même. À n'utiliser que si le médecin a dit LUI-MÊME si les "
           "résultats sont bons ou à revoir : ne le déduis jamais d'un document ni d'une valeur.",
           {"patient_id": _PATIENT_ID,
            "examen": {"type": "string",
                       "description": "Nom courant de l'examen, sans aucune valeur, dans la langue des messages du "
                                      "patient (« prise de sang », « radio du thorax »)."},
            "appreciation": {"type": "string", "enum": ["bons", "a_revoir"],
                             "description": "Ce que le médecin a dit : « bons », ou « a_revoir » (pas bons, à "
                                            "discuter, à contrôler)."},
            "conseil": {"type": "string",
                        "description": "Uniquement ce que le médecin a dit, sans valeur ni diagnostic, dans la langue "
                                       "des messages du patient. bons : une phrase (« On se revoit dans six mois. »), "
                                       "chaîne vide s'il n'a rien dit ; a_revoir : la suite de « le docteur aimerait "
                                       "… » (« vous revoir cette semaine pour en parler »)."},
            "langue": {"type": "string",
                       "description": "Code de la langue des messages du patient (« fr », « he »...), celle "
                                      "d'examen et de conseil ; l'outil la vérifie."}}),
    _outil("rediger_document",
           "Rédige un document médical complet (lettre d'adressage, certificat, arrêt de travail) que le médecin relira "
           "puis téléchargera en PDF. Le PDF ajoute lui-même l'en-tête du cabinet (coordonnées du médecin), le titre "
           "(titre_document), l'identité du patient et la zone de signature : ne les recopie pas en tête ni en fin de "
           "document ; le texte commence directement par « Je soussigné(e)... » ou la formule d'appel.",
           {"titre_document": {"type": "string", "description": "Titre (ex : 'Lettre pour cardiologue')."},
            "contenu_redige": {"type": "string",
                               "description": "Texte complet, formel et professionnel, prêt à être relu et imprimé : "
                                              "de « Je soussigné(e)... » (ou de la formule d'appel) jusqu'à "
                                              "« Fait à <ville>, le <date du jour> »."},
            "patient_id": {"type": "integer",
                           "description": "ID exact du patient concerné (obtenu avec rechercher_patient_par_nom ou "
                                          "donné dans le contexte) ; 0 si le document ne concerne aucun patient."}}),
    # Étape 16.5f : en lecture seule ; ajouté en dernier (ordre fixe des outils : cache de prompt).
    _outil("lire_messagerie",
           "Lit la boîte MedScribe du médecin (e-mails de ses patients et de ses correspondants), en lecture seule, "
           "quand il le demande (« montre-moi les messages de Mme Cohen », « résume les e-mails de ce matin »). Du "
           "plus récent au plus ancien, 10 au plus ; jamais les pourriels. Rien n'est marqué lu, envoyé ni effacé.",
           {"patient_id": {"type": "integer",
                           "description": "ID du patient dont on veut les e-mails (rechercher_patient_par_nom) ; 0 pour "
                                          "toute la boîte."},
            "dossier": {"type": "string", "enum": ["recus", "non_lus", "inconnus", "envoyes"],
                        "description": "recus : e-mails reçus ; non_lus : pas encore ouverts par le médecin ; inconnus : "
                                       "expéditeur rattaché à aucun patient ; envoyes : ce que le cabinet a envoyé."},
            "jours": {"type": "integer",
                      "description": "Seulement les e-mails des N derniers jours (1 = dernières 24 heures) ; 0 = sans "
                                     "limite de date."}}),
]


# Mode strict : réservé aux outils qui ÉCRIVENT DU CONTENU MÉDICAL (texte libre, médicaments, dossier) : l'API
# garantit alors le format dès le premier essai. L'API limite les outils stricts (20 au plus, et une « grammaire »
# compilée de taille bornée : erreurs 400 mesurées le 14/10 avec les 24 outils, puis avec 18) ; tout ajout ici se
# vérifie sur la vraie API (une requête refusée n'est pas facturée). Les autres outils (lecture, agenda, tâches,
# navigation, demandes de confirmation) n'ont que des arguments simples, revérifiés par `_arguments_invalides` puis
# par les contrôles métier (RdvIn, TacheIn, patient du médecin, confirmation du médecin).
OUTILS_STRICTS = {"creer_patient", "modifier_dossier", "ajouter_complement", "rediger_document", "ajouter_medicament",
                  "retirer_medicament", "modifier_medicament", "modifier_examens", "ecrire_recommandations",
                  "ajouter_symptome", "modifier_diagnostic", "ajouter_examen_clinique"}


JARVIS_TOOLS = [{k: v for k, v in o.items() if k != "strict" or o["name"] in OUTILS_STRICTS} for o in JARVIS_TOOLS]


_SCHEMAS = {o["name"]: o["input_schema"] for o in JARVIS_TOOLS}


_TYPES = {"string": lambda v: isinstance(v, str), "boolean": lambda v: isinstance(v, bool),
          "integer": lambda v: isinstance(v, int) and not isinstance(v, bool), "array": lambda v: isinstance(v, list)}


def _arguments_invalides(nom: str, args, schemas: dict | None = None) -> str | None:
    """Ce que garantit le mode strict, vérifié côté serveur : champs obligatoires, aucun champ en plus, types, enum.
    `schemas` : ceux d'un autre agent (Zikaron, étape 12.14) ; par défaut ceux de Jarvis."""
    schema = (schemas or _SCHEMAS)[nom]
    if not isinstance(args, dict):
        return "les arguments doivent être un objet"
    problemes = [f"« {k} » inconnu" for k in args if k not in schema["properties"]]
    problemes += [f"« {k} » manquant" for k in schema.get("required", []) if k not in args]
    for k, v in args.items():
        attendu = schema["properties"].get(k)
        if attendu is None:
            continue
        if not _TYPES[attendu["type"]](v):
            problemes.append(f"« {k} » doit être de type {attendu['type']}")
        elif attendu["type"] == "array" and not all(_TYPES[attendu["items"]["type"]](x) for x in v):
            problemes.append(f"« {k} » : liste de {attendu['items']['type']} attendue")
        elif "enum" in attendu and v not in attendu["enum"]:
            problemes.append(f"« {k} » doit valoir l'une de ces valeurs : {', '.join(map(str, attendu['enum']))}")
    return " ; ".join(problemes) or None


@dataclass
class _ResultatOutil:
    texte: str  # renvoyé à Claude (tool_result)
    erreur: bool = False
    action: dict | None = None  # action effectuée sur un dossier, pour que l'interface la montre au médecin
    fin: dict | None = None  # réponse immédiate au médecin (confirmation, document) : la boucle s'arrête


def _extrait(texte: str, n: int = 120) -> str:
    texte = " ".join(texte.split())
    return texte if len(texte) <= n else texte[:n - 1] + "…"
