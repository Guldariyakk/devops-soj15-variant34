# CourseCheck — ақпараттық жүйенің архитектурасы

**Нұсқа №34:** «Курстық жұмыстардың электрондық шлюзі (Антиплагиат)».
Жүйе курстық жұмыстарды жүктеуге, авторды, тақырыпты және түпнұсқалық пайызын тіркеуге,
файлдарды Docker Volume-да сақтауға және деректерді мұрағаттауға (backup) арналған.

PNG нұсқасы: [`docs/architecture.png`](architecture.png) — `scripts/render_architecture.py` арқылы [`architecture.html`](architecture.html) файлынан жасалады (Mermaid бастапқы коды: [`architecture.mmd`](architecture.mmd)).

## 1. Құрамдас бөліктер сызбасы

```mermaid
flowchart LR
    user(["Пайдаланушы<br/>(студент / оқытушы)"])
    browser["Веб-браузер<br/>HTML5 · CSS3 · JS"]

    subgraph gh["GitHub"]
        repo[("GitHub Repository<br/>main · feature/*")]
        actions["GitHub Actions CI/CD<br/>Flake8 → Pytest + PostgreSQL →<br/>Docker build → /health smoke → Trivy"]
    end

    subgraph host["Docker Desktop · Docker Compose — жоба: coursecheck"]
        subgraph front["frontend_network (bridge)"]
            web["web: Flask + Gunicorn<br/>appuser (UID 10001)<br/>Веб-беттер · REST API /api/v1<br/>/health · /metrics"]
            prom["Prometheus<br/>(profile: monitoring)"]
            graf["Grafana<br/>(profile: monitoring)"]
        end
        subgraph back["backend_network (internal: true)"]
            db[("db: PostgreSQL 17<br/>порт сыртқа ашылмаған")]
        end
        pgvol[("postgres_data<br/>Docker Volume")]
        upvol[("uploads_data<br/>Docker Volume")]
        hc{{"Docker healthcheck<br/>pg_isready · GET /health"}}
        scripts["Bash: deploy.sh · status.sh ·<br/>test.sh · security-audit.sh"]
        backup["backup.sh / restore.sh<br/>pg_dump + tar + SHA-256"]
        bdir[("backups/<br/>coursecheck_backup_*.tar.gz")]
    end

    user --> browser
    browser -- "HTTP :8085 → :8000" --> web
    web -- "SQLAlchemy (psycopg3)" --> db
    db --- pgvol
    web --- upvol
    hc -.-> web
    hc -.-> db
    prom -- "scrape /metrics" --> web
    graf --> prom
    scripts -.-> web
    scripts -.-> db
    backup -- "pg_dump" --> db
    backup -- "tar uploads" --> upvol
    backup --> bdir
    repo -- "push / pull_request" --> actions
    actions -. "сынақтан өткен образ" .-> host
```

## 2. Компоненттердің сипаттамасы

| Компонент | Технология | Міндеті |
|---|---|---|
| Пайдаланушы және браузер | HTML5, CSS3, JavaScript | Қазақ тіліндегі Dashboard, жүктеу формасы (drag-and-drop), кестелер, графиктер |
| Веб-қосымша (`web`) | Python 3.12, Flask 3, Gunicorn | Веб-беттер, REST API (`/api/v1`), мәтінді алу, TF-IDF салыстыру, `/health`, `/metrics` |
| REST API | Flask Blueprint `api` | `GET/POST/DELETE /api/v1/works`, `GET /api/v1/stats`; жазу операциялары `X-API-Key` арқылы қорғалған |
| Деректер қоры (`db`) | PostgreSQL 17 (alpine) | `course_works`, `similarity_matches` кестелері; порт хостқа ашылмаған |
| Docker Compose | `docker-compose.yml` | Сервистерді, желілерді, томдарды, healthcheck және ресурс шектеулерін сипаттайды |
| Оқшауланған желі | `backend_network` (`internal: true`) | ДҚ тек `web` сервисіне қолжетімді, интернетке және хостқа шыға алмайды |
| PostgreSQL Volume | `postgres_data` | ДҚ файлдары контейнерді қайта құрғанда сақталады |
| Uploads Volume | `uploads_data` | Жүктелген PDF/DOCX/TXT файлдары (`/app/uploads`) |
| GitHub Repository | Git, GitHub | `main` және `feature/*` тармақтары, мазмұнды коммиттер |
| GitHub Actions CI/CD | `.github/workflows/ci.yml` | Flake8 → Pytest (PostgreSQL service) → Docker build → контейнерде `/health` → Trivy |
| Monitoring және Healthcheck | `/health`, Docker healthcheck, Prometheus/Grafana (profile) | ДҚ, файл қоймасы және қосымша күйін бақылау, JSON логтар |
| Backup/Restore | `scripts/backup.sh`, `scripts/restore.sh` | `pg_dump` + uploads архиві + SHA-256, оқшауланған ортада қалпына келтіру |

