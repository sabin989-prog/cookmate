#!/bin/sh
# Runs every time the container starts: bring the database up to date, then run the command.
set -e

echo "Applying database migrations..."
python manage.py migrate --noinput

exec "$@"
