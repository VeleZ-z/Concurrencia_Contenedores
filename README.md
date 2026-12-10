# Concurrencia con contenedores

Laboratorio de Sistemas Operativos. Seis contenedores, con dos hilos cada uno, toman registros de una tabla de PostgreSQL, calculan el SHA-256 de cada uno, guardan el resultado y escriben una línea en un archivo compartido. El objetivo es que trabajen en paralelo sin interferencias: ni filas procesadas dos veces ni líneas del archivo a medio escribir.

El repositorio incluye además una variante sin locks, útil para observar los fallos que produce la ausencia de exclusión. Con 600 registros generó 540 `input_id` repetidos y 306 líneas corruptas de 1803; la versión segura, con los mismos 600, terminó sin ninguno de los dos problemas.

## Cómo funciona

```
db (PostgreSQL 16) ──► init (crea tablas, siembra datos) ──► worker-1 … worker-6
                                                                  │
                                              cada worker: 2 hilos, 1 conexión por hilo
                                                                  │
                                        resultados ──► tabla result + /shared/resultados.log
```

Cada hilo repite este ciclo hasta que no quedan filas pendientes:

1. **Reclama un lote.** `SELECT ... FOR UPDATE SKIP LOCKED` de hasta 3 filas `pending`, las marca `in_process` y confirma. Si otro hilo ya las tiene bloqueadas, las salta.
2. **Procesa** fuera de cualquier transacción (hash y una pausa simulada), sin mantener locks abiertos durante el trabajo.
3. **Guarda** el resultado y pasa la fila a `processed` en un mismo commit.
4. **Escribe una línea** en el archivo compartido con `threading.Lock` + `flock` + un solo `os.write` + `fsync`. El lock de hilos es necesario porque `flock` no distingue entre hilos del mismo proceso (comparten el descriptor).

## Puesta en marcha

Requisitos: Linux, Podman con el plugin `podman compose` y Git. No se necesita `psql` en el host: las consultas usan el cliente de la imagen de Postgres.

```bash
git clone https://github.com/VeleZ-z/Concurrencia_Contenedores.git
cd Concurrencia_Contenedores
cp .env.example .env            # ajustar POSTGRES_PASSWORD
systemctl --user enable --now podman.socket

podman compose -p concurrencia build init
podman compose -p concurrencia up -d --no-build
./scripts/verify.sh
```

`verify.sh` espera a que terminen los seis workers y comprueba que `input` y `result` cuadren, que no haya repetidos ni filas sin terminar, que el archivo compartido tenga una línea válida por resultado y que la base no esté publicada al host. Termina con `RESULTADO GENERAL: PASS` o con el detalle de la comprobación que falló. Con las 200 filas por defecto, la ejecución completa tarda menos de un minuto.

Para detener el sistema:

```bash
podman compose -p concurrencia down          # conserva los datos
podman compose -p concurrencia down
podman volume rm concurrencia_pgdata concurrencia_shared_data   # borra todo
```

Si el primer `down` falla con `rootless netns: kill network process: permission denied`, basta con repetir el comando: el fallo se da en Podman rootless y no afecta a los volúmenes.

Los parámetros (hilos, tamaño de lote, retardos, número de filas) están en `.env.example`.

## Demos de fallo

Dos pruebas independientes, que **borran los datos** y no forman parte de la ejecución de entrega.

**Sin locks.** La misma aplicación se ejecuta con el override `docker-compose.naive.yml`, que desactiva los bloqueos, y muestra duplicados y líneas intercaladas. Primero se reinician los datos:

```bash
podman compose -p concurrencia down
podman volume rm concurrencia_pgdata concurrencia_shared_data

podman compose -p concurrencia \
  -f docker-compose.yml -f docker-compose.naive.yml build init
podman compose -p concurrencia \
  -f docker-compose.yml -f docker-compose.naive.yml up -d --no-build
```

Al terminar los seis workers, `./scripts/verify.sh` devuelve FAIL, como se espera. Para regresar a la versión segura se bajan los contenedores, se borran los volúmenes y se repiten los comandos de «Puesta en marcha».

**Matar un worker.** Con los retardos por defecto la ejecución dura segundos; para capturar filas `in_process` antes del kill se pausan los seis contenedores:

```bash
podman pause concurrencia-worker-1-1 concurrencia-worker-2-1 \
  concurrencia-worker-3-1 concurrencia-worker-4-1 \
  concurrencia-worker-5-1 concurrencia-worker-6-1

podman unpause concurrencia-worker-1-1 concurrencia-worker-2-1 \
  concurrencia-worker-3-1 concurrencia-worker-4-1 \
  concurrencia-worker-5-1 concurrencia-worker-6-1
podman kill concurrencia-worker-3-1
```

La pausa congela el avance sin modificar datos. Las filas que el worker tenía en `in_process` quedan huérfanas, ningún proceso las reclama y `verify.sh` falla, como se espera.

## Resultados

| | Seguro (600 filas) | Sin locks (600 filas) |
|---|---:|---:|
| Filas en `result` | 600 | 1803 |
| `input_id` repetidos | 0 | 540 |
| Líneas válidas en el archivo | 600 | 1497 |
| Líneas mal formadas | 0 | 306 |

El resto de cifras (reparto por worker, prueba con 37 filas, kill del worker) está en el [informe](docs/informe/informe.docx); las salidas originales quedan en `evidence/`.

## Limitaciones

- Si un worker muere después de reclamar un lote, esas filas quedan en `in_process` y no existe recuperación automática. Se conserva así de forma intencional para poder mostrarlo.
- No se probó en una máquina limpia distinta a la de desarrollo.

## Estructura

| Ruta | Qué hay |
|---|---|
| `app/` | Imagen y código Python (`worker.py`, `db.py`, `shared_log.py`, `naive_worker.py`) |
| `sql/` | Esquema, datos iniciales y consultas de verificación |
| `scripts/` | `verify.sh` |
| `docs/` | Arquitectura, decisiones, informe y preguntas de sustentación |
| `evidence/` | Salidas reales de las ejecuciones y capturas |

## Equipo

Sistemas Operativos, Universidad de Antioquia. Integrantes: Juan Camilo Velez, Aldo Camera, Juan Manuel Velásquez y Julian Vanegas.
