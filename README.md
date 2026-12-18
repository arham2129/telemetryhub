# TelemetryHub

[![Verify](https://github.com/arham2129/telemetryhub/actions/workflows/verify.yml/badge.svg)](https://github.com/arham2129/telemetryhub/actions/workflows/verify.yml) · [Mobile view](docs/mobile.png) · [OpenAPI](docs/openapi.yml) · [Tests](core/test_api.py)

Monitor cold storage in real time with Django Channels. Monthly PostgreSQL partitions keep temperature history searchable and make retention predictable.

[Watch the 18-second dashboard walkthrough](docs/tour.mp4) · Captioned MP4 using project screenshots

![TelemetryHub dashboard with fictional demo data](docs/desktop.png)

## Run the demo

From a clone with Docker Compose v2, run

```sh
docker compose up --build
```

Open [localhost:8421](http://127.0.0.1:8421/) and sign in with **demo** / **demo-local**. Setup migrates PostgreSQL and seeds fictional records on first start. Use a fresh browser profile for each application if running several at once, as localhost cookies can be shared across ports.

## Try the cold room monitor

1. Switch between 6, 24 and 48 hours. The dashed line marks the limit. The graph shows up to 250 recent readings while the statistics cover the full selected window.
2. Change a device limit, then run `docker compose exec web python manage.py simulate` in a second terminal. The simulator writes every five seconds. Stop it with Ctrl+C. Each sample retains the alarm decision made on ingestion.
3. To connect your own probe, choose **Register device** and copy its one-time key. Send up to 1,000 samples per batch to `POST /api/ingest/` using the `X-Device-Key` header. Supply a recent ISO 8601 timestamp in UTC.

```sh
curl http://127.0.0.1:8421/api/ingest/ -H "X-Device-Key: $DEVICE_KEY" \
  -H "Content-Type: application/json" \
  -d "{\"samples\":[{\"at\":\"$(date -u +%FT%TZ)\",\"value\":8.6}]}"
```

## Why the partition key matters

```mermaid
flowchart LR
  Probe --> DRF --> PostgreSQL
  PostgreSQL -->|after commit| Channels --> Redis --> Browser
  Beat --> Celery -->|rotate monthly tables| PostgreSQL
```

```mermaid
erDiagram
  USER ||--o{ DEVICE : owns
  DEVICE ||--o{ READING : reports
  READING {
    bigint device_id PK
    timestamptz at PK
    float value
    boolean alarm
  }
```

The [SQL migration](core/migrations/0002_samples.py) creates a range-partitioned table. Its composite primary key includes the partition column. Retrying the same device and timestamp preserves the first value. HTTP 202 reports the submitted count, including duplicates. Keys are stored as SHA-256 digests. The API rejects samples older than the retained window or over five minutes ahead of server time.

[Rotation](core/partitions.py) takes a PostgreSQL advisory lock, precreates two future months and drops partitions older than the two preceding calendar months. This permanently discards old history. Review your archiving needs before using real data. Only the device owner receives a WebSocket refresh signal. Without Redis, updates stay in one process.

## Reproduce the query plan

Run `python manage.py benchmark` after migration. This creates 60,000 synthetic records across three months, reads EXPLAIN ANALYZE JSON and rolls back the inserts. A local PostgreSQL 19 run produced the following results.

| Count query | Partitions scanned | Execution time |
| --- | ---: | ---: |
| All 60,000 readings | 5 | 15.019 ms |
| One month, 20,000 readings | 1 | 5.264 ms |

Two partitions were empty. The useful comparison is the number of partitions touched. The counts cover different row sets, so timings do not isolate the speedup from partitioning. The pruning test checks the plan independently of machine speed.

Prometheus scrapes Django at `/metrics`. Check [targets](http://localhost:9090/targets) and open [Grafana](http://localhost:3000/) with the local default admin login. In Explore, choose the provisioned Telemetry source and query `up{job="django"}`. The counters represent the web process.

## API and local development

[Swagger UI](http://127.0.0.1:8421/docs/) loads assets from a CDN. The [schema](docs/openapi.yml) also works offline. The browser uses Django sessions and CSRF protection. API clients can POST a JSON username and password to `/api/token/`, send the access token as `Authorization: Bearer <token>`, and exchange the refresh token at `/api/refresh/`.

For development without containers, use Python 3.12 in a virtual environment and a local PostgreSQL database named `telemetryhub`. Set `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD` and optionally `PGDATABASE`. The test role needs permission to create a disposable database. Run from the repository root.

```sh
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed
python -m pytest -q
python -m daphne -b 127.0.0.1 -p 8421 core.asgi:application
```

Without a broker, tasks run inline and scheduled work needs a manual trigger. Run `python manage.py shell -c "from core.tasks import maintain; maintain()"` or start the Compose stack. Compose runs a single Celery worker with embedded Beat. Keep one scheduler when scaling workers. Tests run with local defaults and real PostgreSQL. The [workflow](.github/workflows/verify.yml) also checks migrations, the API contract, Compose startup and Celery connectivity.

Use `python manage.py createsuperuser` for local administration at `/admin/`. To stop the container stack while preserving data, run `docker compose down`.

## Scope

An independent portfolio project. The Compose profile is for loopback use with disposable data. Before hosting, remove demo seeding, replace demo secrets and database credentials, configure allowed hosts and HTTPS, isolate internal services, serve static files separately and run Django's deployment checks. No live customer data or production deployment is implied.
