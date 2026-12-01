"""gunicorn settings: the public portal on :8000 and the internal API on :9000 (same process tree)."""
bind = ["0.0.0.0:8000", "0.0.0.0:9000"]
worker_class = "gthread"
workers = 2
threads = 8
timeout = 30
graceful_timeout = 10
keepalive = 5
worker_tmp_dir = "/tmp"
limit_request_line = 8190
limit_request_fields = 100
accesslog = "-"
errorlog = "-"
