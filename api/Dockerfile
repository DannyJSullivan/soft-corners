FROM python:3.13-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.12.3 /uv /usr/local/bin/uv

# The packages live outside /app, so mounting the source folder doesn't hide them.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_LINK_MODE=copy PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

# The backup uses both: pg_dump, which must be as new as the database, and age, which encrypts.
ADD --chmod=644 https://www.postgresql.org/media/keys/ACCC4CF8.asc /usr/share/keyrings/postgresql.asc
RUN . /etc/os-release \
    && echo "deb [signed-by=/usr/share/keyrings/postgresql.asc] https://apt.postgresql.org/pub/repos/apt $VERSION_CODENAME-pgdg main" \
       > /etc/apt/sources.list.d/postgresql.list \
    && apt-get update \
    && apt-get install --yes --no-install-recommends age postgresql-client-18 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml uv.lock ./

# For local development. compose.yaml asks for this one.
FROM base AS dev
RUN uv sync --frozen --no-cache
COPY . .
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]

# For the Pi. GitHub builds it, and anyone can download it, so no key may ever go in.
FROM base AS live
RUN uv sync --frozen --no-cache --no-dev --compile-bytecode
COPY . .
# Collecting the admin site's styles needs settings, but never uses these.
RUN DJANGO_SETTINGS_MODULE=config.admin_settings DJANGO_SECRET_KEY=unused DATABASE_URL=postgresql://unused \
    ADMIN_ORIGIN=https://unused python manage.py collectstatic --noinput
USER nobody
# One process, because limits such as sign-in attempts are counted in its memory. A second would keep its own count.
# AT_ONCE in config/middleware.py depends on the number of threads.
CMD ["gunicorn", "config.wsgi", "--bind=0.0.0.0:8000", "--workers=1", "--threads=8", \
     "--worker-tmp-dir=/dev/shm", "--no-control-socket"]
