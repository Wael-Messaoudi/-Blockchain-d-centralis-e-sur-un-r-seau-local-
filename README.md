# Registre de présence décentralisé

Application de gestion des présences des élèves basée sur une **mini-blockchain en réseau**. Chaque acteur de l'établissement (professeur, scolarité, directeur) exécute son propre **nœud**, avec son adresse IP et son port. Les nœuds communiquent entre eux par une **API REST (Flask)** pour s'échanger les données, sans serveur central. Chaque ordinateur utilise la même interface **Streamlit**.

## Fonctionnalités

- Réseau de nœuds indépendants, reliés par adresse IP et port
- Blockchain avec preuve de travail légère (SHA-256) et vérification de la chaîne
- Trois rôles, chacun avec des droits d'écriture différents
- Diffusion automatique de chaque nouveau bloc aux autres nœuds
- Consensus : un nœud adopte la plus longue chaîne valide de ses voisins
- Quarantaine : un nœud à la blockchain invalide ne peut ni ajouter ni recevoir de blocs
- Historique complet et traçabilité de l'auteur de chaque modification
- Interface Streamlit identique sur tous les ordinateurs
- Démonstration de falsification et de réparation

## Architecture

```
PC du prof                 PC de la scolarité          PC du directeur
┌────────────────────┐     ┌────────────────────┐     ┌────────────────────┐
│ app.py (Streamlit) │     │ app.py (Streamlit) │     │ app.py (Streamlit) │
│        ↓ local     │     │        ↓ local     │     │        ↓ local     │
│ noeud.py :5001     │ ←─→ │ noeud.py :5002     │ ←─→ │ noeud.py :5003     │
└────────────────────┘ API └────────────────────┘ API └────────────────────┘
```

- `noeud.py` : le nœud (serveur Flask, blockchain, consensus)
- `app.py` : l'interface, qui ne parle qu'à son nœud local
- Les nœuds se parlent entre eux par HTTP, via leur IP et leur port

## Rôles et droits

| Rôle | Statuts autorisés |
|---|---|
| `prof` | présent, absent, retard |
| `scolarite` | absent justifié, absent injustifié |
| `directeur` | validé, exclusion |

Tous les rôles peuvent consulter l'état actuel, l'historique et vérifier la chaîne.

## Structure du projet

```
.
├── noeud.py            # Nœud : blockchain + API Flask
├── app.py              # Interface Streamlit
├── test.py             # Scénario de test automatique
├── requirements.txt    # Dépendances
└── README.md
```

## Prérequis

- Python 3.9 ou plus
- Flask 2.2 ou plus

## Installation

```bash
git clone <url-du-depot>
cd <nom-du-depot>
python -m pip install -r requirements.txt
```

Contenu de `requirements.txt` :

```
flask
requests
streamlit
pandas
```

## Lancement

### Test sur un seul ordinateur (6 terminaux)

Lance d'abord les trois nœuds, puis les trois interfaces.

| Terminal | Commande |
|---|---|
| 1 | `python noeud.py 5001 prof` |
| 2 | `python noeud.py 5002 scolarite` |
| 3 | `python noeud.py 5003 directeur` |
| 4 | `python -m streamlit run app.py --server.port 8501 -- 5001` |
| 5 | `python -m streamlit run app.py --server.port 8502 -- 5002` |
| 6 | `python -m streamlit run app.py --server.port 8503 -- 5003` |

Ouvre ensuite :

- Prof : http://localhost:8501
- Scolarité : http://localhost:8502
- Directeur : http://localhost:8503

Dans la barre latérale de chaque interface, ajoute les autres nœuds avec l'IP `127.0.0.1` et leur port.

### Sur trois ordinateurs du même réseau

Sur chaque ordinateur, lance deux terminaux avec les mêmes fichiers :

| PC | Nœud | Interface |
|---|---|---|
| Prof | `python noeud.py 5001 prof` | `python -m streamlit run app.py -- 5001` |
| Scolarité | `python noeud.py 5002 scolarite` | `python -m streamlit run app.py -- 5002` |
| Directeur | `python noeud.py 5003 directeur` | `python -m streamlit run app.py -- 5003` |

1. Relève l'adresse IPv4 de chaque PC (`ipconfig` sous Windows, `ip a` sous Linux).
2. Dans l'interface du Prof, ajoute la Scolarité puis le Directeur (IP + port).
3. Dans l'interface de la Scolarité, ajoute le Directeur.

