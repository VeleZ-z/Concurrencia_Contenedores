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

Las capturas posteriores de los modos ingenuo y robustez se numerarán desde 08 cuando se ejecuten esos hitos.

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

## Otras carpetas y corridas

- `safe/h07-*`: corrida Compose de H7 con 200 filas, retardos de 200–600 ms y dos hilos por worker.
- `safe/h05-*` y `safe/h06-*`: corridas anteriores del worker y de los locks.
- `naive/`: resultados de la comparación ingenua; puede permanecer vacía hasta H9.
- `screenshots/`: capturas manuales; puede permanecer vacía hasta que se copien las imágenes reales.

No se recrean capturas con datos editados. Si se pierde la ventana de ejecución, se repite la corrida.
