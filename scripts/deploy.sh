#!/usr/bin/env bash
# =============================================================
# CourseCheck — автоматты орналастыру (deploy)
#   1) Docker және Compose бар-жоғын тексеру
#   2) Конфигурацияны (.env, міндетті айнымалылар, compose синтаксисі) тексеру
#   3) Образды жинау
#   4) Контейнерлерді іске қосу
#   5) Сервистер healthy болғанша күту
#   6) /health эндпоинтін тексеру және сайт адресін шығару
# Қолдану: ./scripts/deploy.sh [--no-build] [--with-monitoring]
# =============================================================
set -Eeuo pipefail
source "$(dirname "$0")/lib.sh"
trap 'on_error $LINENO' ERR

BUILD=1
PROFILE_ARGS=()
for arg in "$@"; do
  case "$arg" in
    --no-build) BUILD=0 ;;
    --with-monitoring) PROFILE_ARGS=(--profile monitoring) ;;
    -h|--help) sed -n '2,11p' "$0"; exit 0 ;;
    *) die "Белгісіз параметр: $arg (көмек: --help)" ;;
  esac
done

cd "$PROJECT_DIR"

section "1. Docker тексерісі"
require_docker
require_cmd curl
ok "Docker $(docker version --format '{{.Server.Version}}'), $(docker compose version --short | sed 's/^/Compose v/')"

section "2. Конфигурация тексерісі"
load_env
for var in SECRET_KEY POSTGRES_DB POSTGRES_USER POSTGRES_PASSWORD; do
  [[ -n "${!var:-}" ]] || die "$var .env файлында көрсетілмеген"
  [[ "${!var}" != change-me* ]] || die "$var әлі үлгі мәнінде (change-me…). Нақты құпия орнатыңыз."
done
perms="$(stat -f '%Lp' .env 2>/dev/null || stat -c '%a' .env)"
[[ "$perms" == "600" ]] || warn ".env рұқсаттары ${perms}; ұсынылатыны 600 (chmod 600 .env)"
git check-ignore -q .env 2>/dev/null && ok ".env Git-тен шығарылған (.gitignore)" || warn ".env .gitignore-да жоқ!"
compose config --quiet || die "docker-compose.yml конфигурациясында қате бар"
ok "docker-compose.yml синтаксисі дұрыс"

if (( BUILD )); then
  section "3. Образды жинау"
  compose build web
  ok "Образ жиналды: $(docker image inspect coursecheck-web:1.0.0 --format '{{.Id}}' | cut -c1-19)"
else
  section "3. Образды жинау (өткізілді: --no-build)"
fi

section "4. Контейнерлерді іске қосу"
compose ${PROFILE_ARGS[@]+"${PROFILE_ARGS[@]}"} up -d --remove-orphans
compose ps

section "5. Сервистердің дайындығын күту"
wait_healthy db 120
wait_healthy web 180

section "6. /health тексерісі"
for attempt in 1 2 3 4 5; do
  if http_check "${APP_URL}/health" 200; then
    curl -s "${APP_URL}/health" | python3 -m json.tool
    ok "Қосымша жұмыс істейді"
    break
  fi
  (( attempt == 5 )) && die "${APP_URL}/health 200 қайтармады. Логтар: docker compose logs web"
  sleep 3
done

section "Орналастыру аяқталды"
printf '%s🌐 Сайт адресі:%s  %s\n' "$C_BOLD" "$C_RESET" "$APP_URL"
printf '   Health:        %s/health\n   REST API:      %s/api/v1/stats\n   Метрикалар:    %s/metrics\n' "$APP_URL" "$APP_URL" "$APP_URL"
if (( ${#PROFILE_ARGS[@]} )); then
  printf '   Prometheus:    http://localhost:%s\n   Grafana:       http://localhost:%s\n' "${PROMETHEUS_PORT:-9090}" "${GRAFANA_PORT:-3000}"
fi
