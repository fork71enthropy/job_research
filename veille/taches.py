import sys
from datetime import datetime
from zoneinfo import ZoneInfo

import psycopg

from veille.etapes.alerte import envoyer_alerte
from veille.telegram.bot import traiter_messages
from veille.etapes.collecte import collecter, enregistrer
from veille.config import DATABASE_URL
from veille.etapes.notation import noter_offres_en_attente
from veille.telegram.client import alerter, envoyer

# Points d'entrée des crons. La tâche quotidienne se termine par un message Telegram :
# un heartbeat si tout va bien, une alerte sinon. Pas de message = la tâche n'a pas tourné.

FUSEAU = ZoneInfo("Europe/Paris")


def quotidien():
    offres, alertes = collecter()
    for message in alertes:
        alerter(message)
    with psycopg.connect(DATABASE_URL) as connexion:
        nouvelles = enregistrer(connexion, offres)
    notees, erreurs_notation = noter_offres_en_attente()
    if erreurs_notation:
        alerter("Notation en échec, offre(s) retentée(s) demain :\n" + "\n".join(erreurs_notation))
    with psycopg.connect(DATABASE_URL) as connexion:
        envoyees = envoyer_alerte(connexion)
    return f"{nouvelles} nouvelle(s) offre(s) sur {len(offres)} renvoyée(s), {notees} notée(s), {envoyees} envoyée(s)."


def bot():
    with psycopg.connect(DATABASE_URL) as connexion:
        traites = traiter_messages(connexion)
    return f"{traites} message(s) traité(s)."


# nom -> (fonction, libellé, heure de Paris où la tâche doit tourner ou None, heartbeat)
TACHES = {
    "quotidien": (quotidien, "Veille alternance", 8, True),
    "bot": (bot, "Bot de suivi", None, False),
}


def executer(nom, forcer=False):
    fonction, libelle, heure, heartbeat = TACHES[nom]
    # Les crons de Railway sont en UTC : ils sont programmés aux deux heures UTC possibles
    # (heure d'hiver et d'été), et seule celle qui tombe à la bonne heure de Paris s'exécute.
    if heure is not None and not forcer and datetime.now(FUSEAU).hour != heure:
        print(f"{libelle} : pas l'heure à Paris ({datetime.now(FUSEAU):%H:%M}), rien à faire.")
        return
    try:
        resume = fonction()
    except Exception as erreur:
        alerter(f"{libelle} : la tâche a planté ({type(erreur).__name__} : {erreur}).")
        raise
    if heartbeat:
        envoyer(f"💓 {libelle} : OK. {resume}")
    print(resume)


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in TACHES:
        sys.exit(f"Usage : python -m veille.taches {{{'|'.join(TACHES)}}} [--forcer]")
    executer(sys.argv[1], forcer="--forcer" in sys.argv[2:])
