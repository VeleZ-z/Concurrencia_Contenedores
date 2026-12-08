#!/usr/bin/env bash
set -euo pipefail

export DOCKER_HOST="${DOCKER_HOST:-unix:///run/user/1000/podman/podman.sock}"

if (( $# != 1 )); then
  echo "Uso: $0 <directorio>" >&2
  exit 2
fi

cd "$(dirname "${BASH_SOURCE[0]}")/.."
mkdir -p "$1"
DESTINO=$(cd "$1" && pwd)

COMPOSE=(podman compose -p concurrencia)
WORKERS=(worker-1 worker-2 worker-3 worker-4 worker-5 worker-6)
PROYECTO=com.docker.compose.project=concurrencia
SERVICIO=com.docker.compose.service

set -a
# shellcheck disable=SC1091
source .env
set +a

consulta() {
  "${COMPOSE[@]}" exec -T db psql -tA -F '|' \
    -U "${POSTGRES_USER:-lab_user}" -d "${POSTGRES_DB:-concurrencia}" -c "$1"
}

id_servicio() {
  local servicio="$1"
  local estado="$2"
  podman ps -aq \
    --filter "label=${PROYECTO}" \
    --filter "label=${SERVICIO}=${servicio}" \
    --filter "status=${estado}" | head -n 1
}

workers_en_ejecucion() {
  local servicio id
  local total=0
  for servicio in "${WORKERS[@]}"; do
    id=$(id_servicio "$servicio" running)
    if [[ -n "$id" ]]; then
      total=$((total + 1))
    fi
  done
  printf '%s\n' "$total"
}

echo "INFO | esperando workers en ejecución (máximo 120 s)"
limite=$((SECONDS + 120))
while (( SECONDS < limite )); do
  if (( $(workers_en_ejecucion) > 0 )); then
    break
  fi
  sleep 1
done

if (( $(workers_en_ejecucion) == 0 )); then
  echo "FAIL | no apareció ningún worker en ejecución; no hubo capturas" >&2
  exit 1
fi

capturas=0
while (( $(workers_en_ejecucion) > 0 )); do
  marca=$(date -u +%Y%m%dT%H%M%SZ)
  podman ps -a --filter "label=${PROYECTO}" \
    --format 'table {{.Names}}\t{{.Status}}\t{{.Image}}' \
    > "$DESTINO/ps-${marca}.txt"

  mapfile -t activos < <(podman ps -q --filter "label=${PROYECTO}")
  if (( ${#activos[@]} > 0 )); then
    if ! podman stats --no-stream "${activos[@]}" \
      > "$DESTINO/stats-${marca}.txt" 2>&1; then
      echo "INFO | stats no disponible en la captura ${marca}" >&2
    fi
  fi

  if ! consulta "SELECT now() AT TIME ZONE 'UTC' AS captured_at, status, COUNT(*) FROM input GROUP BY status ORDER BY status;" \
    > "$DESTINO/input-${marca}.txt" 2>&1; then
    echo "INFO | estados de input no disponibles en la captura ${marca}" >&2
  fi

  if ! consulta "SELECT now() AT TIME ZONE 'UTC' AS captured_at, pid, application_name, state, wait_event_type, wait_event, left(query, 120) AS query FROM pg_stat_activity WHERE datname = current_database() AND application_name LIKE 'worker-%' ORDER BY application_name, pid;" \
    > "$DESTINO/activity-${marca}.txt" 2>&1; then
    echo "INFO | pg_stat_activity no disponible en la captura ${marca}" >&2
  fi

  capturas=$((capturas + 1))
  sleep 2
done

if (( capturas == 0 )); then
  echo "FAIL | no se obtuvo ninguna captura durante la ejecución" >&2
  exit 1
fi
printf 'capturas_periodicas=%s\n' "$capturas" > "$DESTINO/capturas-conteo.txt"

echo "INFO | workers terminados; guardando evidencias finales (${capturas} capturas)"
"${COMPOSE[@]}" ps -a > "$DESTINO/compose-ps.txt" 2>&1
"${COMPOSE[@]}" exec -T db psql -v ON_ERROR_STOP=1 \
  -U "${POSTGRES_USER:-lab_user}" -d "${POSTGRES_DB:-concurrencia}" \
  < sql/99_verify.sql > "$DESTINO/verify-sql.txt" 2>&1
consulta "SELECT split_part(worker_identifier, '/', 1) AS worker, COUNT(*) AS filas, MIN(date) AS primer_resultado, MAX(date) AS ultimo_resultado FROM result GROUP BY 1 ORDER BY 1;" \
  > "$DESTINO/distribucion-contenedores.txt"

mkdir -p /tmp/opencode
combinado_tmp=$(mktemp /tmp/opencode/h08-logs.XXXXXX)
trap 'rm -f "$combinado_tmp"' EXIT
for servicio in db init "${WORKERS[@]}"; do
  id=$(id_servicio "$servicio" exited)
  if [[ -z "$id" ]]; then
    id=$(podman ps -aq --filter "label=${PROYECTO}" \
      --filter "label=${SERVICIO}=${servicio}" | head -n 1)
  fi
  if [[ -z "$id" ]]; then
    echo "FAIL | no se encontró el contenedor de ${servicio}" >&2
    exit 1
  fi

  podman logs -t "$id" > "$DESTINO/logs-${servicio}.txt" 2>&1
  if [[ "$servicio" != "db" ]]; then
    podman logs -t "$id" 2>&1 | awk -v servicio="$servicio" '{
      marca=$1
      sub(/^[^ ]+ +/, "")
      print marca " | " servicio " | " $0
    }' >> "$combinado_tmp"
  fi
done
sort "$combinado_tmp" > "$DESTINO/logs-combinados.txt"

podman run --rm -v concurrencia_shared_data:/shared:ro \
  --entrypoint cat docker.io/library/alpine:3.20 /shared/resultados.log \
  > "$DESTINO/resultados.log"
wc -l "$DESTINO/resultados.log" > "$DESTINO/resultados-wc.txt"
tail -n 20 "$DESTINO/resultados.log" > "$DESTINO/resultados-tail.txt"

(
  cd "$DESTINO"
  find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS
)
echo "PASS | evidencias guardadas en $DESTINO"
