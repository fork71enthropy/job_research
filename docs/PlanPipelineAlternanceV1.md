# Pipeline de veille d'offres d'alternance : analyse et plan V1

> Note du 22/12/2026 : le code a depuis été regroupé dans le paquet `veille/` (voir `README.md`). Les chemins cités ci-dessous sont ceux de la V1.

Date : 21 décembre 2026. Statut : version 2, après retours (test local puis Railway, top 5 quotidien, passage en postulé via le bot Telegram).

Cible : alternance en data engineering ou développement Python, rentrée 2027, de préférence dans l'énergie, à Lyon ou dans les environs. Source V1 unique : API La bonne alternance.

---

## 1. Architecture du pipeline news énergie (référence)

Code lu dans `/tmp/pipeline_energy_ref/project` (zip décompressé, zip et PDF intacts).

### Stack et conventions
- Python 3.15 dans `.venv`, dépendances figées dans `requirements.txt`, noms de fichiers, fonctions et colonnes en français, statuts en ASCII (`collecte`, `resume`, `expire`).
- Postgres 18 local dans Docker (port 5433), Postgres sur Railway en production.
- `config.py` charge `.env` avec python-dotenv ; une vraie variable d'environnement (Railway) gagne. Chaque script importe `DATABASE_URL` depuis `config`.
- `init_db.py` applique `schema.sql` seulement si la base est vide (premier lancement sur Railway).
- Tests : scripts simples `tests/test_*.py` (pas de pytest), lancés par `tests/lancer.sh`, base locale requise, Claude et Telegram simulés, données de test supprimées à la fin. Pas de linter.

### Collecte (`collecte.py`)
- Lit le flux RSS (urllib, User-Agent explicite), construit des dicts dont les clés sont les noms de colonnes, insère avec `ON CONFLICT (url) DO NOTHING` : Postgres dédoublonne lui-même.
- Filtre à la collecte (tribunes écartées avant la base, donc avant tout appel payant).
- Deuxième passe `completer_textes()` : télécharge le texte complet, échec écrit dans `erreur`, retenté au passage suivant.

### Base de données (`schema.sql`)
- Table `articles` : `url` UNIQUE, source, titre, contenu, dates de publication et de collecte, `score`, `justification`, `statut` (enum), `nb_tentatives`, `erreur`.
- Tables annexes `publications` (une ligne par article et plateforme) et `jetons_oauth` (X).

### Champ statut
- Enum `statut_article` : `collecte` → `resume` → `publie`, ou `rejete` / `expire`. Règle clé : ne jamais supprimer une ligne publiée ou expirée, sinon la collecte la retrouve et la republie.

### Notation par un agent avec une grille fixe (`notation.py`)
- La skill (`skills/notation-articles-energie/SKILL.md`, en-tête YAML retiré) sert de prompt système.
- L'agent renvoie une note entière 0 à 5 par critère plus une phrase de justification, en sortie structurée (`client.beta.messages.parse` + modèle Pydantic).
- Le score pondéré est calculé par le script (`POIDS`), jamais par le modèle ; notes hors bornes rejetées.
- Modèle `claude-opus-5-5`, effort `low`, repli serveur en cas de refus. Un échec écrit `erreur` et passe à l'article suivant ; la fonction renvoie `(notés, erreurs)` pour l'alerte.
- Principe : « l'agent pour le créatif, le script pour la vérité ».

### Crons (`taches.py`, `configurer_railway.py`)
- Points d'entrée `matin` (collecte + notation), `publication`, `nuit` (ménage).
- Crons Railway en UTC, programmés aux deux heures UTC possibles ; `executer()` ne tourne que si l'heure de Paris correspond (`--forcer` pour contourner).
- Un service cron Railway par tâche, même Dockerfile, réglés par `configurer_railway.py` via `railway api`.

