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

SQLite data is stored in `db.sqlite3`. During local development, uploaded profile and post images are stored under `media/` and are intentionally excluded from version control. On Render, the Blueprint mounts a persistent disk at `/var/data` and sets `MEDIA_ROOT=/var/data/media`, so new profile and post uploads survive restarts and deploys. Cloudinary remains an optional storage backend when a valid `CLOUDINARY_URL` is configured.

## Deploy to Render

The `render.yaml` Blueprint creates a web service, PostgreSQL database, and persistent media disk. Push this project to GitHub, then in the Render Dashboard create or sync the Blueprint from the repository's `master` branch. Render installs dependencies, collects static files, runs migrations, and starts Gunicorn. If Cloudinary is configured, set `CLOUDINARY_URL` to the API environment URL from your Cloudinary console and keep it secret; otherwise the app stores uploads on the configured Render disk.

The Blueprint generates `SECRET_KEY` and configures production-only HTTPS settings. The media disk is mounted at `/var/data`, so uploaded files saved under `/var/data/media` remain available after restarts and deploys. If you later choose Cloudinary, configure a valid `CLOUDINARY_URL`, deploy, and run `python manage.py migrate_media_to_cloudinary` from the Render Shell to copy recoverable disk images. The command uses stable per-record Cloudinary IDs, can be safely rerun, and never deletes the original disk files. Keep the disk until migration is verified; the command reports files already missing locally. The free PostgreSQL plan has limits and may not be suitable for permanent user data; select a persistent database plan for production use.

The app's deployed `onrender.com` hostname is allowed by the Blueprint. If you use a custom domain, add it to `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` in the Render environment settings. Existing database records are preserved, but images that are already missing from the old media disk cannot be recovered by changing storage; affected users will need to upload those images again.
