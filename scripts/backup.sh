#!/usr/bin/env bash
# =============================================================
# CourseCheck — резервтік көшіру (backup)
#   1) PostgreSQL: pg_dump → database.sql.gz (SQL-дамп)
#   2) uploads_data Docker Volume → uploads.tar.gz + әр файлдың SHA-256 тізімі
#   3) metadata.json (жазбалар/файлдар саны, нұсқалар) және SHA256SUMS
#   4) backups/coursecheck_backup_YYYY-MM-DD_HH-MM-SS.tar.gz (+ .sha256)
#   5) Архивтің тұтастығын тексеру, ескі архивтерді ротациялау (BACKUP_KEEP)
#
# Қолдану:
#   ./scripts/backup.sh                    # жаңа резервтік көшірме жасау
#   ./scripts/backup.sh --verify <архив>   # бар архивтің тұтастығын тексеру
#
# Тұрақты кесте (cron, күн сайын 02:30):
#   30 2 * * * cd $HOME/devops-soj15-variant34 && ./scripts/backup.sh >> backups/backup.log 2>&1
# =============================================================
set -Eeuo pipefail
source "$(dirname "$0")/lib.sh"
trap 'on_error $LINENO' ERR

BACKUP_DIR="${BACKUP_DIR:-${PROJECT_DIR}/backups}"
WEB_IMAGE="coursecheck-web:1.0.0"

# verify_archive <path> — сыртқы .sha256, ішкі SHA256SUMS, gzip және дамп маркерін тексеру
verify_archive() {
  local archive="$1" tmp
  [[ -f "$archive" ]] || die "Архив табылмады: $archive"
  info "Тұтастықты тексеру: $(basename "$archive")"
  if [[ -f "${archive}.sha256" ]]; then
    (cd "$(dirname "$archive")" && sha256_of -c "$(basename "$archive").sha256" >/dev/null) \
      || die "Архивтің SHA-256 сомасы сәйкес келмейді (бүлінген немесе өзгертілген)"
    ok "Архивтің SHA-256 сомасы сәйкес"
  else
    warn "${archive}.sha256 табылмады — сыртқы бақылау сомасы тексерілмеді"
  fi
  gzip -t "$archive" || die "Архив gzip ретінде бүлінген"
  tmp="$(mktemp -d)"
  tar xzf "$archive" -C "$tmp"
  for f in database.sql.gz uploads.tar.gz uploads.sha256 metadata.json SHA256SUMS; do
    [[ -f "$tmp/$f" ]] || { rm -rf "$tmp"; die "Архивте $f жоқ"; }
  done
  (cd "$tmp" && sha256_of -c SHA256SUMS >/dev/null) || { rm -rf "$tmp"; die "Ішкі файлдардың SHA-256 сомалары сәйкес емес"; }
  ok "Ішкі файлдардың SHA-256 сомалары сәйкес (SHA256SUMS)"
  gzip -t "$tmp/database.sql.gz" "$tmp/uploads.tar.gz" || { rm -rf "$tmp"; die "Ішкі gzip файлдары бүлінген"; }
  gzip -dc "$tmp/database.sql.gz" | tail -n 5 | grep -q "PostgreSQL database dump complete" \
    || { rm -rf "$tmp"; die "SQL-дамп толық емес (аяқталу маркері жоқ)"; }
  ok "SQL-дамп толық (\"PostgreSQL database dump complete\")"
  local in_tar in_sums
  in_tar="$(tar tzf "$tmp/uploads.tar.gz" | grep -cv '/$' || true)"
  in_sums="$(grep -c . "$tmp/uploads.sha256" || true)"
  [[ "$in_tar" == "$in_sums" ]] || { rm -rf "$tmp"; die "Файлдар саны сәйкес емес: tar=$in_tar, sha256=$in_sums"; }
  ok "Файлдар архиві: ${in_tar} файл, бақылау сомаларының тізімі сәйкес"
  python3 -c 'import json,sys; m=json.load(open(sys.argv[1])); print("  metadata: жұмыстар={works} сәйкестіктер={matches} файлдар={files} құрылған={created_at}".format(**m))' "$tmp/metadata.json"
  rm -rf "$tmp"
  ok "Резервтік көшірме тұтас және қалпына келтіруге жарамды"
}

if [[ "${1:-}" == "--verify" ]]; then
  [[ -n "${2:-}" ]] || die "Қолдану: $0 --verify <архив>"
  verify_archive "$2"
  exit 0
fi
[[ "${1:-}" =~ ^(-h|--help)$ ]] && { sed -n '2,17p' "$0"; exit 0; }

