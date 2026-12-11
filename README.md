# Concurrencia con contenedores

Laboratorio de Sistemas Operativos. Seis contenedores, con dos hilos cada uno, toman registros de una tabla de PostgreSQL, calculan el SHA-256 de cada uno, guardan el resultado y escriben una línea en un archivo compartido. La idea es que trabajen a la vez sin pisarse: ninguna fila se procesa dos veces y ninguna línea del archivo queda a medio escribir.

También incluimos una variante sin locks para ver qué falla cuando no hay exclusión mutua. Con 600 registros produjo 540 `input_id` repetidos y 306 líneas corruptas de 1803. La versión segura, con los mismos 600, no tuvo ninguno de los dos problemas.

## Cómo funciona

```
db (PostgreSQL 16) ──► init (crea tablas y siembra datos) ──► worker-1 … worker-6
                                                                   │
                                               cada worker: 2 hilos, 1 conexión por hilo
                                                                   │
                                         resultados ──► tabla result + /shared/resultados.log
```

Cada hilo repite este ciclo hasta que no quedan filas pendientes:

1. Reclama un lote: `SELECT ... FOR UPDATE SKIP LOCKED` de hasta 3 filas `pending`, las marca `in_process` en un solo `UPDATE` y confirma. Las filas que otro hilo ya tiene bloqueadas se saltan, no se esperan.
2. Procesa fuera de cualquier transacción: calcula el hash y hace una pausa que simula trabajo. Así no se mantienen locks de base mientras se "trabaja".
3. Guarda el resultado y pasa la fila a `processed` en el mismo commit.
4. Escribe una línea en el archivo compartido, con `threading.Lock`, `flock`, un solo `os.write` y `fsync`. Hace falta el lock de hilos porque `flock` se asocia a la *open file description*, y los hilos de un proceso comparten el descriptor y, con él, esa misma descripción.

El detalle de las dos transacciones y de los tres niveles de lock está en [docs/arquitectura.md](docs/arquitectura.md).

## Requisitos

- Linux con Podman (modo rootless), el comando `podman compose` y Git.
- Lo probamos en Kubuntu (Ubuntu 26.04) con Podman 5.7.0 y Docker Compose v5.8.0 como proveedor de `podman compose`. Con `podman-compose` no lo hemos probado.
- No hace falta `psql` en el host: las consultas usan el cliente de la imagen de Postgres.
- `verify.sh` llama a `podman` directamente, así que no funciona con Docker.

## Ejecución

```bash
git clone https://github.com/VeleZ-z/Concurrencia_Contenedores.git
cd Concurrencia_Contenedores
cp .env.example .env            # cambiar POSTGRES_PASSWORD
systemctl --user enable --now podman.socket

podman compose -p concurrencia build init
podman compose -p concurrencia up -d --no-build
./scripts/verify.sh
```

`verify.sh` espera a que terminen los seis workers y comprueba que:

- `input` y `result` tengan las mismas filas,
- no haya `input_id` repetidos ni filas sin terminar,
- el archivo compartido tenga una línea válida por resultado,
- al menos cinco contenedores distintos hayan escrito resultados,
- la base no esté publicada al host.

Termina con `RESULTADO GENERAL: PASS`, o con el detalle de lo que falló. Con las 200 filas por defecto tarda menos de un minuto.

### Parámetros

Se cambian en `.env` (el ejemplo está en `.env.example`).

| Variable | Por defecto | Qué hace |
|---|---|---|
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | `concurrencia`, `lab_user`, la de ejemplo | credenciales de la base |
| `THREADS_PER_WORKER` | 2 | hilos por contenedor, cada uno con su conexión |
| `BATCH_SIZE` | 3 | filas que reclama cada hilo por vuelta |
| `PROCESS_DELAY_MS_MIN`, `PROCESS_DELAY_MS_MAX` | 200, 600 | pausa simulada por fila, en milisegundos |
| `SEED_ROWS` | 200 | filas que siembra `init` (solo si `input` está vacía) |
| `EMPTY_POLLS_BEFORE_EXIT` | 2 | reclamos vacíos seguidos antes de que un hilo termine |
| `SHARED_DIR`, `SHARED_LOG_FILE` | `/shared`, `resultados.log` | dónde se escribe el archivo compartido |

`WORKER_ID` y `WORKER_MODE` los fija el compose, no hace falta tocarlos.

