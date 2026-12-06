#!/usr/bin/env bash
# =============================================================
# CourseCheck — базалық қауіпсіздік аудиті (DevSecOps)
#   1) Құпиялар: .env рұқсаттары, .gitignore, Git тарихы, кодтағы құпия мәндер
#   2) Контейнер пайдаланушысы (UID), capabilities, read-only FS, no-new-privileges
#   3) Жарияланған порттар және желі оқшаулауы (ДҚ сыртқа ашылмаған)
#   4) Файлдарға қол жеткізу құқықтары
#   5) HTTP қорғанысы: тақырыптар, CSRF, файл форматы/өлшемі, path traversal, SQL-инъекция
#   6) Тәуелділіктер аудиті (pip-audit)
#   7) Docker образының осалдықтары және конфигурация (Trivy)
# Қолдану: ./scripts/security-audit.sh [--skip-trivy] [--skip-pip-audit] [--trivy-offline]
#   --trivy-offline  осалдықтар базасын жаңартпай, кэштегі Trivy DB-мен тексеру
#                    (желі баяу болса; базаның күні есепте көрсетіледі)
# Есептер: docs/evidence/trivy-*.txt|json
# =============================================================
set -Eeuo pipefail
source "$(dirname "$0")/lib.sh"
trap 'on_error $LINENO' ERR

SKIP_TRIVY=0; SKIP_PIP=0; TRIVY_OFFLINE=0
for arg in "$@"; do
  case "$arg" in
    --skip-trivy) SKIP_TRIVY=1 ;;
    --trivy-offline) TRIVY_OFFLINE=1 ;;
    --skip-pip-audit) SKIP_PIP=1 ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    *) die "Белгісіз параметр: $arg" ;;
  esac
done

cd "$PROJECT_DIR"
require_docker
load_env
EVIDENCE="$PROJECT_DIR/docs/evidence"
mkdir -p "$EVIDENCE"
PASS=0; FAILED=0; WARNED=0
pass()  { ok "PASS: $*"; PASS=$((PASS + 1)); }
bad()   { fail "FAIL: $*"; FAILED=$((FAILED + 1)); }
soft()  { warn "WARN: $*"; WARNED=$((WARNED + 1)); }
check() { local msg="$1"; shift; if "$@" >/dev/null 2>&1; then pass "$msg"; else bad "$msg"; fi; }

