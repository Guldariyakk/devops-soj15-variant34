# СӨЖ №15 бағалау критерийлері бойынша тексеру парағы

Жоба: **CourseCheck — Антиплагиат жүйесі** · нұсқа №34 · барлығы 100 балл.
Белгілер: ✅ — орындалды және нақты тексерілді · ⏳ — пайдаланушының әрекетін күтеді.

| № | Критерий | Макс. | Мәртебе |
|---|---|---:|---|
| 1 | Ақпараттық жүйе архитектурасы мен байланыс сызбасы | 10 | ✅ |
| 2 | Репозиторийді ұйымдастыру және Git (тармақтар, коммиттер) | 10 | ✅ |
| 3 | Docker және Docker Compose (томдар, желілер) | 15 | ✅ |
| 4 | CI/CD конвейері және автотесттер | 20 | ✅ |
| 5 | Bash-автоматтандыру (deploy.sh, status.sh) | 10 | ✅ |
| 6 | Резервтік көшіру және ДҚ-ны қалпына келтіру | 10 | ✅ |
| 7 | Мониторинг, /health, қателер логын талдау | 10 | ✅ |
| 8 | Базалық қауіпсіздік (.env, non-root, порттар аудиті) | 5 | ✅ |
| 9 | Техникалық есеп (10–15 бет) және ауызша қорғау | 10 | ⏳ есеп дайын, ауызша қорғау — студенттің өзі |
| | **Барлығы** | **100** | |

---

## 1. Архитектура — 10 балл

* **Файлдар:** `docs/architecture.md` (компоненттер сызбасы, ER-диаграмма, жүктеу тізбегі, алгоритм), `docs/architecture.mmd`, README.md ішіндегі сызба.
* **Тексеру:** GitHub-та `docs/architecture.md` ашу — Mermaid сызбалары автоматты түрде салынады.
* **Дәлел:** `docs/architecture.md`, `docs/screenshots/02-dashboard.png`.

## 2. Git және репозиторий — 10 балл

* **Файлдар:** `.gitignore`, `README.md`, `feature/*` тармақтары, `main`.
* **Тексеру:** `git branch -a`, `git log --oneline --graph --all`.
* **Дәлел:** `docs/evidence/07-git-branches.txt`, `docs/evidence/08-git-log.txt`, `docs/screenshots/09-github-repo.png`.
* **Нақты нәтиже:** 13 тармақ (`main` + 12 `feature/*`), әр функционалдық бөлік жеке тармақта жасалып, `main`-ге `--no-ff` арқылы біріктірілген; коммиттер Conventional Commits стилінде. Нақты тарих — `08-git-log.txt`. Репозиторий: https://github.com/Guldariyakk/devops-soj15-variant34 (барлық тармақтар жүктелген).

## 3. Docker және Docker Compose — 15 балл

* **Файлдар:** `Dockerfile` (multi-stage, digest-пен бекітілген `python:3.12.16-slim-trixie`, ARM64, `appuser` UID 10001, HEALTHCHECK, Gunicorn), `docker-compose.yml` (web + db, `postgres_data`, `uploads_data`, `backend_network` internal, healthcheck, `depends_on: service_healthy`, `restart: unless-stopped`, CPU/RAM шектеулері), `.dockerignore`, `docker-entrypoint.sh`, `gunicorn.conf.py`.
* **Тексеру:** `docker compose build`, `docker compose up -d`, `docker compose ps`, `docker volume ls | grep coursecheck`.
* **Дәлел:** `docs/evidence/10-docker-build.txt`, `11-docker-compose-ps.txt`, `12-docker-volumes.txt`, `12-volume-persistence.txt` (down/up кейін деректер сақталды).

## 4. CI/CD және автотесттер — 20 балл

* **Файлдар:** `.github/workflows/ci.yml`, `tests/` (87 тест), `pytest.ini`, `.flake8`, `scripts/test.sh`.
* **Тексеру:** `./scripts/test.sh`; GitHub → Actions бөлімі.
* **Дәлел:** `docs/evidence/13-actionlint.txt` (workflow синтаксисі: 0 қате), `14-flake8.txt` (0 ескерту), `15-pytest-postgres.txt` (87 passed, coverage 91%), `docs/evidence/13-github-actions.txt`, `docs/screenshots/13-github-actions.png`.
* **Нақты нәтиже:** GitHub Actions, `main` (run 47627591718) — **success**: Flake8 0 ескерту, Pytest 87 passed (coverage 91%), Docker build, `/health` және API smoke-тесті, non-root (UID 10001), Trivy — түзетуі бар HIGH/CRITICAL 0, Dockerfile misconfig 0. `feature/security`-ке дейінгі 4 тармақта Trivy CVE-2025-47273 тауып, конвейерді тоқтатты (қауіпсіздік қақпасы жұмыс істейді). Локалды: flake8 0, pytest 87 passed, actionlint 0 қате.

