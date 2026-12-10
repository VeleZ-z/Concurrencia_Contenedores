#!/usr/bin/env bash
set -euo pipefail

export DOCKER_HOST="${DOCKER_HOST:-unix:///run/user/$(id -u)/podman/podman.sock}"

cd "$(dirname "${BASH_SOURCE[0]}")/.."

COMPOSE=(podman compose -p concurrencia)
WORKERS=(worker-1 worker-2 worker-3 worker-4 worker-5 worker-6)
TIMEOUT="${VERIFY_TIMEOUT_SECONDS:-600}"
# Por defecto se copia fuera de evidence/ para no sobrescribir ejecuciones previas.
RESULTADOS_COPY="${RESULTADOS_COPY:-${TMPDIR:-/tmp}/concurrencia-resultados.log}"
FALLOS=0

set -a
# shellcheck disable=SC1091
source .env
set +a

pass() {
  printf 'PASS | %s\n' "$1"
}

fail() {
  printf 'FAIL | %s\n' "$1"
  FALLOS=1
}

contenedor_servicio() {
  local servicio="$1"
  podman ps -aq \
    --filter label=com.docker.compose.project=concurrencia \
    --filter "label=com.docker.compose.service=${servicio}" | head -n 1
}

esperar_workers() {
  if timeout "$TIMEOUT" "${COMPOSE[@]}" wait "${WORKERS[@]}"; then
    pass "los seis workers salieron"
    return 0
  fi

  echo "INFO | compose wait no está disponible o devolvió error; se usará sondeo"
  local limite=$((SECONDS + TIMEOUT))
  local pendientes servicio id estado
  while (( SECONDS < limite )); do
    pendientes=0
    for servicio in "${WORKERS[@]}"; do
      id=$(contenedor_servicio "$servicio")
      if [[ -z "$id" ]]; then
        pendientes=1
        continue
      fi
      estado=$(podman inspect --format '{{.State.Status}}' "$id")
      if [[ "$estado" != "exited" ]]; then
        pendientes=1
      fi
    done
    if (( pendientes == 0 )); then
      pass "el sondeo confirma que los seis workers terminaron"
      return 0
    fi
    sleep 2
  done

  fail "tiempo agotado esperando a los seis workers (${TIMEOUT}s)"
  return 1
}

comprobar_salida() {
  local servicio="$1"
  local id estado codigo
  id=$(contenedor_servicio "$servicio")
  if [[ -z "$id" ]]; then
    fail "no existe el contenedor del servicio ${servicio}"
    return
  fi

  read -r estado codigo < <(
    podman inspect --format '{{.State.Status}} {{.State.ExitCode}}' "$id"
  )
  if [[ "$estado" == "exited" && "$codigo" == "0" ]]; then
    pass "${servicio} terminó con código 0"
  else
    fail "${servicio}: estado=${estado}, código=${codigo}"
  fi
}

consulta() {
  "${COMPOSE[@]}" exec -T db psql -tA \
    -U "${POSTGRES_USER:-lab_user}" -d "${POSTGRES_DB:-concurrencia}" -c "$1"
}

mkdir -p "$(dirname "$RESULTADOS_COPY")"
esperar_workers || true
comprobar_salida init
for servicio in "${WORKERS[@]}"; do
  comprobar_salida "$servicio"
done

resultados=-1
if salida_sql=$("${COMPOSE[@]}" exec -T db psql -v ON_ERROR_STOP=1 \
  -U "${POSTGRES_USER:-lab_user}" -d "${POSTGRES_DB:-concurrencia}" \
  < sql/99_verify.sql 2>&1); then
  printf '%s\n' "$salida_sql"
  if grep -q 'verificación OK' <<< "$salida_sql"; then
    pass "sql/99_verify.sql confirmó la consistencia"
  else
    fail "99_verify.sql terminó sin el aviso de verificación OK"
  fi
else
  codigo=$?
  printf '%s\n' "$salida_sql"
  fail "99_verify.sql terminó con código ${codigo}"
fi

if metricas=$(consulta "SELECT (SELECT COUNT(*) FROM input), (SELECT COUNT(*) FROM result), (SELECT COUNT(*) FROM input WHERE status <> 'processed'), (SELECT COUNT(*) FROM (SELECT input_id FROM result GROUP BY input_id HAVING COUNT(*) > 1) repetidos), (SELECT COUNT(DISTINCT split_part(worker_identifier, '/', 1)) FROM result);"); then
  IFS='|' read -r entradas resultados incompletas duplicados contenedores <<< "$metricas"
  esperadas="${SEED_ROWS:-200}"

  if (( entradas == resultados && resultados == esperadas )); then
    pass "input = result = ${esperadas}"
  else
    fail "input=${entradas}, result=${resultados}, esperadas=${esperadas}"
  fi

  if (( duplicados == 0 )); then
    pass "no hay input_id repetidos"
  else
    fail "hay ${duplicados} input_id repetidos"
  fi

  if (( incompletas == 0 )); then
    pass "no hay filas pending ni in_process"
  else
    fail "hay ${incompletas} filas sin estado processed"
  fi

  if (( contenedores >= 5 )); then
    pass "${contenedores} contenedores distintos escribieron resultados"
  else
    fail "solo ${contenedores} contenedores distintos escribieron resultados (se esperan al menos 5)"
  fi
else
  fail "no se pudieron obtener las métricas de la base"
fi

if podman run --rm -v concurrencia_shared_data:/shared:ro \
  --entrypoint cat docker.io/library/alpine:3.20 /shared/resultados.log \
  > "$RESULTADOS_COPY"; then
  lineas=$(wc -l < "$RESULTADOS_COPY")
  regex='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z \| worker-[0-9]+/t[0-9]+ \| input=[0-9]+ \| [0-9a-f]{16}$'
  validas=$(grep -cE "$regex" "$RESULTADOS_COPY" || true)

  if (( lineas == resultados )); then
    pass "líneas del archivo = filas de result (${lineas})"
  else
    fail "líneas del archivo=${lineas}, filas de result=${resultados}"
  fi

  if (( lineas > 0 && validas == lineas )); then
    pass "las ${lineas} líneas cumplen el formato"
  else
    fail "líneas válidas=${validas}, total=${lineas}"
  fi
else
  fail "no se pudo copiar /shared/resultados.log del volumen compartido"
fi

# "5432/tcp" solo indica el puerto expuesto por la imagen; una publicación
# aparece como "host:puerto->5432/tcp" y es lo que este laboratorio prohíbe.
puertos=$(podman ps --filter label=com.docker.compose.project=concurrencia \
  --format '{{.Ports}}' | grep -F -- '->' || true)
if [[ -z "$puertos" ]]; then
  pass "ningún servicio publica puertos"
else
  fail "hay puertos publicados: ${puertos}"
fi

if (( FALLOS == 0 )); then
  echo "RESULTADO GENERAL: PASS"
  exit 0
fi

echo "RESULTADO GENERAL: FAIL"
exit 1
