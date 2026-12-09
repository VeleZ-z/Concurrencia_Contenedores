# Evidencias

Las evidencias se generan con ejecuciones reales y se conservan sin editar sus resultados. Las carpetas se crean con `mkdir -p` antes de escribir; no necesitan archivos marcadores.

## Corrida H8

La corrida segura de H8 se preparó el 2026-12-07 y se ejecutó manualmente el 2026-12-08, con una duración aproximada de cuatro minutos y estos parámetros:

| Parámetro | Valor |
|---|---|
| `WORKER_MODE` | `safe` |
| `SEED_ROWS` | `600` |
| `THREADS_PER_WORKER` | `2` |
| `BATCH_SIZE` | `3` |
| `PROCESS_DELAY_MS_MIN` | `4000` |
| `PROCESS_DELAY_MS_MAX` | `6000` |
| `EMPTY_POLLS_BEFORE_EXIT` | `2` |

Los retardos de 4000–6000 ms solo simularon trabajo y ampliaron la ventana para observar la concurrencia. No se usaron como mecanismo de sincronización.

Comandos utilizados, en terminales separadas:

```bash
mkdir -p evidence/safe/h08 evidence/screenshots
./scripts/collect_evidence.sh evidence/safe/h08
```

```bash
podman compose -p concurrencia up -d --build
```

Después del collector puede repetirse la verificación sin sobrescribir la evidencia de H7:

```bash
RESULTADOS_COPY=evidence/safe/h08/verify-resultados.log \
  ./scripts/verify.sh 2>&1 | tee evidence/safe/h08/verify-final.txt
```

## Archivos de `safe/h08/`

Los nombres con marca `AAAAMMDDThhmmssZ` corresponden a capturas periódicas tomadas aproximadamente cada dos segundos mientras había workers en ejecución.

| Archivo o patrón | Contenido y momento |
|---|---|
| `ps-<UTC>.txt` | Estados e imágenes de los contenedores del proyecto durante la corrida. |
| `stats-<UTC>.txt` | `podman stats --no-stream` de los contenedores activos del proyecto durante la corrida. |
| `input-<UTC>.txt` | Hora UTC y conteo de `input` por estado durante la corrida. |
| `activity-<UTC>.txt` | Actividad, esperas y consultas de conexiones `worker-%` durante la corrida. |
| `capturas-conteo.txt` | Número de iteraciones periódicas completadas. |
| `logs-db.txt`, `logs-init.txt`, `logs-worker-N.txt` | Logs con timestamp de cada contenedor, recogidos al terminar los workers. |
| `logs-combinados.txt` | Logs de `init` y los seis workers, combinados y ordenados por timestamp al finalizar. |
| `verify-sql.txt` | Salida completa de `sql/99_verify.sql` después de terminar los workers. |
| `distribucion-contenedores.txt` | Conteo e intervalos `MIN(date)`/`MAX(date)` por contenedor al finalizar. |
| `resultados.log` | Copia completa de `/shared/resultados.log`, obtenida al finalizar con el volumen en solo lectura. |
| `resultados-wc.txt` | Número de líneas de la copia anterior. |
| `resultados-tail.txt` | Últimas 20 líneas del archivo compartido. |
| `compose-ps.txt` | Estado final de todos los servicios de Compose. |
| `verify-final.txt` | Salida opcional de `verify.sh` repetida después del collector. |
| `verify-resultados.log` | Copia opcional hecha por esa verificación, separada de la evidencia H7. |
| `SHA256SUMS` | Hashes de los archivos generados por el collector; se calcula al final. |

## Capturas manuales de `screenshots/`

Esta carpeta contiene capturas tomadas manualmente durante o después de la corrida indicada. Para H8 se esperan exactamente estos nombres:

| Archivo | Momento y contenido |
|---|---|
| `01_seis_workers_en_ejecucion.png` | Durante la corrida: seis workers `Running`. |
| `02_logs_intercalados.png` | Durante la corrida: logs con varios workers. |
| `03_estados_in_process.png` | Durante la corrida: coexistencia de `pending`, `in_process` y `processed`. |
| `04_podman_stats.png` | Durante la corrida: estadísticas de los contenedores del proyecto. |
| `05_verificacion_final.png` | Al finalizar: verificación 600/600 sin duplicados. |
| `06_distribucion_workers.png` | Al finalizar: distribución e intervalos de los seis workers. |
| `07_archivo_compartido.png` | Al finalizar: líneas completas del archivo seguro. |
| `extra_vista_conjunta.png` | Captura manual adicional con una vista conjunta de la corrida. |

Las capturas 08 y 09 documentan la demo ingenua de H9; la 10 documenta la prueba de fallo de H10.

## Demo ingenua H9: solo demostración, no es la corrida de entrega

