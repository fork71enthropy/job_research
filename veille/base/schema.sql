-- nouvelle : collectée ; envoyee : reçue dans l'alerte du jour ;
-- postule : candidature signalée au bot ; ecartee : pas pour moi.
CREATE TYPE statut_offre AS ENUM ('nouvelle', 'envoyee', 'postule', 'ecartee');

-- Aucune ligne n'est jamais supprimée : c'est l'historique des offres vues et des candidatures.
-- Une offre absente d'une collecte garde sa ligne, avec une date_derniere_vue plus ancienne.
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
