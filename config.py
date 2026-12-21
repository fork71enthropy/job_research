import os

from dotenv import load_dotenv

# Charge le fichier .env du projet. Une variable déjà définie dans l'environnement
# (par exemple sur Railway) garde sa valeur.
load_dotenv()

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://pipeline:pipeline@localhost:5434/alternance"
)
