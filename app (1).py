import sys
from datetime import date, datetime

import pandas as pd
import requests
import streamlit as st

# Port du nœud local, passé au lancement : streamlit run app.py -- 5001
PORT = sys.argv[1] if len(sys.argv) > 1 else "5001"
URL = f"http://127.0.0.1:{PORT}"

TITRES = {"prof": "Professeur", "scolarite": "Scolarité", "directeur": "Directeur"}

st.set_page_config(page_title="Registre de présence", layout="wide")


def appeler(methode, url, **kwargs):
    try:
        return requests.request(methode, url, timeout=4, **kwargs)
    except requests.RequestException:
        return None


# ------------------------------------------------------------ Nœud local
r = appeler("GET", URL + "/role")
if r is None or not r.ok:
    st.error(f"Le nœud local ({URL}) est injoignable. "
             f"Lance-le d'abord : python noeud.py {PORT} <rôle>")
    st.stop()

info = r.json()
role = info["role"]
statuts = info["statuts"]
titre = TITRES.get(role, role)

st.title("Registre de présence décentralisé")
st.caption(f"Connecté en tant que **{titre}** · nœud local : {info['adresse']}")

# ------------------------------------------------------------ Barre latérale
with st.sidebar:
    st.header(titre)
    st.write(f"Adresse : `{info['adresse']}`")

    st.markdown("**Voisins**")
    voisins = (appeler("GET", URL + "/noeuds").json()["voisins"]
               if appeler("GET", URL + "/noeuds") is not None else [])
    if not voisins:
        st.caption("Aucun voisin connecté.")
    for v in voisins:
        rv = appeler("GET", v + "/role")
        if rv is not None and rv.ok:
            st.write(f"🟢 {TITRES.get(rv.json()['role'], rv.json()['role'])} — `{v}`")
        else:
            st.write(f"🔴 hors ligne — `{v}`")

    st.markdown("**Ajouter un voisin**")
    with st.form("voisin"):
        ip = st.text_input("Adresse IP", placeholder="192.168.1.11")
        port_v = st.text_input("Port", placeholder="5002")
        ajouter = st.form_submit_button("Connecter")
    if ajouter:
        if not ip.strip() or not port_v.strip():
            st.warning("Saisis l'IP et le port.")
        else:
            rep = appeler("POST", URL + "/noeuds/enregistrer",
                          json={"adresse": f"http://{ip.strip()}:{port_v.strip()}"})
            if rep is not None and rep.ok:
                st.success("Voisin connecté et chaîne synchronisée.")
                st.rerun()
            else:
                st.error(rep.json() if rep is not None else "Nœud local injoignable")

    if st.button("Synchroniser (consensus)"):
        rep = appeler("GET", URL + "/consensus")
        if rep is not None:
            st.info(f"Chaîne remplacée : {rep.json()['chaine_remplacee']} "
                    f"(longueur {rep.json()['longueur']})")

    if st.button("Rafraîchir"):
        st.rerun()

onglets = st.tabs(["Enregistrer", "État actuel", "Historique (chaîne)", "Sécurité"])

# ------------------------------------------------------------ Enregistrer
with onglets[0]:
    st.subheader(f"Nouvelle entrée ({titre})")
    with st.form("formulaire"):
        eleve = st.text_input("Élève")
        jour = st.date_input("Date", value=date.today())
        statut = st.selectbox("Statut", statuts)
        envoyer = st.form_submit_button("Enregistrer")
    if envoyer:
        if not eleve.strip():
            st.warning("Saisis le nom de l'élève.")
        else:
            rep = appeler("POST", URL + "/presences",
                          json={"eleve": eleve.strip(), "date": str(jour), "statut": statut})
            if rep is not None and rep.status_code == 201:
                st.success("Bloc créé et diffusé aux autres nœuds.")
            else:
                st.error(rep.json() if rep is not None else "Nœud injoignable")

# ------------------------------------------------------------ État actuel
with onglets[1]:
    st.subheader("État actuel des présences")
    rep = appeler("GET", URL + "/presences")
    if rep is not None and rep.ok and rep.json():
        st.dataframe(pd.DataFrame(rep.json()), use_container_width=True)
    else:
        st.info("Aucune présence enregistrée.")

# ------------------------------------------------------------ Historique
with onglets[2]:
    st.subheader("Chaîne complète (tout l'historique)")
    rep = appeler("GET", URL + "/chaine")
    if rep is not None and rep.ok:
        lignes = []
        for b in rep.json()["chaine"]:
            d = b["donnees"]
            if isinstance(d, dict):
                lignes.append({
                    "bloc": b["index"],
                    "heure": datetime.fromtimestamp(b["horodatage"]).strftime("%H:%M:%S"),
                    "auteur": d["role"], "élève": d["eleve"],
                    "date": d["date"], "statut": d["statut"],
                    "hash": b["hachage"][:10],
                    "hash précédent": b["hachage_precedent"][:10],
                })
            else:
                lignes.append({"bloc": b["index"], "heure": "-", "auteur": "-",
                               "élève": d, "date": "-", "statut": "-",
                               "hash": b["hachage"][:10], "hash précédent": "-"})
        st.dataframe(pd.DataFrame(lignes), use_container_width=True)

# ------------------------------------------------------------ Sécurité
with onglets[3]:
    st.subheader("Vérification et simulation de triche")
    if st.button("Vérifier la validité de la chaîne de ce nœud"):
        rep = appeler("GET", URL + "/valide")
        if rep is not None and rep.json()["valide"]:
            st.success("Chaîne valide ✅")
        else:
            st.error("Chaîne INVALIDE ❌ : un bloc a été modifié")

    st.markdown("**Démo : falsifier un bloc sur ce nœud**")
    col1, col2 = st.columns(2)
    index = col1.number_input("Index du bloc", min_value=1, value=1, step=1)
    faux = col2.text_input("Faux statut", value="présent")
    if st.button("Falsifier"):
        rep = appeler("POST", URL + "/triche", json={"index": int(index), "statut": faux})
        if rep is not None:
            st.warning(rep.json().get("message", rep.json()))
    st.caption("Après la falsification, clique sur « Vérifier », puis sur "
               "« Synchroniser (consensus) » dans la barre latérale pour réparer.")