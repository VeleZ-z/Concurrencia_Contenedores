# Sustentación

## Preguntas probables y respuestas cortas

1. **¿Qué demuestra el sistema?**
   Que seis workers con dos hilos cada uno procesan 600 registros sin duplicarlos, con locks de fila, dos transacciones y un archivo compartido íntegro. La corrida segura de 600 filas termina en PASS.

2. **¿Por qué PostgreSQL y no una cola en memoria?**
   PostgreSQL ofrece transacciones, locks de fila y `SKIP LOCKED`, y conserva los datos entre reinicios. Una cola en memoria no coordina contenedores ni sobrevive a una caída.

3. **¿Por qué `flock` no basta entre hilos del mismo proceso?**
   Los hilos comparten el descriptor y la misma *open file description*. `flock` se asocia a esa descripción, no al hilo, así que dos hilos del mismo proceso no se excluyen con `flock`. Para eso usamos `threading.Lock`.

4. **¿Por qué se usa `fsync` y no `flush`?**
   `os.write` escribe sobre un descriptor sin búfer de usuario; no hay nada que vaciar con `flush`. `fsync` baja los datos al disco antes de liberar el lock. `flush` pertenece a objetos de archivo con búfer.

5. **¿Por qué dos transacciones y no una?**
   Tx1 reclama y marca `in_process` con locks cortos. El procesamiento ocurre fuera de la transacción. Tx2 inserta el resultado y marca `processed` en el mismo commit. Una sola transacción mantendría locks durante la pausa y mezclaría reclamo con trabajo.

6. **¿Qué pasa si muere un worker a mitad de un lote?**
   Las filas que ya reclamó quedan `in_process` y no se reasignan automáticamente. La verificación falla. En la prueba E quedaron 4 huérfanas (ids 32, 33, 35 y 36), 116 resultados y `input=120`.

7. **¿Por qué la demo ingenua a veces no falla y por qué igual es incorrecta?**
   El fallo depende de la ventana de carrera: si un worker actualiza antes de que otro lea, puede no duplicar. Pero sin locks la lectura y la actualización no son atómicas, así que el duplicado es posible; en la demo ingenua ocurrió 540 veces y el archivo tuvo 306 líneas mal formadas. Que a veces no falle no la hace correcta.

8. **¿Qué es el lote lógico?**
   Es el conjunto de hasta 3 filas `pending` que un hilo reclama en Tx1. No es una partición fija: el lote final puede tener 1 fila, como ocurrió con el id 37.

9. **¿Cómo se evita que dos workers lean la misma fila?**
   Con `SELECT ... FOR UPDATE SKIP LOCKED`. La fila queda bloqueada; otro hilo que la encuentra la salta y toma otra. Antes de confirmar, Tx1 la marca `in_process`, así que tampoco se vuelve a reclamar después de liberar el lock.

10. **¿Por qué no se calculan ids a mano y qué significan los huecos de `SERIAL`?**
    Porque la base asigna el id con su secuencia. `RETURNING id` solo se usa para el log. `SERIAL` garantiza unicidad, no contigüidad: un rollback consume un valor y deja un hueco válido. `99_verify.sql` solo mide huecos con `MIN/MAX/COUNT`.

11. **¿Qué representa `CURRENT_TIMESTAMP`?**
    El inicio de la transacción actual. Es el valor por defecto de `result.date`. Como Tx2 inserta una sola fila, en la práctica coincide con el momento de la inserción.

12. **¿Por qué `init` usa root y cómo baja privilegios?**
    Root solo hace `chown 1000:1000 /shared`. Después, antes de importar `src.init_db`, ejecuta `setgroups([])`, `setgid(1000)` y `setuid(1000)`. El log `init_identity` muestra `uid=1000 gid=1000 groups=[]`.

13. **¿Por qué los workers usan `pull_policy: never`?**
    Porque `init` construye la imagen local `localhost/concurrencia-app:0.1.0`. Los workers la reutilizan y no la reconstruyen ni la descargan. Eso evita reconstrucciones y descargas innecesarias.

