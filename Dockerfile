# CookMate development image.  Build and run with:  docker compose up --build
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install dependencies first: this layer is reused until requirements.txt changes.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Run as a normal user, not root. The folders for the database and uploads must be writable by it.
# The sed line removes Windows line endings, which would break the script inside Linux.
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /app/data /app/media \
    && sed -i 's/\r$//' /app/docker/entrypoint.sh \
    && chown -R app:app /app/data /app/media
USER app

EXPOSE 8000

# The entrypoint applies migrations, then starts whatever command follows (the CMD below by default).
ENTRYPOINT ["sh", "/app/docker/entrypoint.sh"]
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
