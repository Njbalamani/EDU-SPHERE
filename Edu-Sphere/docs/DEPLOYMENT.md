# Deployment guide

## Production checklist

1. Create a `.env` from `.env.example` and set a long random `DJANGO_SECRET_KEY`.
2. Set `DJANGO_DEBUG=0`, your `ALLOWED_HOSTS`, `SITE_URL` and `CSRF_TRUSTED_ORIGINS` if behind a proxy.
3. Provide `DATABASE_URL` for PostgreSQL, `CELERY_BROKER_URL` and `CELERY_RESULT_BACKEND` for Redis.
4. Configure SMTP through `EMAIL_HOST`, `EMAIL_HOST_USER` and `EMAIL_HOST_PASSWORD`.
5. Optionally set `OPENAI_API_KEY` and `ENABLE_EXTERNAL_AI=1` to enrich AI explanations.
6. Enable HTTPS at the reverse proxy. Set `SECURE_SSL_REDIRECT=1`, `SECURE_HSTS_SECONDS=31536000`, `SESSION_COOKIE_SECURE=1`, `CSRF_COOKIE_SECURE=1`, `TRUST_X_FORWARDED_PROTO=1`, and include the public origin in `CSRF_TRUSTED_ORIGINS` (for example `https://lms.example.com`). With `DJANGO_DEBUG=0`, secure cookies are enabled automatically unless explicitly disabled.
7. Build, migrate, collect static files and start services with Docker Compose:

```bash
docker compose build
docker compose up -d
docker compose exec web python manage.py migrate --noinput
docker compose exec web python manage.py collectstatic --noinput
docker compose exec web python manage.py createsuperuser
```

## Local development

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
copy .env.example .env        # Windows
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Without `DATABASE_URL`, Django uses local SQLite so development and tests need no external services. Set `DATABASE_URL` to exercise PostgreSQL.

## Static and media files

- `collectstatic` writes to `staticfiles/`; WhiteNoise serves it in production.
- Public images (thumbnails, avatars) use `media/`.
- Videos, assignment attachments and lesson documents are stored under `media/protected/` and are served only by signed views after authorization. Configure your reverse proxy to deny direct access to `/media/protected/`.

## Background work

- `celery` worker processes email delivery and assignment reminders.
- `celery-beat` schedules reminder and recommendation refresh tasks defined in `config/settings.py`.
- For lightweight local runs set `CELERY_TASK_ALWAYS_EAGER=1`.

## Health and monitoring

- `GET /health/` verifies database connectivity.
- Django admin exposes `AuditLog` entries for sensitive actions.
- Application logs are written to stdout in the standard Django format.

## Backups

Back up the PostgreSQL database and the mounted `media` volume together. Certificates can be regenerated from the database with the Django admin action **Regenerate selected certificate PDFs**.