La demo ingenua elimina locks a propósito. No se usa en la corrida segura ni en la entrega. Sus parámetros fueron `SEED_ROWS=600`, `BATCH_SIZE=3`, dos hilos por worker y retardos de 200–600 ms; las pausas adicionales del código ingenuo solo ampliaron las carreras.

Resultado real de H9: 600 entradas, 1803 resultados, 540 `input_id` repetidos, 1803 líneas en el archivo, 1497 líneas válidas, 306 mal formadas y 24 con varios workers intercalados. Los seis workers terminaron con código 0. La tabla calculada está en `naive/h09/comparativa.md`.

La secuencia completa, con confirmación explícita antes del borrado, es:

```bash
mkdir -p evidence/naive/h09 evidence/screenshots
podman compose -p concurrencia down
podman volume rm concurrencia_pgdata concurrencia_shared_data
podman compose -p concurrencia \
  -f docker-compose.yml -f docker-compose.naive.yml build init
podman compose -p concurrencia \
  -f docker-compose.yml -f docker-compose.naive.yml up -d --no-build
for n in 1 2 3 4 5 6; do
  podman wait "concurrencia-worker-${n}-1"
done
podman compose -p concurrencia ps -a \
  > evidence/naive/h09/compose-ps.txt 2>&1
```

Los logs por contenedor y las consultas SQL se guardan con los comandos del README principal. La copia del archivo se hace así:

```bash
podman run --rm -v concurrencia_shared_data:/shared:ro \
  --entrypoint cat docker.io/library/alpine:3.20 /shared/resultados.log \
  > evidence/naive/h09/resultados.log
wc -l evidence/naive/h09/resultados.log \
  > evidence/naive/h09/resultados-wc.txt
```

La clasificación de líneas usa el mismo formato de la corrida segura, sin modificar el archivo:

```bash
regex='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z \| worker-[0-9]+/t[0-9]+ \| input=[0-9]+ \| [0-9a-f]{16}$'
grep -cE "$regex" evidence/naive/h09/resultados.log || true
grep -vE "$regex" evidence/naive/h09/resultados.log \
  > evidence/naive/h09/lineas-mal-formadas.txt || true
grep -E 'worker-[0-9]+/t[0-9]+.*worker-[0-9]+/t[0-9]+' \
  evidence/naive/h09/resultados.log \
  > evidence/naive/h09/lineas-intercaladas.txt || true
```

### Archivos de `naive/h09/`

| Archivo | Contenido |
|---|---|
| `compose-ps.txt` | Estado final de los servicios de la demo. |
| `logs-db.txt`, `logs-init.txt`, `logs-worker-N.txt` | Logs con timestamp por contenedor. |
| `estados-input.txt` | Conteo final de `input` por estado. |
| `input-id-repetidos.txt` | Ejemplos de `input_id` con más de un resultado y sus workers. |
| `resultados.log` | Archivo compartido completo, copiado sin editarlo. |
| `resultados-wc.txt` | Número total de líneas. |
| `lineas-mal-formadas.txt` | Líneas que no cumplen la regex segura. |
| `lineas-intercaladas.txt` | Ejemplos con más de un worker en la misma línea. |
| `resumen.txt` | Conteos calculados mediante consultas y análisis del archivo. |
| `comparativa.md` | Tabla segura H8 frente a ingenua H9, con números leídos de ambas evidencias. |

Las capturas manuales presentes son `08_naive_duplicados.png` para los `input_id` repetidos y `09_naive_archivo_corrupto.png` para las líneas intercaladas o mal formadas; ambas fueron revisadas y no muestran secretos. Si una corrida futura no muestra ambos defectos, será inconclusa y deberá repetirse con una nueva confirmación; no se corrigen los datos a mano.

Al cerrar la demo se restaura `.env` a `SEED_ROWS=200` y retardos 200–600 ms, y se ejecuta `podman compose -p concurrencia down` sin `-v`.

## Robustez H10

Las pruebas de H10 usan `WORKER_MODE=safe`, `BATCH_SIZE=3`, dos hilos por worker y 200 filas salvo donde se indique. El `.env` final queda con `SEED_ROWS=200` y retardos de 200–600 ms.

Cada reinicio de volúmenes se hizo con confirmación explícita y borró únicamente `concurrencia_pgdata` y `concurrencia_shared_data`. El primer `down` de cada cierre puede fallar al retirar la red rootless de Podman; se repite el mismo comando y termina bien.

