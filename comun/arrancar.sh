#!/bin/sh
# Arranque de cualquier servicio: migra su base (con candado) y levanta gunicorn.
set -e
python manage.py migrar_seguro
exec gunicorn config.wsgi:application \
  --bind 0.0.0.0:8000 \
  --workers "${WEB_CONCURRENCY:-2}" \
  --timeout "${GUNICORN_TIMEOUT:-30}" \
  --access-logfile - \
  --access-logformat '%(h)s "%(r)s" %(s)s %(L)ss rid=%({x-request-id}i)s' \
  ${GUNICORN_RECARGA:+--reload}
