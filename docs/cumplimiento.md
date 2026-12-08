# Matriz de cumplimiento

Estados posibles: `PENDIENTE`, `CUMPLE`, `NO CUMPLE`, `NO VERIFICABLE`. Cada fila se marca únicamente después de revisar la evidencia indicada.

| Requisito | Implementación | Evidencia | Comando de verificación | Estado |
|---|---|---|---|---|
| Al menos 5 contenedores concurrentes | Seis workers en `docker-compose.yml` | `evidence/safe/h08/` y captura 01 | `podman ps --filter label=com.docker.compose.project=concurrencia` | PENDIENTE |
| Entradas distintas por contenedor | Reclamo por lotes en `app/src/db.py` | Sin `input_id` repetidos en H5/H6 y en el smoke de dos contenedores | `SELECT input_id FROM result GROUP BY input_id HAVING COUNT(*) > 1;` | CUMPLE |
| Tabla `input` y tres estados | `sql/01_schema.sql` | `pending` → `in_process` → `processed` en `evidence/safe/h05-verify.txt` y `h06-verify.txt` | `podman exec concurrencia-lab-db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c '\d input'` | CUMPLE |
| Tabla `result` con sus cuatro datos | `sql/01_schema.sql` | `evidence/h03/schema_result.txt` y `evidence/h03/result_empty.txt` | `podman exec concurrencia-lab-db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c '\d result'` | CUMPLE |
| Escrituras concurrentes en la BD | Tx2 por fila en `app/src/db.py` | Inserciones intercaladas en `evidence/safe/h06-smoke-flock.txt` | `SELECT id, input_id, worker_identifier, date FROM result ORDER BY id LIMIT 40;` | CUMPLE |
| Evidencia de concurrencia | `scripts/collect_evidence.sh` | Capturas periódicas, logs, stats e intervalos | Revisar al menos 20 instantáneas y capturas 01–04 | PENDIENTE |
| Contenedor de inicialización | Servicio `init` | Logs y doble ejecución sin duplicados | `podman compose -p concurrencia run --rm init` | PENDIENTE |
| PostgreSQL y Compose | `docker-compose.yml` | Configuración y corrida completa | `podman compose -p concurrencia config --quiet && ./scripts/up.sh` | PENDIENTE |
| No leer el mismo `pending` | `FOR UPDATE SKIP LOCKED` | Duplicados seguros = 0; comparación ingenua | `./scripts/verify.sh` y `CONFIRM_NAIVE_RESET=yes ./scripts/demo_naive.sh` | PENDIENTE |
| No calcular IDs manualmente | `SERIAL` e inserciones sin `id` | Revisión estática; `RETURNING id` solo para el log | `! grep -RniE 'MAX[[:space:]]*\([[:space:]]*id|last_insert_id' app/src sql` | CUMPLE |
| Autoincremental a cargo de la BD | `SERIAL` en `result` | `min(id)`, `max(id)`, `count(*)` y huecos en `evidence/safe/h05-verify.txt` y `h06-verify.txt` | `\d result` y consulta de `min(id)`, `max(id)`, `count(*)` | CUMPLE |
| Locks explícitos | `app/src/db.py` y `app/src/shared_log.py` | `SKIP LOCKED`, `threading.Lock`, `flock`, `os.write` y `os.fsync`; archivo sin líneas corruptas | `grep -RniE 'SKIP LOCKED|threading.Lock|flock|os.write|os.fsync' app/src` | CUMPLE |
| Escrituras atómicas cortas | Un `os.write` en `shared_log.py` | `evidence/safe/h06-resultados.log` (200 líneas válidas) y `h06-smoke-flock.txt` (600) | Validación regex y comparación de líneas con `COUNT(*) FROM result` | CUMPLE |
| Código en GitHub | Rama `main`, commits y tag final | Se verificará al cierre (H12) | `git log --graph --all && git ls-remote origin` | PENDIENTE |
| Scripts de tablas y datos | `sql/01_schema.sql` y `sql/02_seed.sql` | `evidence/h03/seed_counts.txt` (dos ejecuciones dejan 200 filas) | Aplicar el seed dos veces y comparar conteos | CUMPLE |
| Informe técnico de siete secciones | `docs/informe/informe.md` e `informe.docx` | Documento con las secciones del enunciado | Apertura del DOCX y `grep '^## ' docs/informe/informe.md` | PENDIENTE |
| Sustentación | `docs/sustentacion.md` | Preguntas, guion y ensayo final | Revisar `evidence/safe/h12/ensayo-final.txt` | PENDIENTE |
## Cobertura prevista de la rúbrica
| Criterio | Cobertura |
|---|---|
| Despliegue de contenedores | Compose, corrida completa y ensayo final. |
| Lectura concurrente | Reclamos seguros y distribución de resultados. |
| Escrituras concurrentes | Inserciones intercaladas y actividad de la BD. |
| Análisis de concurrencia | Comparación seguro/ingenuo y explicación del informe. |
| Uso explícito de locks | Locks de fila, mutex de hilos y `flock`. |
