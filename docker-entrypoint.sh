#!/bin/sh
# CourseCheck контейнерінің кіру нүктесі:
#   1) Prometheus multiprocess папкасын дайындау;
#   2) негізгі процесті (gunicorn) exec арқылы PID 1 ретінде іске қосу.
# ДҚ дайындығын күту және кестелерді құру gunicorn.conf.py ішіндегі on_starting
# хугінде (master процесінде, бір рет) орындалады.
set -eu

if [ -n "${PROMETHEUS_MULTIPROC_DIR:-}" ]; then
    rm -rf "${PROMETHEUS_MULTIPROC_DIR}"
    mkdir -p "${PROMETHEUS_MULTIPROC_DIR}"
fi

exec "$@"
