# Evidencias

Cada carpeta conserva lo necesario para revisar una corrida. Las marcas `AAAAMMDDThhmmssZ` corresponden a capturas periódicas tomadas por el collector.

## `safe/h08/` — corrida segura

600 filas, retardos de 4000–6000 ms, dos hilos por worker y lote de 3, con seis workers y `WORKER_MODE=safe`. Conserva un juego de instantáneas del medio de la corrida (`activity-`, `input-`, `ps-` y `stats-` de `20261208T054637Z`), los logs combinados, `verify-sql.txt`, `verify-final.txt` (600/600 PASS), `distribucion-contenedores.txt`, `compose-ps.txt` y `resultados-tail.txt`.

## `safe/h10/` — pruebas de robustez

Corridas con lote de 3 y dos hilos: 200 filas en la corrida final, 120 en la prueba de fallo y 37 en el lote incompleto. Conserva `final-verify.txt` (200/200 PASS), `seed-37.txt` (37/37 PASS), `init-idempotencia.txt` (dos ejecuciones sin duplicar) y `kill-worker.txt` (`worker-3` con código 137, 4 filas `in_process` y la verificación en FAIL esperado).

## `naive/h09/` — demo ingenua

600 filas, retardos de 200–600 ms, dos hilos por worker y lote de 3, sin locks a propósito. Conserva el archivo completo, `comparativa.md`, `resumen.txt`, los `input_id` repetidos y las líneas mal formadas o intercaladas.

## `screenshots/`

Capturas manuales 01–10 y `extra_vista_conjunta.png`: seis workers en ejecución, logs intercalados, estados `in_process`, stats, verificación, distribución por worker, archivo compartido y el kill de `worker-3`.

Las salidas son de ejecuciones reales y no se editaron.
