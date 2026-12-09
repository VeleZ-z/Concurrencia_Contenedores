# Matriz de cumplimiento

Estados posibles: `PENDIENTE`, `CUMPLE`, `NO CUMPLE`, `NO VERIFICABLE`. Cada fila se marca únicamente después de revisar la evidencia indicada.

| Requisito | Implementación | Evidencia | Comando de verificación | Estado |
|---|---|---|---|---|
| Al menos 5 contenedores concurrentes | Seis workers en `docker-compose.yml`; `verify.sh` exige al menos 5 con resultados | `evidence/safe/h08/distribucion-contenedores.txt` (seis intervalos solapados) y `evidence/screenshots/01_seis_workers_en_ejecucion.png` | `podman compose -p concurrencia ps -a` y `./scripts/verify.sh` | CUMPLE |
| Entradas distintas por contenedor | Reclamo por lotes en `app/src/db.py` | Sin `input_id` repetidos en H5/H6, H8 y en el ensayo H12 | `SELECT input_id FROM result GROUP BY input_id HAVING COUNT(*) > 1;` | CUMPLE |
| Tabla `input` y tres estados | `sql/01_schema.sql` | `evidence/screenshots/03_estados_in_process.png` (coexistencia en H8), `evidence/safe/h08/` y `evidence/safe/h10/seed-37.txt` | `podman compose -p concurrencia exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c '\d input'` | CUMPLE |
| Tabla `result` con sus cuatro datos | `sql/01_schema.sql` | `evidence/h03/schema_result.txt` y `evidence/h03/result_empty.txt` | `podman compose -p concurrencia exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c '\d result'` | CUMPLE |
| Escrituras concurrentes en la BD | Tx2 por fila en `app/src/db.py` | Inserciones intercaladas en `evidence/safe/h06-smoke-flock.txt` | `SELECT id, input_id, worker_identifier, date FROM result ORDER BY id LIMIT 40;` | CUMPLE |
| Evidencia de concurrencia | `scripts/collect_evidence.sh` | `evidence/safe/h08/`: 96 capturas periódicas, estados `in_process`, stats, actividad, logs e intervalos; capturas manuales 01–07 | `./scripts/collect_evidence.sh evidence/safe/h08` y revisión de al menos 20 instantáneas | CUMPLE |
| Contenedor de inicialización | Servicio `init` | `evidence/safe/h07-ps.txt` (salida 0) y `evidence/safe/h10/init-idempotencia.txt` (dos ejecuciones sin duplicar) | `podman compose -p concurrencia ps -a` y `./scripts/verify.sh` | CUMPLE |
| `init` sin privilegios tras el `chown` | D21 en `docs/decisiones.md` | `evidence/safe/h10/init-idempotencia.txt`: `init_identity uid=1000 gid=1000 groups=[]` | `podman compose -p concurrencia run --rm init` y revisar el log `init_identity` | CUMPLE |
| Reinicio sin perder datos | Volúmenes `concurrencia_pgdata` y `concurrencia_shared_data` | `evidence/safe/h10/down-conserva.txt`, `volumenes-conservados.txt` y `reinicio-verify.txt` (200/200 tras `down` sin `-v`) | `podman compose -p concurrencia down && podman compose -p concurrencia up -d` | CUMPLE |
| Lote final incompleto | `BATCH_SIZE=3` y reclamo por lotes | `evidence/safe/h10/seed-37.txt` (37/37) y `lote-final-37.txt` (12 lotes de 3 y uno de 1) | Cambiar `.env` a `SEED_ROWS=37`, reiniciar volúmenes y ejecutar `./scripts/verify.sh` | CUMPLE |
| Fallo de un worker visible | Sin reasignar filas huérfanas | `evidence/safe/h10/kill-worker.txt`: `worker-3` sale con 137, 4 filas `in_process` (32, 33, 35, 36) y `99_verify.sql` falla con `input=120 y result=116`; captura `10_worker_kill_in_process.png` | `podman kill concurrencia-worker-3-1` y `./scripts/verify.sh` | CUMPLE |
| Corrida final limpia | 200 filas, modo seguro | `evidence/safe/h10/final-verify.txt` y `final-verify-revalidacion.txt`: 200/200; H11 `evidence/safe/h11/verify-final.txt`: 200/200; ensayo desde cero en `evidence/safe/h12/ensayo-final.txt`: 200/200 PASS | `podman compose -p concurrencia build init && podman compose -p concurrencia up -d --no-build && ./scripts/verify.sh` | CUMPLE |
| Máquina limpia | README y Compose | No se dispone de un segundo equipo; un clon en esta máquina no es equivalente | Repetir la preparación y la corrida en otro equipo | NO VERIFICABLE |
| PostgreSQL y Compose | `docker-compose.yml` | `evidence/safe/h07-config-services.txt`, `h07-up.txt`, `h07-verify.txt` y `h07-ps.txt`; H11: `evidence/safe/h11/verify-final.txt` y `compose-build-pull.txt` | `podman compose -p concurrencia config --quiet && podman compose -p concurrencia build init && podman compose -p concurrencia up -d --no-build && ./scripts/verify.sh` | CUMPLE |
| No leer el mismo `pending` | `FOR UPDATE SKIP LOCKED` | Segura H8: 0 duplicados; ingenua H9: 540 `input_id` repetidos en `evidence/naive/h09/comparativa.md` | `./scripts/verify.sh` y los comandos del modo ingenuo documentados en `README.md` | CUMPLE |
| No calcular IDs manualmente | `SERIAL` e inserciones sin `id` | Revisión estática; `RETURNING id` solo para el log. `sql/99_verify.sql` usa `MAX(id)` solo para métricas de huecos, no para asignar identificadores | `! grep -RniE 'MAX[[:space:]]*\([[:space:]]*id|last_insert_id' app/src` | CUMPLE |
| Autoincremental a cargo de la BD | `SERIAL` en `result` | `min(id)`, `max(id)`, `count(*)` y huecos en `evidence/safe/h05-verify.txt` y `h06-verify.txt` | `\d result` y consulta de `min(id)`, `max(id)`, `count(*)` | CUMPLE |
| Locks explícitos | `app/src/db.py` y `app/src/shared_log.py` | `SKIP LOCKED`, `threading.Lock`, `flock`, `os.write` y `os.fsync`; archivo sin líneas corruptas | `grep -RniE 'SKIP LOCKED|threading.Lock|flock|os.write|os.fsync' app/src` | CUMPLE |
| Escrituras atómicas cortas | Un `os.write` en `shared_log.py` | `evidence/safe/h06-resultados.log` (200 líneas válidas), `h06-smoke-flock.txt` (600), `h07-resultados.log` (200), `h08/resultados.log` (600) y `h10/resultados-final.log` (200) | `./scripts/verify.sh`: validación regex y comparación de líneas con `COUNT(*) FROM result` | CUMPLE |
| Código en GitHub | Rama `main`, commits y tag final | `evidence/safe/h12/remoto.txt`: remoto HTTPS accesible en `f805b02`; historial local completo y tag final. La publicación de H11/H12 queda para el push manual del usuario | `git log --graph --all && git ls-remote origin` | PENDIENTE |
| Scripts de tablas y datos | `sql/01_schema.sql` y `sql/02_seed.sql` | `evidence/h03/seed_counts.txt` (dos ejecuciones dejan 200 filas) | Aplicar el seed dos veces y comparar conteos | CUMPLE |
| Informe técnico de siete secciones | `docs/informe/informe.md` e `informe.docx` | Documento con las siete secciones y el anexo de datos pendientes; el DOCX abre, muestra los nueve encabezados (título, siete secciones y anexo) y cierra | Apertura del DOCX y `grep '^## ' docs/informe/informe.md` | CUMPLE |
| Datos del equipo en el informe | Siete placeholders en `docs/equipo.md` y en el anexo del informe | Aún no se sustituyen integrantes, docente, grupo ni fecha; el anexo los declara como pendientes | `grep -n 'PENDIENTE' docs/informe/informe.md` | PENDIENTE |
| Sustentación | `docs/sustentacion.md` | 28 preguntas con respuesta corta, guion de cinco minutos y dos ensayos cronometrados: desde cero en `evidence/safe/h12/ensayo-final.txt` y del guion completo en `evidence/safe/h12/ensayo-sustentacion.txt` (17 s, 200/200 PASS) | Revisión del documento y repetición de los comandos del guion | CUMPLE |
| Ensayo desde cero | Comandos de `README.md` | `evidence/safe/h12/ensayo-final.txt`: reset autorizado, build, up, verify 200/200 PASS y down; tiempos por comando | Repetir preparación, reset confirmado, build, up, verify y down del README | CUMPLE |
| Entrega sin archivos prohibidos ni secretos | `.git/info/exclude` y archivos versionados | `evidence/safe/h12/comprobaciones-archivos.txt`, `busqueda-secretos.txt`, `finales-linea.txt` y `git-diff-check.txt` | `git ls-files`, búsqueda de secretos, comprobación CRLF y `git diff --check` | CUMPLE |
## Cobertura prevista de la rúbrica
| Criterio | Cobertura |
|---|---|
| Despliegue de contenedores | Compose, corrida completa y ensayo final. |
| Lectura concurrente | Reclamos seguros y distribución de resultados. |
| Escrituras concurrentes | Inserciones intercaladas y actividad de la BD. |
| Análisis de concurrencia | Comparación seguro/ingenuo y explicación del informe. |
| Uso explícito de locks | Locks de fila, mutex de hilos y `flock`. |
