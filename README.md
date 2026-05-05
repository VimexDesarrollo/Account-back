# Vimex Backend

Backend Django para Vimex. Este proyecto actua como intermediario entre Next.js y Google Workspace.

## Stack base

- Python 3.12
- Django 5
- Django REST Framework
- Simple JWT
- django-cors-headers
- python-decouple

## Arranque local

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

## Variables importantes

Las variables viven en `backend/.env`.

- `GOOGLE_CLIENT_ID` y `GOOGLE_CLIENT_SECRET`
  OAuth para que usuarios del sistema inicien sesion con Google Workspace.
- `GOOGLE_REDIRECT_URI`
  URL de callback configurada en Google Cloud.
- `GOOGLE_SERVICE_ACCOUNT_EMAIL` y `GOOGLE_SERVICE_ACCOUNT_KEY_PATH`
  Credenciales de service account para lecturas de Drive/Sheets en fases posteriores.
- `DATABASE_URL`
  Conexion principal a PostgreSQL.

## Endpoints base

- `GET /api/health/`
- `GET /api/users/me/`
