import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo

import config  # noqa: F401  (charge le .env)

NOM = "la_bonne_alternance"
URL = "https://api.apprentissage.beta.gouv.fr/api/job/v1/search"

# Toutes les offres à 50 km de Lyon, sans filtre ROME : les offres data et développement sont
# rangées sous des codes ROME très dispersés (M1826, M1872, K2313…), un filtre ROME en rate.
PARAMETRES = {
    "latitude": 45.764,
    "longitude": 4.836,
    "radius": 50,
}

# Filtre de la collecte : seules les offres informatique ou data entrent en base,
# donc seules elles coûtent un appel de notation. La notation fait le tri fin.
TITRE_PERTINENT = re.compile(
    r"\bdata\b|donn[ée]es|python|d[ée]veloppeu|d[ée]veloppement (logiciel|web|informatique|d.applications?|full|back|front)"
    r"|informatique|logiciel|\bsql\b|\betl\b|cloud|devops|\bBI\b|power ?bi|machine learning|intelligence artificielle"
    r"|\bIA\b|syst[èe]mes? d.information",
    re.IGNORECASE,
)
TEXTE_PERTINENT = re.compile(r"python|\bsql\b|\betl\b|data engineer|ing[ée]nieur data|pipelines? de donn[ée]es", re.IGNORECASE)

# L'API renvoie au plus 150 offres par source (La bonne alternance, France Travail, les autres
# partenaires ensemble), sans pagination : au-delà, des offres manquent.
LIMITE_PAR_SOURCE = 150
SOURCES_API = {"offres_emploi_lba": "La bonne alternance", "France Travail": "France Travail"}
ATTENTE_MAX_429 = 120
FUSEAU = ZoneInfo("Europe/Paris")


def appeler(parametres):
    cle = os.environ.get("LBA_API_KEY")
    if not cle:
        raise RuntimeError("LBA_API_KEY absente du .env")
    requete = urllib.request.Request(
        f"{URL}?{urllib.parse.urlencode(parametres)}",
        headers={"Authorization": f"Bearer {cle}", "Accept": "application/json"},
    )
    for essai in range(2):
        try:
            with urllib.request.urlopen(requete, timeout=60) as reponse:
                return json.load(reponse)
        except urllib.error.HTTPError as erreur:
            if erreur.code == 401:
                raise RuntimeError("clé API La bonne alternance refusée (401) : absente, expirée ou révoquée") from None
            if erreur.code == 429 and essai == 0:
                time.sleep(min(int(erreur.headers.get("retry-after") or 60), ATTENTE_MAX_429))
                continue
            raise RuntimeError(f"API La bonne alternance : HTTP {erreur.code} {erreur.read()[:300]!r}") from None


def lire_date(texte):
    return datetime.fromisoformat(texte) if texte else None


def jour_paris(texte):
    # Une date de début à minuit à Paris arrive en UTC la veille à 22 h ou 23 h.
    date = lire_date(texte)
    return date.astimezone(FUSEAU).date() if date else None


def convertir(job):
    identifiant, lieu_travail = job["identifier"], job["workplace"]
    contrat, offre = job["contract"], job["offer"]
    diplome = offre.get("target_diploma") or {}
    return {
        "source": NOM,
        "partenaire": identifiant["partner_label"],
        "id_externe": identifiant["partner_job_id"],
        "intitule": html.unescape(offre["title"]),
        "entreprise": lieu_travail.get("name") or lieu_travail.get("legal_name"),
        "lieu": (lieu_travail.get("location") or {}).get("address"),
        "type_contrat": ", ".join(contrat.get("type") or []) or None,
        "date_debut": jour_paris(contrat.get("start")),
        "duree_mois": contrat.get("duration"),
        "teletravail": contrat.get("remote"),
        "niveau_diplome": diplome.get("label"),
        "description": html.unescape(offre["description"]) if offre.get("description") else None,
        "competences": ", ".join(offre.get("desired_skills") or []) or None,
        "url": job["apply"]["url"],
        "date_publication": lire_date((offre.get("publication") or {}).get("creation")),
    }


def est_pertinente(job):
    offre = job["offer"]
    texte = " ".join([offre.get("description") or "", *(offre.get("desired_skills") or [])])
    return (
        any(code.startswith("M18") for code in offre.get("rome_codes") or [])
        or bool(TITRE_PERTINENT.search(offre["title"]))
        or bool(TEXTE_PERTINENT.search(texte))
    )


def collecter():
    reponse = appeler(PARAMETRES)
    jobs = reponse["jobs"]
    offres = [convertir(job) for job in jobs if est_pertinente(job)]
    alertes = [f"Avertissement de l'API : {a['message']} ({a['code']})" for a in reponse.get("warnings", [])]
    par_source = Counter(SOURCES_API.get(j["identifier"]["partner_label"], "autres partenaires") for j in jobs)
    for source, nombre in par_source.items():
        if nombre >= LIMITE_PAR_SOURCE:
            alertes.append(
                f"{source} renvoie {nombre} offres, le maximum de l'API : des offres manquent, "
                "il faut resserrer la recherche (rayon, départements)."
            )
    return offres, alertes


if __name__ == "__main__":
    offres, alertes = collecter()
    print(f"{len(offres)} offre(s) informatique ou data retenue(s).")
    for offre in offres:
        print(f"- [{offre['partenaire']}] {offre['intitule']} | {offre['entreprise']} | {offre['lieu']} | début {offre['date_debut']}")
    for alerte in alertes:
        print(f"ALERTE : {alerte}")
