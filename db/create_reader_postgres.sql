-- Compte en LECTURE SEULE utilisé par l'application.
-- À exécuter en tant qu'administrateur (postgres), après le seed.
-- Mot de passe de TEST uniquement : changez-le pour une vraie base.

CREATE ROLE kpi_reader LOGIN PASSWORD 'changeme';

GRANT CONNECT ON DATABASE kpi_test TO kpi_reader;
GRANT USAGE   ON SCHEMA public     TO kpi_reader;
GRANT SELECT  ON ALL TABLES IN SCHEMA public TO kpi_reader;

-- Les tables créées plus tard (si on relance le seed) seront aussi lisibles.
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO kpi_reader;
