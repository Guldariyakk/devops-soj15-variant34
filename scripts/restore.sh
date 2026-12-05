#!/usr/bin/env bash
# =============================================================
# CourseCheck — резервтік көшірмеден қалпына келтіру (restore)
#
# Қауіпсіз әдепкі режим: --target test
#   Архив бөлек, оқшауланған Compose жобасына (coursecheck-restore) қалпына келтіріледі:
#   өз томдары (coursecheck-restore_*), өз желілері, веб-порт 127.0.0.1:${RESTORE_WEB_PORT:-8095}.
#   Негізгі ДҚ мен файлдарға ЕШҚАНДАЙ әсер етпейді.
#
# Негізгі ортаны қалпына келтіру: --target main --yes
#   Алдымен ағымдағы күйдің қауіпсіздік көшірмесі жасалады, содан кейін ғана деректер ауыстырылады.
#
# Қолдану:
#   ./scripts/restore.sh latest                       # соңғы архивті тест ортасына
#   ./scripts/restore.sh backups/<архив>.tar.gz --cleanup   # тексеріп, тест ортасын жою
#   ./scripts/restore.sh backups/<архив>.tar.gz --target main --yes
# =============================================================
set -Eeuo pipefail
source "$(dirname "$0")/lib.sh"
trap 'on_error $LINENO' ERR

TARGET="test"
CONFIRMED=0
CLEANUP=0
ARCHIVE=""
while (( $# )); do
  case "$1" in
    --target) TARGET="${2:-}"; shift ;;
    --yes) CONFIRMED=1 ;;
    --cleanup) CLEANUP=1 ;;
    -h|--help) sed -n '2,18p' "$0"; exit 0 ;;
    -*) die "Белгісіз параметр: $1" ;;
    *) ARCHIVE="$1" ;;
  esac
  shift
done
[[ "$TARGET" == "test" || "$TARGET" == "main" ]] || die "--target тек 'test' немесе 'main' болуы мүмкін"

cd "$PROJECT_DIR"
require_docker
load_env
WEB_IMAGE="coursecheck-web:1.0.0"

if [[ -z "$ARCHIVE" || "$ARCHIVE" == "latest" ]]; then
  ARCHIVE="$(ls -1t backups/coursecheck_backup_*.tar.gz 2>/dev/null | head -n 1 || true)"
  [[ -n "$ARCHIVE" ]] || die "backups/ папкасында архив жоқ. Алдымен ./scripts/backup.sh орындаңыз."
fi

section "1. Архивті тексеру"
"$PROJECT_DIR/scripts/backup.sh" --verify "$ARCHIVE"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
tar xzf "$ARCHIVE" -C "$WORK"
EXPECTED_WORKS="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["works"])' "$WORK/metadata.json")"
EXPECTED_MATCHES="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["matches"])' "$WORK/metadata.json")"
EXPECTED_FILES="$(grep -c . "$WORK/uploads.sha256" || true)"
info "Күтілетін мәндер: жұмыстар=${EXPECTED_WORKS}, сәйкестіктер=${EXPECTED_MATCHES}, файлдар=${EXPECTED_FILES}"

