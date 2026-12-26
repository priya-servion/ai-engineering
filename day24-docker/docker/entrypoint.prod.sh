#!/bin/sh
set -e
echo "Starting production server (gunicorn + uvicorn workers), APP_ENV=${APP_ENV}"
# stop here with CONFIG ERROR instead of letting gunicorn restart failing workers forever
python -m app.check_config
exec gunicorn app.main:app -c gunicorn.conf.py