### Ver qué pasa mientras corre

```bash
# logs de todos los workers
podman compose -p concurrencia logs -f --tail=20

# filas por estado
podman compose -p concurrencia exec -T db sh -c \
  'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT status, count(*) FROM input GROUP BY status ORDER BY status;"'

# reparto de resultados por contenedor
podman compose -p concurrencia exec -T db sh -c \
  'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT split_part(worker_identifier, chr(47), 1) AS contenedor, count(*) FROM result GROUP BY 1 ORDER BY 1;"'

# archivo compartido
podman run --rm -v concurrencia_shared_data:/shared:ro docker.io/library/alpine:3.20 \
  sh -c 'wc -l /shared/resultados.log; tail -n 8 /shared/resultados.log'
```

### Detener y reiniciar

```bash
podman compose -p concurrencia down     # conserva los datos
```

Si el primer `down` falla con `rootless netns: kill network process: permission denied`, se repite el mismo comando. Es un problema de Podman rootless con la red y no afecta a los volúmenes.

Para empezar desde cero también hay que borrar los volúmenes:

```bash
podman volume rm concurrencia_pgdata concurrencia_shared_data
```

## Demos de fallo

Son dos pruebas independientes. **Borran los datos** y no forman parte de la ejecución de entrega.

### Sin locks

Es la misma aplicación, pero con el override `docker-compose.naive.yml`, que reemplaza el worker por una versión sin bloqueos. Hay que reiniciar los datos antes:

```bash
podman compose -p concurrencia down
podman volume rm concurrencia_pgdata concurrencia_shared_data

podman compose -p concurrencia \
  -f docker-compose.yml -f docker-compose.naive.yml build init
podman compose -p concurrencia \
  -f docker-compose.yml -f docker-compose.naive.yml up -d --no-build
```

Cuando terminan los seis workers, `./scripts/verify.sh` devuelve FAIL, que es lo esperado. Para volver a la versión segura se bajan los contenedores, se borran los volúmenes y se repiten los comandos de la sección Ejecución.

### Matar un worker

Con los retardos por defecto todo termina en segundos, así que primero se congelan los seis contenedores para poder mirar el estado y luego se mata uno:

```bash
# 1. congelar los workers (no cambia ningún dato)
podman pause concurrencia-worker-1-1 concurrencia-worker-2-1 \
  concurrencia-worker-3-1 concurrencia-worker-4-1 \
  concurrencia-worker-5-1 concurrencia-worker-6-1

# 2. consultar las filas por estado (comando de "Ver qué pasa mientras corre")

# 3. reanudar y matar worker-3 enseguida
podman unpause concurrencia-worker-1-1 concurrencia-worker-2-1 \
  concurrencia-worker-3-1 concurrencia-worker-4-1 \
  concurrencia-worker-5-1 concurrencia-worker-6-1
podman kill concurrencia-worker-3-1
```

Las filas que worker-3 tenía en `in_process` quedan huérfanas: nadie las reclama y `verify.sh` falla. Es lo esperado.

## Resultados

| | Segura (600 filas) | Sin locks (600 filas) |
|---|---:|---:|
| Filas en `result` | 600 | 1803 |
| `input_id` repetidos | 0 | 540 |
| Líneas válidas en el archivo | 600 | 1497 |
| Líneas mal formadas | 0 | 306 |

El reparto por worker, la prueba con 37 filas y la del worker caído están en el [informe](docs/informe/informe.docx), con sus capturas.

## Limitaciones

- Si un worker muere después de reclamar un lote, esas filas se quedan en `in_process` y no hay recuperación automática. Lo dejamos así a propósito para poder mostrarlo.
- No lo hemos probado en una máquina distinta a la de desarrollo.

## Estructura

| Ruta | Qué hay |
|---|---|
| `app/` | imagen y código Python: `worker.py`, `db.py`, `shared_log.py`, `init_db.py` y `naive_worker.py` (solo para la demo) |
| `sql/` | esquema, datos iniciales y consultas de verificación |
| `scripts/verify.sh` | comprobación de una ejecución completa |
| `docker-compose.yml` | base, inicializador y seis workers |
| `docker-compose.naive.yml` | override para la demo sin locks |
| `docs/arquitectura.md` | transacciones, locks y diagrama |
| `docs/informe/` | informe técnico con las capturas |
