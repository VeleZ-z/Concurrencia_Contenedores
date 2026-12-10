# Informe técnico: concurrencia con contenedores

| Campo | Valor |
|---|---|
| Integrantes | Estudiante 1, Estudiante 2, Estudiante 3, Estudiante 4 |
| Docente | [DOCENTE] |
| Grupo | [GRUPO] |
| Fecha de entrega | [FECHA_DE_ENTREGA] |

Este informe describe el sistema que construimos para procesar registros por lotes con PostgreSQL, un inicializador y seis workers; la corrida de 600 entradas fue la comparación y la corrida final tuvo 200. La corrida segura evita duplicados y líneas corruptas; la variante sin mecanismos de exclusión, que conservamos solo como demostración, permite observar los fallos que queremos evitar. Todas las cifras de este documento provienen de las evidencias citadas.

## 1. Arquitectura del sistema

El sistema se ejecuta con `podman compose` y el proyecto `concurrencia`. Tiene una base PostgreSQL 16 Alpine, un servicio `init` y seis workers. La base guarda los datos en el volumen `concurrencia_pgdata`; el archivo de resultados vive en `concurrencia_shared_data`. Los servicios comparten una red interna de Compose y ninguno publica el puerto 5432 al host. `verify.sh` comprueba que no exista una publicación `host:puerto->5432/tcp`.

La aplicación usa una sola imagen, `localhost/concurrencia-app:0.1.0`, construida por `init`. Los seis workers usan esa misma imagen local con `pull_policy: never`; no la reconstruyen ni intentan descargarla. La base usa la imagen oficial `docker.io/library/postgres:16-alpine`. El inicializador es el único servicio con `build` y el único servicio de la aplicación que Compose configura explícitamente como root, y solo para ejecutar `chown 1000:1000 /shared`. Después, el mismo comando de shell ejecuta Python y baja privilegios con `os.setgroups([])`, `os.setgid(1000)` y `os.setuid(1000)` antes de importar `src.init_db`. El log `init_identity` deja constancia de la identidad efectiva; en la evidencia aparece `init_identity uid=1000 gid=1000 groups=[]`.

Cada worker crea dos hilos, y cada hilo abre su propia conexión a PostgreSQL. El worker principal abre el archivo compartido una sola vez y pasa el descriptor a sus hilos. El procesamiento de cada fila consiste en calcular un SHA-256 y simular trabajo con una pausa configurable; el resultado se guarda en la tabla `result`.

[Captura 01 — Seis workers en ejecución: evidence/screenshots/01_seis_workers_en_ejecucion.png]

La arquitectura separa tres responsabilidades: PostgreSQL decide qué filas se reclaman, los workers procesan fuera de la transacción de reclamo y el archivo compartido registra cada resultado. Esta separación permite que los locks de fila duren poco y que el trabajo pesado ocurra sin mantener bloqueos sobre la base.

## 2. Distribución de la carga

Cada hilo reclama hasta `BATCH_SIZE=3` filas `pending` ordenadas por `id`. Los seis workers y sus dos hilos compiten por los mismos lotes; no hay una partición fija por worker. Por eso la distribución no es uniforme por diseño, sino el resultado de la competencia y de `SKIP LOCKED`. Un hilo que encuentra filas bloqueadas por otro no espera: se salta esas filas y toma las siguientes disponibles.

En la corrida segura de 600 entradas, con `SEED_ROWS=600`, los seis contenedores escribieron resultados y los 12 identificadores worker/hilo aparecieron en la tabla `result`. La distribución por contenedor fue:

| Worker | Resultados |
|---|---:|
| worker-1 | 102 |
| worker-2 | 96 |
| worker-3 | 99 |
| worker-4 | 102 |
| worker-5 | 99 |
| worker-6 | 102 |

Dentro de cada worker, los dos hilos quedaron en mitades de entre 48 y 51 resultados. Esa diferencia es esperable: los hilos no reciben un turno fijo y el tiempo de cada fila depende de la pausa simulada. Lo importante no es que los números sean iguales, sino que no haya filas reclamadas dos veces y que las 600 entradas terminen procesadas.

[Captura 06 — Distribución de resultados por worker: evidence/screenshots/06_distribucion_workers.png]

El lote final puede ser incompleto. En la prueba con `SEED_ROWS=37`, se reclamaron 12 lotes de 3 y un lote final de 1, correspondiente al id 37. El sistema no exige que el tamaño del lote sea siempre 3.

