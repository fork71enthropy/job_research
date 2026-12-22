import re
import unicodedata

import psycopg
from psycopg.rows import dict_row

from veille.config import DATABASE_URL
from veille.etapes.notation import SCORE_MAX
from veille.telegram.client import envoyer

NB_OFFRES = 5

# Candidates : offres jamais envoyées, notées, encore en ligne aujourd'hui (vues à la collecte du jour),
# de la meilleure à la moins bonne ; à score égal, la plus récente.
REQUETE_CANDIDATES = """
    SELECT id, intitule, entreprise, lieu, type_contrat, date_debut, duree_mois, url, score, justification
    FROM offres
    WHERE statut = 'nouvelle'
      AND score IS NOT NULL
      AND date_derniere_vue >= date_trunc('day', now() AT TIME ZONE 'Europe/Paris') AT TIME ZONE 'Europe/Paris'
    ORDER BY score DESC, date_publication DESC NULLS LAST, id DESC
"""
REQUETE_DEJA_TRAITEES = "SELECT entreprise, intitule FROM offres WHERE statut <> 'nouvelle'"

MENTION_GENRE = re.compile(r"\(?\b[hf]\s*/\s*[hf]\b\)?", re.IGNORECASE)


def normaliser(texte):
    texte = unicodedata.normalize("NFKD", MENTION_GENRE.sub(" ", texte or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", texte.lower()).strip()


def cle_doublon(offre):
    # La même offre arrive souvent par plusieurs sources ou partenaires (La bonne alternance,
    # Indeed, Direct Emploi…), sous un autre identifiant : on la reconnaît à l'entreprise et à l'intitulé.
    return normaliser(offre["entreprise"]), normaliser(offre["intitule"])


def selectionner(connexion):
    # Les 5 meilleures, sans doublon entre elles ni avec une offre déjà envoyée, postulée ou écartée.
    # Un doublon reste en statut nouvelle et n'est jamais proposé.
    curseur = connexion.cursor(row_factory=dict_row)
    vues = {cle_doublon(o) for o in curseur.execute(REQUETE_DEJA_TRAITEES).fetchall()}
    retenues = []
    for offre in curseur.execute(REQUETE_CANDIDATES).fetchall():
        cle = cle_doublon(offre)
        if cle in vues:
            continue
        vues.add(cle)
        retenues.append(offre)
        if len(retenues) == NB_OFFRES:
            break
    return retenues


def formater_offre(offre):
    contrat = [offre["type_contrat"] or "Contrat non précisé"]
    if offre["date_debut"]:
        contrat.append(f"début {offre['date_debut']:%d/%m/%Y}")
    if offre["duree_mois"]:
        contrat.append(f"{offre['duree_mois']} mois")
    lieu = ", ".join(x for x in (offre["entreprise"], offre["lieu"]) if x) or "Lieu non précisé"
    return "\n".join([
        f"#{offre['id']} [{offre['score']}/{SCORE_MAX}] {offre['intitule']}",
        lieu,
        ", ".join(contrat),
        offre["justification"],
        offre["url"],
    ])


def formater(offres):
    entete = (
        f"🎓 Alternance : les {len(offres)} meilleures offres du jour"
        if len(offres) > 1 else "🎓 Alternance : la meilleure offre du jour"
    )
    pied = "Pour signaler une candidature, envoie le numéro de l'offre (ex. 42). Pour l'écarter : ecarte 42."
    return "\n\n".join([entete, *(formater_offre(o) for o in offres), pied])


def envoyer_alerte(connexion, envoi=envoyer):
    # Les offres ne passent en envoyée que si le message est bien parti.
    offres = selectionner(connexion)
    if not offres:
        return 0
    if not envoi(formater(offres)):
        raise RuntimeError("l'alerte des offres du jour n'a pas pu être envoyée sur Telegram")
    connexion.execute(
        "UPDATE offres SET statut = 'envoyee', date_envoi = now(), date_statut = now() WHERE id = ANY(%s)",
        ([o["id"] for o in offres],),
    )
    connexion.commit()
    return len(offres)


if __name__ == "__main__":
    # Aperçu, sans envoi ni changement de statut.
    with psycopg.connect(DATABASE_URL) as connexion:
        offres = selectionner(connexion)
    print(formater(offres) if offres else "Aucune offre notée et jamais envoyée vue aujourd'hui.")
