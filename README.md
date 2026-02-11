# Sphere2

A self-hosted Django platform that bundles several personal tools behind one login: an anime tracker, a reader, a Discord relay manager, and an EVE Online recon dashboard.

![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Django](https://img.shields.io/badge/django-5.x-green)
![Node](https://img.shields.io/badge/node-18%2B-brightgreen)

---

## Features

| Module | Path | What it does |
| --- | --- | --- |
| **Anime** | `/anime/` | Weekly airing calendar and personal lists from the AniList GraphQL API, with optional AniList OAuth to sync watch progress. |
| **Reader** | `/doujinshi/` | Gallery and page viewer for locally stored ZIP archives or a remote API, with bookmarks and per-user reading progress. |
| **Discord Relay** | `/relay/` | Web UI for creating, starting, and stopping Dockerized Discord relay bots, mapping channels to webhooks, and viewing logs and stats. |
| **Recon** | `/recon/` | Ingests EVE Online system scans and local-channel data, enriches them through ESI, and posts live-updating Discord alerts. |
| **Accounts** | `/accounts/` | Sign-up and login, Discord OAuth, TOTP two-factor auth, profiles, a music library, agents, and hash lookup tools. |

Platform features:

- Celery workers and beat scheduler for background cache warming and cleanup
- Redis caching with circuit breakers around external APIs
- Prometheus metrics at `/metrics/`
- Gunicorn and Nginx production config, with optional MariaDB read replica

## Tech stack

- **Backend:** Django 5, Django REST Framework, Celery
- **Data:** MariaDB/MySQL, Redis
- **Relay bots:** Node.js (`discord.js`) running in Docker containers
- **Serving:** Gunicorn, WhiteNoise, Nginx

## Project layout

```
anime_site/   Django project: settings, URLs, Celery app
accounts/     Auth, 2FA, Discord OAuth, profiles, agents, hashes, music
anime/        AniList integration and caching
doujinshi/    Reader app (local ZIP + remote source)
recon/        EVE Online recon ingest, ESI enrichment, Discord alerts
relay/        Discord relay manager + Node relay/repeater clients
templates/    Shared templates
static/       Static assets
```

## Getting started

### Prerequisites

- Python 3.11+
- MariaDB or MySQL
- Redis
- Docker (required for the relay module)
- Node.js 18+ (only if you run relay clients outside Docker)

### Local setup

```bash
git clone https://github.com/ru-dash/Sphere2.git
cd Sphere2

python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env            # then fill in the values below
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open <http://127.0.0.1:8000/> and sign in.

To run background jobs in another terminal:

```bash
celery -A anime_site worker -l info
celery -A anime_site beat -l info
```

On Windows, `start_dev.ps1` / `start_dev.bat` start the dev servers together.

### Docker

```bash
docker compose up -d                                  # Redis, MariaDB, relay client
docker compose -f docker-compose.relay.yml up -d      # full stack: web, celery, nginx, db, redis
```

## Configuration

All settings are read from environment variables (or `.env`). See `.env.example` and `.env.production.example` for the full list.

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` | Django secret key. **Required in production.** |
| `DEBUG` | `False` in production |
| `ALLOWED_HOSTS` | Comma-separated host names |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Database connection |
| `REDIS_HOST`, `REDIS_PORT` / `REDIS_URL` | Cache and Celery broker |
| `ANILIST_CLIENT_ID`, `ANILIST_CLIENT_SECRET`, `ANILIST_REDIRECT_URI` | AniList OAuth (optional) |
| `API_BASE_URL` | URL relay containers use to reach the web app |

Discord webhooks for Recon alerts are set in the Django admin under **Recon config**, not in code.

## Module notes

### Discord Relay

Each relay instance runs as its own container built from `relay/Dockerfile`. Instances are created and controlled from `/relay/`. Containers pull their configuration and channel mappings from the API at `/relay/api/instances/<id>/…`. Run `python setup_relay.py` for first-time setup.

### Recon

Scan data is sent to `POST /recon/api/ingest/`, and local-channel pilot lists to `/recon/api/ingest-local/`. Character, corporation, and alliance details are resolved in parallel through EVE's ESI API and cached. `entityLogServer-django.py` is an optional Flask bridge that forwards ingest data to both Django and Discord.

### Reader

Upload ZIP archives through the Django admin (stored under `media/doujinshi_files/`, which is git-ignored), or import entries with `python manage.py import_doujinshi`.

## Production

- `gunicorn.conf.py` and `deploy.sh` run multiple Gunicorn workers behind `nginx.conf`.
- Set `DEBUG=False`, a strong `SECRET_KEY`, and the `SECURE_*` / `*_COOKIE_SECURE` flags.
- Run `python manage.py collectstatic` before deploying.

## Management commands

| Command | Description |
| --- | --- |
| `update_anime_cache` / `warm_cache` / `clear_cache` / `cleanup_cache` | Manage the AniList cache |
| `import_doujinshi` | Import reader entries from the remote API |
| `import_hashes` / `clear_hashes` | Manage hash mappings |
| `generate_fake_agents` / `create_test_dossiers` | Seed fake data for development |
| `clone_relay` | Duplicate a relay configuration |
