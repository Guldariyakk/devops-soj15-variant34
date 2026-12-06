# CourseCheck — Антиплагиат жүйесі

**СӨЖ №15 · «DevOps қолданбалы аспектілері» · жеке нұсқа №34**
**«Курстық жұмыстардың электрондық шлюзі (Антиплагиат)»**

[![CI/CD](https://github.com/Guldariyakk/devops-soj15-variant34/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Guldariyakk/devops-soj15-variant34/actions/workflows/ci.yml)

CourseCheck — курстық жұмыстарды тіркейтін, файлдарын (PDF/DOCX/TXT) сақтайтын және мәтінді бұрын жүктелген
жұмыстармен салыстырып, түпнұсқалық пайызын көрсететін веб-қосымша. Жоба DevOps тәжірибелерін көрсетеді:
контейнерлеу, CI/CD, автотесттер, Bash-автоматтандыру, резервтік көшіру, мониторинг және DevSecOps.

> ⚠️ **Тексеру алгоритмі — оқу прототипі** (TF-IDF + косинустық ұқсастық). Ол тек осы жүйеге жүктелген
> жұмыстар арасындағы ұқсастықты есептейді және ресми антиплагиат жүйесінің орнын баспайды.
> Сыртқы жүйеден алынған нәтижені «Нәтижені қолмен тіркеу» формасы арқылы көзін көрсетіп енгізуге болады.
> Пайыздар ешқашан кездейсоқ генерацияланбайды: мәтін алынбаса — «Мәтін алынбады»,
> салыстыратын жұмыс жоқ болса — «Салыстыру базасы жоқ» мәртебесі қойылады.

![Басты бет](docs/screenshots/02-dashboard.png)

## Мазмұны
1. [Мүмкіндіктер](#1-мүмкіндіктер)
2. [Технологиялар](#2-технологиялар)
3. [Архитектура](#3-архитектура)
4. [Жылдам іске қосу](#4-жылдам-іске-қосу)
5. [Командалар](#5-командалар)
6. [Компьютерді қайта қосқаннан кейін](#6-компьютерді-қайта-қосқаннан-кейін)
7. [Жоба құрылымы](#7-жоба-құрылымы)
8. [REST API](#8-rest-api)
9. [CI/CD](#9-cicd)
10. [Қауіпсіздік](#10-қауіпсіздік)
11. [Құжаттама және дәлелдер](#11-құжаттама-және-дәлелдер)

## 1. Мүмкіндіктер

| Бет | Не істейді |
|---|---|
| **Басты бет** | Жалпы көрсеткіштер, мәртебелер диаграммасы, түпнұсқалықтың таралуы, 14 күндік белсенділік, жүйе күйі |
| **Курстық жұмысты жүктеу** | Студенттің аты-жөні, тобы, тақырып, пән; drag-and-drop арқылы PDF/DOCX/TXT (≤ 10 МБ) жүктеу |
| **Курстық жұмыстар** | Кесте, студент/тақырып бойынша іздеу, топ/мәртебе/пән сүзгілері, сұрыптау, беттерге бөлу, жүктеп алу, растаумен жою |
| **Жұмыс беті** | Түпнұсқалық индикаторы, ең ұқсас 3 жұмыс, файл ақпараты (SHA-256), алынған мәтін, қайта тексеру, нәтижені қолмен тіркеу |
| **Тексеру нәтижелері** | Барлық тексерілген жұмыстар және ең ұқсас жұптар |
| **Статистика** | Мәртебелер, топтар, пәндер, файл түрлері бойынша графиктер |
| **Жүйе мониторингі** | `/health` нәтижесі (ДҚ, файл қоймасы, қосымша), әр 10 секунд сайын жаңарады |

Мәртебелер (шектері `.env` арқылы өзгертіледі): **Қабылданды** (≥ 70%), **Қосымша тексеру** (50–70%),
**Түпнұсқалығы төмен** (< 50%), **Мәтін алынбады**, **Салыстыру базасы жоқ**.

## 2. Технологиялар

Python 3.12 · Flask 3.1 · SQLAlchemy 2.1 · PostgreSQL 17 · Gunicorn · HTML/CSS/JS (фреймворксіз, CSP-мен үйлесімді) ·
Docker (multi-stage, ARM64/AMD64) · Docker Compose · Docker Volumes · Git/GitHub · GitHub Actions · Pytest ·
Flake8 · Bash · Trivy · pip-audit · Prometheus + Grafana (міндетті емес профиль).

## 3. Архитектура

```mermaid
flowchart LR
    U([Пайдаланушы]) -->|HTTP :8085| W
    subgraph host["Docker Compose жобасы: coursecheck"]
      subgraph fe["frontend_network"]
        W["web<br/>Flask + Gunicorn<br/>appuser (UID 10001)"]
      end
      subgraph be["backend_network (internal)"]
        D[("db<br/>PostgreSQL 17")]
      end
      W -->|SQLAlchemy| D
      W --- V1[["uploads_data<br/>volume"]]
      D --- V2[["postgres_data<br/>volume"]]
    end
    GH["GitHub Actions<br/>lint · test · build · Trivy"] -.->|образ| W
    P["Prometheus / Grafana<br/>(profile: monitoring)"] -.->|/metrics| W
```

Толық сипаттама (компоненттер, ER-диаграмма, жүктеу тізбегі, алгоритм): [docs/architecture.md](docs/architecture.md).

## 4. Жылдам іске қосу

Талаптар: Docker Desktop (немесе Docker Engine) және Docker Compose v2, Bash, Python 3 (тек скрипттерге).

```bash
git clone https://github.com/Guldariyakk/devops-soj15-variant34.git
cd devops-soj15-variant34

# 1) Конфигурация: үлгіні көшіріп, құпия мәндерді кездейсоқ жолдармен ауыстырыңыз
cp .env.example .env && chmod 600 .env
python3 -c "import secrets; print(secrets.token_hex(32))"   # SECRET_KEY, API_TOKEN, парольдер үшін

# 2) Орналастыру: образ жинау → іске қосу → healthy күту → /health тексеру
./scripts/deploy.sh

# 3) Демо-деректер (12 ойдан шығарылған жұмыс; қайта іске қосқанда қайталанбайды)
.venv/bin/python scripts/seed_demo.py    # немесе: python3 scripts/seed_demo.py
```

Сайт: **http://localhost:8085** (порт `.env` ішіндегі `WEB_PORT` арқылы өзгертіледі).
PostgreSQL порты сыртқа ашылмайды; веб-порт тек `127.0.0.1`-ге байланған.

Мониторинг профилімен бірге: `./scripts/deploy.sh --with-monitoring` → Prometheus http://127.0.0.1:9090,
Grafana http://127.0.0.1:3000 (логин/пароль `.env` ішінде).

## 5. Командалар

| Команда | Мақсаты |
|---|---|
| `./scripts/deploy.sh [--no-build] [--with-monitoring]` | Тексеру, жинау, іске қосу, healthcheck күту |
| `./scripts/status.sh [N]` | Контейнерлер, healthcheck, `/health`, томдар, ресурстар, соңғы N лог жолы, қателер |
| `./scripts/test.sh [--sqlite]` | Flake8 + Pytest (уақытша оқшауланған PostgreSQL контейнерінде) + coverage |
| `./scripts/backup.sh` | `pg_dump` + `uploads_data` томы → уақыт белгісі бар архив + SHA-256 + тексеріс |
| `./scripts/backup.sh --verify <архив>` | Архивтің тұтастығын тексеру |
| `./scripts/restore.sh latest [--cleanup]` | Соңғы архивті **бөлек** `coursecheck-restore` ортасына (порт 8095) қалпына келтіріп, сандар мен бақылау сомаларын салыстыру |
| `./scripts/restore.sh <архив> --target main --yes` | Негізгі ортаны қалпына келтіру (алдымен қауіпсіздік көшірмесі жасалады) |
| `./scripts/security-audit.sh [--trivy-offline]` | UID, порттар, желі, `.env`, файл құқықтары, HTTP қорғанысы, pip-audit, Trivy |
| `./scripts/failover-test.sh` | Тек осы жобаның PostgreSQL контейнерін тоқтатып, ақауды анықтау мен қалпына келуді тексеру |
| `docker compose ps` / `docker compose logs -f web` | Күй және логтар |
| `docker compose logs web \| grep '"level": "ERROR"'` | Тек қателерді сүзу |
| `docker stats --no-stream` | CPU/RAM пайдалану |
| `docker compose down` | Тоқтату (деректер томдарда сақталады) |

> `docker compose down -v` командасы осы жобаның томдарын (ДҚ мен файлдарды) **біржола жояды** — оны тек
> деректер керек болмаса ғана қолданыңыз. Жаһандық `docker system prune` қажет емес.

## 6. Компьютерді қайта қосқаннан кейін

1. Docker Desktop-ты іске қосыңыз (Settings → General → *Start Docker Desktop when you sign in* қосулы болса, автоматты).
2. Контейнерлерде `restart: unless-stopped` саясаты бар — Docker іске қосылғанда олар өздігінен көтеріледі.
3. Тексеру: `./scripts/status.sh`. Егер контейнерлер тоқтап тұрса: `./scripts/deploy.sh --no-build`.
4. Деректер `coursecheck_postgres_data` және `coursecheck_uploads_data` томдарында сақталады.

## 7. Жоба құрылымы

```
devops-soj15-variant34/
├── app/                      # Flask қосымшасы (app factory)
│   ├── routes/               # web.py (беттер), api.py (/api/v1), health.py (/health, /metrics)
│   ├── services/             # text_extract, similarity (TF-IDF), checker, storage, works, stats
│   ├── templates/            # Jinja2 шаблондары (қазақ тілінде)
│   ├── static/               # CSS, JS (графиктер, drag-and-drop), SVG логотип
│   ├── models.py             # CourseWork, SimilarityMatch
│   ├── config.py · metrics.py · logging_config.py · forms.py
├── tests/                    # 87 pytest тесті
├── scripts/                  # deploy, status, test, backup, restore, security-audit, failover-test, seed
├── demo_data/                # ойдан шығарылған демо-жұмыстар және manifest.json
├── monitoring/               # Prometheus конфигурациясы, Grafana provisioning + дашборд
├── docs/                     # архитектура, регламенттер, дәлелдер, скриншоттар, есеп
├── .github/workflows/ci.yml  # CI/CD конвейері
├── Dockerfile · docker-compose.yml · docker-entrypoint.sh · gunicorn.conf.py · wsgi.py
├── requirements.txt · requirements-dev.txt · .env.example · .flake8 · pytest.ini
```

## 8. REST API

Оқу операциялары ашық, жазу операциялары `X-API-Key: <API_TOKEN>` тақырыбын талап етеді.

| Әдіс | Жол | Сипаттама |
|---|---|---|
| GET | `/api/v1/works?q=&group=&status=&discipline=&sort=&page=&per_page=` | Тізім, іздеу, сүзгілер |
| GET | `/api/v1/works/<id>` | Бір жұмыс және ұқсас жұмыстар |
| POST | `/api/v1/works` (multipart) | Жаңа жұмыс + файл (`student_name, group_name, topic, discipline, file`) |
| POST | `/api/v1/works/<id>/recheck` | Қайта тексеру |
| DELETE | `/api/v1/works/<id>` | Жою |
| GET | `/api/v1/stats` · `/api/v1/groups` | Статистика, топтар |
| GET | `/health` · `/health/live` · `/metrics` | Денсаулық (200/503), тірілік, Prometheus метрикалары |

## 9. CI/CD

`.github/workflows/ci.yml` — әр `push` және `pull_request` кезінде:
checkout → Python 3.12 → тәуелділіктер → **Flake8** → PostgreSQL service → **Pytest + coverage** →
**Docker build** → `docker compose up --wait` → `/health`, API және файл жүктеу smoke-тесті →
контейнер root емес екенін және ДҚ порты ашылмағанын тексеру → **Trivy** (образ: түзетуі бар HIGH/CRITICAL
табылса конвейер құлайды; Dockerfile конфигурациясы) → есептерді артефакт ретінде сақтау.
Барлық Actions commit SHA бойынша бекітілген.

## 10. Қауіпсіздік

* Құпиялар тек `.env` файлында (рұқсат `600`, `.gitignore`-да); репозиторийде тек `.env.example`.
* Контейнер `appuser` (UID 10001) атынан, `read_only` түбір ФЖ, `cap_drop: ALL`, `no-new-privileges`, CPU/RAM шектеулері.
* ДҚ тек ішкі `backend_network` желісінде (`internal: true`), порты жарияланбаған.
* CSRF қорғанысы, қатаң CSP және қауіпсіздік тақырыптары, файл кеңейтімі + сигнатурасы (magic bytes) + өлшемі тексеріледі,
  файлдар UUID атауымен сақталады (path traversal мүмкін емес), SQL тек параметрленген ORM сұраулары арқылы.
* Толығырақ: [docs/security.md](docs/security.md).

## 11. Құжаттама және дәлелдер

| Құжат | Мазмұны |
|---|---|
| [docs/architecture.md](docs/architecture.md) | Архитектура, Mermaid диаграммалары, алгоритм |
| [docs/backup-restore.md](docs/backup-restore.md) | Резервтік көшіру регламенті, кесте, нақты тест нәтижелері |
| [docs/monitoring.md](docs/monitoring.md) | Мониторинг, логтар, ДҚ істен шығуын модельдеу |
| [docs/security.md](docs/security.md) | DevSecOps тексерістері және нәтижелері |
| [docs/assessment-checklist.md](docs/assessment-checklist.md) | Бағалау критерийлері бойынша тексеру парағы |
| [docs/defense-questions.md](docs/defense-questions.md) | Бақылау сұрақтарына жауаптар |
| [docs/evidence/](docs/evidence/) | Командалардың нақты терминал шығыстары |
| [docs/screenshots/](docs/screenshots/) | Интерфейстің және құралдардың нақты скриншоттары |
| [docs/report/](docs/report/) | Техникалық есеп (.docx) |

Барлық демо-деректер ойдан шығарылған; нақты студенттердің деректері мен құжаттары қолданылмайды.
