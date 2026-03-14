# E-Commerce Daily Sales Report

Automated daily sales aggregation and reporting across multiple e-commerce platforms (Shopify, Amazon SP-API, Takealot, Makro). Each morning the tool collects the previous day's orders in parallel, converts all currencies to USD, writes a styled Excel workbook, renders a 30-day trend chart, and optionally pushes a Markdown summary card to a DingTalk group.

---

## Table of Contents

1. [Features](#features)
2. [Quick Start](#quick-start)
3. [Configuration Reference](#configuration-reference)
4. [Credential Encryption](#credential-encryption)
5. [Platform Setup Guides](#platform-setup-guides)
6. [Running Options](#running-options)
7. [Cron Setup](#cron-setup)
8. [Directory Structure](#directory-structure)
9. [Development & Testing](#development--testing)

---

## Features

- **Parallel data collection** — one thread per platform; a failed platform never blocks the others.
- **FX conversion** — all platform sales are normalised to USD using configurable rates.
- **Excel report** — two-sheet workbook (Summary + Top Products) written to `output/daily_reports/`.
- **Trend chart** — 30-day line chart (one series per platform + grand total) saved to `output/charts/`.
- **DingTalk notification** — Markdown card with a per-platform table and top-10 product list.
- **Encrypted credentials** — `enc:`-prefixed Fernet tokens in `config.yaml`; decrypted at runtime.
- **Mock mode** — every collector supports `use_mock: true` for local development without live API keys.
- **Persistent history** — atomic JSON store in `data/sales_history.json` for trend data.
- **Rotating log file** — 10 MB / 5 backups, with a sanitising filter that redacts tokens from all log lines.

---

## Quick Start

### 1. Clone and install dependencies

```bash
git clone <repo-url>
cd ecommerce-daily-report
pip install -r requirements.txt
```

### 2. Configure `config/config.yaml`

Copy the template and fill in your credentials:

```bash
cp config/config.yaml config/config.yaml.bak   # keep a backup
```

At a minimum, set `use_mock: true` for any platform you don't yet have credentials for (see [Platform Setup Guides](#platform-setup-guides) for real credentials).

### 3. Run for yesterday

```bash
python src/daily_report.py
```

The tool prints a summary table, writes an Excel file to `output/daily_reports/`, and a PNG chart to `output/charts/`.

---

## Configuration Reference

All configuration lives in `config/config.yaml`. The file has four top-level sections.

### `app` section

```yaml
app:
  log_level: INFO              # DEBUG | INFO | WARNING | ERROR | CRITICAL
  output_dir: output           # root output directory (created automatically)
  data_dir: data               # data storage directory
  history_file: data/sales_history.json  # persistent history store
  chart_lookback_days: 30      # how many history records to include in the trend chart
  excel_enabled: true          # write the .xlsx report
  chart_enabled: true          # render the trend PNG
  dingtalk_enabled: false      # push to DingTalk (requires webhook_url to be set)
  # report_date_override: 2026-03-01   # optional: override the default "yesterday" date
```

| Field | Type | Default | Description |
|---|---|---|---|
| `log_level` | string | `INFO` | Python logging level. |
| `output_dir` | string | `output` | Root directory for Excel and chart files. |
| `data_dir` | string | `data` | Directory for data files. |
| `history_file` | string | `data/sales_history.json` | Append-only history store. |
| `chart_lookback_days` | int | `30` | Days of history included in the trend chart. |
| `excel_enabled` | bool | `true` | Toggle Excel report generation. |
| `chart_enabled` | bool | `true` | Toggle trend chart generation. |
| `dingtalk_enabled` | bool | `false` | Toggle DingTalk push. |
| `report_date_override` | string | — | ISO date (`YYYY-MM-DD`) to override "yesterday". |

### `fx_rates` section

```yaml
fx_rates:
  USD: 1.0
  ZAR: 0.054    # 1 ZAR = 0.054 USD
  GBP: 1.27
  EUR: 1.09
  AUD: 0.64
  CAD: 0.74
```

Add or update rates as needed. Any currency not listed here will be treated as 1:1 with USD (with a warning in the log).

### `dingtalk` section

```yaml
dingtalk:
  webhook_url: "https://oapi.dingtalk.com/robot/send?access_token=YOUR_TOKEN"
  secret: ""   # optional — the HMAC signing secret shown in DingTalk robot settings
```

Both values accept `enc:`-prefixed encrypted strings (see [Credential Encryption](#credential-encryption)).

### `collectors` section

Each list entry configures one platform collector.

```yaml
collectors:
  - platform: shopify          # shopify | amazon | takealot | makro
    enabled: true              # set false to skip this platform entirely
    use_mock: false            # set true to use deterministic fake data
    rate_limit_rps: 2.0        # maximum API requests per second
    max_retries: 3             # retry attempts on HTTP / network errors
    retry_backoff_seconds: 2.0 # base backoff; doubles with each attempt
    credentials:
      shop_domain: "mystore.myshopify.com"
      access_token: "shpat_xxxx"
```

| Field | Type | Default | Description |
|---|---|---|---|
| `platform` | string | required | Platform identifier. |
| `enabled` | bool | `true` | When `false` the collector is skipped entirely. |
| `use_mock` | bool | `false` | Return seeded fake data (no API calls). |
| `rate_limit_rps` | float | `1.0` | Requests per second throttle. |
| `max_retries` | int | `3` | HTTP retry attempts before giving up. |
| `retry_backoff_seconds` | float | `2.0` | Base sleep between retries (exponential backoff). |
| `credentials` | dict | `{}` | Platform-specific key-value pairs (see below). |

---

## Credential Encryption

Storing raw API tokens in `config.yaml` is convenient for development but should be avoided in production. The config loader supports **Fernet symmetric encryption** via the `enc:` prefix.

### Step 1 — generate a key (once, per environment)

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Store the output (a 44-character base64 string) as an environment variable:

```bash
# Linux / macOS
export ECOMMERCE_ENCRYPTION_KEY="your-44-char-key-here"

# Windows PowerShell
$env:ECOMMERCE_ENCRYPTION_KEY = "your-44-char-key-here"
```

Add this to your shell profile, systemd unit, or CI/CD secret store so it is available at runtime.

### Step 2 — encrypt a secret

```bash
python -c "
from cryptography.fernet import Fernet
import os
key = os.environ['ECOMMERCE_ENCRYPTION_KEY'].encode()
f = Fernet(key)
secret = b'shpat_MyRealAccessToken'
print('enc:' + f.encrypt(secret).decode())
"
```

### Step 3 — paste the `enc:…` value into `config.yaml`

```yaml
collectors:
  - platform: shopify
    credentials:
      shop_domain: "mystore.myshopify.com"
      access_token: "enc:gAAAAABl..."   # encrypted token
```

At runtime the loader decrypts the token transparently. If `ECOMMERCE_ENCRYPTION_KEY` is not set, the raw `enc:` string is used as-is and a warning is logged — the app still starts, which is useful during local development when the key is not configured.

---

## Platform Setup Guides

### Shopify

1. In the Shopify admin, go to **Settings > Apps and sales channels > Develop apps**.
2. Create a new app and enable the Admin API scopes: `read_orders`, `read_products`.
3. Install the app and copy the **Admin API access token** (starts with `shpat_`).

```yaml
- platform: shopify
  credentials:
    shop_domain: "mystore.myshopify.com"   # no https:// prefix
    access_token: "shpat_xxxxxxxxxxxx"
```

The collector calls the `GET /admin/api/2023-10/orders.json` endpoint filtered to `created_at_min` / `created_at_max` for the report date.

### Amazon SP-API

1. Register as a developer in [Seller Central > Apps & Services > Develop Apps](https://sellercentral.amazon.com/sellerapp/marketplace).
2. Create an application and note the **Client ID** and **Client Secret**.
3. Follow the SP-API authorization flow to obtain a **Refresh Token** for your seller account.
4. Set the `marketplace_id` to your region (default `ATVPDKIKX0DER` = US).

```yaml
- platform: amazon
  rate_limit_rps: 0.5        # SP-API sandbox burst limit
  credentials:
    refresh_token: "Atzr|..."
    client_id: "amzn1.application-oa2-client...."
    client_secret: "..."
    marketplace_id: "ATVPDKIKX0DER"
```

Common marketplace IDs: `ATVPDKIKX0DER` (US), `A2EUQ1WTGCTBG2` (CA), `A1F83G8C2ARO7P` (UK), `APJ6JRA9NG5V4` (IT).

### Takealot

1. Log in to the [Takealot Seller Portal](https://seller.takealot.com).
2. Navigate to **Account > API Keys** and generate a new key.

```yaml
- platform: takealot
  credentials:
    api_key: "tak_live_xxxxxxxxxxxx"
```

The collector queries the Takealot Seller API v2 orders endpoint for the given date range.

### Makro

The Makro Seller API integration is currently a placeholder that falls back to mock data automatically. Set `use_mock: true` until your Makro seller API credentials are issued.

```yaml
- platform: makro
  use_mock: true
  credentials:
    api_key: ""     # leave empty until credentials are issued
```

---

## Running Options

### Default run (yesterday's data)

```bash
python src/daily_report.py
```

### Specific date

```bash
python src/daily_report.py --date 2026-03-13
```

### Dry-run (skip DingTalk push)

```bash
python src/daily_report.py --dry-run
python src/daily_report.py --date 2026-03-13 --dry-run
```

Collects data, writes Excel and chart files, but does not send a DingTalk message. Useful for testing the full pipeline without spamming the notification channel.

### Custom config path

```bash
python src/daily_report.py --config /etc/ecommerce/prod.yaml
```

### Scheduled mode (stays alive, runs daily at 09:00)

```bash
python src/daily_report.py --schedule
```

In schedule mode the tool runs once immediately (so you can verify it works), then registers a daily job at `09:00` local time using the `schedule` library. It checks for pending jobs every 30 seconds. Stop it with `Ctrl+C`.

You can combine flags:

```bash
python src/daily_report.py --schedule --config /etc/ecommerce/prod.yaml
```

---

## Cron Setup

For production use, prefer cron (Linux/macOS) or Task Scheduler (Windows) over `--schedule`, since cron survives reboots without a process supervisor.

### Linux / macOS (crontab)

```bash
crontab -e
```

Add this line to run at 09:05 every day (the 5-minute offset gives midnight-UTC batch jobs time to finalise):

```cron
5 9 * * * cd /opt/ecommerce-daily-report && \
  ECOMMERCE_ENCRYPTION_KEY="your-key" \
  /opt/ecommerce-daily-report/.venv/bin/python src/daily_report.py \
  >> /var/log/ecommerce-daily-report.log 2>&1
```

Or, using a wrapper script that sources an `.env` file:

```bash
# /opt/ecommerce-daily-report/run.sh
#!/usr/bin/env bash
set -euo pipefail
source /opt/ecommerce-daily-report/.env
cd /opt/ecommerce-daily-report
.venv/bin/python src/daily_report.py "$@"
```

```cron
5 9 * * * /opt/ecommerce-daily-report/run.sh >> /var/log/ecommerce-daily-report.log 2>&1
```

### Windows Task Scheduler

1. Open **Task Scheduler** and click **Create Basic Task**.
2. Set the trigger to **Daily** at **09:05**.
3. Set the action to **Start a Program**:
   - Program: `C:\Python312\python.exe`
   - Arguments: `src\daily_report.py`
   - Start in: `C:\path\to\ecommerce-daily-report`
4. Under **Properties > Environment Variables**, add `ECOMMERCE_ENCRYPTION_KEY`.

---

## Directory Structure

```
ecommerce-daily-report/
├── config/
│   └── config.yaml              # main configuration file
├── data/
│   └── sales_history.json       # persistent daily history (auto-created)
├── logs/
│   └── app.log                  # rotating log file (auto-created)
├── output/
│   ├── charts/
│   │   └── trend_YYYY-MM-DD.png # 30-day trend chart
│   └── daily_reports/
│       └── sales_report_YYYY-MM-DD.xlsx
├── src/
│   ├── __init__.py
│   ├── daily_report.py          # main orchestrator (entry point)
│   ├── config_loader.py         # YAML loader with Fernet decryption
│   ├── logger.py                # rotating logger with sanitising filter
│   ├── models.py                # dataclasses (AppConfig, DailyReport, …)
│   ├── collectors/
│   │   ├── __init__.py          # get_collector() factory
│   │   ├── base_collector.py    # abstract base with rate limiting & retries
│   │   ├── mock_collector.py    # seeded fake data for development
│   │   ├── shopify_collector.py
│   │   ├── amazon_collector.py
│   │   ├── takealot_collector.py
│   │   └── makro_collector.py
│   ├── processors/
│   │   ├── aggregator.py        # DataAggregator — FX conversion + totals
│   │   └── excel_reporter.py    # ExcelReporter — styled .xlsx workbook
│   ├── notifiers/
│   │   ├── chart_generator.py   # ChartGenerator — matplotlib trend PNG
│   │   └── dingtalk_notifier.py # DingTalkNotifier — Markdown webhook card
│   └── storage/
│       └── history_store.py     # HistoryStore — atomic JSON persistence
├── requirements.txt
└── README.md
```

---

## Development & Testing

### Install in editable mode with dev dependencies

```bash
pip install -r requirements.txt
```

### Run all tests

```bash
pytest
```

### Run a single test file

```bash
pytest tests/test_aggregator.py -v
```

### Run with mock data (no real API calls)

Set `use_mock: true` for every collector in `config.yaml`, then run normally:

```bash
python src/daily_report.py --dry-run
```

### Backfill missing history

Run the tool for each missing date to rebuild the history store:

```bash
for d in 2026-03-01 2026-03-02 2026-03-03; do
    python src/daily_report.py --date "$d" --dry-run
done
```

### Regenerating an encryption key

If you need to rotate the encryption key:

1. Generate a new key.
2. Re-encrypt every `enc:` value in `config.yaml` with the new key.
3. Update the `ECOMMERCE_ENCRYPTION_KEY` environment variable everywhere it is set (cron, Task Scheduler, CI/CD secrets).
4. Restart any long-running processes.
