# SpotPulse
SpotPulse fetches the German da-ahead electricity prices (bidding zone DE-LU) 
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
- Sends an HTML mail with the chart embedded, the key figures and a list of all slots
  above 200 EUR/MWh (plain text fallback included)
- Every step is idempotent: prices, chart and mail are skipped of they already
  exist for the day
- Central command line interface for all tasks, plus scripts for backfilling
  and importing legacy data

Planned: a Flask API with a `/data` endpoint.


## How it works

```mermaid
flowchart LR
    A[ENTSO-E API] --> B[entsoe_client]
    B --> C[parser]
    C --> D[validator]
    D --> E[(prices)]
    E --> F[enricher + period stats]
    F --> G[chart renderer]
    G --> H[(charts)]
    F --> I[mail builder]
    H --> I
    I --> J[SMTP]
    J --> K[(mail_log)]
```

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

## Installation

```bash
git clone <repository-url>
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

Examples:

```bash
python -m src.cli daily
python -m src.cli daily 2026-12-05 --no-wait
python -m src.cli add-recipient me@example.com "My Name"
python -m src.cli send-mail 2026-12-04 --test-to me@example.com
python -m src.cli backfill --from 2026-01-01
python -m src.cli import-legacy "C:\path\to\old.db" --dry-run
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

## Project structure

```
src/
├── cli.py                        # central command line interface
├── scripts/                      # command implementations
│   ├── add_recipient.py
│   ├── backfill.py
│   ├── import_legacy_prices.py
│   ├── run_pipeline.py
│   └── send_mail.py
└── spotpulse/
    ├── main.py                   # daily job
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
    │   ├── mail_builder.py       # mail text, HTML and inline chart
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
 