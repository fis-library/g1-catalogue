#!/bin/sh

# Si algo falla (por ejemplo, migrate), el contenedor se para
set -e

python manage.py migrate --noinput

exec gunicorn config.wsgi:application \
     --bind 0.0.0.0:8000 --workers 2 --access-logfile -
