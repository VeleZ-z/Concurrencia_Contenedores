INSERT INTO input (description)
SELECT 'Registro de prueba ' || numero
FROM generate_series(1, :seed_rows) AS numero
WHERE NOT EXISTS (SELECT 1 FROM input);