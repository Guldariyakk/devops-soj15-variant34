#!/usr/bin/env bash
# =============================================================
# CourseCheck — жүйе күйін тексеру
#   * контейнерлер күйі (docker compose ps)
#   * қосымшаның қолжетімділігі (/health)
#   * PostgreSQL күйі (pg_isready + жазбалар саны)
#   * CPU және RAM тұтынуы (docker stats --no-stream)
#   * соңғы логтар және қателер сүзгісі
# Қолдану: ./scripts/status.sh [логтар_саны]   (әдепкі: 15)
# Шығу коды: 0 — бәрі қалыпты, 1 — ақау бар
# =============================================================
set -Eeuo pipefail
source "$(dirname "$0")/lib.sh"
trap 'on_error $LINENO' ERR

TAIL="${1:-15}"
[[ "$TAIL" =~ ^[0-9]+$ ]] || die "Логтар саны сан болуы керек: $TAIL"
cd "$PROJECT_DIR"
require_docker
load_env
problems=0

section "1. Контейнерлер күйі (docker compose ps)"
compose ps --format 'table {{.Service}}\t{{.State}}\t{{.Status}}\t{{.Ports}}'
for svc in db web; do
  st="$(container_health "$svc")"
  if [[ "$st" == "healthy" ]]; then ok "$svc: $st"; else fail "$svc: $st"; problems=$((problems + 1)); fi
done

section "2. Қосымшаның қолжетімділігі (${APP_URL}/health)"
body="$(curl -s -m 10 -w '\n%{http_code}' "${APP_URL}/health" || true)"
code="${body##*$'\n'}"
json="${body%$'\n'*}"
if [[ "$code" == "200" ]]; then
  ok "HTTP 200 — қосымша жұмыс істейді"
else
  fail "HTTP ${code:-000} — қосымшада ақау бар"
  problems=$((problems + 1))
fi
if [[ -n "$json" && "$json" == \{* ]]; then
  HEALTH_JSON="$json" python3 - <<'PY'
import json, os
d = json.loads(os.environ["HEALTH_JSON"])
c = d["checks"]
db, st = c["database"], c["storage"]
print(f"  Жалпы күйі     : {d['status']}  (нұсқа {d['version']}, uptime {d['uptime_seconds']} с)")
print(f"  Деректер қоры  : {db['status']}  latency={db.get('latency_ms')} мс  {db.get('version') or db.get('error', '')}")
print(f"  Файл қоймасы   : {st['status']}  файлдар={st.get('files', '-')}  бос={st.get('free_mb', '-')} МБ")
PY
fi

section "3. PostgreSQL күйі"
if [[ -n "$(container_id db)" ]] && compose exec -T db pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB" >/dev/null 2>&1; then
  ok "pg_isready: байланыс қабылданады"
  compose exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -F ' | ' -c \
    "SELECT 'Курстық жұмыстар: ' || count(*) FROM course_works
     UNION ALL SELECT 'Тексерілгендер: ' || count(*) FROM course_works WHERE originality IS NOT NULL
     UNION ALL SELECT 'ДҚ өлшемі: ' || pg_size_pretty(pg_database_size(current_database()))
     UNION ALL SELECT 'Белсенді қосылымдар: ' || count(*) FROM pg_stat_activity WHERE datname = current_database();" \
    | sed 's/^/  /'
else
  fail "PostgreSQL жауап бермейді"
  problems=$((problems + 1))
fi

section "4. Ресурстарды тұтыну (docker stats --no-stream)"
ids="$(compose ps -q)"
if [[ -n "$ids" ]]; then
  # shellcheck disable=SC2086
  docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.NetIO}}\t{{.PIDs}}' $ids
else
  warn "Іске қосылған контейнер жоқ"
fi

section "5. Docker томдары"
docker volume ls --filter "name=${COMPOSE_PROJECT_NAME}_" --format 'table {{.Name}}\t{{.Driver}}'

section "6. Соңғы ${TAIL} лог жазбасы (web)"
compose logs --no-color --tail="$TAIL" web 2>/dev/null || warn "web логтары қолжетімсіз"

section "7. Қателер сүзгісі (соңғы 500 жолдағы WARNING/ERROR)"
errors="$(compose logs --no-color --tail=500 web db 2>/dev/null | grep -E '"level": "(ERROR|WARNING|CRITICAL)"|ERROR|FATAL' || true)"
if [[ -n "$errors" ]]; then
  printf '%s\n' "$errors" | tail -n 10
  warn "Табылған қате/ескерту жолдары: $(printf '%s\n' "$errors" | wc -l | tr -d ' ')"
else
  ok "Қате жазбалары табылмады"
fi

section "Қорытынды"
if (( problems == 0 )); then
  ok "Жүйе толық жұмыс істейді: ${APP_URL}"
else
  fail "Табылған ақаулар саны: ${problems}"
  exit 1
fi
