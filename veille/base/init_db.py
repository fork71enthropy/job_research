from pathlib import Path

import psycopg

from veille.config import DATABASE_URL

# Crée les tables au premier lancement sur une base vide (Railway). Sans effet ensuite.
if __name__ == "__main__":
    with psycopg.connect(DATABASE_URL) as connexion:
        existe = connexion.execute("SELECT to_regclass('public.offres') IS NOT NULL").fetchone()[0]
        if not existe:
            connexion.execute((Path(__file__).parent / "schema.sql").read_text(encoding="utf-8"))
            print("Base initialisée avec schema.sql.")