## 3. Mecanismo contra condiciones de carrera

El trabajo se organiza en dos transacciones. La primera, Tx1, selecciona las filas pendientes y las marca `in_process` antes de confirmar:

```sql
SELECT id, description FROM input
WHERE status = 'pending'
ORDER BY id LIMIT 3
FOR UPDATE SKIP LOCKED;

UPDATE input SET status = 'in_process' WHERE id = ANY(%s);
```

`FOR UPDATE` bloquea las filas seleccionadas. `SKIP LOCKED` hace que otro hilo no espere por una fila ya bloqueada: la ignora y sigue con la siguiente. El `UPDATE` marca todo el lote en una sola sentencia. No usamos `LOCK TABLE`: el bloqueo es por fila. Cuando termina el bloque `with conn`, la transacción confirma y libera los locks de fila, pero las filas quedan en estado `in_process`. Así, otros hilos no las vuelven a reclamar aunque el lock ya no esté activo.

El procesamiento ocurre fuera de la transacción: se calcula el SHA-256 y se aplica la pausa configurada. No mantenemos locks de base durante ese trabajo. Después, por cada fila se ejecuta Tx2: se inserta el resultado y se cambia el estado a `processed` en el mismo commit.

```sql
INSERT INTO result (input_id, worker_identifier, result)
VALUES (%s, %s, %s) RETURNING id;

UPDATE input SET status = 'processed' WHERE id = %s;
```

El `RETURNING id` se usa solo para el log; no lo usamos para calcular identificadores. Una vez confirmada Tx2, el worker escribe la línea en el archivo compartido. Si el proceso muere entre Tx1 y Tx2, la fila queda `in_process` y no se reasigna automáticamente; ese caso se documenta en la prueba de fallo.

Hay tres niveles de exclusión:

| Nivel | Mecanismo | Qué protege |
|---|---|---|
| Fila en PostgreSQL | `FOR UPDATE SKIP LOCKED` | Evita que dos hilos reclamen la misma fila. |
| Hilos del mismo proceso | `threading.Lock` | Serializa el acceso al descriptor compartido. |
| Procesos de distintos contenedores | `fcntl.flock` | Coordina la escritura en el volumen compartido. |

`flock` no basta entre hilos del mismo proceso. Cada worker abre el archivo una sola vez con `os.open` y entrega el mismo descriptor a sus dos hilos. Los hilos comparten el descriptor y, con él, la misma *open file description*. `flock` se asocia a esa descripción, no al hilo que llama; por eso dos llamadas desde hilos del mismo proceso no se excluyen entre sí. El `threading.Lock` cubre esa parte. Cada contenedor abre el archivo con su propio `os.open`, así que tiene una *open file description* distinta y `flock` sí lo excluye frente a los demás contenedores.

La escritura usa un único `os.write` por línea, comprueba que se hayan escrito todos los bytes y llama a `os.fsync` antes de liberar el lock. No usamos `flush` porque `os.write` escribe directamente sobre un descriptor y no pasa por un búfer de usuario; `flush` pertenece a objetos de archivo con búfer. El descriptor se cierra después de esperar a los hilos, en el bloque `finally` del worker principal.

[Captura 07 — Archivo compartido con líneas completas: evidence/screenshots/07_archivo_compartido.png]

La comparación con la variante sin mecanismos de exclusión muestra el efecto de quitar estos mecanismos. En esa variante, con las mismas 600 entradas, se produjeron 1803 resultados y 540 `input_id` repetidos. El archivo tuvo 1803 líneas, de las cuales 1497 fueron válidas y 306 quedaron mal formadas; además se registraron 24 líneas intercaladas. La variante es solo una demostración del fallo, no la corrida de entrega.

[Captura 08 — Duplicados en la variante sin mecanismos de exclusión: evidence/screenshots/08_naive_duplicados.png]

[Captura 09 — Archivo corrupto en la variante sin mecanismos de exclusión: evidence/screenshots/09_naive_archivo_corrupto.png]

## 4. Manejo del autoincremental

La tabla `result` usa `SERIAL`, que en PostgreSQL crea una secuencia y asigna el valor siguiente en cada inserción. No calculamos ids a mano ni consultamos el máximo para decidir el próximo identificador. El `RETURNING id` de Tx2 solo sirve para registrar qué id devolvió la base.

