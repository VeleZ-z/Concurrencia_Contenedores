# Concurrencia con contenedores

Laboratorio de Sistemas Operativos para procesar registros de forma concurrente con PostgreSQL, Podman y seis workers. El resultado permite comprobar cómo se evitan duplicados, condiciones de carrera y escrituras corruptas.

## Requisitos

- Linux con servicios de usuario de `systemd`.
- Podman rootless y `podman compose`.
- Git.
- No hace falta instalar `psql` en el host: se usa el cliente incluido en la imagen de PostgreSQL.

## Clonación

```bash
git clone https://github.com/VeleZ-z/Concurrencia_Contenedores.git
cd Concurrencia_Contenedores
```

## Preparación

Copia el archivo de variables y cambia la contraseña local:

```bash
cp .env.example .env
```

`.env` no se versiona. No compartas su contenido.

Activa el socket de usuario:

```bash
systemctl --user enable --now podman.socket
```

## Ejecución segura

Desde la raíz del repositorio, construye la imagen mediante `init` y levanta los servicios sin reconstruirla en los workers:

```bash
podman compose -p concurrencia build init
podman compose -p concurrencia up -d --no-build
./scripts/verify.sh
podman compose -p concurrencia ps -a
```

Compose levanta PostgreSQL, espera su healthcheck, ejecuta el inicializador y después arranca seis workers. Los workers usan la imagen local con `pull_policy: never`. La verificación espera a que terminen, ejecuta `sql/99_verify.sql` y compara la base con `resultados.log`.

Para revisar los servicios definidos sin mostrar variables sensibles:

```bash
podman compose -p concurrencia config --services
```

## Parada y limpieza

Detener y retirar los contenedores y la red, conservando los volúmenes:

```bash
podman compose -p concurrencia down
```

El reset es destructivo. Solo se ejecuta después de confirmar explícitamente que se pueden borrar los datos:

```bash
podman compose -p concurrencia down
podman volume rm concurrencia_pgdata concurrencia_shared_data
```

En algunos equipos el primer `down` falla al retirar la red rootless (`rootless netns: kill network process: permission denied`). Se repite el mismo comando: termina de retirar contenedores y red sin tocar los volúmenes.

## Demo ingenua: solo demostración, no es la corrida de entrega

La demo elimina locks a propósito para observar duplicados y escrituras intercaladas. Es destructiva, requiere confirmación antes de borrar los volúmenes y nunca representa la solución. La ejecución segura usa únicamente `docker-compose.yml`; el override ingenuo no es la configuración predeterminada.

Prepara las carpetas y, solo con confirmación explícita, reinicia los datos:

```bash
mkdir -p evidence/naive/h09 evidence/screenshots
podman compose -p concurrencia down
podman volume rm concurrencia_pgdata concurrencia_shared_data
```

Construye la imagen mediante `init` y levanta la demo sin reconstruir en el segundo comando:

```bash
podman compose -p concurrencia \
  -f docker-compose.yml -f docker-compose.naive.yml build init
podman compose -p concurrencia \
  -f docker-compose.yml -f docker-compose.naive.yml up -d --no-build
```

Espera a los seis workers y guarda los estados y logs:

```bash
for n in 1 2 3 4 5 6; do
  podman wait "concurrencia-worker-${n}-1"
done
podman compose -p concurrencia ps -a \
  > evidence/naive/h09/compose-ps.txt 2>&1
for servicio in db init worker-1 worker-2 worker-3 worker-4 worker-5 worker-6; do
  podman logs -t "concurrencia-${servicio}-1" \
    > "evidence/naive/h09/logs-${servicio}.txt" 2>&1
done
```

Para consultar la base sin instalar `psql` en el host:

```bash
set -a
source .env
set +a
podman compose -p concurrencia exec -T db \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c \
  "SELECT status, COUNT(*) FROM input GROUP BY status ORDER BY status;" \
  > evidence/naive/h09/estados-input.txt
podman compose -p concurrencia exec -T db \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c \
  "SELECT input_id, COUNT(*) AS veces, array_agg(worker_identifier ORDER BY id) AS workers FROM result GROUP BY input_id HAVING COUNT(*) > 1 ORDER BY veces DESC, input_id LIMIT 40;" \
  > evidence/naive/h09/input-id-repetidos.txt
```

Copia el archivo ingenuo con el volumen en solo lectura:

```bash
podman run --rm -v concurrencia_shared_data:/shared:ro \
  --entrypoint cat docker.io/library/alpine:3.20 /shared/resultados.log \
  > evidence/naive/h09/resultados.log
wc -l evidence/naive/h09/resultados.log \
  > evidence/naive/h09/resultados-wc.txt
```

Las consultas de resumen, la validación de líneas y la comparativa se documentan en `evidence/README.md`. Después de las capturas y el análisis, restaura los valores de `.env` indicados allí y baja los contenedores sin borrar los volúmenes:

```bash
podman compose -p concurrencia down
```

## Prueba de fallo controlada: solo evidencia

Para documentar qué ocurre cuando un worker muere a mitad de trabajo se puede matar uno mientras hay filas `in_process`. Con retardos largos, la pausa de los seis workers permite tomar la captura antes del kill sin que la corrida termine:

```bash
podman pause concurrencia-worker-1-1 concurrencia-worker-2-1 \
  concurrencia-worker-3-1 concurrencia-worker-4-1 \
  concurrencia-worker-5-1 concurrencia-worker-6-1
podman unpause concurrencia-worker-1-1 concurrencia-worker-2-1 \
  concurrencia-worker-3-1 concurrencia-worker-4-1 \
  concurrencia-worker-5-1 concurrencia-worker-6-1
podman kill concurrencia-worker-3-1
```

La pausa no modifica datos: solo congela el avance para que la captura sea válida. Después del kill, las filas que ese worker tenía `in_process` quedan huérfanas, `sql/99_verify.sql` falla y no se reasignan ni se corrigen a mano. Es una prueba de fallo, no la corrida de entrega; la corrida final vuelve a empezar con volúmenes limpios.

## Evidencias

La recolección ampliada de logs, métricas y capturas corresponde a H8:

```bash
mkdir -p evidence/safe/h08
./scripts/collect_evidence.sh evidence/safe/h08
```

`verify.sh` copia el archivo compartido a `${TMPDIR:-/tmp}/concurrencia-resultados.log` por defecto, para no sobrescribir corridas anteriores. Cuando la copia forme parte de una evidencia, se indica un destino explícito:

```bash
RESULTADOS_COPY=evidence/safe/h10/resultados-final.log ./scripts/verify.sh
```

Las carpetas de evidencias vacías se crean con `mkdir -p` cuando un comando vaya a escribir en ellas.

## Estructura

| Ruta | Contenido |
|---|---|
| `app/` | Imagen y código de inicialización y workers. |
| `sql/` | Esquema, datos iniciales y consultas de verificación. |
| `scripts/` | Verificación y recolección de evidencias. |
| `evidence/` | Salidas de corridas seguras e ingenuas y capturas. |
| `docs/` | Enunciado, arquitectura, decisiones, informe y sustentación. |

## Estilo de trabajo

El código y los comentarios deben ser fáciles de explicar por cualquier integrante. Las evidencias se obtienen de ejecuciones reales; no se editan para aparentar concurrencia ni resultados correctos.
