#!/usr/bin/env bash
# =============================================================
# CourseCheck — Bash скрипттеріне ортақ функциялар
# Қолдану: source "$(dirname "$0")/lib.sh"
# =============================================================

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_PROJECT="coursecheck"
export COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-$COMPOSE_PROJECT}"

if [[ -t 1 ]]; then
  C_RED=$'\033[0;31m'; C_GREEN=$'\033[0;32m'; C_YELLOW=$'\033[0;33m'
  C_BLUE=$'\033[0;34m'; C_BOLD=$'\033[1m'; C_RESET=$'\033[0m'
else
  C_RED=""; C_GREEN=""; C_YELLOW=""; C_BLUE=""; C_BOLD=""; C_RESET=""
fi

ts()      { date '+%Y-%m-%d %H:%M:%S'; }
info()    { printf '%s [%sINFO%s] %s\n' "$(ts)" "$C_BLUE" "$C_RESET" "$*"; }
ok()      { printf '%s [%s OK %s] %s\n' "$(ts)" "$C_GREEN" "$C_RESET" "$*"; }
warn()    { printf '%s [%sWARN%s] %s\n' "$(ts)" "$C_YELLOW" "$C_RESET" "$*" >&2; }
fail()    { printf '%s [%sFAIL%s] %s\n' "$(ts)" "$C_RED" "$C_RESET" "$*" >&2; }
die()     { fail "$*"; exit 1; }
section() { printf '\n%s==== %s ====%s\n' "$C_BOLD" "$*" "$C_RESET"; }

on_error() {
  local code=$? line=${1:-?}
  fail "Скрипт ${BASH_SOURCE[1]##*/} ${line}-жолда тоқтады (код: ${code})"
  exit "$code"
}

require_cmd() {
  local cmd
  for cmd in "$@"; do
    command -v "$cmd" >/dev/null 2>&1 || die "'$cmd' командасы табылмады. Орнатыңыз да, қайталаңыз."
  done
}

require_docker() {
  require_cmd docker
  docker info >/dev/null 2>&1 || die "Docker daemon қолжетімсіз. Docker Desktop-ты іске қосыңыз."
  docker compose version >/dev/null 2>&1 || die "Docker Compose v2 табылмады."
}

load_env() {
  local env_file="${PROJECT_DIR}/.env"
  [[ -f "$env_file" ]] || die ".env табылмады. Жасаңыз: cp .env.example .env және құпия мәндерді толтырыңыз."
  set -a
  # shellcheck disable=SC1090
  source "$env_file"
  set +a
  WEB_PORT="${WEB_PORT:-8085}"
  APP_URL="http://localhost:${WEB_PORT}"
}

compose() {
  docker compose --project-directory "$PROJECT_DIR" -f "${PROJECT_DIR}/docker-compose.yml" "$@"
}

container_id() {
  compose ps -q "$1" 2>/dev/null
}

container_health() {
  local cid
  cid="$(container_id "$1")"
  [[ -n "$cid" ]] || { echo "missing"; return; }
  docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$cid" 2>/dev/null || echo "missing"
}

# wait_healthy <service> [timeout_seconds]
wait_healthy() {
  local service="$1" timeout="${2:-120}" waited=0 status
  info "'${service}' сервисі healthy күйге өткенше күтеміз (ең көбі ${timeout} с)…"
  while (( waited < timeout )); do
    status="$(container_health "$service")"
    if [[ "$status" == "healthy" ]]; then
      ok "'${service}' — healthy (${waited} с)"
      return 0
    fi
    sleep 3
    waited=$((waited + 3))
  done
  fail "'${service}' ${timeout} с ішінде healthy болмады (соңғы күйі: ${status})"
  return 1
}

# http_check <url> [expected_code]
http_check() {
  local url="$1" expected="${2:-200}" code
  code="$(curl -s -o /dev/null -m 10 -w '%{http_code}' "$url" || true)"
  [[ "$code" == "$expected" ]]
}

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$@"; else shasum -a 256 "$@"; fi
}
