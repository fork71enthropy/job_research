from pathlib import Path

import anthropic
import psycopg
from psycopg.rows import dict_row
from pydantic import BaseModel

from veille.config import DATABASE_URL

MODELE = "claude-opus-5-5"
DOSSIER_SKILL = Path(__file__).resolve().parents[2] / "skills" / "notation-offres-alternance"


def charger_skill(dossier):
    # SKILL.md commence par un en-tête YAML entre deux lignes "---" : on n'envoie que les instructions.
    texte = (dossier / "SKILL.md").read_text(encoding="utf-8")
    _, _, corps = texte.split("---\n", 2)
    return corps.strip()


SKILL = charger_skill(DOSSIER_SKILL)

# Le score final est calculé ici, pas par l'agent : l'agent note, le script compte.
POIDS = {
    "metier": 3,
    "contrat": 2,
    "energie": 2,
    "localisation": 1,
}
SCORE_MAX = 5 * sum(POIDS.values())

CHAMPS = {
    "intitule": "Intitulé",
    "entreprise": "Entreprise",
    "lieu": "Lieu",
    "type_contrat": "Type de contrat",
    "date_debut": "Date de début",
    "duree_mois": "Durée (mois)",
    "teletravail": "Mode de travail",
    "niveau_diplome": "Niveau de diplôme visé",
    "competences": "Compétences demandées",
    "description": "Description",
}


class Notation(BaseModel):
    metier: int
    contrat: int
    energie: int
    localisation: int
    justification: str


def construire_message(offre):
    lignes = [f"{libelle} : {offre[champ]}" for champ, libelle in CHAMPS.items() if offre.get(champ) is not None]
    return "<offre>\n" + "\n".join(lignes) + "\n</offre>"


def noter(client, offre):
    reponse = client.beta.messages.parse(
        model=MODELE,
        max_tokens=4000,
        system=SKILL,
        messages=[{"role": "user", "content": construire_message(offre)}],
        output_config={"effort": "low"},
        output_format=Notation,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if reponse.stop_reason == "refusal":
        raise RuntimeError(f"refus du modèle ({reponse.stop_details.category if reponse.stop_details else 'inconnu'})")
    if reponse.stop_reason == "max_tokens":
        raise RuntimeError("réponse tronquée (max_tokens)")

    notes = reponse.parsed_output
    score = 0
    for critere, poids in POIDS.items():
        note = getattr(notes, critere)
        if not 0 <= note <= 5:
            raise ValueError(f"note hors bornes pour {critere} : {note}")
        score += poids * note
    return score, notes


def noter_offres_en_attente(client=None):
    client = client or anthropic.Anthropic()
    with psycopg.connect(DATABASE_URL) as connexion:
        connexion.row_factory = dict_row
        offres = connexion.execute(
            f"SELECT id, {', '.join(CHAMPS)} FROM offres WHERE score IS NULL ORDER BY date_premiere_vue DESC, id"
        ).fetchall()
        print(f"{len(offres)} offre(s) à noter.\n")

        notees, erreurs = 0, []
        for offre in offres:
            try:
                score, notes = noter(client, offre)
            except (anthropic.APIError, RuntimeError, ValueError) as erreur:
                connexion.execute("UPDATE offres SET erreur = %s WHERE id = %s", (str(erreur), offre["id"]))
                connexion.commit()
                print(f"[ERREUR] #{offre['id']} {offre['intitule']} : {erreur}")
                erreurs.append(f"#{offre['id']} {offre['intitule']} : {erreur}")
                continue

            connexion.execute(
                "UPDATE offres SET score = %s, justification = %s, erreur = NULL WHERE id = %s",
                (score, notes.justification, offre["id"]),
            )
            connexion.commit()
            notees += 1
            detail = " ".join(f"{c}={getattr(notes, c)}" for c in POIDS)
            print(f"[{score:2d}/{SCORE_MAX}] #{offre['id']} {offre['intitule']} ({offre['entreprise']})")
            print(f"        {detail}")
            print(f"        {notes.justification}\n")
    return notees, erreurs


if __name__ == "__main__":
    noter_offres_en_attente()