`SERIAL` garantiza unicidad, no contigüidad. Si una transacción consume un valor de la secuencia y luego hace rollback, ese valor no se reutiliza y aparece un hueco. Los huecos son válidos y no indican pérdida de datos. `sql/99_verify.sql` usa `MIN(id)`, `MAX(id)` y `COUNT(*)` solo para medir cuántos huecos hay; no los usa para asignar identificadores. En las corridas registradas los huecos fueron 0: en la corrida de 600 entradas, `min_id=1`, `max_id=600`, `filas=600`; en las corridas de 200 filas de las pruebas de robustez y la revalidación final, `min_id=1`, `max_id=200`, `filas=200`. No observamos huecos en estas corridas, pero el esquema no los prohíbe.

`result.date` tiene `DEFAULT CURRENT_TIMESTAMP`. En PostgreSQL, `CURRENT_TIMESTAMP` representa el inicio de la transacción actual, no el instante exacto de cada sentencia. Como Tx2 inserta una sola fila, en la práctica el valor coincide con el momento de la inserción. No usamos ese campo para ordenar la concurrencia ni para calcular nada; solo registra la fecha del resultado.

## 5. Concurrencia en la base de datos

La concurrencia no se limita a tener seis contenedores levantados. En la corrida de 600 entradas, los logs combinados muestran a los workers reclamando lotes en milisegundos distintos y a los dos hilos de cada worker abriendo conexiones propias. Las instantáneas de actividad de `pg_stat_activity` listan los 12 backends con nombres `worker-N/tM`. Las instantáneas de la tabla `input` muestran filas `in_process` conviviendo con filas `pending` y `processed`, lo que indica que varios hilos trabajan al mismo tiempo sobre lotes distintos.

[Captura 02 — Logs intercalados de varios workers: evidence/screenshots/02_logs_intercalados.png]

[Captura 03 — Estados in_process conviviendo con pending y processed: evidence/screenshots/03_estados_in_process.png]

Las inserciones también se intercalan. En `verify-final.txt`, los primeros resultados no siguen el orden de `input`: aparecen ids de entrada salteados y workers distintos en cada fila. Eso es consistente con el reclamo por competencia y con Tx2 por fila. El archivo compartido es la segunda estructura concurrente: los procesos de los seis contenedores escriben en el mismo volumen y la sección crítica del archivo es independiente de la transacción de base.

[Captura 04 — Consumo de los contenedores durante la corrida: evidence/screenshots/04_podman_stats.png]

`verify.sh` espera a los seis workers con `podman compose wait`. Si ese comando no está disponible o devuelve error, cae a un sondeo por estado cada dos segundos hasta el tiempo límite. En las corridas registradas la espera terminó con `PASS` y no observamos el mensaje de sondeo. No afirmamos que el sondeo se haya usado en la corrida final; solo existe como respaldo.

## 6. Resultados obtenidos

La corrida segura de 600 entradas y la variante sin mecanismos de exclusión usaron `SEED_ROWS=600`. La tabla resume las métricas que sí podemos comparar; no comparamos velocidad porque los retardos y el objetivo de ambas corridas fueron distintos.

| Métrica | Corrida de 600 entradas (segura) | Variante sin exclusión |
|---|---:|---:|
| Filas de `input` | 600 | 600 |
| Filas de `result` | 600 | 1803 |
| `input_id` repetidos | 0 | 540 |
| Líneas del archivo | 600 | 1803 |
| Líneas válidas | 600 | 1497 |
| Líneas mal formadas | 0 | 306 |
| Contenedores con resultados | 6 | 6 |

La corrida segura terminó con `RESULTADO GENERAL: PASS`: `input = result = 600`, sin `input_id` repetidos, sin filas `pending` ni `in_process`, con seis contenedores y 600 líneas válidas. La variante sin mecanismos de exclusión produjo 540 duplicados y 306 líneas mal formadas; además, 24 líneas quedaron intercaladas. Ese resultado es el fallo que buscábamos mostrar, no una salida aceptable.

[Captura 05 — Verificación final en PASS: evidence/screenshots/05_verificacion_final.png]

Las pruebas de robustez se resumen así:

