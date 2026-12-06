# syntax=docker/dockerfile:1.7
# =============================================================
# CourseCheck — Антиплагиат жүйесі · көп сатылы (multi-stage) Docker образы
# Базалық образ нақты нұсқамен және multi-arch digest-пен бекітілген (ARM64 + AMD64).
# =============================================================
ARG PYTHON_IMAGE=python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# ---------- 1-саты: тәуелділіктерді жеке venv-ке орнату ----------
FROM ${PYTHON_IMAGE} AS builder
ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /build
# requirements.txt өзгермесе, бұл қабат кештен алынады (қабаттарды оңтайландыру)
COPY requirements.txt .
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir --upgrade "pip==26.3" \
    && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt \
    && /opt/venv/bin/python -m compileall -q /opt/venv/lib
# Runtime-та pip қажет емес: оны (және ішіндегі ескі setuptools/pkg_resources) алып тастаймыз
RUN /opt/venv/bin/python -m pip uninstall -y --root-user-action=ignore pip

# ---------- 2-саты: минималды runtime образы ----------
FROM ${PYTHON_IMAGE} AS runtime
LABEL org.opencontainers.image.title="CourseCheck — Антиплагиат жүйесі" \
      org.opencontainers.image.description="Курстық жұмыстардың электрондық шлюзі (СӨЖ №15, нұсқа №34)" \
      org.opencontainers.image.version="1.0.0" \
      org.opencontainers.image.licenses="MIT"

ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    UPLOAD_FOLDER=/app/uploads \
    PROMETHEUS_MULTIPROC_DIR=/tmp/prometheus

# Қауіпсіздік жаңартулары; apt кеші қабатта қалмайды
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 appuser \
    && useradd --system --uid 10001 --gid appuser --home-dir /app --no-create-home \
               --shell /usr/sbin/nologin appuser

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --chown=root:root app ./app
COPY --chown=root:root wsgi.py gunicorn.conf.py ./
COPY --chown=root:root --chmod=0755 docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh

# Базалық образдағы жүйелік pip жойылады (Trivy: pip/setuptools осалдықтары, шабуыл беті азаяды)
# Код тек оқу үшін (root иесі), жүктеу папкасы тек appuser-ге жазуға рұқсат
# Bytecode алдын ала компиляцияланады: read-only контейнер жылдам іске қосылады
RUN /usr/local/bin/python -m pip uninstall -y --root-user-action=ignore pip \
    && python -m compileall -q /app/app /app/wsgi.py /app/gunicorn.conf.py \
    && mkdir -p /app/uploads \
    && chown appuser:appuser /app/uploads \
    && chmod 0750 /app/uploads \
    && chmod -R a-w /app/app /app/wsgi.py /app/gunicorn.conf.py

USER appuser:appuser
EXPOSE 8000
VOLUME ["/app/uploads"]

HEALTHCHECK --interval=15s --timeout=10s --start-period=120s --retries=3 \
  CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=8).status == 200 else 1)"]

ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["gunicorn", "-c", "gunicorn.conf.py", "wsgi:app"]
