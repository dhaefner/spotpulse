FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    MPLCONFIGDIR=/tmp/matplotlib

WORKDIR /app

# Install the dependencies first: this layer is cached until requirements.txt changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Application code and database migrations
# (adjust the two Alembic lines if your files have other names or locations)
COPY src ./src
COPY alembic.ini ./
COPY alembic ./alembic

# Run as an unprivileged user
RUN useradd --create-home --uid 1000 spotpulse
USER spotpulse

EXPOSE 8000

# Default: the API with a production WSGI server.
# Other tasks use the same image, see the "cli" and "migrate" services in docker-compose.yaml.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "src.spotpulse.api.app:create_app()"]