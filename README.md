# Snapbond

A responsive social media app built with Django, SQLite, HTML, CSS, and vanilla JavaScript. It includes registration and authentication, profile search, image-enabled posts, comments, likes, follows, and a feed containing your posts and posts from people you follow.

## Requirements

- Python 3.10 or newer
- pip

## Local setup

Open a terminal in this directory and run:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open <http://127.0.0.1:8000/> in your browser. Create an account on the registration page to start posting and following people.

To create an administrator account for Django's admin site, run `python manage.py createsuperuser`, then visit <http://127.0.0.1:8000/admin/>.

## Configuration

The app uses a clearly marked, local-only fallback secret key and enables debug mode for local development. For a different environment, set `SECRET_KEY`, `DEBUG`, and `ALLOWED_HOSTS` as environment variables before starting Django. Never deploy with the development fallback key or `DEBUG=True`. `.env.example` documents the variables; Django does not load it automatically.

SQLite data is stored in `db.sqlite3`. Uploaded profile and post images are stored under `media/` during development and are intentionally excluded from version control.

## Deploy to Render

The `render.yaml` Blueprint creates a free web service and PostgreSQL database. Push this project to GitHub, then in the Render Dashboard create a new Blueprint from the repository's `master` branch and apply it. Render will install the dependencies, collect static files, run migrations, and start Gunicorn.

The Blueprint generates `SECRET_KEY` and configures production-only HTTPS settings. The free PostgreSQL plan has limits and may not be suitable for permanent user data; select a persistent paid plan for production use. Uploaded profile and post images are stored on the web service filesystem and may be lost on redeploy or restart. Persistent uploads require external object storage or a persistent disk.

The app's deployed `onrender.com` hostname is allowed by the Blueprint. If you use a custom domain, add it to `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` in the Render environment settings.
