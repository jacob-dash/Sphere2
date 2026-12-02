# Sphere2

**A self-hosted Django platform that puts my hobby tools behind one login: anime tracking, a reader, Discord relays, and EVE Online recon.**

![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/django-5.x-092E20?logo=django&logoColor=white)
![Node](https://img.shields.io/badge/node-18%2B-339933?logo=node.js&logoColor=white)
![Status](https://img.shields.io/badge/status-archived-lightgrey)

Sphere2 is the Django rewrite of [Sphere 1.5](https://github.com/jacob-dash/Sphere-1.5), a small Flask anime tracker and manga viewer. The rewrite was meant to make room for every other hobby project in one place. It got about halfway there before I moved the project to Rust. This repository is that halfway point, kept as it was.

> **About the name:** "Sphere" is an inside joke, picked to poke fun at a group of people we didn't much like. It stuck.

---

## What's in this version

| Module | Path | What it does |
| --- | --- | --- |
| **Anime** | `/anime/` | Weekly airing calendar and personal lists from the AniList GraphQL API, with optional AniList OAuth to sync watch progress. |
| **Reader** | `/doujinshi/` | Gallery and page viewer for uploaded ZIP archives or a remote API, with bookmarks and per-user reading progress. |
| **Discord Relay** | `/relay/` | Web UI for creating, starting and stopping Dockerized Discord relay bots, mapping channels to webhooks, and viewing logs and stats. |
| **Recon** | `/recon/` | Takes in EVE Online scan and local-channel data, enriches it through ESI, and posts live-updating Discord alerts. |
| **Mumble hashes** | `/mumble-hashes/` | Upload, search and export Mumble certificate-hash mappings. This is the first piece of the Mumble connector. |
| **Accounts** | `/accounts/` | Sign-up and login, Discord OAuth, TOTP two-factor auth, profiles, a music library, agents and dossiers. |

Platform features:

- Celery workers and beat scheduler for background cache warming and cleanup
- Redis caching with circuit breakers around external APIs
- Prometheus metrics at `/metrics/`
- Gunicorn and Nginx production config, with optional MariaDB read replica

## Not finished here

These features were planned for Sphere2 but were never fully added before the move to Rust. Some have a first piece in this repo; the rest don't exist here at all:

| Feature | State in Sphere2 |
| --- | --- |
| **NewsMap** | Not started here. Lives in the Rust version. |
| **ImageHost** | Not started here. Lives in the Rust version. |
| **Mumble connector** | Partial. Only the certificate-hash lookup and export exist. Live server integration was never added. |
| **Game integrations** | Partial. EVE Online recon works. Minecraft and other games were never added. |
| **Web terminal** | Not started here. |

## Tech stack

- **Backend:** Django 5, Django REST Framework, Celery
- **Data:** MariaDB/MySQL, Redis
- **Relay bots:** Node.js (`discord.js`) in Docker containers
- **Serving:** Gunicorn, WhiteNoise, Nginx

## Project layout

```text
anime_site/                Django project: settings, URLs, Celery app, hash views
accounts/                  Auth, 2FA, Discord OAuth, profiles, agents, dossiers, music
anime/                     AniList integration and caching
doujinshi/                 Reader app
recon/                     EVE Online recon ingest, ESI enrichment, Discord alerts
relay/                     Discord relay manager + Node relay/repeater clients
templates/, static/        Shared templates and static assets
entityLogServer-django.py  Optional Flask bridge that forwards recon data to Django and Discord
examples/                  Standalone relay bot examples and a sample hash file
scripts/                   Manual test and benchmark scripts
```

## Getting started

### Prerequisites

- Python 3.11+
- MariaDB or MySQL
- Redis
- Docker (for the relay module)
- Node.js 18+ (only to run relay clients outside Docker)

### Local setup

```bash
git clone https://github.com/jacob-dash/Sphere2.git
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

To run background jobs, use separate terminals:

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

Settings are read from environment variables or a `.env` file in the project root. `.env` is gitignored, so keep credentials there and never in code. See `.env.example` and `.env.production.example`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | dev-only key | Django secret key. **Required in production.** |
| `DEBUG` | `False` | Django debug mode |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated host names |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | `anime_db` on `172.17.0.1:3306` | MariaDB connection |
| `REDIS_CACHE_URL` | `redis://172.17.0.1:6379/1` | Django cache |
| `CELERY_BROKER_URL` | `redis://127.0.0.1:6379/0` | Celery broker and result backend |
| `DISCORD_CLIENT_ID`, `DISCORD_CLIENT_SECRET`, `DISCORD_REDIRECT_URI` | none | "Sign in with Discord" (optional) |
| `ANILIST_CLIENT_ID`, `ANILIST_CLIENT_SECRET`, `ANILIST_REDIRECT_URI` | none | AniList OAuth (optional) |
| `API_BASE_URL` | `http://web:8000` | URL relay containers use to reach the web app |

Discord webhooks for Recon alerts are set in the Django admin under **Recon config**, not in code.

## Module notes

### Discord Relay

Each relay instance runs in its own container built from `relay/Dockerfile`. You create and control instances from `/relay/`. Containers pull their configuration and channel mappings from `/relay/api/instances/<id>/…`. Run `python setup_relay.py` for first-time setup.

### Recon

An in-game script sends scan data to `/recon/api/ingest/` and local-channel pilot lists to `/recon/api/ingest-local/`. Character, corporation and alliance details are resolved in parallel through EVE's ESI API and cached. Alerts are posted to Discord and edited in place as a system changes. Run `python setup_recon_admin.py` to set up admin access to the Recon configuration.

### Reader

Upload ZIP archives through the Django admin. They're stored under `media/doujinshi_files/`, which is gitignored. You can also import entries with `python manage.py import_doujinshi`.

## Production

- `gunicorn.conf.py`, `deploy.sh` and `stop.sh` run multiple Gunicorn workers behind `nginx.conf`.
- Set `DEBUG=False`, a strong `SECRET_KEY`, your domain in `ALLOWED_HOSTS`, and the `SECURE_*` / `*_COOKIE_SECURE` flags.
- Run `python manage.py collectstatic` before deploying.

## Management commands

| Command | Description |
| --- | --- |
| `update_anime_cache` / `warm_cache` / `clear_cache` / `cleanup_cache` | Manage the AniList cache |
| `import_doujinshi` / `duplicate_doujinshi` | Manage reader entries |
| `import_hashes` / `clear_hashes` | Manage hash mappings |
| `list_discord_profiles` | List linked Discord accounts |
| `generate_fake_agents` / `create_test_dossiers` | Seed fake data for development |
| `clone_relay` | Duplicate a relay configuration |

## Notes

- This is a personal project, archived as it was before the Rust rewrite. It isn't maintained or hardened for public multi-user use.
- Not affiliated with AniList, Discord, CCP Games or Mumble.