14. **¿Cómo se demuestra que hay concurrencia real y no solo seis contenedores?**
    Porque `pg_stat_activity` muestra 12 backends `worker-N/tM`, los logs están intercalados, hay filas `in_process` conviviendo con `pending` y `processed`, y los resultados no siguen el orden de `input`. Las capturas 01–04 y los archivos de actividad lo respaldan.

15. **¿Qué limitaciones tiene la entrega?**
    La máquina limpia es NO VERIFICABLE: no hay un segundo equipo y un clon local no es equivalente. Las filas huérfanas del kill no se reparan. La demo ingenua es solo demostración y no se compara velocidad.

16. **¿Qué pasa si falla Tx2 después de reclamar?**
    La fila queda `in_process`, el worker registra `row_failed` y aborta. No hay reintento automático. Es el mismo caso de fila huérfana que documentamos con el kill.

17. **¿Por qué `SKIP LOCKED` y no esperar o usar `NOWAIT`?**
    `SKIP LOCKED` permite que el hilo siga con otras filas disponibles en vez de esperar. `NOWAIT` produciría un error al encontrar una fila bloqueada. Esperar serializaría el trabajo y desperdiciaría la concurrencia.

18. **¿Por qué `BATCH_SIZE=3`?**
    Porque mantiene los locks de fila por poco tiempo y reparte el trabajo en lotes pequeños. Con 2 hilos por worker y 6 workers, 3 filas por reclamo permiten competencia sin lotes largos. El último lote puede ser de 1.

19. **¿Por qué dos hilos por worker y no más?**
    Dos hilos bastan para demostrar concurrencia dentro del proceso y obligan a compartir el descriptor, que es lo que justifica `threading.Lock`. Más hilos añadirían contención sin aportar un concepto nuevo.

20. **¿Cómo terminan los workers?**
    Cuando acumulan dos consultas vacías consecutivas (`EMPTY_POLLS_BEFORE_EXIT=2`). Cada hilo sale, el principal espera a ambos, cierra el descriptor y el contenedor termina con código 0.

21. **¿Por qué no publican el puerto 5432?**
    Para evitar conflictos y exposición innecesaria en el host. La base solo se usa desde la red interna de Compose. `verify.sh` comprueba que no haya una publicación `host:puerto->5432/tcp`.

22. **¿Cómo se comprueba que el archivo compartido no está corrupto?**
    `verify.sh` copia el archivo en solo lectura, cuenta las líneas y aplica una expresión regular. En la corrida segura las 600 líneas fueron válidas; en la demo ingenua, 306 de 1803 quedaron mal formadas.

23. **¿Qué evita que `init` duplique datos al reiniciar?**
    `init` consulta `COUNT(*) FROM input`; si ya hay filas, omite el seed. El SQL además tiene `WHERE NOT EXISTS` como segunda defensa. En la prueba B, dos ejecuciones dejaron 200 filas antes y después.

24. **¿Qué hace `verify.sh`?**
    Espera a los seis workers con `podman compose wait` y, si falla, usa sondeo por estado. Revisa los códigos de salida, ejecuta `sql/99_verify.sql`, compara conteos, duplicados, pendientes, contenedores con resultados, líneas y formato del archivo, y puertos publicados.

25. **¿Qué evidencia hay de inserciones intercaladas?**
    En `evidence/safe/h08/verify-final.txt`, los primeros resultados tienen `input_id` fuera de orden y workers distintos. Los archivos de actividad muestran los 12 backends y la captura 02 muestra los logs intercalados.

26. **¿Por qué la pausa de los workers no invalida la prueba de kill?**
    Porque la pausa solo congela el avance: no escribe, no cambia estados y no altera datos. Sirve para que la captura coincida con filas `in_process`; después se reanuda y se mata el worker.

