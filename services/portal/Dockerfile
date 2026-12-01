# NexaCorp Portal: the business application (public :8000, internal :9000).
# Build context: app/
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore

COPY services/portal/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt && rm /tmp/requirements.txt

WORKDIR /opt/portal
COPY services/portal/nexacorp ./nexacorp
COPY services/portal/tests ./tests
COPY services/portal/gunicorn.conf.py services/portal/pytest.ini services/portal/requirements.txt ./
RUN python -m compileall -q nexacorp \
 && chmod -R a-w /opt/portal \
 && mkdir -p /data && chown 10001:10001 /data

USER 10001:10001
EXPOSE 8000 9000

HEALTHCHECK --interval=10s --timeout=5s --start-period=10s --retries=12 \
  CMD ["python", "-c", "import urllib.request, json, sys; r = urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3); sys.exit(0 if json.load(r).get('ok') is True else 1)"]

CMD ["gunicorn", "-c", "/opt/portal/gunicorn.conf.py", "nexacorp.wsgi:application"]