La connexion est **réciproque** : quand A ajoute B, B ajoute automatiquement A, et A récupère la chaîne de B si elle est plus longue.

> Sous Windows, autorise Python dans le pare-feu (réseau privé) pour que les autres ordinateurs puissent joindre ton nœud.

### Test automatique

Avec les trois nœuds lancés :

```bash
python test.py
```

Le script connecte les nœuds, enregistre une présence, la corrige, vérifie le refus d'un statut non autorisé, puis simule une falsification et sa réparation.

## Fonctionnement

### Les blocs

Chaque bloc contient son index, un horodatage, les données (élève, date, statut, rôle de l'auteur), le hash du bloc précédent, un nonce et son propre hash. Un bloc est valide si son hash commence par le nombre de zéros demandé (preuve de travail). Le bloc Genesis est identique sur tous les nœuds (horodatage fixe).

### Modifier une présence

Un bloc ne peut pas être modifié, car son hash casserait la chaîne. Pour corriger une information, on **ajoute un bloc de correction**. L'état actuel se calcule en relisant la chaîne : le dernier bloc pour chaque couple (élève, date) l'emporte, et tout l'historique est conservé.

Exemple : le prof enregistre « absent », puis la scolarité ajoute « absent justifié ».

### Diffusion et consensus

1. Un nœud crée et mine un bloc, puis l'envoie à ses voisins (`POST /blocs`).
2. Chaque voisin vérifie le bloc et l'ajoute à sa chaîne.
3. Un nœud en retard ou en désaccord récupère la plus longue chaîne valide d'un voisin (`GET /consensus`).

### Quarantaine d'un nœud invalide

Si la chaîne d'un nœud est invalide (par exemple après une falsification) :

- il **ne peut pas ajouter** de présence (erreur 403),
- il **refuse de recevoir** les blocs des autres nœuds,
- il se répare avec le bouton « Synchroniser (consensus) », qui copie une chaîne valide d'un voisin.

## API des nœuds

| Route | Méthode | Rôle |
|---|---|---|
| `/role` | GET | Rôle, statuts autorisés et adresse du nœud |
| `/noeuds/enregistrer` | POST | Ajouter un voisin (connexion réciproque) |
| `/noeuds` | GET | Liste des voisins |
| `/presences` | POST | Enregistrer une présence (crée et diffuse un bloc) |
| `/presences` | GET | État actuel des présences |
| `/blocs` | POST | Recevoir un bloc d'un autre nœud |
| `/chaine` | GET | Chaîne complète du nœud |
| `/valide` | GET | Vérifier la validité de la chaîne |
| `/consensus` | GET | Adopter la plus longue chaîne valide d'un voisin |
| `/triche` | POST | Démonstration : falsifie un bloc (à retirer en usage réel) |

Exemple de requête :

```bash
curl -X POST http://127.0.0.1:5001/presences \
  -H "Content-Type: application/json" \
  -d '{"eleve": "Karim", "date": "2026-11-13", "statut": "absent"}'
```

## Interface

- **Barre latérale** : rôle et adresse du nœud, état des voisins (en ligne ou hors ligne), ajout d'un voisin, synchronisation
- **Enregistrer** : formulaire dont les statuts dépendent du rôle
- **État actuel** : tableau des présences à jour
- **Historique** : chaîne complète avec auteur, hash et hash précédent
- **Sécurité** : vérification de la chaîne et démonstration de falsification

## Limites

- Les chaînes ne sont **pas sauvegardées** sur disque : un nœud relancé repart de zéro et se resynchronise avec ses voisins.
- Le rôle est un simple argument de lancement : rien n'empêche un nœud de se faire passer pour un autre. Un système réel utiliserait des **signatures numériques**.
- Pas de chiffrement ni d'authentification sur l'API : projet pédagogique, à ne pas exposer sur Internet.
- Deux écritures simultanées sur deux nœuds peuvent créer une fourche, résolue par la règle de la chaîne la plus longue.
- La route `/triche` est destinée à la démonstration uniquement.

## Pistes d'amélioration

- Sauvegarde de la chaîne dans un fichier JSON
- Signatures numériques par rôle
- Découverte automatique des nœuds
- Authentification de l'API
- Tests unitaires

## Technologies

Python, Flask, Requests, Streamlit, Pandas, hashlib (SHA-256)

## Auteur

*Ton nom, ta formation et l'année.*

## Licence

*À préciser (par exemple MIT).*
