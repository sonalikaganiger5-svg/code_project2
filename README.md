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
