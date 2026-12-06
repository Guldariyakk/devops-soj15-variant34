#!/usr/bin/env bash
# =============================================================
# CourseCheck — ДҚ істен шығуын модельдеу (отказоустойчивость)
#   1) Қалыпты жұмысты тексеру
#   2) ТЕК осы жобаның PostgreSQL контейнерін тоқтату (docker compose stop db)
#   3) /health → 503 және web контейнерінің healthcheck → unhealthy күйін тіркеу
#   4) Логтардағы қате хабарламаларын талдау
#   5) PostgreSQL-ді қайта іске қосу
#   6) Жүйенің толық қалпына келгенін және деректердің сақталғанын тексеру
# Скрипт кез келген жағдайда (қате болса да) ДҚ-ны қайта іске қосады.
# =============================================================
set -Eeuo pipefail
source "$(dirname "$0")/lib.sh"
trap 'on_error $LINENO' ERR

cd "$PROJECT_DIR"
require_docker
load_env

restore_db() {
  if [[ "$(container_health db)" != "healthy" ]]; then
    warn "Қауіпсіздік шарасы: db қайта іске қосылуда…"
    compose start db >/dev/null 2>&1 || true
  fi
}
trap restore_db EXIT

health_line() {
  local raw
  raw="$(curl -s -m 8 -w ' HTTP=%{http_code}' "${APP_URL}/health" || true)"
  HEALTH_RAW="$raw" python3 - <<'PY'
import json, os
raw = os.environ["HEALTH_RAW"]
body, _, code = raw.rpartition(" HTTP=")
try:
    d = json.loads(body)
    db = d["checks"]["database"]
    detail = db.get("error") or db.get("version", "")
    print(f"HTTP {code} | status={d['status']} | database={db['status']} {detail}")
except ValueError:
    print(f"HTTP {code} | жауап JSON емес")
PY
}

section "1. Қалыпты күй"
compose ps --format 'table {{.Service}}\t{{.Status}}'
health_line
http_check "${APP_URL}/health" 200 || die "Тест басында жүйе қалыпты емес"
BEFORE="$(compose exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -c 'SELECT count(*) FROM course_works;')"
ok "Жүйе жұмыс істейді; ДҚ-дағы жұмыстар: ${BEFORE}"

section "2. PostgreSQL контейнерін тоқтату (тек coursecheck-db)"
T0="$(date +%s)"
compose stop db
compose ps --format 'table {{.Service}}\t{{.Status}}'

section "3. Ақауды анықтау"
for _ in $(seq 1 10); do
  code="$(curl -s -o /dev/null -m 8 -w '%{http_code}' "${APP_URL}/health" || true)"
  [[ "$code" == "503" ]] && break
  sleep 1
done
health_line
[[ "$code" == "503" ]] && ok "/health ДҚ ақауын анықтады: HTTP 503 ($(( $(date +%s) - T0 )) с)" || die "/health 503 қайтармады (HTTP $code)"
page="$(curl -s -o /dev/null -m 8 -w '%{http_code}' "${APP_URL}/" || true)"
info "Басты бет: HTTP ${page} (пайдаланушыға «Деректер қоры қолжетімсіз» беті көрсетіледі)"
info "Docker healthcheck web контейнерін unhealthy деп белгілегенше күтеміз (interval 10s × retries 3)…"
for _ in $(seq 1 30); do
  st="$(container_health web)"
  [[ "$st" == "unhealthy" ]] && break
  sleep 3
done
compose ps --format 'table {{.Service}}\t{{.Status}}'
[[ "$st" == "unhealthy" ]] && ok "Docker healthcheck: web → unhealthy ($(( $(date +%s) - T0 )) с)" || warn "web күйі: $st"

section "4. Логтардағы қате хабарламалары"
compose logs --no-color --since "$(( $(date +%s) - T0 + 5 ))s" web 2>/dev/null \
  | grep -E '"level": "(ERROR|WARNING)"' | tail -n 6 || warn "Қате жолдары табылмады"

section "5. PostgreSQL-ді қайта іске қосу"
T1="$(date +%s)"
compose start db
wait_healthy db 120
for _ in $(seq 1 30); do http_check "${APP_URL}/health" 200 && break; sleep 2; done
health_line
ok "/health қайтадан 200 ($(( $(date +%s) - T1 )) с)"
wait_healthy web 120

section "6. Қалпына келуді тексеру"
AFTER="$(compose exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -c 'SELECT count(*) FROM course_works;')"
compose ps --format 'table {{.Service}}\t{{.Status}}'
[[ "$AFTER" == "$BEFORE" ]] && ok "Деректер сақталды: ${AFTER} жұмыс (тоқтатуға дейін: ${BEFORE})" || die "Деректер саны өзгерді: ${BEFORE} → ${AFTER}"
http_check "${APP_URL}/" 200 && ok "Басты бет қайтадан HTTP 200"
ok "ДҚ ІСТЕН ШЫҒУЫН МОДЕЛЬДЕУ АЯҚТАЛДЫ: жүйе толық қалпына келді"
