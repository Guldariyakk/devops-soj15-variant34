"""Gunicorn конфигурациясы (production)."""
import os

bind = "0.0.0.0:8000"
workers = int(os.environ.get("GUNICORN_WORKERS", "2"))
threads = int(os.environ.get("GUNICORN_THREADS", "2"))
worker_class = "gthread"
timeout = 60
graceful_timeout = 20
keepalive = 5
max_requests = 1000
max_requests_jitter = 100
worker_tmp_dir = "/tmp"
# Қосымша master процесінде бір рет жүктеліп, worker-лер fork арқылы көшіріледі:
# іске қосу жылдамырақ, жад үнемделеді.
preload_app = True
control_socket_disable = True  # gunicorn 27: басқару сокеті қажет емес (read-only контейнер)

# Логтар stdout/stderr-ге жазылады (docker logs). HTTP сұрау логтарын қосымша өзі JSON түрінде жазады.
accesslog = None
errorlog = "-"
loglevel = os.environ.get("LOG_LEVEL", "info").lower()


def on_starting(server):
    """Master процесінде (fork-қа дейін) ДҚ дайындығын күтіп, кестелерді бір рет құру."""
    from app import create_app, init_database
    from app.extensions import db

    app = create_app()
    init_database(app)
    with app.app_context():
        db.engine.dispose()  # master-дің қосылымдары worker-лерге берілмеуі үшін


def post_fork(server, worker):
    """Әр worker өзінің жеке ДҚ қосылымдар пулын пайдаланады."""
    from app.extensions import db
    from wsgi import app

    with app.app_context():
        db.engine.dispose(close=False)


def child_exit(server, worker):
    """Prometheus multiprocess режимінде тоқтаған worker метрикаларын тазалау."""
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        from prometheus_client import multiprocess

        multiprocess.mark_process_dead(worker.pid)
