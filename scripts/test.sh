#!/usr/bin/env bash
# =============================================================
# CourseCheck — линтер және автотесттер (оқшауланған тест ортасында)
#   1) Python venv дайындау (.venv, requirements-dev.txt)
#   2) Flake8
#   3) Уақытша PostgreSQL тест контейнерін іске қосу (tmpfs, 127.0.0.1 кездейсоқ порт)
#   4) Pytest + coverage (TEST_DATABASE_URL → тест ДҚ)
#   5) Тест контейнерін жою (негізгі ДҚ-ға ешқандай әсер жоқ)
# Қолдану: ./scripts/test.sh [--sqlite] [pytest параметрлері...]
# =============================================================
set -Eeuo pipefail
source "$(dirname "$0")/lib.sh"
trap 'on_error $LINENO' ERR

USE_PG=1
PYTEST_ARGS=()
for arg in "$@"; do
  case "$arg" in
    --sqlite) USE_PG=0 ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) PYTEST_ARGS+=("$arg") ;;
  esac
done

cd "$PROJECT_DIR"
TEST_DB_CONTAINER="coursecheck-pytest-db"
PG_IMAGE="postgres:17.12-alpine3.24"

cleanup() {
  if (( USE_PG )) && docker ps -a --format '{{.Names}}' | grep -qx "$TEST_DB_CONTAINER"; then
    docker rm -f "$TEST_DB_CONTAINER" >/dev/null && info "Тест ДҚ контейнері жойылды"
  fi
}
trap cleanup EXIT

section "1. Python ортасы"
PY="${PYTHON:-python3.12}"
command -v "$PY" >/dev/null 2>&1 || PY=python3
if [[ ! -x .venv/bin/python ]]; then
  info ".venv жасалуда ($($PY --version))"
  "$PY" -m venv .venv
fi
.venv/bin/python -m pip install -q --disable-pip-version-check -r requirements-dev.txt
ok "$(.venv/bin/python --version), тәуелділіктер орнатылған"

section "2. Flake8 (кодтың стилі және қателер)"
.venv/bin/flake8 --statistics --count app tests wsgi.py gunicorn.conf.py scripts/*.py
ok "Flake8: ескертулер жоқ"

if (( USE_PG )); then
  section "3. Уақытша PostgreSQL тест ДҚ"
  require_docker
  cleanup
  docker run -d --name "$TEST_DB_CONTAINER" \
    -e POSTGRES_DB=coursecheck_test -e POSTGRES_USER=test -e POSTGRES_PASSWORD=test \
    -p 127.0.0.1::5432 --tmpfs /var/lib/postgresql/data:rw,size=256m \
    --health-cmd "pg_isready -U test -d coursecheck_test" --health-interval 2s --health-retries 30 \
    "$PG_IMAGE" >/dev/null
  for _ in $(seq 1 60); do
    [[ "$(docker inspect -f '{{.State.Health.Status}}' "$TEST_DB_CONTAINER")" == "healthy" ]] && break
    sleep 1
  done
  [[ "$(docker inspect -f '{{.State.Health.Status}}' "$TEST_DB_CONTAINER")" == "healthy" ]] || die "Тест ДҚ іске қосылмады"
  PORT="$(docker port "$TEST_DB_CONTAINER" 5432/tcp | head -1 | awk -F: '{print $NF}')"
  export TEST_DATABASE_URL="postgresql+psycopg://test:test@127.0.0.1:${PORT}/coursecheck_test"
  ok "Тест ДҚ дайын: 127.0.0.1:${PORT}/coursecheck_test (tmpfs, тест соңында жойылады)"
else
  section "3. Тест ДҚ: жадтағы SQLite (--sqlite)"
  unset TEST_DATABASE_URL || true
fi

section "4. Pytest"
.venv/bin/python -m pytest -v --cov=app --cov-report=term-missing:skip-covered \
  --junitxml=junit-report.xml "${PYTEST_ARGS[@]+"${PYTEST_ARGS[@]}"}"
ok "Барлық тесттер сәтті өтті"