section "1. Құпияларды басқару"
perms="$(stat -f '%Lp' .env 2>/dev/null || stat -c '%a' .env)"
[[ "$perms" == "600" ]] && pass ".env рұқсаттары 600 (тек иесі оқиды)" || bad ".env рұқсаттары ${perms} (600 болуы керек)"
check ".env файлы .gitignore арқылы шығарылған" git check-ignore -q .env
if git ls-files --error-unmatch .env >/dev/null 2>&1; then bad ".env Git индексінде бар!"; else pass ".env Git-те қадағаланбайды"; fi
[[ -z "$(git log --all --oneline -- .env 2>/dev/null)" ]] && pass ".env Git тарихында ешқашан болмаған" || bad ".env Git тарихында табылды"
leaked=0
for var in SECRET_KEY API_TOKEN POSTGRES_PASSWORD GRAFANA_ADMIN_PASSWORD; do
  val="${!var:-}"
  [[ ${#val} -ge 8 ]] || continue
  if git grep -q -F -e "$val" -- . 2>/dev/null; then bad "$var мәні Git-тегі файлда кездеседі!"; leaked=1; fi
done
(( leaked == 0 )) && pass "Нақты құпия мәндер Git-тегі файлдарда жоқ"
grep -q "change-me" .env.example && pass ".env.example тек үлгі мәндерді қамтиды" || soft ".env.example тексеріңіз"
for var in SECRET_KEY POSTGRES_PASSWORD API_TOKEN; do
  val="${!var:-}"
  [[ ${#val} -ge 32 ]] && pass "$var ұзындығы ${#val} таңба (≥32)" || soft "$var қысқа (${#val} таңба)"
done

section "2. Контейнердің артықшылықтары"
WEB="$(container_id web)"; DB="$(container_id db)"
[[ -n "$WEB" && -n "$DB" ]] || die "Контейнерлер іске қосылмаған: ./scripts/deploy.sh"
uid_line="$(compose exec -T web id)"
info "web: ${uid_line}"
[[ "$uid_line" == uid=10001\(appuser\)* ]] && pass "Веб-қосымша non-root пайдаланушымен (appuser, UID 10001)" || bad "web root ретінде жұмыс істейді"
pid1_user="$(docker top "$WEB" -o user,pid,comm | awk 'NR==2{print $1}')"
info "web PID 1 пайдаланушысы (хост көзқарасы): ${pid1_user}"
db_uid="$(compose exec -T db sh -c 'ps -o user= -p "$(pgrep -o postgres)" 2>/dev/null || stat -c %U /var/lib/postgresql/data')"
info "db: postgres процесінің пайдаланушысы: ${db_uid}"
[[ "$db_uid" != "root" ]] && pass "PostgreSQL root емес пайдаланушымен ($db_uid)" || bad "PostgreSQL root ретінде"
insp() { docker inspect -f "$1" "$WEB"; }
[[ "$(insp '{{.HostConfig.ReadonlyRootfs}}')" == "true" ]] && pass "web: түбірлік файл жүйесі тек оқу үшін (read_only)" || bad "web: read_only өшірулі"
[[ "$(insp '{{.HostConfig.CapDrop}}')" == *ALL* ]] && pass "web: барлық Linux capabilities алынып тасталған (cap_drop: ALL)" || bad "web: cap_drop ALL жоқ"
[[ "$(insp '{{.HostConfig.SecurityOpt}}')" == *no-new-privileges* ]] && pass "web: no-new-privileges қосулы" || bad "web: no-new-privileges жоқ"
[[ "$(insp '{{.HostConfig.Privileged}}')" == "false" ]] && pass "web: privileged режим өшірулі" || bad "web: privileged!"
mem="$(insp '{{.HostConfig.Memory}}')"; [[ "$mem" -gt 0 ]] && pass "web: жад шектеуі $((mem / 1024 / 1024)) МБ" || soft "web: жад шектеуі жоқ"

section "3. Порттар және желі оқшаулауы"
compose ps --format 'table {{.Service}}\t{{.Ports}}'
db_ports="$(docker port "$DB" 2>/dev/null || true)"
[[ -z "$db_ports" ]] && pass "PostgreSQL порты хостқа жарияланбаған" || bad "PostgreSQL порты ашық: $db_ports"
web_ports="$(docker port "$WEB")"
info "web порттары: ${web_ports}"
if grep -qv '^8000/tcp -> 127.0.0.1:' <<< "$web_ports"; then bad "web тек 127.0.0.1-ге байланбаған"; else pass "web порты тек localhost-қа (127.0.0.1:${WEB_PORT}) жарияланған"; fi
internal="$(docker network inspect "${COMPOSE_PROJECT_NAME}_backend_network" -f '{{.Internal}}')"
[[ "$internal" == "true" ]] && pass "backend_network: internal=true (сыртқы әлемнен оқшауланған)" || bad "backend_network internal емес"
if compose exec -T db sh -c 'wget -q -T 3 -O /dev/null http://1.1.1.1 2>/dev/null'; then
  bad "db контейнері интернетке шыға алады"
else
  pass "db контейнерінің интернетке шығуы жоқ (оқшауланған)"
fi
if lsof -nP -iTCP:5432 -sTCP:LISTEN 2>/dev/null | grep -qi docker; then soft "Хостта 5432 портын Docker тыңдайды (басқа жоба болуы мүмкін)"; else pass "Хостта Docker арқылы 5432 порты тыңдалмайды"; fi

section "4. Файлдарға қол жеткізу"
compose exec -T web sh -c 'ls -ld /app /app/app /app/uploads; ls -l /app/uploads | head -5'
check "web: қосымша коды өзгертілмейді (/app/app жазуға жабық)" bash -c "! docker exec $WEB sh -c 'touch /app/app/x' 2>/dev/null"
check "web: /etc жазуға жабық" bash -c "! docker exec $WEB sh -c 'touch /etc/x' 2>/dev/null"
check "web: uploads томына жазуға болады (тек appuser)" docker exec "$WEB" sh -c 'f=/app/uploads/.audit-$$; touch $f && rm $f'
up_perm="$(docker exec "$WEB" stat -c '%a %U:%G' /app/uploads)"
[[ "$up_perm" == "750 appuser:appuser" ]] && pass "/app/uploads: ${up_perm}" || soft "/app/uploads: ${up_perm}"
bad_files="$(docker exec "$WEB" sh -c 'find /app/uploads -type f ! -perm 640 ! -name ".healthcheck-*" | wc -l')"
[[ "$bad_files" == "0" ]] && pass "Жүктелген файлдар рұқсаты 640" || soft "${bad_files} файлдың рұқсаты 640 емес"

section "5. HTTP қорғанысы (тірі жүйеде)"
hdrs="$(curl -s -I -m 10 "${APP_URL}/")"
for h in "Content-Security-Policy" "X-Content-Type-Options: nosniff" "X-Frame-Options: DENY" "Referrer-Policy"; do
  grep -qi "^$h" <<< "$hdrs" && pass "Тақырып бар: $h" || bad "Тақырып жоқ: $h"
done
code="$(curl -s -o /dev/null -w '%{http_code}' -m 10 -X POST -F student_name=x "${APP_URL}/upload")"
[[ "$code" == "400" ]] && pass "CSRF: токенсіз POST /upload қабылданбайды (HTTP 400)" || bad "CSRF қорғанысы жұмыс істемейді (HTTP $code)"
code="$(curl -s -o /dev/null -w '%{http_code}' -m 10 -X DELETE "${APP_URL}/api/v1/works/1")"
[[ "$code" == "401" ]] && pass "API: X-API-Key-сіз DELETE қабылданбайды (HTTP 401)" || bad "API кілтсіз DELETE (HTTP $code)"
TMPD="$(mktemp -d)"; trap 'rm -rf "$TMPD"' EXIT
printf 'MZ fake executable' > "$TMPD/virus.exe"
api_post() { curl -s -m 20 -H "X-API-Key: ${API_TOKEN}" --form-string student_name="Аудит Тест" --form-string group_name="AUDIT-1" \
  --form-string topic="Қауіпсіздік аудитінің уақытша жазбасы" --form-string discipline="Аудит" "$@" "${APP_URL}/api/v1/works"; }
resp="$(api_post -F "file=@$TMPD/virus.exe" -w '\n%{http_code}')"
[[ "${resp##*$'\n'}" == "400" ]] && pass "Рұқсат етілмеген формат (.exe) қабылданбайды" || bad ".exe қабылданды: ${resp##*$'\n'}"
printf '%s' 'Бұл PDF емес' > "$TMPD/fake.pdf"
resp="$(api_post -F "file=@$TMPD/fake.pdf" -w '\n%{http_code}')"
[[ "${resp##*$'\n'}" == "400" ]] && pass "Сигнатурасы сәйкес емес файл (жалған .pdf) қабылданбайды" || bad "Жалған PDF қабылданды"
head -c $(( (${MAX_UPLOAD_MB:-10} + 1) * 1024 * 1024 )) /dev/zero | tr '\0' 'a' > "$TMPD/big.txt"
code="$(api_post -F "file=@$TMPD/big.txt" -o /dev/null -w '%{http_code}')"
[[ "$code" == "413" ]] && pass "Өлшем шектеуі: ${MAX_UPLOAD_MB:-10} МБ-тан үлкен файл қабылданбайды (HTTP 413)" || bad "Үлкен файл: HTTP $code"
printf 'Қауіпсіздік аудиті үшін уақытша мәтін. Файл атауы path traversal тексеруіне арналған.' > "$TMPD/evil.txt"
resp="$(api_post -F "file=@$TMPD/evil.txt;filename=../../../../etc/passwd.txt")"
new_id="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get("id",""))' "$resp" 2>/dev/null || true)"
if [[ -n "$new_id" ]]; then
  orig="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["original_filename"])' "$resp")"
  stored="$(compose exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -c "SELECT stored_filename FROM course_works WHERE id=${new_id};")"
  [[ "$orig" == "passwd.txt" && "$stored" =~ ^[0-9a-f]{32}\.txt$ ]] \
    && pass "Path traversal: '../../../../etc/passwd.txt' → атауы '${orig}', дискіде '${stored}'" \
    || bad "Файл атауы тазартылмады: ${orig} / ${stored}"
  curl -s -o /dev/null -m 10 -X DELETE -H "X-API-Key: ${API_TOKEN}" "${APP_URL}/api/v1/works/${new_id}"
  info "Уақытша аудит жазбасы (#${new_id}) жойылды"
else
  bad "Path traversal тесті үшін жазба құрылмады: $resp"
fi
code="$(curl -s -o /dev/null -w '%{http_code}' -m 10 --path-as-is "${APP_URL}/works/../../etc/passwd")"
[[ "$code" == "404" ]] && pass "URL арқылы path traversal (/works/../../etc/passwd) → 404" || bad "URL traversal: HTTP $code"
total="$(curl -s -m 10 -G --data-urlencode "q=' OR '1'='1' --" "${APP_URL}/api/v1/works" | python3 -c 'import json,sys; print(json.load(sys.stdin)["total"])')"
[[ "$total" == "0" ]] && pass "SQL-инъекция іздеу өрісінде әсер етпейді (нәтиже: 0)" || bad "SQL-инъекция күдігі: total=$total"

section "6. Тәуелділіктер аудиті (pip-audit)"
if (( SKIP_PIP )); then
  soft "pip-audit өткізілді (--skip-pip-audit)"
elif [[ -x .venv/bin/pip-audit ]]; then
  if .venv/bin/pip-audit -r requirements.txt --progress-spinner off 2>&1 | tee "$EVIDENCE/pip-audit.txt"; then
    pass "pip-audit: requirements.txt ішінде белгілі осалдықтар табылмады"
  else
    bad "pip-audit осалдықтар тапты (docs/evidence/pip-audit.txt)"
  fi
else
  soft "pip-audit орнатылмаған (.venv) — ./scripts/test.sh арқылы орнатыңыз"
fi

section "7. Trivy: образ осалдықтары және конфигурация"
if (( SKIP_TRIVY )); then
  soft "Trivy өткізілді (--skip-trivy)"
elif command -v trivy >/dev/null 2>&1; then
  info "Trivy $(trivy --version | head -1 | awk '{print $2}')"
  TRIVY_ARGS=(--quiet --scanners vuln --skip-db-update)
  if (( TRIVY_OFFLINE )); then
    soft "Trivy DB жаңартылмады (--trivy-offline) — кэштегі база қолданылады"
  elif trivy image --download-db-only --quiet --timeout 5m >/dev/null 2>&1; then
    pass "Trivy осалдықтар базасы жаңартылды"
  else
    soft "Trivy DB жүктелмеді (желі) — кэштегі база қолданылады"
  fi
  trivy version --format json 2>/dev/null | python3 -c '
import json, sys
db = json.load(sys.stdin).get("VulnerabilityDB") or {}
print("  Trivy DB жаңартылған күні: " + str(db.get("UpdatedAt", "белгісіз"))[:19])' || true
  trivy image "${TRIVY_ARGS[@]}" --format json --output "$EVIDENCE/trivy-image.json" coursecheck-web:1.0.0
  trivy image "${TRIVY_ARGS[@]}" --severity LOW,MEDIUM,HIGH,CRITICAL coursecheck-web:1.0.0 > "$EVIDENCE/trivy-image-all.txt"
  python3 - "$EVIDENCE/trivy-image.json" <<'PY' | tee "$EVIDENCE/trivy-summary.txt"
import json, sys, collections
data = json.load(open(sys.argv[1]))
total = collections.Counter(); fixable = collections.Counter()
for res in data.get("Results", []):
    for v in res.get("Vulnerabilities") or []:
        total[v["Severity"]] += 1
        if v.get("FixedVersion"):
            fixable[v["Severity"]] += 1
print("Trivy (coursecheck-web:1.0.0) — осалдықтар саны:")
for sev in ("CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"):
    print(f"  {sev:<9} барлығы={total[sev]:<4} түзетуі бар={fixable[sev]}")
PY
  if trivy image "${TRIVY_ARGS[@]}" --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 coursecheck-web:1.0.0 > "$EVIDENCE/trivy-image-high-critical.txt"; then
    pass "Trivy: түзетуі бар HIGH/CRITICAL осалдықтар жоқ"
  else
    bad "Trivy: түзетуі бар HIGH/CRITICAL осалдықтар бар (docs/evidence/trivy-image-high-critical.txt)"
  fi
  cat "$EVIDENCE/trivy-image-high-critical.txt"
  # Trivy misconfig сканері Dockerfile-ды тексереді (docker-compose форматын қолдамайды)
  CFG_DIR="$(mktemp -d)"; cp Dockerfile "$CFG_DIR/"
  if trivy config --quiet --severity HIGH,CRITICAL --exit-code 1 "$CFG_DIR" > "$EVIDENCE/trivy-config.txt" 2>&1; then
    pass "Trivy config: Dockerfile ішінде HIGH/CRITICAL қате баптаулар жоқ"
  else
    soft "Trivy config ескертулері бар (docs/evidence/trivy-config.txt)"
  fi
  rm -rf "$CFG_DIR"
  cat "$EVIDENCE/trivy-config.txt"
else
  soft "Trivy орнатылмаған (brew install trivy)"
fi

section "Аудит қорытындысы"
printf 'PASS: %s   WARN: %s   FAIL: %s\n' "$PASS" "$WARNED" "$FAILED"
(( FAILED == 0 )) && ok "Базалық қауіпсіздік талаптары орындалған" || { fail "Түзетуді қажет ететін тармақтар бар"; exit 1; }
