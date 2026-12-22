import re

# Filtres de la collecte, communs à toutes les sources : seules les offres retenues entrent
# en base, donc seules elles coûtent un appel de notation. La notation fait le tri fin.
TITRE_PERTINENT = re.compile(
    r"\bdata\b|donn[ée]es|python|d[ée]veloppeu|d[ée]veloppement (logiciel|web|informatique|d.applications?|full|back|front)"
    r"|informatique|logiciel|\bsql\b|\betl\b|cloud|devops|\bBI\b|power ?bi|machine learning|intelligence artificielle"
    r"|\bIA\b|syst[èe]mes? d.information",
    re.IGNORECASE,
)
TEXTE_PERTINENT = re.compile(r"python|\bsql\b|\betl\b|data engineer|ing[ée]nieur data|pipelines? de donn[ée]es", re.IGNORECASE)

# Pour les sources qui ne sont pas réservées à l'alternance (Indeed). « apprentissage » seul ne
# suffit pas (« apprentissage automatique ») ; un intitulé de stage est écarté même si le texte
# évoque l'alternance (« stage, puis alternance possible »).
ALTERNANCE = re.compile(
    r"alternan|\bapprenti(e|s|\(e\))?\b|contrat d.apprentissage|en apprentissage|contrat de professionnalisation",
    re.IGNORECASE,
)
STAGE = re.compile(r"\bstages?\b|stagiaire|\binternship\b|\bintern\b", re.IGNORECASE)


def informatique_ou_data(titre, texte):
    return bool(TITRE_PERTINENT.search(titre or "")) or bool(TEXTE_PERTINENT.search(texte or ""))


def est_alternance(titre, texte):
    if ALTERNANCE.search(titre or ""):
        return True
    return not STAGE.search(titre or "") and bool(ALTERNANCE.search(texte or ""))
