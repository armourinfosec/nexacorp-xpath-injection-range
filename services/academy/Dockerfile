# syntax=docker/dockerfile:1
# NexaCorp XPath Injection Range: XPath Range, the NexaCorp Security Academy (training dashboard).
# Build context: app/. Baked in as read-only text: the lab manifests and walkthroughs, docs/*.md, and the lab
# source files of the three data services (for the code view; never imported or executed here).
#   docker build -f services/academy/Dockerfile -t nexacorp-xpath-injection-range/academy:1.0 .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

COPY services/academy/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt && rm /tmp/requirements.txt \
 && groupadd -g 10001 academy && useradd -u 10001 -g 10001 -M -d /opt/academy -s /usr/sbin/nologin academy

WORKDIR /opt/academy
COPY services/academy/academy /opt/academy/academy
COPY services/academy/tests /opt/academy/tests
# Copied through a bind mount of the context so the build also works while docs/ or a service's lab sources
# are still being written (a plain COPY fails on a missing folder):
#   labs/<id>/lab-manifest.yaml, walkthrough.md and solution.py (Very Hard and Insane labs)
#                                                    -> /opt/nexacorp/labs/<id>/   (no data/)
#   docs/*.md                                        -> /opt/nexacorp/docs/
#   the three lab source folders                     -> /opt/nexacorp/sources/<same path>
RUN --mount=type=bind,source=.,target=/mnt/ctx \
    mkdir -p /opt/nexacorp/labs /opt/nexacorp/docs /opt/nexacorp/sources /data && \
    for manifest in /mnt/ctx/labs/*/lab-manifest.yaml; do \
      [ -f "$manifest" ] || continue; \
      dir="$(dirname "$manifest")"; lab="$(basename "$dir")"; \
      mkdir -p "/opt/nexacorp/labs/$lab" && cp "$manifest" "/opt/nexacorp/labs/$lab/"; \
      if [ -f "$dir/walkthrough.md" ]; then cp "$dir/walkthrough.md" "/opt/nexacorp/labs/$lab/"; fi; \
      if [ -f "$dir/solution.py" ]; then cp "$dir/solution.py" "/opt/nexacorp/labs/$lab/"; fi; \
    done && \
    if [ -d /mnt/ctx/docs ]; then find /mnt/ctx/docs -maxdepth 1 -type f -name '*.md' -exec cp {} /opt/nexacorp/docs/ \; ; fi && \
    for src in services/people/directory_service/labs \
               services/crm/src/main/java/com/nexacorp/crm/labs \
               services/intranet/src/Labs; do \
      if [ -d "/mnt/ctx/$src" ]; then mkdir -p "/opt/nexacorp/sources/$src" && cp -r "/mnt/ctx/$src/." "/opt/nexacorp/sources/$src/"; fi; \
    done && \
    find /opt/academy /opt/nexacorp -name '__pycache__' -prune -exec rm -rf {} + && \
    chown 10001:10001 /data && chmod -R a+rX /opt/academy /opt/nexacorp

ENV LABS_DIR=/opt/nexacorp/labs \
    DOCS_DIR=/opt/nexacorp/docs \
    SOURCES_DIR=/opt/nexacorp/sources \
    DATABASE_PATH=/data/academy.db

USER 10001:10001
EXPOSE 8100
VOLUME ["/data"]
# 32 threads per worker: each open solve-notification stream (/__solve/events) holds one, so 16 or more can be
# open at once (the gateway caps them at 20 per client) without starving the academy's pages.
CMD ["gunicorn", "--bind", "0.0.0.0:8100", "--workers", "2", "--threads", "32", "--timeout", "60", \
     "--worker-tmp-dir", "/tmp", "--access-logfile", "-", "academy.wsgi:app"]