## 5. Bash-автоматтандыру — 10 балл

* **Файлдар:** `scripts/deploy.sh`, `status.sh`, `backup.sh`, `restore.sh`, `test.sh`, `security-audit.sh`, `failover-test.sh`, `lib.sh` (ортақ функциялар, `set -Eeuo pipefail`, ERR trap).
* **Тексеру:** `./scripts/deploy.sh`, `./scripts/status.sh`.
* **Дәлел:** `docs/evidence/09-deploy-sh.txt`, `09-status-sh.txt`, `09-scripts-error-handling.txt` (.env жоқ / қате параметр / жоқ архив жағдайлары).

## 6. Backup және Restore — 10 балл

* **Файлдар:** `scripts/backup.sh`, `scripts/restore.sh`, `docs/backup-restore.md` (регламент, cron/launchd кестесі).
* **Тексеру:** `./scripts/backup.sh`, `./scripts/restore.sh latest`.
* **Дәлел:** `docs/evidence/19-backup.txt`, `19-backup-tamper-test.txt` (бүлінген архив анықталды), `20-restore-test.txt` (12/12 жұмыс, 27/27 сәйкестік, 12/12 файл SHA-256 OK), `docs/screenshots/20-restored-site.png`.

## 7. Мониторинг және логтар — 10 балл

* **Файлдар:** `app/routes/health.py` (`/health`, `/health/live`, `/metrics`), `app/logging_config.py` (JSON логтар), `monitoring/` (Prometheus + Grafana), «Жүйе мониторингі» беті, `scripts/failover-test.sh`, `docs/monitoring.md`.
* **Тексеру:** `curl -s localhost:8085/health`, `docker compose logs web | grep '"level": "ERROR"'`, `docker stats --no-stream`, `./scripts/failover-test.sh`.
* **Дәлел:** `docs/evidence/16-healthcheck.txt`, `17-docker-logs.txt`, `17-logs-error-filter.txt`, `17-prometheus-targets.txt`, `18-docker-stats.txt`, `24-25-failover-test.txt`; скриншоттар `16-monitoring-page.png`, `17-prometheus-targets.png`, `17-grafana-dashboard.png`, `24-monitoring-db-down.png`, `24-error-page-db-down.png`, `25-monitoring-recovered.png`.

## 8. Қауіпсіздік — 5 балл

* **Файлдар:** `scripts/security-audit.sh`, `docs/security.md`, `.env.example`, `.gitignore`.
* **Тексеру:** `./scripts/security-audit.sh`.
* **Дәлел:** `docs/evidence/21-security-audit-before-fix.txt` (табылған осалдық), `docs/evidence/21-23-security-audit.txt` (түзетуден кейін), `pip-audit.txt`, `trivy-*.txt`.
* **Нақты нәтиже:** `security-audit.sh`: PASS 41 · WARN 1 · FAIL 0. Алғашқы іске қосуда табылған CVE-2025-47273 (pip ішіндегі setuptools) pip-ті runtime бейнесінен алып тастау арқылы жойылды. Түзетуі әлі шықпаған 229 Debian осалдығы жасырылмай `docs/security.md` ішінде көрсетілген; WARN — Trivy базасы кэштен алынды.

## 9. Техникалық есеп және қорғау — 10 балл

* **Файлдар:** `docs/report/` (.docx, қазақ тілінде), `docs/defense-questions.md` (15 бақылау сұрағына жауап).
* **Пайдаланушының әрекеті:** титул бетіндегі өрістерді толтыру (аты-жөні, тобы, университет, оқытушы), есепті Word-та ашып мазмұнды жаңарту (F9), ауызша қорғауға дайындалу.

---

## Пайдаланушының қатысуын қажет ететін әрекеттер

1. Есептің титул бетін толтыру.
2. Ауызша қорғау (бақылау сұрақтары: `docs/defense-questions.md`).
3. Қаласаңыз, `docs/backup-restore.md` бойынша cron/launchd кестесін қосу (жүйеге автоматты орнатылмаған).
