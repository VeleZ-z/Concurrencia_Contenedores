# Concurrencia con contenedores

Laboratorio de Sistemas Operativos. Seis contenedores (cada uno con dos hilos) sacan registros de una tabla de PostgreSQL, calculan un SHA-256 de cada uno, guardan el resultado y lo anotan en un archivo compartido. La gracia es que lo hacen todos a la vez sin pisarse: ni filas procesadas dos veces ni líneas del archivo a medio escribir.

El repo tiene también una ejecución sin locks, para ver qué se rompe cuando se hace mal. En una ejecución con 600 registros produjo 540 `input_id` repetidos y 306 líneas corruptas de 1803. La versión segura, con los mismos 600, terminó sin ninguno de los dos problemas.

## Cómo funciona

```
db (PostgreSQL 16) ──► init (crea tablas, siembra datos) ──► worker-1 … worker-6
                                                                  │
                                              cada worker: 2 hilos, 1 conexión por hilo
                                                                  │
                                        resultados ──► tabla result + /shared/resultados.log
```

Cada hilo repite este ciclo hasta que no queda nada pendiente:

1. **Reclama un lote.** `SELECT ... FOR UPDATE SKIP LOCKED` de hasta 3 filas `pending`, las marca `in_process` y confirma. Si otro hilo ya las tiene bloqueadas, las salta.
2. **Procesa** fuera de cualquier transacción (hash y una pausa simulada), para no tener locks abiertos mientras "trabaja".
3. **Guarda** el resultado y pasa la fila a `processed` en un mismo commit.
4. **Escribe una línea** en el archivo compartido con `threading.Lock` + `flock` + un solo `os.write` + `fsync`. Hace falta el lock de hilos porque `flock` no distingue entre hilos del mismo proceso (comparten el descriptor).

## Para correrlo

Necesitas Linux, Podman con `podman compose` y Git. No hace falta tener `psql` instalado: se usa el que viene en la imagen de Postgres.

```bash
git clone https://github.com/VeleZ-z/Concurrencia_Contenedores.git
cd Concurrencia_Contenedores
cp .env.example .env            # cambia POSTGRES_PASSWORD
systemctl --user enable --now podman.socket

podman compose -p concurrencia build init
podman compose -p concurrencia up -d --no-build
./scripts/verify.sh
```

`verify.sh` espera a que terminen los seis workers y revisa que `input` y `result` cuadren, que no haya repetidos ni filas sin terminar, que el archivo compartido tenga una línea válida por resultado y que la base no esté publicada al host. Termina con `RESULTADO GENERAL: PASS` o diciendo qué falló. Con las 200 filas por defecto toda la ejecución dura menos de un minuto.

Para apagar:

```bash
podman compose -p concurrencia down          # conserva los datos
podman compose -p concurrencia down
podman volume rm concurrencia_pgdata concurrencia_shared_data   # borra todo
```

Si el primer `down` falla con `rootless netns: kill network process: permission denied`, se repite y termina bien (nos pasó en Podman rootless).

Los parámetros (hilos, tamaño de lote, retardos, número de filas) están en `.env.example`.

## Demos de fallo

Dos pruebas aparte, que **borran los datos** y no son la ejecución de entrega.

**Sin locks.** Los mismos workers con el override `docker-compose.naive.yml`, sin bloqueos, para ver duplicados y líneas intercaladas. Borra los datos, construye con `init` y levanta sin reconstruir:

```bash
podman compose -p concurrencia down
podman volume rm concurrencia_pgdata concurrencia_shared_data

podman compose -p concurrencia \
  -f docker-compose.yml -f docker-compose.naive.yml build init
podman compose -p concurrencia \
  -f docker-compose.yml -f docker-compose.naive.yml up -d --no-build
```

Cuando terminen los seis workers, `./scripts/verify.sh` falla: es lo esperado. Para volver a la versión segura, baja los contenedores, borra los volúmenes y repite los comandos de «Para correrlo».

**Matar un worker.** Con los retardos por defecto la ejecución dura segundos, así que se pausan los seis para tomar la captura con filas `in_process` antes del kill:

```bash
podman pause concurrencia-worker-1-1 concurrencia-worker-2-1 \
  concurrencia-worker-3-1 concurrencia-worker-4-1 \
  concurrencia-worker-5-1 concurrencia-worker-6-1

podman unpause concurrencia-worker-1-1 concurrencia-worker-2-1 \
  concurrencia-worker-3-1 concurrencia-worker-4-1 \
  concurrencia-worker-5-1 concurrencia-worker-6-1
podman kill concurrencia-worker-3-1
```

La pausa solo congela el avance, no cambia datos. Las filas que ese worker tenía `in_process` quedan huérfanas, nadie las recoge y `verify.sh` falla a propósito.

## Qué encontramos

| | Seguro (600 filas) | Sin locks (600 filas) |
|---|---:|---:|
| Filas en `result` | 600 | 1803 |
| `input_id` repetidos | 0 | 540 |
| Líneas válidas en el archivo | 600 | 1497 |
| Líneas mal formadas | 0 | 306 |

Más cifras (reparto por worker, prueba con 37 filas, kill del worker) en el [informe](docs/informe/informe.docx), y las salidas originales en `evidence/`.

## Limitaciones

- Si un worker muere después de reclamar un lote, esas filas se quedan en `in_process` y no hay recuperación automática. Lo dejamos así a propósito para poder mostrarlo.
- No pudimos probarlo en una máquina limpia distinta a la nuestra.

## Estructura

| Ruta | Qué hay |
|---|---|
| `app/` | Imagen y código Python (`worker.py`, `db.py`, `shared_log.py`, `naive_worker.py`) |
| `sql/` | Esquema, datos iniciales y consultas de verificación |
| `scripts/` | `verify.sh` y `collect_evidence.sh` |
| `docs/` | Enunciado, arquitectura, decisiones, informe, preguntas de sustentación |
| `evidence/` | Salidas reales de las ejecuciones y capturas |

## Equipo

Sistemas Operativos, Universidad de Antioquia. Integrantes: Juan Camilo Velez, Aldo Camera, Juan Manuel Velásquez y Julian Vanegas.
