"""Gunicorn settings for the production image (like in the video, but with numbers for this app)."""
import multiprocessing
import os

bind = f"0.0.0.0:{os.getenv('APP_PORT', '8000')}"
worker_class = "uvicorn_worker.UvicornWorker"

# Gunicorn's rule of thumb is 2 x CPUs + 1. That fits apps that spend their time on CPU or a database.
# Here every worker mostly waits for Groq, and every worker has its own cache, rate limiter and circuit
# breakers, so 17 workers would just mean 17x the requests against one free-tier key. Start small.
workers = int(os.getenv("WEB_CONCURRENCY", min(2, multiprocessing.cpu_count() * 2 + 1)))

# The workflow may run up to 180s (day 18 RUN_TIMEOUT_S). Gunicorn's default 30s would kill the
# worker in the middle of a long run.
timeout = int(os.getenv("GUNICORN_TIMEOUT", "200"))
graceful_timeout = 30
keepalive = 5

# restart workers now and then, so a slow memory leak can't build up
max_requests = 1000
max_requests_jitter = 50

accesslog = "-"      # stdout, so `docker logs` shows it
errorlog = "-"
loglevel = os.getenv("LOG_LEVEL", "info").lower()
