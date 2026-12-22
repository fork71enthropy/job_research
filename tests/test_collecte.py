import commun
from datetime import date

import psycopg

from veille.etapes import collecte
from veille.config import DATABASE_URL
from veille.sources import la_bonne_alternance

# Conversion d'une offre de l'API (champs du swagger) vers les colonnes de la table.
job = {
    "identifier": {"partner_job_id": "abc123", "id": None, "partner_label": "France Travail"},
    "workplace": {"name": "Énergie Lyon", "legal_name": "ENERGIE LYON SAS", "location": {"address": "10 rue X 69003 Lyon"}},
    "apply": {"url": "https://labonnealternance.apprentissage.beta.gouv.fr/offre/abc123", "recipient_id": None},
    "contract": {"start": "2027-08-31T22:00:00.000Z", "duration": 24, "type": ["Apprentissage", "Professionnalisation"], "remote": "hybrid"},
    "offer": {"title": "Data engineer en alternance", "description": "Pipelines Python.", "desired_skills": ["Rigueur", "SQL"],
              "publication": {"creation": "2026-12-20T10:00:00.000Z", "expiration": None},
              "target_diploma": {"european": "7", "label": "Master, titre ingénieur"}},
}
offre = la_bonne_alternance.convertir({**job, "offer": {**job["offer"], "title": "Data &amp; IA en alternance"}})
assert offre["intitule"] == "Data & IA en alternance"
offre = la_bonne_alternance.convertir(job)
assert offre["partenaire"] == "France Travail" and offre["id_externe"] == "abc123"
assert offre["date_debut"] == date(2027, 9, 1), offre["date_debut"]  # minuit à Paris, pas la veille
assert offre["type_contrat"] == "Apprentissage, Professionnalisation"
assert offre["competences"] == "Rigueur, SQL" and offre["niveau_diplome"] == "Master, titre ingénieur"
assert set(offre) == set(collecte.COLONNES), set(offre) ^ set(collecte.COLONNES)

# Une offre revue ne change que sa date de dernière apparition : statut et score restent.
with psycopg.connect(DATABASE_URL) as connexion:
    connexion.commit = lambda: None
    try:
        offre_base = commun.offre_test(1)
        assert collecte.enregistrer(connexion, [offre_base]) == 1
        connexion.execute(
            "UPDATE offres SET statut = 'postule', score = 30, date_derniere_vue = now() - interval '5 days' "
            "WHERE source = 'test'"
        )
        assert collecte.enregistrer(connexion, [{**offre_base, "intitule": "Titre modifié"}]) == 0
        statut, score, intitule, recente = connexion.execute(
            "SELECT statut, score, intitule, date_derniere_vue > now() - interval '1 minute' FROM offres WHERE source = 'test'"
        ).fetchone()
        assert (statut, score, intitule, recente) == ("postule", 30, "Offre de test 1", True), (statut, score, intitule, recente)
    finally:
        connexion.rollback()

# Filtre de la collecte : informatique ou data seulement (titre, code ROME M18, ou Python/SQL dans le texte).
def avec(**offre):
    return {**job, "offer": {**job["offer"], "rome_codes": [], "description": "", "desired_skills": [], **offre}}


commercial = avec(title="Chargé de développement commercial", rome_codes=["D1407"])
assert not la_bonne_alternance.est_pertinente(commercial)
assert la_bonne_alternance.est_pertinente(avec(title="Chargé d'études", rome_codes=["M1826"]))
assert la_bonne_alternance.est_pertinente(avec(title="Apprenti ingénieur", description="Scripts Python et SQL."))
assert la_bonne_alternance.est_pertinente(avec(title="Développeur web"))

# Alerte quand une source de l'API atteint le plafond de 150 offres (les partenaires comptent ensemble).
autre = {**job, "identifier": {**job["identifier"], "partner_label": "Direct Emploi"}}
la_bonne_alternance.appeler = lambda parametres: {
    "jobs": [job] * 150 + [commercial] * 10 + [autre] * 149, "recruiters": [], "warnings": [{"message": "m", "code": "C"}]}
offres, alertes = la_bonne_alternance.collecter()
assert len(offres) == 299 and len(alertes) == 2, (len(offres), alertes)
print("Collecte : OK")

# Indeed (JobSpy) : NaN de pandas -> None, filtre alternance + informatique/data, stage écarté.
from datetime import date as jour
from veille.sources import filtres, jobspy_indeed

nan = float("nan")
ligne = {"site": "indeed", "id": "in-1", "title": "Alternance développeur Python", "company": "EDF", "location": "Lyon, ARA, France",
         "is_remote": nan, "description": "Contrat d'apprentissage de 24 mois.", "skills": nan,
         "job_url": "https://fr.indeed.com/viewjob?jk=1", "date_posted": jour(2026, 12, 21)}
offre = jobspy_indeed.convertir(ligne)
assert set(offre) == set(collecte.COLONNES), set(offre) ^ set(collecte.COLONNES)
assert offre["teletravail"] is None and offre["competences"] is None and offre["date_publication"].day == 21
assert jobspy_indeed.est_pertinente(ligne)
assert not jobspy_indeed.est_pertinente({**ligne, "title": "Data analyst", "description": "CDI."})
assert not filtres.est_alternance("Stage - Data analyst", "Stage pouvant déboucher sur une alternance.")
assert not filtres.est_alternance("Data scientist", "Algorithmes d'apprentissage automatique.")
assert filtres.est_alternance("Développeur Python", "Poste en apprentissage, rythme 3 semaines / 1 semaine.")

# Indeed muet (blocage) : alerte.
jobspy_indeed.rechercher = lambda terme: []
jobspy_indeed.PAUSE_ENTRE_RECHERCHES = 0
offres, alertes = jobspy_indeed.collecter()
assert offres == [] and any("blocage" in a for a in alertes), alertes
print("Collecte Indeed : OK")