# ---------------------------------------------------------------
if [[ "$TARGET" == "test" ]]; then
  RPROJECT="${COMPOSE_PROJECT}-restore"
  RPORT="${RESTORE_WEB_PORT:-8095}"
  rc() { WEB_PORT="$RPORT" docker compose -p "$RPROJECT" --project-directory "$PROJECT_DIR" -f "$PROJECT_DIR/docker-compose.yml" "$@"; }
  rhealth() {
    local cid; cid="$(rc ps -q "$1")"
    [[ -n "$cid" ]] && docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$cid" || echo missing
  }
  rwait() {
    local s="$1" t=0
    while (( t < 180 )); do [[ "$(rhealth "$s")" == "healthy" ]] && { ok "${RPROJECT}/${s} — healthy"; return 0; }; sleep 3; t=$((t + 3)); done
    die "${RPROJECT}/${s} healthy болмады"
  }

  section "2. Оқшауланған тест ортасы: ${RPROJECT} (порт ${RPORT})"
  rc down -v --remove-orphans >/dev/null 2>&1 || true
  rc up -d --no-build db
  rwait db

  section "3. ДҚ-ны SQL-дамптан қалпына келтіру"
  gzip -dc "$WORK/database.sql.gz" | rc exec -T db psql -v ON_ERROR_STOP=1 -q -U "$POSTGRES_USER" -d "$POSTGRES_DB" >/dev/null
  ok "SQL-дамп ${RPROJECT}-db ішіне жүктелді"

  section "4. Файлдарды uploads томына қалпына келтіру"
  rc up -d --no-build web
  rwait web
  rc exec -T web tar xzf - -C /app/uploads < "$WORK/uploads.tar.gz"
  ok "uploads.tar.gz ${RPROJECT}_uploads_data томына шығарылды"

  section "5. Тексеру: жазбалар саны"
  rq() { rc exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -c "$1"; }
  GOT_WORKS="$(rq 'SELECT count(*) FROM course_works;')"
  GOT_MATCHES="$(rq 'SELECT count(*) FROM similarity_matches;')"
  printf '  %-22s күтілген=%-5s қалпына келтірілген=%s\n' "course_works" "$EXPECTED_WORKS" "$GOT_WORKS" "similarity_matches" "$EXPECTED_MATCHES" "$GOT_MATCHES"
  [[ "$GOT_WORKS" == "$EXPECTED_WORKS" && "$GOT_MATCHES" == "$EXPECTED_MATCHES" ]] || die "Жазбалар саны сәйкес емес!"
  ok "Жазбалар саны сәйкес"

  section "6. Тексеру: файлдардың SHA-256 бақылау сомалары"
  rc exec -T web sh -c 'cd /app/uploads && sha256sum -c -' < "$WORK/uploads.sha256" > "$WORK/check.txt"
  GOT_OK="$(grep -c ': OK$' "$WORK/check.txt" || true)"
  head -n 5 "$WORK/check.txt" | sed 's/^/  /'
  [[ "$GOT_OK" == "$EXPECTED_FILES" ]] || die "Бақылау сомалары сәйкес емес: OK=${GOT_OK}/${EXPECTED_FILES}"
  ok "Барлық ${GOT_OK}/${EXPECTED_FILES} файлдың SHA-256 сомасы сәйкес"

  section "7. Тексеру: қалпына келтірілген қосымша"
  curl -s -m 10 "http://localhost:${RPORT}/health" | python3 -c 'import json,sys; d=json.load(sys.stdin); print("  /health:", d["status"], "| db:", d["checks"]["database"]["status"], "| storage files:", d["checks"]["storage"].get("files"))'
  http_check "http://localhost:${RPORT}/health" 200 || die "Қалпына келтірілген қосымшаның /health жауабы 200 емес"
  API_TOTAL="$(curl -s -m 10 "http://localhost:${RPORT}/api/v1/stats" | python3 -c 'import json,sys; print(json.load(sys.stdin)["summary"]["total"])')"
  [[ "$API_TOTAL" == "$EXPECTED_WORKS" ]] || die "API бойынша жұмыстар саны сәйкес емес: ${API_TOTAL}"
  ok "REST API: ${API_TOTAL} жұмыс; қалпына келтірілген сайт: http://localhost:${RPORT}"

  if (( CLEANUP )); then
    section "8. Тест ортасын жою (тек ${RPROJECT}_* томдары)"
    rc down -v --remove-orphans
    ok "Тест ортасы жойылды; негізгі 'coursecheck' жобасы өзгеріссіз"
  else
    info "Тест ортасы қаралу үшін қалдырылды. Жою: docker compose -p ${RPROJECT} down -v"
  fi
  ok "ҚАЛПЫНА КЕЛТІРУ ТЕСТІ СӘТТІ: $(basename "$ARCHIVE")"
  exit 0
fi

# ---------------------------------------------------------------
section "2. НЕГІЗГІ ортаны қалпына келтіру"
(( CONFIRMED )) || die "Негізгі ДҚ мен файлдар ауыстырылады. Растау үшін --yes параметрін қосыңыз."
info "Қауіпсіздік үшін ағымдағы күйдің резервтік көшірмесі жасалады…"
"$PROJECT_DIR/scripts/backup.sh"
compose stop web
gzip -dc "$WORK/database.sql.gz" | compose exec -T db psql -v ON_ERROR_STOP=1 -q -U "$POSTGRES_USER" -d "$POSTGRES_DB" >/dev/null
ok "ДҚ қалпына келтірілді"
docker run --rm -i --network none -v "${COMPOSE_PROJECT_NAME}_uploads_data:/data" --entrypoint sh "$WEB_IMAGE" \
  -c 'find /data -mindepth 1 -delete && tar xzf - -C /data' < "$WORK/uploads.tar.gz"
docker run --rm -i --network none -v "${COMPOSE_PROJECT_NAME}_uploads_data:/data:ro" --entrypoint sh "$WEB_IMAGE" \
  -c 'cd /data && sha256sum -c --quiet -' < "$WORK/uploads.sha256" || die "Файлдардың бақылау сомалары сәйкес емес"
ok "Файлдар қалпына келтірілді және SHA-256 бойынша тексерілді"
compose start web
wait_healthy web 180
GOT_WORKS="$(compose exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -c 'SELECT count(*) FROM course_works;')"
[[ "$GOT_WORKS" == "$EXPECTED_WORKS" ]] || die "Жазбалар саны сәйкес емес: ${GOT_WORKS} != ${EXPECTED_WORKS}"
ok "Негізгі орта қалпына келтірілді: ${GOT_WORKS} жұмыс, ${APP_URL}"
