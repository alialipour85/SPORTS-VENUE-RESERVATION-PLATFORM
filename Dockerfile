FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DJANGO_CONTAINER_STATIC=1 POSTGRES_CONN_MAX_AGE=60
WORKDIR /app

COPY backend/requirements.txt backend/requirements-deploy.txt ./
RUN pip install --no-cache-dir -r requirements-deploy.txt

COPY backend/ ./
RUN DJANGO_DEBUG=1 DJANGO_SECRET_KEY=static-build-only python manage.py collectstatic --noinput \
    && adduser --disabled-password --gecos '' app \
    && mkdir -p media && chown app:app media

USER app
EXPOSE 8000
CMD ["sh", "-c", "python container_migrate.py && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 2 --timeout 60 --access-logfile - --error-logfile -"]
