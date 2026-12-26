#!/bin/sh
set -e
echo "Starting development server (uvicorn, auto-reload) on ${APP_HOST:-0.0.0.0}:${APP_PORT:-8080}, APP_ENV=${APP_ENV:-development}"
exec uvicorn app.main:app --host "${APP_HOST:-0.0.0.0}" --port "${APP_PORT:-8080}" --reload --reload-dir app
