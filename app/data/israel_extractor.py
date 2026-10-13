import time

import requests


def forcer_api_israel():
    url = "https://israeldrugs.health.gov.il/GovServiceList/IDRServer/SearchByName"
    headers = {
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Origin": "https://israeldrugs.health.gov.il",
        "Referer": "https://israeldrugs.health.gov.il/"
    }

    lettres = list("אבגדהוזחטיכלמנסעפצקרשתabcdefghijklmnopqrstuvwxyz")
    noms_extraits = set()
    
    print("Démarrage de l'extraction avec analyse JSON adaptative...")
    
    with requests.Session() as session:
        for lettre in lettres:
            page = 1
            print(f"Recherche de la lettre : {lettre}", end="", flush=True)
            
            while True:
                payload = {
                    "val": lettre,
                    "prescription": False,
                    "healthServices": False,
                    "pageIndex": page,
                    "orderBy": 0
                }
                
                try:
                    res = session.post(url, headers=headers, json=payload, timeout=10)
                    
                    if res.status_code != 200:
                        break
                        
                    data = res.json()
                    
                    # 1. Protection : Si l'API englobe la liste dans un dictionnaire {"results": [...]}
                    if isinstance(data, dict):
                        for key, value in data.items():
                            if isinstance(value, list):
                                data = value
                                break
                                
                    # 2. Si ce n'est toujours pas une liste, c'est la fin des résultats
                    if not data or not isinstance(data, list):
                        break 
                        
                    medicaments_ajoutes = 0
                    for item in data:
                        # Cas A : C'est juste une liste de textes ["Acamol", "Aspirin"]
                        if isinstance(item, str):
                            noms_extraits.add(item.strip())
                            medicaments_ajoutes += 1
                            
                        # Cas B : C'est une liste d'objets [{"drugNameHebrew": "Acamol"}, ...]
                        elif isinstance(item, dict):
                            nom_hebreu = item.get("drugNameHebrew") or item.get("drugRegNameHeb") or ""
                            nom_anglais = item.get("drugNameEnglish") or item.get("drugRegNameEng") or ""
                            
                            if isinstance(nom_hebreu, str) and nom_hebreu:
                                noms_extraits.add(nom_hebreu.strip())
                                medicaments_ajoutes += 1
                            if isinstance(nom_anglais, str) and nom_anglais:
                                noms_extraits.add(nom_anglais.strip())
                                medicaments_ajoutes += 1
                            
                    if medicaments_ajoutes == 0:
                        break
                        
                    print(".", end="", flush=True) # Point de progression par page
                    page += 1
                    time.sleep(0.3)
                    
                except Exception as e:
                    print(f" (Erreur: {e})")
                    break
            
            print(" -> OK")

    fichier_destination = "app/data/medicaments.txt"
    print(f"\nOpération réussie ! {len(noms_extraits)} médicaments israéliens récupérés.")
    print(f"Écriture dans {fichier_destination}...")
    
    with open(fichier_destination, "a", encoding="utf-8") as f_out:
        for nom in sorted(noms_extraits):
            f_out.write(nom + "\n")
            
    print("Base israélienne injectée avec succès !")

if __name__ == "__main__":
    forcer_api_israel()