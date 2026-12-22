from datetime import datetime, timezone

import psycopg

from veille.config import DATABASE_URL
from veille.sources import SOURCES

COLONNES = [
    "source", "partenaire", "id_externe", "intitule", "entreprise", "lieu", "type_contrat",
    "date_debut", "duree_mois", "teletravail", "niveau_diplome", "description", "competences",
    "url", "date_publication",
]

# Une offre déjà connue ne voit changer que sa date de dernière apparition :
# statut, score et suivi ne sont jamais écrasés par la collecte.
REQUETE_ENREGISTREMENT = f"""
    INSERT INTO offres ({", ".join(COLONNES)}, date_premiere_vue, date_derniere_vue)
    VALUES ({", ".join(f"%({c})s" for c in COLONNES)}, %(date_collecte)s, %(date_collecte)s)
    ON CONFLICT (source, partenaire, id_externe)
    DO UPDATE SET date_derniere_vue = EXCLUDED.date_derniere_vue
    RETURNING (xmax = 0) AS nouvelle
"""


def collecter():
    # Une source en panne n'empêche pas les autres : son erreur devient une alerte.
    offres, alertes = [], []
    for source in SOURCES:
        try:
            offres_source, alertes_source = source.collecter()
        except Exception as erreur:
            alertes.append(f"Source {source.NOM} en échec : {type(erreur).__name__} : {erreur}")
            continue
        offres.extend(offres_source)
        alertes.extend(f"{source.NOM} : {a}" for a in alertes_source)
    return offres, alertes


def enregistrer(connexion, offres):
    date_collecte = datetime.now(timezone.utc)
    nouvelles = 0
    for offre in offres:
        nouvelles += connexion.execute(
            REQUETE_ENREGISTREMENT, {**offre, "date_collecte": date_collecte}
        ).fetchone()[0]
    connexion.commit()
    return nouvelles


if __name__ == "__main__":
    offres, alertes = collecter()
    with psycopg.connect(DATABASE_URL) as connexion:
        nouvelles = enregistrer(connexion, offres)
    print(f"{len(offres)} offre(s) renvoyée(s), {nouvelles} nouvelle(s) en base.")
    for alerte in alertes:
        print(f"ALERTE : {alerte}")