| Archivo | Contenido |
|---|---|
| `up-inicial.txt` | Reinicio limpio y arranque con 200 filas. |
| `reset-verify.txt`, `resultados.log` | `verify.sh` tras el reinicio limpio: 200/200, PASS. |
| `init-primero.txt` | Log del `init` que corrió durante el arranque. |
| `init-idempotencia.txt` | Dos ejecuciones adicionales de `run --rm init`, identidad `uid=1000 gid=1000 groups=[]` y conteos sin duplicar. |
| `down-conserva.txt`, `volumenes-conservados.txt` | `down` sin `-v` y volúmenes que permanecen. |
| `up-reinicio.txt`, `reinicio-verify.txt`, `resultados-reinicio.log` | Nuevo arranque sobre los volúmenes conservados y verificación 200/200. |
| `up-seed37.txt`, `seed-37.txt`, `resultados-seed37.log` | Corrida con `SEED_ROWS=37`: 37/37, PASS. |
| `lote-final-37.txt` | Lotes reclamados: 12 de 3 filas y el último de 1 (`ids=37`). |
| `up-fallo.txt`, `estados-in-process.txt` | Intento 1 de la prueba de fallo. No sirvió: los workers terminaron antes del kill y la captura mostraba contenedores detenidos. |
| `up-fallo-2.txt` | Intento 2. Tampoco sirvió: la captura se tomó durante el arranque y solo mostraba `podman ps`. |
| `up-fallo-3.txt`, `estados-in-process-pausa.txt` | Intento 3: workers pausados con 36 filas `in_process` y 84 `pending`. |
| `estados-in-process-pausa.txt` | Estado congelado usado para la captura válida. |
| `kill-worker.txt` | Evidencia válida: `worker-3` terminó con código 137, quedaron 4 filas huérfanas `in_process` (32, 33, 35, 36), 116 resultados y `99_verify.sql` falló con `input=120 y result=116`. |
| `kill-worker-intento-1.txt` | Salida real del intento 1, conservada para mostrar la falla de coordinación. |
| `resultados-fallo.log` | Copia del archivo compartido después del kill: 116 líneas válidas. |
| `up-final.txt` | Último arranque limpio con 200 filas. |
| `final-verify.txt`, `resultados-final.log` | Corrida final: 200/200, sin duplicados ni pendientes, PASS. |
| `up-revalidacion.txt`, `final-verify-revalidacion.txt`, `resultados-revalidacion.log` | Revalidación con el `verify.sh` corregido: umbral de al menos 5 contenedores con resultados y copia por defecto fuera de `evidence/`; 200/200 PASS. |
| `down-final.txt` | Cierre sin `-v`, configuración final y recursos que permanecen. |
| `SHA256SUMS` | Hashes de los archivos de esta carpeta, para comprobar su integridad. |

La evidencia A–F se generó con la versión anterior de `verify.sh`, que usaba el mensaje “los seis workers terminaron” y exigía al menos 2 contenedores con resultados. La revalidación final se ejecutó con el script corregido: umbral de 5 contenedores y copia por defecto fuera de `evidence/`. `safe/h10/SHA256SUMS` y `naive/h09/SHA256SUMS` permiten comprobar la integridad de esas carpetas; H8 ya tenía el suyo.

La prueba de fallo usó `SEED_ROWS=120` y retardos de 4000–6000 ms para ampliar la ventana. Para que la captura fuera válida se pausaron los seis workers cuando había filas `in_process`, se despausaron y se mató `worker-3` de inmediato. La pausa solo congela el avance; no modifica datos. Las filas huérfanas no se reasignaron ni se corrigieron a mano: el informe las documenta como limitación y deja como mejora futura un proceso que devuelva a `pending` las filas viejas.

Las capturas que se conservan de este hito son `10_worker_kill_in_process.png` (válida, con 36 filas `in_process`) y `10_worker_kill_post_kill_137.png` (complementaria, con `worker-3` en `Exited (137)`). Las tres capturas descartadas (`10_worker_kill_in_process_intento_1.png`, `10_worker_kill_in_process_intento_2.png` y `10_worker_kill_estado_processed_120.png`) se retiraron en el cierre y no forman parte de la entrega. Ninguna de las conservadas muestra secretos.

## Otras carpetas y corridas

- `safe/h10/`: pruebas de robustez de H10 (privilegios de `init`, idempotencia, persistencia, lote incompleto, fallo de un worker y corrida final).
- `safe/h11/`: revalidación 200/200 con build solo en `init` y `pull_policy: never` en los workers.
- `safe/h12/`: comprobaciones de cierre, placeholders, marcadores de captura, ensayo cronometrado desde cero y ensayo continuo del guion de sustentación, ambos con verificación 200/200 PASS.
- `safe/h07-*`: corrida Compose de H7 con 200 filas, retardos de 200–600 ms y dos hilos por worker.
- `safe/h05-*` y `safe/h06-*`: corridas anteriores del worker y de los locks.
- `naive/h09/`: demo ingenua y comparación con la corrida segura.
- `screenshots/`: capturas manuales 01–10 y la vista conjunta de H8.

No se recrean capturas con datos editados. Si se pierde la ventana de ejecución, se repite la corrida.
