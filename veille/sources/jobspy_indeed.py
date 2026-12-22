import time
from datetime import datetime
from zoneinfo import ZoneInfo

from jobspy import scrape_jobs

from veille.sources.filtres import est_alternance, informatique_ou_data

# Indeed par la bibliothèque JobSpy (scraping, pas une API). Indeed seulement : LinkedIn est écarté.
NOM = "jobspy"
TERMES = ["alternance data", "alternance python", "alternance développeur", "apprentissage data engineer"]
LIEU = "Lyon"
RAYON_KM = 50
RESULTATS_PAR_TERME = 30
# Une semaine : une offre reste « vue aujourd'hui », donc proposable à l'alerte, tant qu'Indeed la renvoie.
HEURES_MAX = 168
PAUSE_ENTRE_RECHERCHES = 5
FUSEAU = ZoneInfo("Europe/Paris")


def valeur(ligne, cle):
    # pandas met NaN là où Indeed ne donne rien.
    v = ligne.get(cle)
    return None if v is None or v != v else v


def convertir(ligne):
    date = valeur(ligne, "date_posted")
    return {
        "source": NOM,
        "partenaire": ligne["site"],
        "id_externe": ligne["id"],
        "intitule": ligne["title"],
        "entreprise": valeur(ligne, "company"),
        "lieu": valeur(ligne, "location"),
        # Indeed ne donne ni type de contrat d'alternance, ni date de début, ni durée :
        # l'agent les lit dans la description.
        "type_contrat": "Alternance",
        "date_debut": None,
        "duree_mois": None,
        "teletravail": "remote" if valeur(ligne, "is_remote") else None,
        "niveau_diplome": None,
        "description": valeur(ligne, "description"),
        "competences": valeur(ligne, "skills"),
        "url": ligne["job_url"],
        "date_publication": datetime(date.year, date.month, date.day, tzinfo=FUSEAU) if date else None,
    }


def est_pertinente(ligne):
    titre, texte = ligne["title"], valeur(ligne, "description")
    return est_alternance(titre, texte) and informatique_ou_data(titre, texte)


def rechercher(terme):
    resultats = scrape_jobs(
        site_name=["indeed"], search_term=terme, location=LIEU, distance=RAYON_KM,
        results_wanted=RESULTATS_PAR_TERME, country_indeed="France", hours_old=HEURES_MAX, verbose=0,
    )
    return resultats.to_dict("records")


def collecter():
    lignes, echecs = {}, []
    for i, terme in enumerate(TERMES):
        if i:
            time.sleep(PAUSE_ENTRE_RECHERCHES)
        try:
            for ligne in rechercher(terme):
                lignes[ligne["id"]] = ligne
        except Exception as erreur:
            echecs.append(f"« {terme} » : {type(erreur).__name__} : {erreur}")
    alertes = [f"recherche Indeed en échec, {e}" for e in echecs]
    if not lignes:
        alertes.append("Indeed n'a renvoyé aucune offre pour aucune recherche : blocage probable (adresse IP ou changement du site).")
    offres = [convertir(l) for l in lignes.values() if est_pertinente(l)]
    return offres, alertes


if __name__ == "__main__":
    offres, alertes = collecter()
    print(f"{len(offres)} offre(s) d'alternance informatique ou data retenue(s).")
    for offre in offres:
        print(f"- {offre['intitule']} | {offre['entreprise']} | {offre['lieu']} | {offre['date_publication']:%d/%m/%Y}")
    for alerte in alertes:
        print(f"ALERTE : {alerte}")
