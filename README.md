# Veille alternance

Pipeline quotidien de veille d'offres d'alternance (data engineering / Python, rentrée 2027, énergie, Lyon) : collecte par l'API La bonne alternance et Indeed (via JobSpy), notation par un agent, les 5 meilleures offres du jour sur Telegram, suivi des candidatures par le bot. Conception : `docs/PlanPipelineAlternanceV1.md`. Commandes : `CLAUDE.md`. Déploiement : `docs/DeploiementRailway.md`.

```
veille/                code du pipeline (paquet Python, lancé avec python -m depuis la racine)
├── config.py          chargement du .env
├── taches.py          points d'entrée des crons : quotidien et bot
├── base/              schema.sql et init_db.py (Postgres)
├── sources/           une source d'offres par module, filtres communs
├── etapes/            collecte, notation, alerte
└── telegram/          client de l'API Bot, bot de suivi des candidatures
skills/                skill de notation (prompt système de l'agent)
tests/                 tests (tests/lancer.sh)
deploiement/           configuration des crons Railway
docs/                  conception et procédure de déploiement
```
