import requests

prof = "http://127.0.0.1:5001"
scolarite = "http://127.0.0.1:5002"
directeur = "http://127.0.0.1:5003"
noeuds = [prof, scolarite, directeur]

# Connexion en maillage complet
for a in noeuds:
    for b in noeuds:
        if a != b:
            requests.post(a + "/noeuds/enregistrer", json={"adresse": b})

# 1. Le prof marque Karim absent
requests.post(prof + "/presences", json={
    "eleve": "Karim", "date": "2026-11-13", "statut": "absent"})

# 2. La scolarité justifie l'absence
requests.post(scolarite + "/presences", json={
    "eleve": "Karim", "date": "2026-11-13", "statut": "absent justifié"})

# 3. Le prof essaie de justifier lui-même : refusé (403)
r = requests.post(prof + "/presences", json={
    "eleve": "Karim", "date": "2026-11-13", "statut": "absent justifié"})
print("Test des droits :", r.status_code, r.json())

# 4. Le directeur voit le même état que les autres
print("État vu par le directeur :", requests.get(directeur + "/presences").json())
print("Longueur de la chaîne :", requests.get(directeur + "/chaine").json()["longueur"])  # 3

# 5. Triche sur le nœud directeur, détection, puis réparation
requests.post(directeur + "/triche", json={"index": 1, "statut": "présent"})
print("Directeur valide après triche :", requests.get(directeur + "/valide").json())  # False
requests.get(directeur + "/consensus")
print("Directeur valide après consensus :", requests.get(directeur + "/valide").json())  # True