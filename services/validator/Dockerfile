# syntax=docker/dockerfile:1
# NexaCorp XPath Injection Range: validator (lab state, completion rules, per-reset values, resets, reconciler).
# Build context: app/ (only the lab manifests are baked in, never the lab datasets).
#   docker build -f services/validator/Dockerfile -t nexacorp-xpath-injection-range/validator:1.0 .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

COPY services/validator/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt && rm /tmp/requirements.txt \
 && groupadd -g 10001 validator && useradd -u 10001 -g 10001 -M -d /opt/validator -s /usr/sbin/nologin validator

WORKDIR /opt/validator
COPY services/validator/validator /opt/validator/validator
COPY services/validator/tests /opt/validator/tests
# labs/<id>/lab-manifest.yaml -> /opt/nexacorp/labs/<id>/lab-manifest.yaml (manifests only, no data/).
RUN --mount=type=bind,source=labs,target=/mnt/labs \
    mkdir -p /opt/nexacorp/labs /data && \
    for manifest in /mnt/labs/*/lab-manifest.yaml; do \
      [ -f "$manifest" ] || continue; \
      lab="$(basename "$(dirname "$manifest")")"; \
      mkdir -p "/opt/nexacorp/labs/$lab" && cp "$manifest" "/opt/nexacorp/labs/$lab/lab-manifest.yaml"; \
    done && \
    find /opt/validator -name '__pycache__' -prune -exec rm -rf {} + && \
    chown 10001:10001 /data && chmod -R a+rX /opt/validator /opt/nexacorp

ENV LABS_DIR=/opt/nexacorp/labs \
    DATABASE_PATH=/data/validator.db

USER 10001:10001
EXPOSE 7100
VOLUME ["/data"]
# One worker process (it owns the reconciler thread), several threads for concurrent requests.
CMD ["gunicorn", "--bind", "0.0.0.0:7100", "--workers", "1", "--threads", "8", "--timeout", "60", \
     "--worker-tmp-dir", "/tmp", "--access-logfile", "-", "validator.wsgi:app"]
