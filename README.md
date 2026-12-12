# SpotPulse
SpotPulse fetches the German day-ahead electricity prices (bidding zone DE-LU)
from the [ENTSO-E Transparency Platform](https://transparency.entsoe.eu/),
stores them in a database and sends a daily mail with key figures
and a price chart.

It is the rebuild of the earlier ESMP spot market project.

## Features

- Fetches day-ahead prices in 15-minute resolution from the ENTSO-E API,
  with retries and backoff
- Validates every day (completeness, plausible prices) before anything is stored
- Handles daylight saving time: delivery days have 96 slots, or 92 / 100
  on clock-change days
- Computes key figures per day: average, minimum and maximum slot, cheapest hour,
  negative-price slots
- Computes the average of the current month, the current year,
  and the year-to-date **workdays average** (Monday 06:00 to Saturday 06:00, Europe/Berlin)
- Renders a price chart (PNG) with the day, month, year and workday averages as lines
- Sends an HTML mail with the key figures and a list of all slots above 200 EUR/MWh
  (plain text fallback included), with the price chart attached as a PNG file
- Every step is idempotent: prices, chart and mail are skipped if they already
  exist for the day
- Read-only JSON API with the prices and key figures of a delivery day (`GET /data`)
- Central command line interface for all tasks, plus scripts for backfilling
  and importing legacy data
- Docker setup with Compose: MySQL, API, and services for the CLI and database migrations

## How it works

![How it works](how-it-works.svg)

- **Day-ahead prices** are published for the next day around 13:00 Berlin time.
  The daily job starts earlier if you like and waits (retrying every 10 minutes, up to 4 hours).
- **Delivery days** are defined in market time (Europe/Berlin). Positions are 1-based, as in ENTSO-E.
- **ENTSO-E series:** the API may return several time series for the same day. SpotPulse uses
  classification sequence 2. Compressed series (curve type A03) omit points whose price equals the
  previous one; the parser fills these gaps.
- **Mail:** every recipient gets an individual mail. The day is recorded in the mail log as soon as
  at least one mail was delivered, so a retry never sends duplicates.

## Requirements

- Python 3.11 or newer
- A database (MySQL is the target; the models use SQLAlchemy 2.0)
- An ENTSO-E Transparency Platform API token
- An SMTP account for sending mail
- Docker with Compose (optional, to run everything in containers)

## Installation

```bash
git clone https://github.com/dhaefner/spotpulse.git
cd spotpulse
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux / macOS
pip install -r requirements.txt
```

`tzdata` is required for time zone support on Windows and in slim Docker images.

## Configuration

Settings are read from environment variables or a `.env` file in the project root
(next to `src/`). All settings are defined in `src/spotpulse/core/config.py`.
Never commit the `.env` file.

```
# Database (see config.py for the full list of database settings)
DB_HOST=localhost
DB_PASSWORD=...

# ENTSO-E
ENTSOE_API_KEY=...

# Mail
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USER=...
SMTP_PASSWORD=...
SMTP_FROM="SpotPulse <spotpulse@example.com>"

LOG_LEVEL=INFO
```

SMTP port 465 uses implicit TLS, every other port uses STARTTLS.

Once the settings are in place, create or update the database schema with the Alembic migrations:

```bash
alembic upgrade head
```

## Usage

All tasks run through the central CLI. Run it from the project root:

```bash
python -m src.cli                    # list all commands
```

| Command | Description |
| --- | --- |
| `daily` | Daily job: fetch prices, create the chart, send the mail (waits for the prices) |
| `send-mail` | Send the mail for a day, or a test mail with `--test-to ADDRESS` |
| `backfill` | Load prices for given days or a range (`--from` / `--to`) |
| `add-recipient` | Add a mail recipient: `<email> [name]` |
| `import-legacy` | One-off import of legacy prices from a SQLite file (`--dry-run` to check first) |
| `run-pipeline` | Test run: prices, statistics and a chart file for one day |
| `serve` | Run the API with the Flask development server (`--host`, `--port`) |

Examples:

```bash
python -m src.cli daily
python -m src.cli daily 2026-12-05 --no-wait
python -m src.cli add-recipient me@example.com "My Name"
python -m src.cli send-mail 2026-12-04 --test-to me@example.com
python -m src.cli backfill --from 2026-01-01
python -m src.cli import-legacy "C:\path\to\old.db" --dry-run
python -m src.cli serve --port 8000
```

Days are given as `YYYY-MM-DD` and always mean the **delivery day**, the day the prices apply to.
Without a day, commands use the next delivery day.

### Exit codes

`daily` returns `0` on success and `1` on any failure, including mails that could not be
delivered to individual recipients. This makes failures visible to cron or other monitoring.
Running the job again is safe: finished steps are skipped.

## Scheduling

Run the daily job from an external scheduler rather than inside a long-running process.
Example crontab entry (the server time zone decides the start time; thanks to the waiting
logic the exact hour is not critical):

```
0 12 * * * cd /path/to/spotpulse && /path/to/spotpulse/.venv/bin/python -m src.cli daily >> /var/log/spotpulse.log 2>&1
```

On Windows, create a task in the Task Scheduler with the interpreter from `.venv\Scripts\python.exe`,
the arguments `-m src.cli daily`, and the project folder as the start directory.

## Docker

The repository contains a `Dockerfile` and a Compose setup. One image runs everything.

| Service | Purpose |
| --- | --- |
| `mysql` | MySQL 8.4 with a persistent volume (also reachable on `127.0.0.1:3307` for database tools) |
| `api` | The API, served by gunicorn on `127.0.0.1:8000` |
| `migrate` | Runs Alembic, for example `upgrade head` |
| `cli` | The central CLI: the daily job and one-off commands |

`migrate` and `cli` are not started by `docker compose up`. Run them with `docker compose run --rm`.

### Setup

1. Create the `.env` file (see [Configuration](#configuration)). The database container additionally needs
   `MYSQL_ROOT_PASSWORD`, `DB_NAME`, `DB_USER` and `DB_PASSWORD`. Compose sets `DB_HOST` and `DB_PORT` for the
   containers itself, because inside the Compose network the database is reachable as `mysql` on port 3306.
2. Build the image, start the database and wait until it is healthy (`docker compose ps`):

   ```bash
   docker compose build
   docker compose up -d mysql
   ```

3. Create or update the database schema:

   ```bash
   docker compose run --rm migrate upgrade head
   ```

4. Start the API and check it:

   ```bash
   docker compose up -d api
   curl http://127.0.0.1:8000/data
   ```

### Running commands

```bash
docker compose run --rm cli                    # list all commands
docker compose run --rm cli send-mail 2026-12-04 --test-to me@example.com
docker compose run --rm cli backfill --from 2026-01-01
docker compose run --rm cli daily --no-wait
docker compose run --rm migrate current        # current migration version
docker compose logs -f api
```

### Daily job

Run the daily job from the scheduler of the machine that hosts Docker, for example with cron:

```
0 12 * * * cd /path/to/spotpulse && docker compose run --rm -T cli daily >> /var/log/spotpulse.log 2>&1
```

`-T` is required because cron has no terminal. On Windows, create a task in the Task Scheduler with the
program `docker`, the arguments `compose run --rm -T cli daily` and the project folder as the start directory.

### Good to know

- Rebuild the image after every code change: `docker compose build`.
- Settings reach the containers through the `x-app` block of `docker-compose.yaml`. A new setting in
  `config.py` must be added there as well.
- The `.env` file is not part of the image (see `.dockerignore`).
- The database lives in the volume `mysql_data`. `docker compose down` keeps it, `docker compose down -v` deletes it.
- Containers run in UTC. This only affects log timestamps, the application calculates in Europe/Berlin.
- The API is bound to `127.0.0.1`. Put a reverse proxy in front of it to reach it from other machines.
- The legacy import needs the SQLite file inside the container:
  `docker compose run --rm -v /path/to/old.db:/data/old.db:ro cli import-legacy /data/old.db --dry-run`

## API

SpotPulse provides a small read-only JSON API.

```bash
python -m src.cli serve                          # http://127.0.0.1:5000
python -m src.cli serve --host 0.0.0.0 --port 8000
```

### `GET /data`

Returns the prices and key figures of one delivery day.

| Parameter | Description |
| --- | --- |
| `date` | Delivery day as `YYYY-MM-DD`. Optional: without it, the latest stored delivery day is returned. |

Example: `GET /data?date=2026-12-04` (shortened; the real response contains all slots
and all `period_stats` fields)

```json
{
  "delivery_date": "2026-12-04",
  "unit": "EUR/MWh",
  "timezone": "Europe/Berlin",
  "slot_count": 96,
  "prices": [
    { "position": 1, "start": "2026-12-04T00:00:00+01:00", "price": 293.0 },
    { "position": 2, "start": "2026-12-04T00:15:00+01:00", "price": 285.0 }
  ],
  "stats": {
    "average": 441.79,
    "minimum": { "position": 96, "start": "2026-12-04T23:45:00+01:00", "price": 250.06 },
    "maximum": { "position": 70, "start": "2026-12-04T17:15:00+01:00", "price": 716.3 },
    "cheapest_hour": { "start": "2026-12-04T03:30:00+01:00", "average": 254.9 },
    "negative_slots": 0
  },
  "period_stats": {
    "month_average": 0,
    "month_days_covered": 4,
    "month_days_total": 4,
    "year_average": 0,
    "year_days_covered": 338,
    "year_days_total": 338,
    "workdays_average_year": 0,
    "workdays_slot_count": 0
  }
}
```

| Status | Meaning |
| --- | --- |
| `200` | Prices and key figures of the day |
| `400` | Invalid `date` parameter |
| `404` | No prices stored (for the requested day) |
| `500` | The stored prices of the day are incomplete |

Errors are returned as `{"error": "..."}`.

Notes:

- `start` times are in Europe/Berlin with the UTC offset, so clock-change days are unambiguous.
- The `*_days_covered` and `*_days_total` fields show how complete the month and year averages are.
- The server started by `serve` is the Flask development server. For production use a WSGI server
  behind a reverse proxy, for example `gunicorn "src.spotpulse.api.app:create_app()"` on Linux
  or `waitress` on Windows.
- The API has no authentication.

## Importing legacy data

`import-legacy` reads the table `energy_price` (columns `date`, `position`, `value`) from a SQLite file:

- Hourly days are expanded to 15-minute slots (each hourly price applies to its four quarter-hours)
- Each day is validated; incomplete days are rejected and listed
- Days that already exist in the database are skipped
- `VALUE_DIVISOR` in `src/scripts/import_legacy_prices.py` sets the unit conversion of the source values

Run it with `--dry-run` first. Rejected days can be loaded from ENTSO-E with `backfill`.

## Data model

| Table | Primary key | Content |
| --- | --- | --- |
| `prices` | `delivery_date`, `position` | Day-ahead price (EUR/MWh) of a 15-minute slot |
| `charts` | `delivery_date` | Rendered chart (PNG) of the day |
| `mail_log` | `delivery_date` | Days for which the mail was already sent |
| `recipients` | `id` | Mail recipients (unique email, optional name) |

The schema is managed with Alembic migrations (`alembic upgrade head`).

## Project structure

Besides `src/`, the project root contains the `Dockerfile`, `docker-compose.yaml`, `.dockerignore`,
the Alembic configuration and migrations, `requirements.txt` and `.env.example`.

```
src/
├── cli.py                        # central command line interface
├── scripts/                      # command implementations
│   ├── add_recipient.py
│   ├── backfill.py
│   ├── import_legacy_prices.py
│   ├── run_pipeline.py
│   ├── send_mail.py
│   └── serve.py
└── spotpulse/
    ├── main.py                   # daily job
    ├── api/                      # Flask app and the /data endpoint
    ├── core/                     # settings and database setup
    ├── models/                   # SQLAlchemy models
    ├── repositories/             # database access per table
    ├── pipeline/
    │   ├── entsoe_client.py      # API access with retries
    │   ├── parser.py             # XML to {position: price}
    │   ├── validator.py          # completeness and plausibility checks
    │   ├── enricher.py           # daily key figures
    │   ├── period_stats.py       # month, year and workdays averages
    │   ├── runner.py             # fetch, parse, validate, store
    │   ├── chart_renderer.py     # chart as PNG
    │   ├── chart_service.py      # render and store the chart
    │   ├── mail_builder.py       # mail text, HTML and chart attachemnt
    │   └── mail_service.py       # recipients, sending, mail log
    └── utils/
        └── time_utils.py         # market time, slots, DST handling
```

## Adjusting behavior

| What | Where |
| --- | --- |
| Price limit for the slot list in the mail (default 200 EUR/MWh) | `HIGH_PRICE_THRESHOLD` in `pipeline/enricher.py` |
| ENTSO-E series that is used | `DEFAULT_CLASSIFICATION_SEQUENCE` in `pipeline/parser.py` |
| Plausible price range for validation | `MIN_PLAUSIBLE_PRICE` / `MAX_PLAUSIBLE_PRICE` in `pipeline/validator.py` |
| Waiting behavior of the daily job | `RETRY_INTERVAL_SECONDS` / `MAX_WAIT_SECONDS` in `main.py` |
| Workweek window for the workdays average | `WORKWEEK_CUTOFF_HOUR` in `pipeline/period_stats.py` |

## Contributing

Contributions are welcome, see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Released under the [MIT License](LICENSE).