27. **¿Qué pasa si se ejecuta la demo ingenua por error?**
    Es destructiva y no es la entrega: quita locks a propósito y produce duplicados y líneas corruptas. Hay que restaurar los valores de `.env`, volver a la configuración segura y, si se necesitan datos limpios, hacer el reset con confirmación.

28. **¿Qué harían con más tiempo?**
    Probar la preparación en un segundo equipo para volver verificable la máquina limpia, y evaluar una recuperación explícita de filas `in_process`. También repetiríamos la demo ingenua con varios retardos. Nada de eso está implementado.

## Guion de demostración de cinco minutos

### Preparación, fuera del tiempo de la demo

Activamos el socket de usuario y copiamos el archivo de variables:

```bash
systemctl --user enable --now podman.socket
cp .env.example .env
```

En `.env` dejamos `SEED_ROWS=200`, `PROCESS_DELAY_MS_MIN=200`, `PROCESS_DELAY_MS_MAX=600` y `WORKER_MODE=safe`. El archivo no se versiona.

Revisamos que no haya contenedores de una corrida anterior:

```bash
podman compose -p concurrencia ps -a
```

Si hay contenedores, los retiramos sin borrar volúmenes:

```bash
podman compose -p concurrencia down
```

Para que la demo muestre el procesamiento desde cero hace falta que la base no tenga las 200 filas ya procesadas. El reset de volúmenes es destructivo y solo se hace antes de la demo, con confirmación explícita:

```bash
podman compose -p concurrencia down
podman volume rm concurrencia_pgdata concurrencia_shared_data
```

Durante los cinco minutos no ejecutamos ese reset. Si no se autoriza, mostramos la corrida sobre los datos existentes y aclaramos que la verificación puede pasar aunque no se vea el procesamiento.

### Minuto 0:00–0:30 — contexto y configuración

Mostramos el `.env` con `SEED_ROWS=200` y los retardos de 200–600 ms. Decimos que hay una base PostgreSQL 16 Alpine, un `init` y seis workers, y que `init` es el único que construye la imagen.

Opcionalmente mostramos los servicios definidos:

```bash
podman compose -p concurrencia config --services
```

### Minuto 0:30–1:00 — arranque y primera observación

Levantamos todo:

```bash
podman compose -p concurrencia build init
podman compose -p concurrencia up -d --no-build
```

Decimos que Compose espera el healthcheck de la base, ejecuta `init` y solo entonces arranca los seis workers. Los workers usan la imagen local con `pull_policy: never`.

La corrida de 200 filas con pausas de 200–600 ms dura unos 8 segundos, así que la ventana para ver `in_process` es corta. Sin esperar, mostramos el estado y consultamos la tabla:

```bash
podman compose -p concurrencia ps -a
set -a
source .env
set +a
podman compose -p concurrencia exec -T db \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c \
  "SELECT status, COUNT(*) FROM input GROUP BY status ORDER BY status;"
```

Si la corrida ya terminó, mostramos la captura 03 y explicamos que la instantánea se tomó durante una corrida real; no inventamos datos.

### Minuto 1:00–2:15 — logs y concurrencia

Mostramos los logs con `podman logs -t`, el mismo comando que usa el README para recoger evidencias, aplicado a dos workers para no alargar la salida:

```bash
podman logs -t concurrencia-worker-1-1
podman logs -t concurrencia-worker-2-1
```

Señalamos que los lotes reclamados por distintos workers se intercalan y que cada worker muestra `worker-N/t1` y `worker-N/t2`. Si la corrida ya terminó, los logs siguen mostrando el orden real de reclamos y resultados.

### Minuto 2:15–3:15 — verificación

Ejecutamos:

```bash
./scripts/verify.sh
```

Leemos en voz alta los `PASS`: los seis workers salieron, `init` terminó con 0, `input = result = 200`, no hay `input_id` repetidos, no hay filas `pending` ni `in_process`, seis contenedores escribieron resultados, las 200 líneas cumplen el formato y ningún servicio publica puertos. Cerramos con `RESULTADO GENERAL: PASS`.

