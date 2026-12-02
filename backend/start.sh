#!/bin/sh
# Container entrypoint.
#   web (default): run migrations, then the API. With RUN_WORKER_IN_WEB=true it also runs the Celery worker and
#                  beat in the same container, which suits a single small server (Render, Railway).
#   anything else: run that command, for example "celery -A app.workers.celery_app worker".
# Hosts that attach a disk mount it owned by root, so when started as root this script gives the upload folder to
# the "app" user and then drops to it. Nothing runs as root after that.
set -e
UPLOADS="${UPLOAD_DIR:-/app/storage/uploads}"
if [ "$(id -u)" = "0" ]; then
  mkdir -p "$UPLOADS"
  chown app:app "$UPLOADS"
  exec setpriv --reuid=app --regid=app --init-groups env HOME=/home/app "$0" "$@"
fi

if [ "${1:-web}" = "web" ]; then
  alembic upgrade head
  if [ "${RUN_WORKER_IN_WEB:-false}" = "true" ]; then
    celery -A app.workers.celery_app worker -B --loglevel=info --pool=solo \
      --schedule /tmp/celerybeat-schedule &
  fi
  exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
fi
exec "$@"
