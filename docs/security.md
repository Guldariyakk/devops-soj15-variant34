# Қауіпсіздік (DevSecOps)

Тексеру командасы: `./scripts/security-audit.sh` (желі баяу болса `--trivy-offline` — кэштегі Trivy базасымен).
Скрипт 7 бөлімді тексереді және кемінде бір `FAIL` болса `exit 1` қайтарады.

## 1. Қолданылған шаралар

| Аймақ | Шара | Қайда |
|---|---|---|
| Құпиялар | Тек `.env` (рұқсат `600`, `.gitignore`), репозиторийде тек `.env.example` үлгі мәндерімен; compose міндетті айнымалыларды `${VAR:?}` арқылы талап етеді; өндірісте әлсіз `SECRET_KEY` болса қосымша іске қосылмайды | `.gitignore`, `.env.example`, `docker-compose.yml`, `app/__init__.py` |
| Контейнер | `appuser` (UID/GID 10001), `read_only` түбір ФЖ, `tmpfs /tmp`, `cap_drop: ALL`, `no-new-privileges`, CPU/RAM/лог шектеулері, код root иелігінде және жазуға жабық | `Dockerfile`, `docker-compose.yml` |
| Бейне | Multi-stage build, базалық бейне digest-пен бекітілген, `apt-get upgrade`, runtime-та pip жоқ, тәуелділіктер нақты нұсқамен | `Dockerfile`, `requirements.txt` |
| Желі | ДҚ тек `backend_network` (`internal: true`) желісінде, порты жарияланбаған; веб тек `127.0.0.1:8085`; Prometheus/Grafana тек `127.0.0.1` | `docker-compose.yml` |
| Қосымша | CSRF (Flask-WTF), қатаң CSP (inline скрипт/стильсіз), `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`; API жазу операциялары `X-API-Key` (`hmac.compare_digest`) | `app/__init__.py`, `app/routes/api.py` |
| Файлдар | Кеңейтім + сигнатура (magic bytes) + өлшем (10 МБ) тексерісі, UUID атауымен сақтау, `safe_path` (path traversal қорғанысы), рұқсат `640` | `app/services/storage.py` |
| ДҚ | Тек ORM/параметрленген сұраулар, `LIKE` арнайы таңбаларын экрандау, `scram-sha-256` аутентификациясы | `app/services/works.py`, `docker-compose.yml` |
| Қателер | Traceback пайдаланушыға көрсетілмейді, JSON құрылымдық логтар, ДҚ қолжетімсіз болса 503 беті | `app/__init__.py` |
| CI | Actions commit SHA бойынша бекітілген, Trivy (түзетуі бар HIGH/CRITICAL → конвейер құлайды), минималды `permissions: contents: read` | `.github/workflows/ci.yml` |

## 2. Аудит нәтижелері

`./scripts/security-audit.sh` екі рет іске қосылды (толық шығыстар `docs/evidence/` ішінде):

| Іске қосу | Нәтиже | Дәлел |
|---|---|---|
| 1 — түзетуге дейін | **PASS 40 · WARN 1 · FAIL 1** — Trivy: `setuptools 70.3.0` → **CVE-2025-47273 (HIGH, түзетуі бар: 78.1.1)** | `21-security-audit-before-fix.txt`, `21-trivy-image-all-before-fix.txt` |
| 2 — түзетуден кейін | **PASS 41 · WARN 1 · FAIL 0** | `21-23-security-audit.txt`, `trivy-summary.txt`, `trivy-image-all.txt` |

**Табылған осалдықтың себебі және түзету.** Осал setuptools бөлек пакет ретінде емес, pip ішіне енгізілген
(`pip/_vendor/pkg_resources`, `vendor.txt: setuptools==70.3.0`) күйде екі жерде болды: базалық бейнедегі жүйелік
pip 25.0.1 және виртуалды ортадағы pip 26.3. Runtime-та pip қажет емес, сондықтан ол builder сатысында venv-тен,
runtime сатысында жүйеден жойылды (`Dockerfile`). Нәтижесінде pip-тің өз осалдықтары да (CVE-2025-8869 т.б.)
жойылды, бейне 341 МБ-тан 323 МБ-қа кішірейді (`docs/evidence/22-docker-build-no-pip.txt`).

