# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Daily watch of apprenticeship (alternance) job offers: collect offers from an API, score them with an AI agent against a fixed grid, send the 5 best of the day to a Telegram bot, and let the user mark an offer as applied by sending its number to the bot. Target: data engineering or Python development, start in September 2027, energy sector preferred, Lyon area. The design and its decisions are in `docs/PlanPipelineAlternanceV1.md` (French; its file paths are the V1 flat layout). It reuses the architecture and conventions of the user's energy news pipeline (reference copy: `pipeline_energy.zip` and `PipelineNewsEnergie.pdf`, both gitignored, never modify them).

Sources: the La bonne alternance API, and **Indeed through JobSpy** (added 2026-12-21). **Never add LinkedIn** (user decision: too risky; its terms forbid scraping and it blocks fast). France Travail may come later as a new module in `veille/sources/`. Keep it simple: nothing the pipeline does not need.

**Data retention: never delete a row.** The table is the history of every offer seen and every application. An offer missing from a collection keeps its row (its `date_derniere_vue` stays older). There is no expiry or cleanup job; do not add one.

## Commands

Python 3.15 in `.venv` (`python3.15 -m venv .venv && .venv/bin/pip install -r requirements.txt`). Secrets in `.env` (gitignored, template `.env.example`): `LBA_API_KEY`, `ANTHROPIC_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`. Never ask the user to paste a key into the conversation.

