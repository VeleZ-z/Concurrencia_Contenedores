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

## Otras carpetas y corridas

- `safe/h07-*`: corrida Compose de H7 con 200 filas, retardos de 200–600 ms y dos hilos por worker.
- `safe/h05-*` y `safe/h06-*`: corridas anteriores del worker y de los locks.
- `naive/`: resultados de la comparación ingenua; puede permanecer vacía hasta H9.
- `screenshots/`: capturas manuales; puede permanecer vacía hasta que se copien las imágenes reales.

No se recrean capturas con datos editados. Si se pierde la ventana de ejecución, se repite la corrida.