### Minuto 3:15–4:00 — distribución y archivo

Mostramos de nuevo el estado final:

```bash
podman compose -p concurrencia ps -a
```

La salida de `verify.sh` ya incluye la distribución por `worker_identifier`; explicamos que no es uniforme porque el reparto es por competencia y `SKIP LOCKED`.

Mostramos el archivo compartido:

```bash
podman run --rm -v concurrencia_shared_data:/shared:ro \
  --entrypoint cat docker.io/library/alpine:3.20 /shared/resultados.log
```

Señalamos que cada línea tiene el mismo formato y que el número de líneas coincide con las filas de `result`. Si la salida es muy larga, mostramos el final y aclaramos que la comprobación completa la hizo `verify.sh`.

### Minuto 4:00–4:45 — explicación del mecanismo

Explicamos Tx1: `SELECT ... FOR UPDATE SKIP LOCKED`, un `UPDATE` a `in_process` y commit antes de procesar. Luego Tx2 por fila: `INSERT ... RETURNING id` y `UPDATE ... processed` en el mismo commit. Recordamos los tres locks: fila en PostgreSQL, `threading.Lock` entre hilos y `flock` entre contenedores.

Aclaramos por qué `flock` no separa hilos: comparten descriptor y *open file description*. Cada contenedor abre su propio descriptor, por eso `flock` sí lo separa de los demás procesos. La escritura es un `os.write` completo más `fsync`, sin `flush`.

### Minuto 4:45–5:00 — límites y cierre

Decimos que la corrida segura cumple, que la demo ingenua muestra duplicados y líneas corruptas, y que el kill deja filas `in_process` sin reparación automática. Cerramos con la limitación principal: **máquina limpia NO VERIFICABLE**, porque no hay un segundo equipo.

## Qué hacer si algo falla

- **Un worker no sale.** Revisar `podman compose -p concurrencia ps -a` y sus logs con `podman logs -t concurrencia-worker-N-1`. `verify.sh` espera hasta el tiempo límite y, si `podman compose wait` falla, usa sondeo por estado. No matamos un worker para “arreglar” la corrida; si se mata, se documenta como prueba de fallo.
- **La verificación da FAIL.** Leer las líneas `PASS` y `FAIL`, el mensaje de `sql/99_verify.sql` y el código de salida. Si `input` y `result` no coinciden o hay filas `in_process`, probablemente murió un worker o se mató a propósito. Si hay duplicados, revisar que no se esté usando el override ingenuo. Si el archivo no coincide, revisar el volumen compartido y sus permisos.
- **Problema de puerto o red rootless.** La configuración segura no publica el 5432. Si el primer `down` falla con `rootless netns: kill network process: permission denied`, se repite el mismo comando. Si Compose no encuentra el socket, revisar `DOCKER_HOST`; `verify.sh` usa por defecto el socket del usuario actual (`/run/user/<UID>/podman/podman.sock`), y el socket se activa con `systemctl --user enable --now podman.socket`.
- **El `down` falla la primera vez.** Es un fallo conocido de la red rootless. Se repite `podman compose -p concurrencia down`; el segundo intento termina de retirar contenedores y red sin borrar los volúmenes.
- **Cómo leer `verify.sh`.** Cada comprobación imprime `PASS` o `FAIL`; al final aparece `RESULTADO GENERAL: PASS` o `FAIL` y el código de salida es 0 o 1. Las comprobaciones cubren salida de workers, `99_verify.sql`, conteos, duplicados, pendientes, contenedores con resultados, archivo y puertos.
- **Dónde están las evidencias.** Las corridas seguras están en `evidence/safe/h08` y `evidence/safe/h10`; la demo ingenua en `evidence/naive/h09`; las capturas en `evidence/screenshots`. Los archivos `verify-final.txt`, `distribucion-contenedores.txt` y `resultados-tail.txt` son los puntos de partida para revisar una corrida.
