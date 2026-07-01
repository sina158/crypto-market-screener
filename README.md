# Crypto Market Screener

A small web app for screening cryptocurrencies by market cap, trading
activity, and short-term price movement. Enter your criteria in a filter form,
and the app queries a local SQLite database of CoinMarketCap listings and
returns the matching coins in a sortable results table — with one-click export
to Excel.

The repository ships with a **bundled demo database** (`data/crypto_data.db`,
~9,900 coins x 7 daily snapshots from June 2024) so the app runs and returns
real results **offline, with no API key required**.

## Features

- **Multi-criteria screening** — filter by:
  - Time span (1–7 days) — selects the 24h or 7d price-change window
  - Minimum / maximum market cap (in millions or billions USD)
  - Minimum volume-to-market-cap ratio (%) — a liquidity filter
  - Minimum price delta (%) — only coins that moved at least this much
- **Results table** — symbol, name, date, opening/closing price, market cap,
  volume/market-cap %, price change %, and last-updated timestamp
- **Excel export** — download the current screen as an `.xlsx` file
- **Optional live refresh** — pull the latest listings from the CoinMarketCap
  API when a `CMC_API_KEY` is provided; degrades gracefully to read-only mode
  when it is not
- **Runs offline** — no external calls needed for the core screening workflow

## Tech stack

- **Flask** — web framework and routing
- **SQLite** — local market-data store (`market_data` table)
- **pandas** + **openpyxl** — Excel export
- **requests** — CoinMarketCap API client (optional live refresh)

## Project structure

```
reza-market-screener/
├── app.py              # Flask routes: /, /analyze, /export, /refresh
├── engine.py           # DB schema, screening/filter logic, live refresh
├── templates/
│   ├── index.html      # filter form
│   └── results.html    # results table + Excel export button
├── static/
│   └── styles.css
├── data/
│   └── crypto_data.db  # bundled demo market data (no secrets)
├── requirements.txt
├── .env.example
└── LICENSE
```

## Setup

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt
```

## Run

```bash
# Option A
python app.py

# Option B
flask run
```

Then open http://127.0.0.1:5000/, set your filters, and click **Analyze**.

## Configuration (optional)

The app reads configuration from environment variables (see `.env.example`):

| Variable         | Purpose                                                        |
| ---------------- | ------------------------------------------------------------- |
| `CMC_API_KEY`    | CoinMarketCap API key; enables the optional **live refresh**. |
| `CRYPTO_DB_PATH` | Override the SQLite database path.                            |
| `SECRET_KEY`     | Flask session secret (used only for flash messages).          |

**The API key is read only from the `CMC_API_KEY` environment variable — no key
is hard-coded anywhere in this repository.** Without a key, the app simply runs
against the bundled demo database in read-only mode.

## Note on the demo data

`data/crypto_data.db` contains public market data only (coin names, prices,
market caps, volumes, and percent-change figures) and **no credentials**. It is
included so the app is runnable out of the box; refresh it with your own
`CMC_API_KEY` to work with current data.

## License

[MIT](LICENSE)