## 3. Деректер моделі

```mermaid
erDiagram
    COURSE_WORKS ||--o{ SIMILARITY_MATCHES : "work_id (CASCADE)"
    COURSE_WORKS |o--o{ SIMILARITY_MATCHES : "matched_work_id (SET NULL)"
    COURSE_WORKS {
        int id PK
        string student_name "Студенттің аты-жөні"
        string group_name "Оқу тобы"
        string topic "Тақырып"
        string discipline "Пән"
        string original_filename "Тазартылған бастапқы атау"
        string stored_filename UK "UUID + кеңейтім"
        string file_ext "pdf | docx | txt"
        int file_size
        string file_sha256
        text text_content "Алынған мәтін"
        int word_count
        datetime uploaded_at
        datetime checked_at
        float originality "0..100 немесе NULL"
        float similarity "0..100 немесе NULL"
        string status "accepted | review | low | no_text | no_reference"
        string check_method "auto_tfidf | manual"
        string result_source "Нәтиже көзі"
        string check_message
    }
    SIMILARITY_MATCHES {
        int id PK
        int work_id FK
        int matched_work_id FK
        float score "0..100"
        string matched_student
        string matched_topic
    }
```

## 4. Курстық жұмысты жүктеу және тексеру ағыны

```mermaid
sequenceDiagram
    autonumber
    actor U as Пайдаланушы
    participant B as Браузер
    participant W as Flask/Gunicorn
    participant FS as uploads_data
    participant DB as PostgreSQL
    U->>B: Форманы толтырады, файлды сүйреп әкеледі
    B->>W: POST /upload (multipart + CSRF token)
    W->>W: Өрістер, кеңейтім, өлшем, сигнатура (magic bytes) тексерісі
    W->>FS: Файлды UUID атауымен сақтау
    W->>W: Мәтінді алу (pypdf / python-docx / UTF-8)
    W->>DB: Бұрын жүктелген жұмыстардың мәтіндері (SELECT)
    W->>W: TF-IDF + косинустық ұқсастық (1–3 сөз n-грамы)
    W->>DB: INSERT course_works + similarity_matches
    W-->>B: 302 → /works/<id> (түпнұсқалық индикаторы)
```

## 5. Тексеру алгоритмі (оқу прототипі)

1. PDF (`pypdf`), DOCX (`python-docx`), TXT (UTF-8 / CP1251) файлдарынан мәтін алынады.
2. Мәтін кіші әріпке келтіріліп, қазақ/орыс/латын әріптері мен сандары бойынша токендерге бөлінеді, қысқа сөздер мен жиі кездесетін көмекші сөздер алынып тасталады.
3. Әр құжат үшін 1–3 сөздік n-грамдардан **TF-IDF** векторы құрылады (sublinear TF, smoothed IDF, L2 нормализация).
4. Жаңа жұмыс бұрын жүктелген барлық жұмыстармен **косинустық ұқсастық** арқылы салыстырылады.
5. `similarity = max(cosine) × 100`, `originality = 100 − similarity`. Ең ұқсас 3 жұмыс сақталады.
6. Мәтін алынбаса — `no_text` («Мәтін алынбады»), салыстыру базасы бос болса — `no_reference` («Салыстыру базасы жоқ»). Кездейсоқ пайыз **ешқашан** жасалмайды.
7. Мәртебе: `originality ≥ 70` → «Қабылданды», `50–70` → «Қосымша тексеру», `< 50` → «Түпнұсқалығы төмен».
8. Сыртқы жүйеден (мысалы, университеттің ресми антиплагиат жүйесінен) алынған пайызды нәтиже көзін көрсетіп қолмен тіркеуге болады.

> ⚠️ Бұл алгоритм — **оқу прототипі**, коммерциялық антиплагиат жүйесінің орнын баспайды:
> интернет көздерімен салыстырмайды, синонимдер мен аудармаларды анықтамайды.
