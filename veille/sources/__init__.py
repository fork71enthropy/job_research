from veille.sources import jobspy_indeed, la_bonne_alternance

# Sources actives. Chaque module expose NOM et collecter(), qui renvoie
# (offres, alertes) : des dicts dont les clés sont les colonnes de la table offres,
# et des messages à envoyer sur Telegram.
SOURCES = [la_bonne_alternance, jobspy_indeed]