cd "$PROJECT_DIR"
require_docker
load_env
mkdir -p "$BACKUP_DIR"
KEEP="${BACKUP_KEEP:-14}"
STAMP="$(date '+%Y-%m-%d_%H-%M-%S')"
NAME="coursecheck_backup_${STAMP}"
ARCHIVE="${BACKUP_DIR}/${NAME}.tar.gz"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

section "CourseCheck резервтік көшіру: ${NAME}"
[[ "$(container_health db)" == "healthy" ]] || die "db контейнері healthy емес — алдымен ./scripts/deploy.sh орындаңыз"
VOLUME="${COMPOSE_PROJECT_NAME}_uploads_data"
docker volume inspect "$VOLUME" >/dev/null 2>&1 || die "Docker volume табылмады: $VOLUME"
docker image inspect "$WEB_IMAGE" >/dev/null 2>&1 || die "$WEB_IMAGE образы жоқ — ./scripts/deploy.sh орындаңыз"

section "1. PostgreSQL дампы (pg_dump)"
compose exec -T db pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  --clean --if-exists --no-owner --no-privileges --encoding=UTF8 | gzip -9 > "$WORK/database.sql.gz"
gzip -dc "$WORK/database.sql.gz" | tail -n 5 | grep -q "PostgreSQL database dump complete" || die "pg_dump толық аяқталмады"
ok "database.sql.gz — $(du -h "$WORK/database.sql.gz" | cut -f1)"

psql_q() { compose exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -c "$1"; }
WORKS="$(psql_q 'SELECT count(*) FROM course_works;')"
MATCHES="$(psql_q 'SELECT count(*) FROM similarity_matches;')"
PG_VERSION="$(psql_q 'SHOW server_version;')"
info "Жазбалар: course_works=${WORKS}, similarity_matches=${MATCHES} (PostgreSQL ${PG_VERSION})"

section "2. Жүктелген файлдар (${VOLUME})"
# Том тек оқу режимінде, желісіз, бөлек уақытша контейнерде архивтеледі
vol_run() {
  docker run --rm --network none --read-only -v "${VOLUME}:/data:ro" --entrypoint sh "$WEB_IMAGE" -c "$1"
}
vol_run 'cd /data && tar czf - --exclude=".healthcheck-*" .' > "$WORK/uploads.tar.gz"
vol_run 'cd /data && find . -type f ! -name ".healthcheck-*" -print0 | sort -z | xargs -0 -r sha256sum' > "$WORK/uploads.sha256"
FILES="$(grep -c . "$WORK/uploads.sha256" || true)"
ok "uploads.tar.gz — ${FILES} файл, $(du -h "$WORK/uploads.tar.gz" | cut -f1)"

section "3. Метадеректер және бақылау сомалары"
python3 - "$WORK/metadata.json" <<PY
import json, sys
json.dump({
    "project": "CourseCheck — Антиплагиат жүйесі",
    "backup_name": "${NAME}",
    "created_at": "$(date -u '+%Y-%m-%dT%H:%M:%SZ')",
    "works": int("${WORKS}"),
    "matches": int("${MATCHES}"),
    "files": int("${FILES}"),
    "postgres_version": "${PG_VERSION}",
    "database": "${POSTGRES_DB}",
    "volume": "${VOLUME}",
}, open(sys.argv[1], "w"), ensure_ascii=False, indent=2)
PY
(cd "$WORK" && sha256_of database.sql.gz uploads.tar.gz uploads.sha256 metadata.json > SHA256SUMS)
sed 's/^/  /' "$WORK/SHA256SUMS"

section "4. Архив"
tar czf "$ARCHIVE" -C "$WORK" database.sql.gz uploads.tar.gz uploads.sha256 metadata.json SHA256SUMS
(cd "$BACKUP_DIR" && sha256_of "${NAME}.tar.gz" > "${NAME}.tar.gz.sha256")
chmod 600 "$ARCHIVE" "${ARCHIVE}.sha256"
ok "Архив: ${ARCHIVE} ($(du -h "$ARCHIVE" | cut -f1))"

section "5. Тұтастықты тексеру"
verify_archive "$ARCHIVE"

section "6. Ротация (соңғы ${KEEP} архив сақталады)"
old="$(ls -1t "$BACKUP_DIR"/coursecheck_backup_*.tar.gz 2>/dev/null | tail -n +$((KEEP + 1)) || true)"
if [[ -n "$old" ]]; then
  while IFS= read -r f; do rm -f "$f" "${f}.sha256"; info "Ескі архив жойылды: $(basename "$f")"; done <<< "$old"
else
  ok "Жоюға арналған ескі архив жоқ"
fi
printf '%s backup=%s works=%s files=%s status=OK\n' "$(ts)" "$(basename "$ARCHIVE")" "$WORKS" "$FILES" >> "$BACKUP_DIR/backup.log"
ok "Резервтік көшіру сәтті аяқталды"
