-- Uso manual: psql -v seed_rows=200 -f 02_seed.sql
INSERT INTO input (description)
SELECT 'Registro de prueba ' || numero
FROM generate_series(1, :seed_rows) AS numero
WHERE NOT EXISTS (SELECT 1 FROM input);