**Қалған осалдықтар (адал есеп).** Түзетуден кейін Trivy: CRITICAL 0; HIGH 53, MEDIUM 80, LOW 84, UNKNOWN 12 —
**барлығы түзетуі әлі шықпаған** Debian 13 пакеттерінде (`util-linux`, `openssl`, `libsqlite3`, `ncurses`, `perl-base`,
`systemd` кітапханалары; мәртебесі `affected` / `fix_deferred`). Оларды бейнені жаңарту арқылы жою мүмкін емес;
`apt-get upgrade` әр жинауда қолданылады, ал CI-дағы Trivy (`--ignore-unfixed --exit-code 1`) түзету шыққан бойда
конвейерді құлатып, бейнені жаңартуды талап етеді. Қосымшаның Python тәуелділіктерінде осалдық жоқ (pip-audit).

**Ескерту (WARN).** Trivy осалдықтар базасын жүктеу баяу желіде үзілді (`context deadline exceeded`), сондықтан
локалды тексеріс 2026-12-02 07:01 UTC күнгі кэштегі базамен (`--trivy-offline`) жүргізілді. GitHub Actions-та Trivy
әр іске қосылғанда жаңа базаны жүктейді.

## 3. Аудит тексерістері (2-іске қосу)

| Бөлім | Тексерістер | Нәтиже |
|---|---|---|
| 1. Құпиялар | `.env` рұқсаты 600, `.gitignore`-да, Git-те және тарихта жоқ, кодта нақты құпия жоқ, `.env.example` тек үлгі, кілттер ұзындығы ≥ 32 | 9 PASS |
| 2. Контейнер | web — `appuser` UID 10001, db — `postgres`, `read_only`, `cap_drop: ALL`, `no-new-privileges`, privileged емес, жад 512 МБ | 7 PASS |
| 3. Порттар/желі | 5432 жарияланбаған, web тек `127.0.0.1:8085`, `backend_network internal=true`, db-дан интернетке шығу жоқ | 5 PASS |
| 4. Файлдар | `/app/app` және `/etc` жазуға жабық, uploads тек appuser, `750`, файлдар `640` | 5 PASS |
| 5. HTTP | CSP, nosniff, X-Frame-Options, Referrer-Policy, CSRF (400), API кілті (401), `.exe` және жалған PDF қабылданбайды, 413, path traversal (атау және URL), SQL-инъекция | 12 PASS |
| 6. Тәуелділіктер | pip-audit | 1 PASS |
| 7. Trivy | бейне: түзетуі бар HIGH/CRITICAL жоқ; Dockerfile misconfig HIGH/CRITICAL жоқ; DB жаңартылмады | 2 PASS, 1 WARN |

## 4. CI-дағы түзету

Тексеру кезінде `ci.yml` ішіндегі `trivy config Dockerfile docker-compose.yml` қадамының қате екені анықталды:
Trivy `config` бір ғана нысананы қабылдайды және docker-compose форматын қолдамайды. Қадам Dockerfile-ды бөлек
папкада сканерлейтіндей түзетілді (`docs/evidence/13-actionlint.txt` — 0 қате).

**GitHub Actions-тағы нәтиже.** Репозиторий жарияланғаннан кейін CI барлық тармақтарда іске қосылды
(`docs/evidence/13-github-actions.txt`). `feature/ci-cd`, `feature/bash-automation`, `feature/backup`,
`feature/monitoring` тармақтарында (pip әлі жойылмаған нұсқа) Trivy қадамы CVE-2025-47273 (HIGH, түзетуі бар)
осалдығын тауып, конвейерді тоқтатты. Түзетуі бар `feature/security`, `feature/docs` және `main` тармақтарында конвейер
сәтті өтті: Trivy түзетуі бар HIGH/CRITICAL осалдық таппады, Dockerfile конфигурациясында қате жоқ.