### Alertes Telegram (`telegram.py`)
- `envoyer()` poste sur l'API Bot (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` dans `.env`) et ne lève jamais d'exception (stderr en cas d'échec).
- `alerter()` préfixe ⚠️. Chaque exécution se termine par un heartbeat `💓 … : OK` + compteurs, ou une alerte : pas de message = le cron n'a pas tourné.

### Gestion des erreurs
- Une erreur sur un élément (page, notation) est stockée dans la colonne `erreur` et n'arrête pas le run ; retentée au passage suivant.
- Une exception non prévue dans une tâche : alerte Telegram avec le type d'erreur, puis l'exception remonte (le cron est marqué en échec).
- Erreurs d'API (Claude) : rollback, alerte, rien n'est marqué rejeté.

---

## 2. API La bonne alternance (API Apprentissage)

Lu dans le swagger : `https://api.apprentissage.beta.gouv.fr/api/documentation/json` et les CGU (`/fr/cgu`, v1.0 du 31 mars 2025).

### Authentification
- Clé d'API créée gratuitement sur `https://api.apprentissage.beta.gouv.fr/compte/profil` (inscription par e-mail, ouverte à tous).
- Envoyée dans l'en-tête `Authorization: Bearer <clé>`. Absente, mal formée, expirée ou révoquée : 401. Durée de vie : non documentée.
- Deux types de clé : **Production** et **Sandbox**. Une clé sandbox interroge les données de recette de La bonne alternance, différentes de la production. Pour nous : **clé Production** (lecture seule, aucune habilitation requise).

### Route de recherche d'offres
`GET https://api.apprentissage.beta.gouv.fr/api/job/v1/search`

| Paramètre | Type | Détail |
|---|---|---|
| `romes` | string | Codes ROME séparés par des virgules |
| `latitude`, `longitude` | number | Centre de recherche ; sans eux, toute la France |
| `radius` | number | Rayon en km, 0 à 200, défaut 30 |
| `target_diploma_level` | enum `3` à `7` | Renvoie le niveau demandé **et** les offres sans niveau précisé |
| `rncp` | string | `RNCPxxxx` |
| `departements` | tableau | Numéros de départements (`departements=69&departements=01`) |
| `opco`, `partners_to_exclude` | | Non utilisés en V1 |

Autres routes utiles plus tard : `GET /job/v1/offer/{id}` (détail d'une offre), `GET /geographie/v1/commune/search`.

### Format de réponse
`{ "jobs": [...], "recruiters": [...], "warnings": [{message, code}] }`

- `jobs` : offres, triées par priorité de source (La bonne alternance > France Travail > partenaires), puis distance, puis date de création décroissante. Seules les offres actives sont renvoyées.
- `recruiters` : entreprises sans offre publiée mais susceptibles de recruter (candidatures spontanées). **Ignorés en V1.**
- Champs d'une offre utilisés :
  - `identifier.partner_label` (ex. `offres_emploi_lba`, `France Travail`) et `identifier.partner_job_id` : identifiant unique. `identifier.id` est `null` pour les offres France Travail, donc inutilisable seul.
  - `offer.title`, `offer.description`, `offer.desired_skills`, `offer.publication.creation`, `offer.status` (`Active` / `Filled` / `Cancelled`)
  - `workplace.name`, `workplace.siret`, `workplace.location.address`
  - `contract.type` (tableau `Apprentissage` / `Professionnalisation`), `contract.start`, `contract.duration` (mois), `contract.remote`
  - `apply.url` : URL de redirection vers le formulaire de candidature

### Limites
- **150 offres maximum par source, soit 450 au total**, sans pagination : impossible de tout récupérer pour une recherche large. Il faut donc une recherche ciblée (ROME + Lyon + rayon).
- Recherche : **60 appels/minute par clé**. En-têtes `x-ratelimit-*`, et `retry-after` sur 429.

### Conditions d'usage (CGU)
- Clé strictement confidentielle (art. 5.2) : `.env` uniquement.
- Interdiction de commercialiser les données ou de les transmettre à des tiers hors cadre légal (art. 5.2). Usage personnel : conforme.
- Aucune garantie d'exactitude des données ; compte suspendable en cas de non-respect ; CGU modifiables à tout moment.
- Rien dans les CGU n'interdit de stocker les offres. Spécification sous licence Etalab 2.0.

---

## 3. Plan d'adaptation

### Ce qu'on réutilise tel quel
- `config.py` (seule l'URL par défaut de la base change), `init_db.py` (vérifie la table `offres`), `telegram.py` (seul le libellé de l'alerte change).
- `taches.executer()` : heure de Paris, heartbeat, alerte sur exception.
- Mécanique de `notation.py` : chargement de la skill, sortie structurée, score pondéré calculé par le script, erreur par élément.
- `tests/lancer.sh`, `tests/commun.py`, le principe Docker local + Railway.

### Ce qu'on adapte
| Fichier | Adaptation |
|---|---|
| `collecte.py` | Appelle chaque source déclarée, puis upsert en base (au lieu de RSS + `DO NOTHING`) |
| `notation.py` + skill | Nouvelle grille (section 3.3), lit la description de l'offre |
| `selection.py` → `alerte.py` | Choisit les 5 meilleures offres jamais envoyées et construit le message Telegram |
| `validation.py` → `bot.py` | Lit les messages du bot avec `getUpdates` (même mécanique que la validation du pipeline news) et passe une offre en `postule` |
| `taches.py` | Deux tâches : `quotidien` et `bot` |
| `schema.sql` | Table `offres` (section 3.2) |
| `Dockerfile` | Sans Playwright ni Chromium (image beaucoup plus légère) |
| `configurer_railway.py` | Un seul service cron |
| `requirements.txt` | Garde psycopg, anthropic, python-dotenv, tzdata |

### Ce qu'on supprime
- **Ménage et expiration** : `menage.py`, la tâche `nuit`, le délai de 3 jours, le statut `expire`. Aucune ligne n'est jamais supprimée ni expirée.
- **Publication et X** : `publication.py`, `jeton_x.py`, `autoriser_x.py`, `transferer_jeton_x.py`, tables `publications` et `jetons_oauth`, `docs/AccesApiMetaEtX.md`.
- **Titre et affiche** : `resume.py`, `verification.py`, `relecture.py`, `affiche.py`, `templates/`, `assets/`, `affiches/`, les skills titre et relecture.
- **Texte complet** : `completer_textes()` et BeautifulSoup, la description vient directement de l'API.

### Architecture pour ajouter des sources plus tard
Dossier `sources/` : un module par source, chacun expose `collecter()` qui renvoie une liste de dicts dont les clés sont les colonnes de `offres` (même convention que le pipeline news). `sources/__init__.py` liste les sources actives. Ajouter France Travail ou JobSpy = un nouveau module + une ligne dans la liste ; collecte, base, notation et alerte ne changent pas.

### 3.1 Requête de collecte V1
Un seul appel par jour (très loin des 60/min) :
- `romes` : codes ROME du data engineering et du développement informatique. Proposition **M1811** (data engineer) et **M1805** (études et développement informatique), **à vérifier** sur l'API avant de figer.
- Centre Lyon : `latitude=45.764`, `longitude=4.836`, `radius=50` km.
- Pas de `target_diploma_level` en V1 : le filtre est large de toute façon (il garde les offres sans niveau), la notation tranche.
- `warnings` non vide : alerte Telegram. Une source qui atteint 150 offres : alerte (risque d'offres manquées, resserrer la recherche).

### 3.2 Schéma de la table `offres`

```sql
CREATE TYPE statut_offre AS ENUM ('nouvelle', 'envoyee', 'postule', 'ecartee');

CREATE TABLE IF NOT EXISTS offres (
    id                 SERIAL PRIMARY KEY,
    source             TEXT NOT NULL,
    partenaire         TEXT NOT NULL,
    id_externe         TEXT NOT NULL,
    intitule           TEXT NOT NULL,
    entreprise         TEXT,
    lieu               TEXT,
    type_contrat       TEXT,
    date_debut         DATE,
    duree_mois         INTEGER,
    teletravail        TEXT,
    niveau_diplome     TEXT,
    description        TEXT,
    competences        TEXT,
    url                TEXT NOT NULL,
    date_publication   TIMESTAMPTZ,
    date_premiere_vue  TIMESTAMPTZ NOT NULL DEFAULT now(),
    date_derniere_vue  TIMESTAMPTZ NOT NULL DEFAULT now(),
    score              INTEGER,
    justification      TEXT,
    statut             statut_offre NOT NULL DEFAULT 'nouvelle',
    date_statut        TIMESTAMPTZ NOT NULL DEFAULT now(),
    date_envoi         TIMESTAMPTZ,
    erreur             TEXT,
    UNIQUE (source, partenaire, id_externe)
);
```

| Colonne | Rôle |
|---|---|
| `source` | Source de collecte : `la_bonne_alternance` (plus tard `france_travail`, `jobspy`) |
| `partenaire`, `id_externe` | `identifier.partner_label` et `identifier.partner_job_id` ; avec `source`, clé de dédoublonnage |
| `entreprise`, `lieu` | `workplace.name`, `workplace.location.address` |
| `type_contrat` | `contract.type` joint (« Apprentissage, Professionnalisation ») |
| `date_debut`, `duree_mois` | `contract.start`, `contract.duration` |
| `teletravail` | `contract.remote` (`onsite`, `remote`, `hybrid`), utile au critère localisation |
| `niveau_diplome` | `offer.target_diploma.label` |
| `description`, `competences` | `offer.description` et `offer.desired_skills` joints : ce que lit l'agent |
| `url` | `apply.url` |
| `date_publication` | `offer.publication.creation` |
| `date_premiere_vue` / `date_derniere_vue` | Première et dernière apparition dans l'API |
| `statut` | Mon suivi : `nouvelle` (collectée), `envoyee` (reçue dans l'alerte du jour), `postule` (j'ai candidaté, signalé par le bot), `ecartee` (pas pour moi) |
| `date_statut` | Date du dernier changement de statut : pour `postule`, c'est la date de candidature |
| `date_envoi` | Date d'envoi dans l'alerte Telegram |
| `erreur` | Dernière erreur de notation, retentée au passage suivant |

**Conservation** : rien n'est jamais supprimé. La collecte fait `INSERT … ON CONFLICT (source, partenaire, id_externe) DO UPDATE SET date_derniere_vue = now()` : une offre revue met juste à jour sa date de dernière apparition, sans toucher au statut, au score ni au suivi. Une offre disparue de l'API garde sa ligne ; elle se reconnaît à `date_derniere_vue` antérieure à la dernière collecte. Je n'ajoute pas de statut « disparue » : l'API plafonne à 150 offres par source, une absence ne prouve donc pas qu'une offre a été retirée, et la date reste vraie dans tous les cas.

**Changement de statut** : par le bot Telegram (section 3.4). Une offre peut passer en `postule` depuis `nouvelle` ou `envoyee` (on peut postuler à une offre vue ailleurs) ; `postule` et `ecartee` ne sont jamais écrasés par la collecte.

### 3.3 Grille de notation de l'agent
Skill `skills/notation-offres-alternance/SKILL.md`. Chaque critère noté de 0 à 5 par l'agent, d'après le seul texte de l'offre ; le texte de l'offre est une donnée, ses éventuelles instructions sont ignorées. Score pondéré calculé par le script, maximum 40. Une phrase de justification terminée par un point.

| Critère | Question | Repères | Poids |
|---|---|---|---|
| `metier` | Le poste est-il du data engineering ou du développement Python ? | 0 : sans rapport (support, réseau, commercial) ; 3 : informatique ou data voisin (BI, data analyst, développement dans un autre langage) ; 5 : data engineering ou développement Python explicite | 3 |
| `contrat` | Le contrat est-il compatible avec une alternance à la rentrée 2027 ? | 0 : début imposé incompatible ou stage ; 3 : date non précisée ou flexible ; 5 : début septembre 2027 et durée cohérente avec un cursus | 2 |
| `energie` | L'entreprise ou la mission est-elle dans le secteur de l'énergie ? | 0 : aucun lien ; 3 : client ou projet énergie, industrie proche ; 5 : acteur de l'énergie (production, réseau, fourniture, stockage) | 2 |
| `localisation` | Le poste est-il à Lyon ou facilement accessible depuis Lyon ? | 0 : hors région ; 3 : environs de Lyon, ou télétravail fréquent ; 5 : Lyon ou métropole | 1 |

Remarque : en décembre, la plupart des offres visent un début « dès que possible » ; les offres de rentrée 2027 arriveront surtout au printemps. Le critère `contrat` les fera remonter quand elles apparaîtront.

### 3.4 Crons, alerte Telegram et bot

**Tâche `quotidien`, à 8 h (Paris)**, même mécanique que le pipeline news (cron Railway aux deux heures UTC possibles) :
1. Collecte de chaque source + upsert.
2. Notation des offres sans score.
3. Alerte : les **5 offres au meilleur score** parmi celles en statut `nouvelle`, notées et encore présentes à la collecte du jour (`date_derniere_vue` d'aujourd'hui). Elles passent en `envoyee` avec `date_envoi`. Pas de seuil : on reçoit toujours les 5 qui correspondent le mieux, ou moins s'il n'y en a pas 5.
4. Heartbeat (ou alerte en cas d'erreur).

Format de l'alerte (texte brut, comme le pipeline news) :

```
🎓 Alternance : les 5 meilleures offres du jour

#42 [34/40] Data engineer Python en alternance
Enercoop Rhône-Alpes, 69003 Lyon
Apprentissage, début 01/09/2027, 24 mois
Pipeline de données Python dans une coopérative d'énergie, début à la rentrée 2027.
https://labonnealternance.apprentissage.beta.gouv.fr/...

#57 [27/40] Développeur Python en alternance
...

Pour signaler une candidature, envoie le numéro de l'offre (ex. 42).
```

Le numéro `#42` est l'`id` de la table `offres` (court, facile à taper).

**Tâche `bot`, toutes les 10 minutes** : lit les messages reçus par le bot avec `getUpdates` (Telegram garde les messages non lus 24 h ; l'`offset` les acquitte, donc rien à stocker en base) :
- `42` : l'offre 42 passe en `postule`, `date_statut = now()`, réponse `✅ #42 passée en postulé : Data engineer Python en alternance, Enercoop Rhône-Alpes.`
- `ecarte 42` : l'offre passe en `ecartee`, même confirmation.
- Numéro inconnu ou message incompris : réponse qui l'explique, rien ne change.
- Messages d'un autre chat que `TELEGRAM_CHAT_ID` : ignorés.
- Pas de heartbeat pour cette tâche (un message toutes les 10 minutes serait du bruit) : seulement une alerte si elle plante.

Pourquoi un cron toutes les 10 minutes plutôt qu'un bot allumé en permanence : même modèle que les autres tâches Railway (un conteneur qui démarre, traite, s'arrête), aucun processus à surveiller ; la confirmation arrive en 10 minutes au plus. Le bot ne doit pas avoir de webhook (sinon `getUpdates` ne reçoit rien), comme dans le pipeline news.

Heartbeat de la tâche quotidienne : `💓 Veille alternance : OK. 3 nouvelle(s) offre(s) sur 41 renvoyées, 3 notée(s), 5 envoyée(s).`

Alertes d'erreur (préfixe ⚠️ Veille alternance) : clé refusée (401), quota dépassé (429 après une attente de `retry-after`), API injoignable, `warnings` non vides, source à 150 offres, échecs de notation, plantage d'une tâche.

### 3.5 Arborescence

```
job_research/
├── .env.example          modèle sans valeurs (LBA_API_KEY, ANTHROPIC_API_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, DATABASE_URL)
├── .gitignore            .env, .venv/, __pycache__/, pipeline_energy.zip, PipelineNewsEnergie.pdf
├── CLAUDE.md
├── README.md
├── Dockerfile
├── requirements.txt
├── schema.sql
├── config.py
├── init_db.py
├── sources/
│   ├── __init__.py       liste des sources actives
│   └── la_bonne_alternance.py
├── collecte.py
├── notation.py
├── alerte.py
├── bot.py
├── telegram.py
├── taches.py
├── configurer_railway.py
├── skills/
│   └── notation-offres-alternance/
│       └── SKILL.md
└── tests/
    ├── commun.py
    ├── lancer.sh
    ├── test_collecte.py   conversion d'une réponse API, upsert qui garde statut et score
    ├── test_notation.py
    ├── test_alerte.py     top 5, pas de double envoi, offres disparues exclues
    └── test_bot.py        numéro → postule, ecarte, numéro inconnu, autre chat ignoré
```

Base locale : conteneur Docker séparé `alternance_db` sur le port 5434, base `alternance`. Bot Telegram séparé (nouveau token), comme le pipeline news l'avait fait pour le bot des dépenses.

### 3.6 Ordre de construction (après validation)

**Phase 1, en local (tout doit marcher avant Railway)**
1. `git init` dans ce dossier, `.gitignore` (avec `.env`) et `.env.example` dans le premier commit.
2. Création de la clé Production sur le compte API et d'un nouveau bot Telegram ; valeurs dans `.env`.
3. `schema.sql`, `config.py`, `init_db.py`, base Docker locale `alternance_db` (port 5434).
4. `sources/la_bonne_alternance.py` + `collecte.py` : première mission, afficher les offres renvoyées pour Lyon et vérifier les codes ROME.
5. Skill + `notation.py`.
6. `alerte.py`, `telegram.py`, `bot.py`, `taches.py`, tests.
7. Essai réel complet : `python taches.py quotidien --forcer` (alerte reçue), envoi d'un numéro au bot, `python taches.py bot` (statut `postule` en base, confirmation reçue). Relancer `quotidien` le lendemain pour vérifier qu'aucune offre n'est renvoyée et que `postule` est conservé.

**Phase 2, Railway**
8. Nouveau projet Railway avec son Postgres, `Dockerfile`, `configurer_railway.py` (services `quotidien` et `bot`), variables d'environnement.
9. Une fois Railway en place, ne plus lancer la tâche `bot` en local : deux lecteurs `getUpdates` se voleraient les messages.
10. `CLAUDE.md`.

---

## 4. Décisions

| Point | Décision |
|---|---|
| Hébergement | Railway, après une phase complète en local |
| Alerte | Les 5 meilleures offres du jour, sans seuil, à 8 h |
| Candidature | Envoi du numéro de l'offre au bot → statut `postule` |
| Recherche | Toutes les offres à 50 km de Lyon sans filtre ROME (M1811 et M1805 ne renvoyaient aucune offre, les offres data ont des codes dispersés), puis filtre informatique ou data par mots-clés à la collecte |
| Grille | Poids 3 / 2 / 2 / 1, maximum 40 |
| Zip et PDF de référence | Hors du dépôt (`.gitignore`) |
| Dépôt imbriqué | `git init` ici ; ajouter `job_research/` au `.gitignore` du dépôt parent `personnal_projects` |
