import commun  # noqa: F401  (chemin du projet)
from types import SimpleNamespace as NS

from veille.etapes import notation

captured = {}


class FakeMessages:
    def parse(self, **kw):
        captured.update(kw)
        return NS(stop_reason="end_turn", stop_details=None, parsed_output=notes)


client = NS(beta=NS(messages=FakeMessages()))
offre = {"intitule": "Data engineer en alternance", "entreprise": "Énergie Lyon", "lieu": "69003 Lyon",
         "description": "Pipelines Python.", "duree_mois": 24, "date_debut": None}

notes = notation.Notation(metier=5, contrat=3, energie=4, localisation=5, justification="Test.")
score, _ = notation.noter(client, offre)
# Le score est calculé par le script avec les poids, pas par le modèle.
assert score == 3 * 5 + 2 * 3 + 2 * 4 + 5, score
assert notation.SCORE_MAX == 40
assert captured["model"] == notation.MODELE and captured["fallbacks"] == "default"
message = captured["messages"][0]["content"]
assert "Intitulé : Data engineer en alternance" in message and "Date de début" not in message, message
assert not captured["system"].startswith("---"), "le frontmatter de la skill ne doit pas partir au modèle"

notes = notation.Notation(metier=6, contrat=3, energie=4, localisation=5, justification="Test.")
try:
    notation.noter(client, offre)
except ValueError:
    pass
else:
    raise AssertionError("une note hors bornes doit être refusée")
print(f"Notation : OK (score {score}/{notation.SCORE_MAX})")
