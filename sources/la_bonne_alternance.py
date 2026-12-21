import json
import os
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

# Data engineer, études et développement informatique ; Lyon, 50 km.
PARAMETRES = {
    "romes": "M1811,M1805",
    "latitude": 45.764,
    "longitude": 4.836,
    "radius": 50,
}

# L'API renvoie au plus 150 offres par partenaire, sans pagination : au-delà, des offres manquent.
LIMITE_PAR_PARTENAIRE = 150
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
        "intitule": offre["title"],
        "entreprise": lieu_travail.get("name") or lieu_travail.get("legal_name"),
        "lieu": (lieu_travail.get("location") or {}).get("address"),
        "type_contrat": ", ".join(contrat.get("type") or []) or None,
        "date_debut": jour_paris(contrat.get("start")),
        "duree_mois": contrat.get("duration"),
        "teletravail": contrat.get("remote"),
        "niveau_diplome": diplome.get("label"),
        "description": offre.get("description"),
        "competences": ", ".join(offre.get("desired_skills") or []) or None,
        "url": job["apply"]["url"],
        "date_publication": lire_date((offre.get("publication") or {}).get("creation")),
    }


def collecter():
    reponse = appeler(PARAMETRES)
    offres = [convertir(job) for job in reponse["jobs"]]
    alertes = [f"Avertissement de l'API : {a['message']} ({a['code']})" for a in reponse.get("warnings", [])]
    for partenaire, nombre in Counter(o["partenaire"] for o in offres).items():
        if nombre >= LIMITE_PAR_PARTENAIRE:
            alertes.append(
                f"{partenaire} renvoie {nombre} offres, le maximum de l'API : des offres manquent, "
                "il faut resserrer la recherche (codes ROME, rayon)."
            )
    return offres, alertes


if __name__ == "__main__":
    offres, alertes = collecter()
    print(f"{len(offres)} offre(s) renvoyée(s).")
    for offre in offres:
        print(f"- [{offre['partenaire']}] {offre['intitule']} | {offre['entreprise']} | {offre['lieu']} | début {offre['date_debut']}")
    for alerte in alertes:
        print(f"ALERTE : {alerte}")
