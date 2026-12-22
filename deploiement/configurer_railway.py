import json
import subprocess

# Applique aux services Railway leur réglage de cron (Dockerfile, détecté par son chemin ; commande, horaire, pas de
# redémarrage). Railway refuse les fichiers railway.json sur les nouveaux projets : les
# réglages passent par son API, avec la session de `railway login` et le projet relié au dossier.
# Crons en UTC : `veille/taches.py` ne s'exécute que si l'heure de Paris est la bonne (hiver comme été).

SERVICES = {
    "quotidien": "0 6,7 * * *",
    "bot": "*/10 * * * *",
}

MUTATION = (
    "mutation($s: String!, $e: String, $i: ServiceInstanceUpdateInput!) "
    "{ serviceInstanceUpdate(serviceId: $s, environmentId: $e, input: $i) }"
)


def railway_json(*args):
    sortie = subprocess.run(["railway", *args], capture_output=True, text=True, check=True).stdout
    return json.loads(sortie)


if __name__ == "__main__":
    statut = railway_json("status", "--json")
    environnement = statut["environments"]["edges"][0]["node"]["id"]
    ids = {e["node"]["name"]: e["node"]["id"] for e in statut["services"]["edges"]}
    for nom, cron in SERVICES.items():
        reglages = {
            "dockerfilePath": "Dockerfile",
            "startCommand": f"sh -c 'python -m veille.base.init_db && python -m veille.taches {nom}'",
            "cronSchedule": cron,
            "restartPolicyType": "NEVER",
        }
        resultat = subprocess.run(
            ["railway", "api", MUTATION, "--raw-var", f"s={ids[nom]}", "--raw-var", f"e={environnement}",
             "--var", f"i={json.dumps(reglages)}"],
            capture_output=True, text=True,
        )
        print(f"{nom:12} {'ok' if resultat.returncode == 0 and '\"errors\"' not in resultat.stdout else 'ÉCHEC ' + resultat.stdout[-300:]}")
