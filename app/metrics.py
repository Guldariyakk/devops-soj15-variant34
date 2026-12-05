"""Prometheus метрикалары (/metrics).

Gunicorn бірнеше worker-мен жұмыс істегенде PROMETHEUS_MULTIPROC_DIR орнатылады
және метрикалар multiprocess режимінде біріктіріледі.
"""
import os

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    REGISTRY,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
    multiprocess,
)
from prometheus_client.core import GaugeMetricFamily

REQUESTS = Counter(
    "coursecheck_http_requests_total",
    "HTTP сұраулар саны",
    ["method", "endpoint", "status"],
)
LATENCY = Histogram(
    "coursecheck_http_request_duration_seconds",
    "HTTP сұрауды өңдеу уақыты",
    ["endpoint"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)
UPLOADS = Counter("coursecheck_uploads_total", "Жүктеу әрекеттері", ["result"])


class AppCollector:
    """Скрейп кезінде ДҚ мен қойманың ағымдағы күйін есептейтін коллектор."""

    def collect(self):
        from .routes.health import check_database
        from .services import stats
        from .services.storage import storage_status

        db_state = check_database()
        db_up = GaugeMetricFamily("coursecheck_database_up", "PostgreSQL қолжетімділігі (1/0)")
        db_up.add_metric([], 1 if db_state["status"] == "ok" else 0)
        yield db_up

        st = storage_status()
        storage_up = GaugeMetricFamily("coursecheck_storage_up", "Файл қоймасының қолжетімділігі (1/0)")
        storage_up.add_metric([], 1 if st["status"] == "ok" else 0)
        yield storage_up
        if st["status"] == "ok":
            free = GaugeMetricFamily("coursecheck_storage_free_megabytes", "Қоймадағы бос орын (МБ)")
            free.add_metric([], st["free_mb"])
            yield free

        if db_state["status"] != "ok":
            return
        s = stats.summary()
        for name, doc, value in (
            ("coursecheck_works_total", "Барлық курстық жұмыстар", s["total"]),
            ("coursecheck_works_checked", "Түпнұсқалығы тексерілген жұмыстар", s["checked"]),
            ("coursecheck_works_low_originality", "Түпнұсқалығы төмен жұмыстар", s["low_count"]),
            ("coursecheck_originality_average_percent", "Орташа түпнұсқалық (%)", s["avg_originality"] or 0),
        ):
            g = GaugeMetricFamily(name, doc)
            g.add_metric([], value)
            yield g


def metrics_payload() -> tuple[bytes, str]:
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
    else:
        registry = REGISTRY
    app_registry = CollectorRegistry()
    app_registry.register(AppCollector())
    return generate_latest(registry) + generate_latest(app_registry), CONTENT_TYPE_LATEST