Local Postgres 18 in Docker on port **5434** (5433 is the news pipeline's container, 5432 a system cluster). `docker-compose` is broken on this machine, use plain `docker`:

```bash
# first time: creates the DB and runs schema.sql (only when the volume is empty)
docker run -d --name alternance_db \
  -e POSTGRES_USER=pipeline -e POSTGRES_PASSWORD=pipeline -e POSTGRES_DB=alternance \
  -p 5434:5432 -v alternance_pgdata:/var/lib/postgresql \
  -v "$PWD/veille/base/schema.sql:/docker-entrypoint-initdb.d/schema.sql:ro" postgres:18
docker start alternance_db                                   # later runs
docker exec -it alternance_db psql -U pipeline -d alternance

.venv/bin/python -m veille.sources.la_bonne_alternance  # call the API and print the offers (no DB)
.venv/bin/python -m veille.etapes.collecte   # collect every source and upsert into offres
.venv/bin/python -m veille.etapes.notation   # score every offer with no score (calls the Claude API)
.venv/bin/python -m veille.etapes.alerte     # preview the 5-offer alert (no send, no status change)
.venv/bin/python -m veille.telegram.client   # send a test message to the bot
.venv/bin/python -m veille.telegram.bot      # read the bot's messages once and apply them
.venv/bin/python -m veille.taches quotidien|bot [--forcer]  # cron entry points
tests/lancer.sh                              # all tests; one: .venv/bin/python tests/test_bot.py
```

To change the schema locally: edit `veille/base/schema.sql`, then `docker rm -f alternance_db && docker volume rm alternance_pgdata` and rerun the first-time command (wipes the data).

Tests are plain scripts (no pytest, no linter), `tests/commun.py` sets the project path and builds fake offers (`source = 'test'`, URLs under `https://test.invalid/`). They need the local DB, stub Claude, Telegram, the La bonne alternance API and Indeed (`jobspy_indeed.rechercher` is replaced, so no test scrapes), and run inside a transaction that is rolled back (`connexion.commit` is replaced by a no-op), so real rows are never touched. Test rows in `test_alerte.py` get scores above 40 so they outrank real offers of the day.

## Architecture

Layout: all code is the package `veille/` (absolute imports `from veille.x import y`, modules run with `python -m` from the repo root, which the Dockerfile's `WORKDIR /app` and `tests/commun.py` provide): `config.py`, `taches.py`, `base/` (schema, init), `sources/`, `etapes/` (collecte, notation, alerte), `telegram/` (`client.py`, `bot.py`). `skills/` stays at the root (`notation.py` finds it with `parents[2]`), `config.py` loads the root `.env` by explicit path. `deploiement/configurer_railway.py`, docs in `docs/`.

- `config.py` loads `.env`; real environment variables win (Railway). `DATABASE_URL` defaults to the local container. Every script imports `veille.config` (directly or through `veille.telegram.client`) before reading a secret.
- **Sources** (`veille/sources/`): one module per source with `NOM` and `collecter()` returning `(offres, alertes)`: dicts keyed by the `offres` column names (`collecte.COLONNES`) and messages for Telegram. `veille/sources/__init__.py` lists the active ones. `collecte.collecter()` turns a failing source into an alert so the others still run.
- **La bonne alternance** (`veille/sources/la_bonne_alternance.py`): `GET https://api.apprentissage.beta.gouv.fr/api/job/v1/search`, header `Authorization: Bearer <LBA_API_KEY>` (a **Production** key: a Sandbox key reads staging data). Search: every offer within 50 km of Lyon, **no ROME filter** (checked on 2026-12-21: IT and data offers carry scattered ROME codes such as M1826, M1872, K2313, so `romes=M1805,M1811` returned 0 offers around Lyon while the area held ~285 offers in all). `est_pertinente()` then keeps only IT or data offers (ROME starting with M18, keywords in the title, or Python/SQL/ETL in the text), like the news pipeline filtered opinion pieces at collection: the rest never reaches the DB or costs a scoring call. Titles and descriptions are HTML-unescaped (`&amp;`). Only `jobs` is used (`recruiters` are companies without an offer). The API returns at most 150 offers per source (La bonne alternance, France Travail, all other partners together) with no pagination, so a source hitting 150 raises an alert (narrow the radius or split by department). Duplicates across partners are common (same offer from EDF and Direct Emploi): they are separate rows. Rate limit 60 calls/min: one call a day; a 429 waits `retry-after` once. 401 means a bad key. Dedup key is `(source, partenaire, id_externe)` = `identifier.partner_label` + `identifier.partner_job_id`, because `identifier.id` is null for France Travail offers. Dates come in UTC: `date_debut` is converted to the Paris day. Swagger: `https://api.apprentissage.beta.gouv.fr/api/documentation/json`. Terms: keep the key secret, do not resell or pass on the data.
- **Indeed** (`veille/sources/jobspy_indeed.py`, `python-jobspy`): scraping, not an API. Indeed only (`site_name=["indeed"]`). A few search terms (`TERMES`) around Lyon, 50 km, `country_indeed="France"`, offers from the last 7 days (`HEURES_MAX`, so an offer stays "seen today" and can be proposed for a week), 5 s between searches. Indeed also returns permanent jobs and internships, so `filtres.est_alternance()` is required on top of `informatique_ou_data()` (shared filters in `veille/sources/filtres.py`; plain "apprentissage" does not count, it matches "apprentissage automatique", and an internship title is rejected even if its text mentions alternance). Indeed gives no contract start or duration: `type_contrat` is set to `Alternance`, the agent reads the rest in the description. pandas NaN become None (`valeur()`). Every search empty means a likely block (datacenter IP): that raises an alert, the other source still runs. Run alone with `.venv/bin/python -m veille.sources.jobspy_indeed`.
- **Collection** (`collecte.enregistrer`): `INSERT … ON CONFLICT … DO UPDATE SET date_derniere_vue` only, so a known offer never gets its status, score or tracking overwritten. `RETURNING (xmax = 0)` counts new rows. One timestamp per run.
- **Status** (enum `statut_offre`, ASCII): `nouvelle` (collected) → `envoyee` (sent in the daily alert) → `postule` (user sent its number to the bot) or `ecartee` (`ecarte 42`). `date_statut` records the last change (application date for `postule`), `date_envoi` the alert date.
- **Scoring** (`veille/etapes/notation.py`), same mechanics as the news pipeline: skill `skills/notation-offres-alternance/SKILL.md` (frontmatter stripped, body as system prompt), structured output with `client.beta.messages.parse` and the Pydantic `Notation` model, model `claude-opus-5-5`, effort `low`, server-side refusal fallback. The model gives 0-5 per criterion; the script computes the weighted score (`POIDS`: metier 3, contrat 2, energie 2, localisation 1, max 40) and rejects out-of-range marks. Every offer with `score IS NULL` is scored; a failure goes to `erreur` and is retried next run. One paid call per new offer.
- **Alert** (`veille/etapes/alerte.py`): the 5 best `nouvelle` scored offers seen at today's collection (`date_derniere_vue` since midnight Paris), no score threshold. Cross-source duplicates (same offer from La bonne alternance, Indeed, Direct Emploi… under other ids) are recognised by `cle_doublon()` (company + title, lowercased, accents and H/F mention removed): an offer whose key matches an already sent, applied or rejected offer, or a better one of the same day, is skipped and stays `nouvelle`. Each duplicate still costs one scoring call. Plain-text Telegram message with `#id`, score, company, place, contract, justification, apply URL. Offers become `envoyee` only if the send succeeded (otherwise it raises, and the task alerts).
- **Bot** (`veille/telegram/bot.py`): `getUpdates` without long polling, messages from another chat than `TELEGRAM_CHAT_ID` ignored, replies to each message, then acknowledges with `offset = last + 1` only after processing (a crash means the messages are read again; applying a status twice is harmless). Telegram keeps unread updates 24 h. The bot must have no webhook. Only one reader at a time: once Railway runs `bot`, never run it locally.
- **Telegram** (`veille/telegram/client.py`): `envoyer()` never raises (stderr if unconfigured or failing), `alerter()` prefixes ⚠️, `appeler()` is the raw Bot API call that raises (used by the bot); a network error (`OSError`: connection reset, timeout) is retried once after 5 s, an HTTP error is not. A retried `sendMessage` may rarely arrive twice.
- **Crons** (`veille/taches.py`): `quotidien` (collect, score, alert; 8h Paris, ends with a `💓` heartbeat or an alert, so a missing 8h message means it did not run) and `bot` (every 10 min, no heartbeat, alert only on crash). Railway crons are UTC: `quotidien` is scheduled at both possible UTC hours and `executer()` skips unless it is 8h in Paris (`--forcer` bypasses).
- **Railway** (`docs/DeploiementRailway.md`, after everything works locally): one light `Dockerfile` (no Playwright), two cron services configured by `deploiement/configurer_railway.py` through `railway api` (Railway rejects `railway.json` on new projects). The start command is `sh -c 'python -m veille.base.init_db && python -m veille.taches <nom>'`: `init_db` applies `schema.sql` only on an empty DB. A changed start command only applies from the next `railway up`; a changed cron schedule applies at once. Deployed on 2026-12-21 (project `veille-alternance`) and checked end to end with a forced run: since then, never run the bot (`veille.telegram.bot` or `veille.taches bot`) locally.

## Conventions

French names for files, functions, variables and columns, ASCII status labels, short French comments only where the reason is not obvious. Commit messages in French.
