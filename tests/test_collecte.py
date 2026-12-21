import commun
from datetime import date

import psycopg

import collecte
from config import DATABASE_URL
from sources import la_bonne_alternance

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

# Alerte quand un partenaire atteint le plafond de 150 offres.
la_bonne_alternance.appeler = lambda parametres: {"jobs": [job] * 150, "recruiters": [], "warnings": [{"message": "m", "code": "C"}]}
offres, alertes = la_bonne_alternance.collecter()
assert len(offres) == 150 and len(alertes) == 2, alertes
print("Collecte : OK")