| Prueba | Resultado |
|---|---|
| Corrida final | 200/200 PASS. |
| `init` dos veces | 200 filas antes y después, sin duplicar; `init_identity uid=1000 gid=1000 groups=[]`. |
| `down` sin `-v` | Conserva `concurrencia_pgdata` y `concurrencia_shared_data`. |
| `SEED_ROWS=37` | 37/37; 12 lotes de 3 y un lote final de 1 (id 37). |
| Kill de `worker-3` | 120 entradas; salida 137; 4 filas `in_process` (ids 32, 33, 35, 36); 116 resultados; `99_verify.sql` falla con `input=120 y result=116`; los otros cinco workers salen con 0. |
| Reinicio | 200/200 PASS tras reiniciar sin borrar volúmenes. |

En el kill de `worker-3` usamos la pausa de los workers solo para coordinar la captura; la pausa congela el avance pero no modifica datos. Después del kill, las cuatro filas huérfanas quedaron visibles y no se repararon a mano. Esa es la evidencia de que el sistema no reasigna automáticamente un lote reclamado por un worker que muere.

[Captura 10 — Worker eliminado con filas in_process: evidence/screenshots/10_worker_kill_in_process.png]

La revalidación final, con el Compose corregido, terminó 200/200 PASS, sin duplicados ni pendientes, con seis contenedores y 200 líneas válidas. En esa configuración, `init` es el único servicio con `build`; los seis workers tienen `pull_policy: never` y usan `localhost/concurrencia-app:0.1.0`. La imagen se construyó en `init` y los workers no la reconstruyeron ni la descargaron.

**Conclusión.** La corrida segura cumple: no duplica filas, deja la base consistente y produce un archivo con el mismo número de líneas que resultados. La variante sin mecanismos de exclusión muestra el fallo que el diseño evita. El kill de un worker deja filas `in_process` visibles y no se reparan a mano.

**Máquina limpia: NO VERIFICABLE.** No disponemos de un segundo equipo para repetir la preparación desde cero. Un clon local en la misma máquina no es equivalente, porque comparte el mismo Podman, el mismo socket y las mismas imágenes. Por eso no afirmamos haber probado una instalación limpia.

## 7. Dificultades encontradas

- **Socket de Podman y `DOCKER_HOST`.** Al inicio, los comandos de Compose no encontraban el socket rootless. Fijamos `DOCKER_HOST` al socket de usuario; `verify.sh` usa por defecto el socket del usuario actual (`/run/user/<UID>/podman/podman.sock`).
- **Primer `down` rootless.** En algunos intentos, el primer `down` falló al retirar la red con `rootless netns: kill network process: permission denied`. Repetir el mismo comando terminó de retirar contenedores y red sin tocar los volúmenes. La evidencia `down-final.txt` muestra el primer intento con código 1 y el segundo con código 0.
- **Ventana corta para capturar `in_process`.** El kill de `worker-3` necesitó tres intentos. En los dos primeros la corrida ya había avanzado o el contenedor ya estaba detenido; descartamos esas capturas y no forman parte de la entrega. La pausa de los workers permitió congelar el avance para la captura válida, sin modificar datos.
- **Filas huérfanas tras el kill.** Cuando muere un worker después de Tx1, sus filas quedan `in_process` y no hay un mecanismo de recuperación. La verificación falla y las filas siguen visibles; no las corregimos a mano.
- **Permisos del volumen `/shared`.** El worker corre como `1000:1000`, pero el volumen puede montarse con otro propietario. Por eso `init` arranca como root solo para `chown 1000:1000 /shared` y luego baja privilegios antes de importar el inicializador. Sin ese paso, la escritura del archivo podía fallar por permisos.
- **Umbral de `verify.sh`.** El enunciado pide al menos cinco contenedores con resultados; ajustamos la comprobación a `>= 5`. Las corridas registradas muestran seis, pero el umbral no exige exactamente seis.

Con más tiempo, probaríamos la preparación en un segundo equipo para convertir la máquina limpia en una condición verificable. También evaluaríamos un mecanismo explícito de recuperación o reasignación de filas `in_process`, y repetiríamos la variante sin mecanismos de exclusión con varios retardos para mostrar que el fallo depende de la ventana de carrera. Nada de eso está implementado en esta entrega.

## Datos pendientes de reemplazar

- Estudiante 1: nombre completo pendiente.
- Estudiante 2: nombre completo pendiente.
- Estudiante 3: nombre completo pendiente.
- Estudiante 4: nombre completo pendiente.
- Docente: [DOCENTE].
- Grupo: [GRUPO].
- Fecha de entrega: [FECHA_DE_ENTREGA].
