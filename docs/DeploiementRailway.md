# Déploiement sur Railway

À faire seulement quand tout marche en local (voir `CLAUDE.md`). Railway héberge la base Postgres et deux tâches planifiées construites à partir du même code.

| Service | Commande | Cron (UTC) | Heure de Paris |
|---|---|---|---|
| `quotidien` | `python -m veille.taches quotidien` : collecte, notation, alerte des 5 meilleures offres | `0 6,7 * * *` | 8 h |
| `bot` | `python -m veille.taches bot` : lit les numéros envoyés au bot, passe les offres en postulé | `*/10 * * * *` | toutes les 10 min |

`quotidien` est lancé aux deux heures UTC possibles (hiver et été) et `veille/taches.py` ne s'exécute qu'à 8 h, heure de Paris. Chaque exécution de `quotidien` se termine par un heartbeat Telegram ou une alerte : **pas de message à 8 h = la tâche n'a pas tourné**. `bot` n'envoie rien quand tout va bien (sauf ses réponses), seulement une alerte s'il plante.

## Étapes

1. `railway login`, puis dans le dossier du projet `railway init` (nom : `veille-alternance`) et `railway add --database postgres`.
2. `railway add --service quotidien`, `railway add --service bot`, puis `.venv/bin/python deploiement/configurer_railway.py` (Dockerfile, commande `python -m veille.base.init_db` puis `python -m veille.taches <nom>`, cron, jamais de redémarrage). Railway refuse les fichiers `railway.json` sur les nouveaux projets, d'où le script. **Avant le premier `railway up`**, sinon les services démarrent tout de suite comme des programmes ordinaires.
3. Variables partagées (Settings, Shared Variables, Raw Editor), avec les valeurs du `.env`, partagées avec les deux services :
   ```
   LBA_API_KEY=
   ANTHROPIC_API_KEY=
   TELEGRAM_BOT_TOKEN=
   TELEGRAM_CHAT_ID=
   DATABASE_URL=${{Postgres.DATABASE_URL}}
   ```
   Ou sans les afficher : `railway variables --service <nom> --set-from-stdin <CLÉ> --skip-deploys`.
4. `railway up --service quotidien` et `railway up --service bot` (le `.env` n'est pas envoyé : `.dockerignore`).
5. Test : le cron `bot` tourne dans les 10 minutes (il crée les tables au premier passage) ; envoyer un numéro au bot, vérifier la réponse au passage suivant. Le lendemain, vérifier le heartbeat de 8 h.

**Changer la commande ou l'horaire** : `deploiement/configurer_railway.py` modifie le réglage du service, mais une nouvelle commande de démarrage ne vaut qu'à partir du déploiement suivant (`railway up --service <nom> --ci`) ; l'horaire du cron, lui, change tout de suite. Pour tester `quotidien` hors de 8 h (fait le 21/12/2026) : régler la commande sur `python -m veille.taches quotidien --forcer` et le cron quelques minutes plus tard, `railway up`, attendre le passage, puis `deploiement/configurer_railway.py` et `railway up` à nouveau pour revenir à la normale.

**À partir de là, ne lance plus `python -m veille.taches bot` ni `python -m veille.telegram.bot` en local** : deux lecteurs `getUpdates` se voleraient les messages. La base Railway démarre vide (l'historique local ne suit pas).

## En cas de problème

| Symptôme | Cause probable |
|---|---|
| Aucun message à 8 h | Le cron n'a pas tourné : Deployments du service, horaire dans Settings (sinon relancer `deploiement/configurer_railway.py`). |
| « clé API La bonne alternance refusée (401) » | `LBA_API_KEY` absente, ou clé révoquée : en recréer une (type Production) sur le compte API. |
| Le bot ne répond pas | Un autre programme lit les mises à jour du bot (lancement local), ou un webhook est réglé sur le bot (`deleteWebhook`). |
