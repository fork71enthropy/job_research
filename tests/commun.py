import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# Les tests se lancent depuis n'importe où : ils travaillent à la racine du projet.
RACINE = Path(__file__).resolve().parents[1]
os.chdir(RACINE)
sys.path.insert(0, str(RACINE))


def offre_test(numero, **valeurs):
    # Offre factice, source « test » : jamais confondue avec une vraie.
    return {
        "source": "test", "partenaire": "test", "id_externe": f"test-{numero}",
        "intitule": f"Offre de test {numero}", "entreprise": "Entreprise test", "lieu": "69003 Lyon",
        "type_contrat": "Apprentissage", "date_debut": None, "duree_mois": 24, "teletravail": None,
        "niveau_diplome": None, "description": "Description test.", "competences": None,
        "url": f"https://test.invalid/{numero}", "date_publication": datetime.now(timezone.utc),
        **valeurs,
    }
