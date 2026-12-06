# Мониторинг және журналдарды талдау

## 1. Деңгейлер

| Деңгей | Құрал | Не тексеріледі |
|---|---|---|
| Қосымша | `GET /health` | PostgreSQL (`SELECT 1`, latency, нұсқа), файл қоймасы (папка бар, жазуға болады, бос орын, файлдар саны); ақауда **HTTP 503** |
| Тірілік | `GET /health/live` | Процесс жауап береді (ДҚ-ға тәуелсіз) |
| Контейнер | Docker `HEALTHCHECK` | web: `/health` 200 (interval 10s, timeout 10s, retries 3); db: `pg_isready` |
| Оркестрация | `docker compose ps` | `healthy / unhealthy / starting` күйлері, `depends_on: service_healthy` |
| Ресурстар | `docker stats --no-stream` | CPU, RAM (шектеу 512 МБ), желі, I/O, PID |
| Журналдар | `docker compose logs` | Құрылымдық JSON логтар: `ts, level, logger, msg, request_id, method, path, status, duration_ms` |
| Метрикалар | `GET /metrics` (Prometheus форматы) | `coursecheck_http_requests_total`, `…_request_duration_seconds`, `coursecheck_database_up`, `coursecheck_storage_up`, `coursecheck_works_total`, `…_originality_average_percent` және т.б. |
| Визуализация (міндетті емес) | Prometheus + Grafana (`--profile monitoring`) | «CourseCheck — Антиплагиат жүйесі» дашборды |
| UI | «Жүйе мониторингі» беті | Қосымша/ДҚ/қойма карточкалары, әр 10 с сайын `/health` сұралады |

## 2. Командалар

```bash
./scripts/status.sh                                   # толық күй есебі
docker compose ps                                     # контейнерлер және healthcheck
docker compose logs --tail=50 web                     # соңғы логтар
docker compose logs web | grep -E '"level": "(ERROR|WARNING)"'   # қателерді сүзу
docker compose logs web | grep '"status": 5'          # 5xx жауаптар
docker stats --no-stream                              # CPU / RAM
curl -s http://localhost:8085/health | python3 -m json.tool
curl -s http://localhost:8085/metrics | grep ^coursecheck_
docker compose --profile monitoring up -d             # Prometheus :9090, Grafana :3000
```

Логтар `json-file` драйверімен ротацияланады (`max-size: 10m`, `max-file: 3`).

## 3. Метрикалар мен логтардың айырмашылығы

* **Метрика** — уақыт бойынша жинақталған сандық көрсеткіш (мысалы, секундына сұраулар, p95 кідіріс, `database_up=0/1`). Тренд пен шекті мәндерді бақылауға, алертке ыңғайлы.
* **Лог** — нақты оқиғаның толық сипаттамасы (қай сұрау, қандай қате, `request_id`). Себебін талдауға (root cause) қажет.

## 4. Prometheus + Grafana (міндетті емес `monitoring` профилі)

```bash
docker compose --profile monitoring up -d      # немесе ./scripts/deploy.sh --with-monitoring
docker compose --profile monitoring stop prometheus grafana   # тек мониторингті тоқтату
```

* Prometheus (`prom/prometheus:v3.16.0`) әр 15 с сайын `web:8000/metrics` жинайды; деректер `prometheus_data` томында 7 күн сақталады.
* Grafana (`grafana/grafana:13.2.7`) provisioning арқылы автоматты бапталады: `Prometheus` дереккөзі (uid `coursecheck-prom`)
  және «CourseCheck — Антиплагиат жүйесі» дашборды (`monitoring/grafana/dashboards/coursecheck.json`).
* Екеуі де тек `127.0.0.1`-ге байланған, ДҚ желісіне қосылмаған (тек `frontend_network`), логин/пароль `.env` ішінде.

| Тексеріс (2026-12-06) | Нәтиже | Дәлел |
|---|---|---|
| Prometheus targets | `coursecheck-web` және `prometheus` — **UP** | `docs/evidence/17-prometheus-targets.txt`, `docs/screenshots/17-prometheus-targets.png` |
| PromQL | `coursecheck_database_up=1`, `storage_up=1`, `works_total=13`, HTTP сұраулары статус бойынша | `docs/evidence/17-prometheus-targets.txt`, `docs/screenshots/17-prometheus-query.png` |
| Grafana | `/api/health` → `database: ok`, дереккөз health → «Successfully queried the Prometheus API», дашборд provisioning арқылы жүктелді | `docs/screenshots/17-grafana-dashboard.png` |
| Табылған ақау | Grafana 13 бастапқы 256 МБ шекте жад таусылып іске қосылмады (`docker stats`: 255.8 MiB / 256 MiB) → шек 512 МБ-қа көтерілді | `docker-compose.yml` |
| Табылған ақау | Grafana фонда Prometheus плагинін 13.2.7 → 13.3.2 «жаңартуға» тырысып, баяу желіде жүктеу үзілген соң плагин тіркеуден шықты (панельдерде «Plugin not registered»). Түзету: `GF_PLUGINS_PREINSTALL_AUTO_UPDATE=false`, плагин `grafana cli plugins install prometheus 13.2.7` арқылы қайта орнатылды | `docker-compose.yml`, `docs/screenshots/17-grafana-dashboard.png` |

## 5. ДҚ істен шығуын модельдеу (`./scripts/failover-test.sh`)

| Қадам | Нақты нәтиже (2026-12-06) |
|---|---|
| 1. Қалыпты күй | `HTTP 200`, `database=ok PostgreSQL 17.12`, 12 жұмыс |
| 2. `docker compose stop db` | Тек `coursecheck-db-1` тоқтатылды |
| 3. `/health` | **7 с** ішінде `HTTP 503`, `database=error … failed to resolve host 'db'` |
| 3. Docker healthcheck | **42 с** ішінде `web` → `unhealthy` (3 сәтсіз тексеріс) |
| 3. Пайдаланушы | Басты бет `HTTP 503` — «Деректер қоры қолжетімсіз» беті (traceback көрсетілмейді) |
| 4. Логтар | `"level": "ERROR", "msg": "database_unavailable"`, `"health_check_failed"`, `/health` → 503 |
| 5. `docker compose start db` | db 3 с ішінде `healthy`, `/health` **14 с** ішінде қайтадан 200 |
| 6. Тексеру | `web` → `healthy`, деректер сақталды (12 = 12), басты бет 200 |

Толық шығыс: `docs/evidence/24-25-failover-test.txt`; скриншоттар: `docs/screenshots/24-monitoring-db-down.png`, `24-error-page-db-down.png`, `25-monitoring-recovered.png` (скриншот түсіру кезінде ДҚ қайта қосылғаннан кейін `/health` 15 с ішінде 200 қайтарды).

Жеке микросервистің істен шығуын анықтау тәсілдері: healthcheck күйі (`unhealthy`), `/health` HTTP 503 және `checks.<компонент>.status=error`, `coursecheck_database_up == 0` метрикасы (Prometheus/Grafana-да қызыл), логтардағы `ERROR` жазбаларының көбеюі, 5xx жауаптар үлесінің өсуі.
