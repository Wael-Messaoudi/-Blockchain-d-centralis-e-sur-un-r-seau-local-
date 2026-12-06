import hashlib
import json
import socket
import sys
import time

import requests
from flask import Flask, jsonify, request

DIFFICULTE = 2  # faible : preuve de travail légère, sans compétition entre nœuds

# Statuts que chaque rôle a le droit d'enregistrer
DROITS = {
    "prof": {"présent", "absent", "retard"},
    "scolarite": {"absent justifié", "absent injustifié"},
    "directeur": {"validé", "exclusion"},
}
ROLE = "prof"                          # remplacé au lancement (argument 2)
MON_ADRESSE = "http://127.0.0.1:5001"  # remplacée au lancement


def ip_locale():
    """Adresse IP de cet ordinateur sur le réseau local."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))  # aucun paquet n'est envoyé
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


# ---------------------------------------------------------------- Bloc
class Bloc:
    def __init__(self, index, donnees, hachage_precedent, horodatage=None, nonce=0):
        self.index = index
        self.horodatage = time.time() if horodatage is None else horodatage
        self.donnees = donnees
        self.hachage_precedent = hachage_precedent
        self.nonce = nonce
        self.hachage = self.calculer_hachage()

    def calculer_hachage(self):
        contenu = json.dumps({
            "index": self.index,
            "horodatage": self.horodatage,
            "donnees": self.donnees,
            "hachage_precedent": self.hachage_precedent,
            "nonce": self.nonce,
        }, sort_keys=True)
        return hashlib.sha256(contenu.encode()).hexdigest()

    def miner(self):
        while not self.hachage.startswith("0" * DIFFICULTE):
            self.nonce += 1
            self.hachage = self.calculer_hachage()

    def vers_dict(self):
        return {
            "index": self.index,
            "horodatage": self.horodatage,
            "donnees": self.donnees,
            "hachage_precedent": self.hachage_precedent,
            "nonce": self.nonce,
            "hachage": self.hachage,
        }

    @staticmethod
    def depuis_dict(d):
        return Bloc(d["index"], d["donnees"], d["hachage_precedent"],
                    d["horodatage"], d["nonce"])


def genesis():
    # Horodatage fixe : le genesis est identique sur tous les nœuds
    return Bloc(0, "Bloc Genesis", "0", horodatage=0)


def chaine_valide(chaine_dicts):
    if not chaine_dicts:
        return False
    blocs = [Bloc.depuis_dict(d) for d in chaine_dicts]
    if blocs[0].hachage != genesis().hachage:
        return False
    for i, b in enumerate(blocs):
        if b.hachage != chaine_dicts[i]["hachage"]:
            return False
        if i > 0:
            if not b.hachage.startswith("0" * DIFFICULTE):
                return False
            if b.hachage_precedent != blocs[i - 1].hachage:
                return False
    return True


# ---------------------------------------------------------------- Nœud
app = Flask(__name__)
app.json.ensure_ascii = False  # garde les accents dans les réponses JSON
chaine = [genesis()]
voisins = set()


def ma_chaine_valide():
    return chaine_valide([b.vers_dict() for b in chaine])

def diffuser_bloc(bloc):
    for v in voisins:
        try:
            requests.post(v + "/blocs", json=bloc.vers_dict(), timeout=2)
        except requests.RequestException:
            print("Voisin injoignable :", v)


def resoudre_conflits():
    """Remplace ma chaîne par celle d'un voisin si elle est valide et
    plus longue (ou si la mienne est invalide)."""
    global chaine
    ma_valide = chaine_valide([b.vers_dict() for b in chaine])
    for v in list(voisins):
        try:
            r = requests.get(v + "/chaine", timeout=2).json()
        except requests.RequestException:
            continue
        if not chaine_valide(r["chaine"]):
            continue
        if r["longueur"] > len(chaine) or (not ma_valide and r["longueur"] >= len(chaine)):
            chaine = [Bloc.depuis_dict(d) for d in r["chaine"]]
            return True
    return False


@app.route("/role", methods=["GET"])
def donner_role():
    return jsonify({"role": ROLE, "statuts": sorted(DROITS[ROLE]),
                    "adresse": MON_ADRESSE})


@app.route("/noeuds/enregistrer", methods=["POST"])
def enregistrer():
    adresse = request.json["adresse"].rstrip("/")
    if adresse == MON_ADRESSE:
        return jsonify({"erreur": "C'est l'adresse de ce nœud"}), 400
    voisins.add(adresse)
    if not request.json.get("reciproque"):
        # Je me présente aussi au voisin, pour que la connexion soit réciproque
        try:
            requests.post(adresse + "/noeuds/enregistrer",
                          json={"adresse": MON_ADRESSE, "reciproque": True}, timeout=3)
        except requests.RequestException:
            voisins.discard(adresse)
            return jsonify({"erreur": f"{adresse} est injoignable"}), 502
        resoudre_conflits()  # je récupère sa chaîne si elle est plus longue
    return jsonify({"voisins": sorted(voisins)})


@app.route("/noeuds", methods=["GET"])
def lister_noeuds():
    return jsonify({"voisins": sorted(voisins)})


@app.route("/chaine", methods=["GET"])
def donner_chaine():
    return jsonify({"longueur": len(chaine),
                    "chaine": [b.vers_dict() for b in chaine]})


@app.route("/valide", methods=["GET"])
def valide():
    return jsonify({"valide": chaine_valide([b.vers_dict() for b in chaine])})


@app.route("/presences", methods=["POST"])
def ajouter_presence():
    d = request.json  # {"eleve":..., "date":..., "statut":...}
    if not all(k in d for k in ("eleve", "date", "statut")):
        return jsonify({"erreur": "champs requis : eleve, date, statut"}), 400
    if not ma_chaine_valide():
        return jsonify({"erreur": "Ta blockchain est invalide : "
                                  "synchronise-toi (consensus) avant d'ajouter"}), 403
    if d["statut"] not in DROITS[ROLE]:
        return jsonify({"erreur": f"Le rôle '{ROLE}' ne peut pas enregistrer '{d['statut']}'"}), 403
    d["role"] = ROLE  # trace de l'auteur
    bloc = Bloc(len(chaine), d, chaine[-1].hachage)
    bloc.miner()
    chaine.append(bloc)
    diffuser_bloc(bloc)
    return jsonify(bloc.vers_dict()), 201


@app.route("/presences", methods=["GET"])
def etat_actuel():
    etat = {}
    for b in chaine[1:]:
        d = b.donnees
        etat[f'{d["eleve"]}|{d["date"]}'] = d  # le dernier bloc écrase le précédent
    return jsonify(list(etat.values()))


@app.route("/blocs", methods=["POST"])
def recevoir_bloc():
    if not ma_chaine_valide():
        return jsonify({"statut": "refusé",
                        "erreur": "blockchain invalide sur ce nœud"}), 403
    bloc = Bloc.depuis_dict(request.json)
    if bloc.hachage != request.json["hachage"]:
        return jsonify({"erreur": "hash invalide"}), 400
    if (bloc.index == len(chaine)
            and bloc.hachage_precedent == chaine[-1].hachage
            and bloc.hachage.startswith("0" * DIFFICULTE)):
        chaine.append(bloc)
        return jsonify({"statut": "accepté"}), 201
    if bloc.index >= len(chaine):  # je suis en retard ou en désaccord
        resoudre_conflits()
    return jsonify({"statut": "ignoré"}), 200


@app.route("/consensus", methods=["GET"])
def consensus():
    remplacee = resoudre_conflits()
    return jsonify({"chaine_remplacee": remplacee, "longueur": len(chaine)})


@app.route("/triche", methods=["POST"])
def triche():
    """DÉMO UNIQUEMENT : modifie un bloc sans recalculer son hash."""
    i = request.json["index"]
    if i < 1 or i >= len(chaine):
        return jsonify({"erreur": "index invalide"}), 400
    chaine[i].donnees["statut"] = request.json["statut"]
    return jsonify({"message": f"bloc {i} modifié sans recalcul du hash"})


if __name__ == "__main__":
    PORT = int(sys.argv[1])
    ROLE = sys.argv[2]
    MON_ADRESSE = f"http://{ip_locale()}:{PORT}"
    print(f"Nœud '{ROLE}' prêt sur {MON_ADRESSE}")
    app.run(host="0.0.0.0", port=PORT)