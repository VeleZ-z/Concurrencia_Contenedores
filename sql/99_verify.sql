DO $verify$
DECLARE
  entradas integer;
  resultados integer;
  duplicados integer;
  incompletas integer;
  ids_distintos integer;
BEGIN
  SELECT COUNT(*) INTO entradas FROM input;
  SELECT COUNT(*) INTO resultados FROM result;

  SELECT COUNT(*) INTO duplicados
  FROM (
    SELECT input_id
    FROM result
    GROUP BY input_id
    HAVING COUNT(*) > 1
  ) AS repetidos;

  SELECT COUNT(*) INTO incompletas
  FROM input
  WHERE status <> 'processed';

  SELECT COUNT(DISTINCT id) INTO ids_distintos FROM result;

  IF entradas <> resultados THEN
    RAISE EXCEPTION 'input=% y result=% no coinciden', entradas, resultados;
  END IF;

  IF duplicados <> 0 THEN
    RAISE EXCEPTION 'Hay % input_id duplicados', duplicados;
  END IF;

  IF incompletas <> 0 THEN
    RAISE EXCEPTION 'Hay % filas sin processed', incompletas;
  END IF;

  IF ids_distintos <> resultados THEN
    RAISE EXCEPTION 'Los ids de result no son únicos';
  END IF;

  RAISE NOTICE 'verificación OK';
END
$verify$;

SELECT status, COUNT(*) AS filas
FROM input
GROUP BY status
ORDER BY status;

SELECT worker_identifier, COUNT(*) AS filas
FROM result
GROUP BY worker_identifier
ORDER BY worker_identifier;

SELECT id, input_id, worker_identifier, date
FROM result
ORDER BY id
LIMIT 40;

SELECT COUNT(*) AS resultados,
       COUNT(DISTINCT input_id) AS entradas_distintas
FROM result;

SELECT MIN(id) AS min_id,
       MAX(id) AS max_id,
       COUNT(*) AS filas,
       MAX(id) - MIN(id) + 1 - COUNT(*) AS huecos
FROM result;

SELECT worker_identifier, MIN(date) AS primer_resultado, MAX(date) AS ultimo_resultado
FROM result
GROUP BY worker_identifier
ORDER BY worker_identifier;

SELECT COUNT(DISTINCT split_part(worker_identifier, '/', 1)) AS workers
FROM result;
