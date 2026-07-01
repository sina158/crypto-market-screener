"""Crypto market-screener data engine.

Vendored from the original data-collection script so the web app is fully
self-contained (no dependency on the author's local project folders).

Responsibilities:
  * Own the SQLite schema used by the bundled demo database.
  * Screen coins against multi-criteria filters (market cap, volume/market-cap
    ratio and price change over a chosen time window).
  * Optionally refresh the database from the CoinMarketCap API.

The CoinMarketCap API key is read *only* from the ``CMC_API_KEY`` environment
variable. No key is ever hard-coded, and the app runs read-only against the
bundled database when no key is present.
"""

from __future__ import annotations

import logging
import os
import sqlite3
import time
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

# --- CoinMarketCap configuration (used only by the optional live refresh) ----
API_URL = "https://pro-api.coinmarketcap.com/v1/cryptocurrency/listings/latest"
LIMIT = 100          # coins per request
RATE_LIMIT = 30      # requests per minute (CMC free tier)

# --- Database schema ---------------------------------------------------------
# Matches the bundled demo database, which keys coins on (name, date).
CREATE_TABLE_QUERY = """
CREATE TABLE IF NOT EXISTS market_data (
    id INTEGER PRIMARY KEY,
    name TEXT,
    date TEXT,
    price REAL,
    market_cap REAL,
    volume_24h REAL,
    percent_change_24h REAL,
    percent_change_7d REAL,
    percent_change_30d REAL,
    last_updated TEXT,
    UNIQUE(name, date)
)
"""

INSERT_DATA_QUERY = """
INSERT OR IGNORE INTO market_data (
    name, date, price, market_cap, volume_24h,
    percent_change_24h, percent_change_7d, percent_change_30d, last_updated
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

# Whitelist of percent-change columns selectable by the time-span slider.
_PCT_COLUMNS = {
    "24h": "percent_change_24h",
    "7d": "percent_change_7d",
    "30d": "percent_change_30d",
}


# --- Helpers -----------------------------------------------------------------
def get_api_key():
    """Return the CoinMarketCap API key from the environment, or ``None``."""
    return os.environ.get("CMC_API_KEY")


def connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def initialize_database(db_path):
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    with connect(db_path) as conn:
        conn.execute(CREATE_TABLE_QUERY)
        conn.commit()
    logger.info("Database initialized at %s", db_path)


def _table_columns(conn):
    return [row[1] for row in conn.execute("PRAGMA table_info(market_data)").fetchall()]


def available_dates(db_path):
    """Return the sorted list of snapshot dates present in the database."""
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT DISTINCT date FROM market_data ORDER BY date"
        ).fetchall()
    return [r[0] for r in rows]


def latest_date(db_path):
    with connect(db_path) as conn:
        row = conn.execute("SELECT MAX(date) FROM market_data").fetchone()
    return row[0] if row else None


def percent_change_column(time_span):
    """Map the 1-7 day time-span slider onto an available percent-change column.

    A one-day span reads the 24h change; anything longer reads the 7d change.
    """
    try:
        span = int(time_span)
    except (TypeError, ValueError):
        span = 1
    if span <= 1:
        return _PCT_COLUMNS["24h"]
    return _PCT_COLUMNS["7d"]


def parse_market_cap(value, unit):
    """Convert a form value (1-99) plus a ``million``/``billion`` unit to USD."""
    amount = float(value)
    multiplier = 1_000_000_000 if str(unit).lower().startswith("b") else 1_000_000
    return amount * multiplier


# --- Screening ---------------------------------------------------------------
def screen(
    db_path,
    time_span=1,
    min_market_cap=0.0,
    max_market_cap=float("inf"),
    min_volume_market_cap_pct=0.0,
    min_price_delta=0.0,
    snapshot_date=None,
    limit=500,
):
    """Return coins matching the filters as a list of template-ready dicts.

    Filters
    -------
    * ``market_cap`` within ``[min_market_cap, max_market_cap]``
    * ``(volume_24h / market_cap) * 100 >= min_volume_market_cap_pct``
    * ``abs(percent_change) >= min_price_delta`` for the window chosen by
      ``time_span``
    """
    column = percent_change_column(time_span)

    with connect(db_path) as conn:
        columns = _table_columns(conn)
        # The bundled demo DB stores coins by name (no ticker column). Fall back
        # to the name so the "Symbol" results column is always populated, while
        # still using a real ``symbol`` column if a future DB provides one.
        symbol_expr = "symbol" if "symbol" in columns else "name AS symbol"

        if snapshot_date is None:
            snapshot_date = latest_date(db_path)

        query = f"""
            SELECT {symbol_expr},
                   name,
                   date,
                   price,
                   market_cap,
                   volume_24h,
                   {column} AS price_change,
                   last_updated
            FROM market_data
            WHERE date = ?
              AND market_cap > 0
              AND market_cap BETWEEN ? AND ?
              AND (volume_24h / market_cap) * 100 >= ?
              AND ABS({column}) >= ?
            ORDER BY market_cap DESC
            LIMIT ?
        """
        params = (
            snapshot_date,
            min_market_cap,
            max_market_cap,
            min_volume_market_cap_pct,
            min_price_delta,
            limit,
        )
        rows = conn.execute(query, params).fetchall()

    results = []
    for row in rows:
        price = row["price"] or 0.0
        pct = row["price_change"] or 0.0
        market_cap = row["market_cap"] or 0.0
        volume = row["volume_24h"] or 0.0

        # Opening price = price at the start of the window implied by the change.
        denom = 1 + pct / 100.0
        opening = price / denom if denom else price
        vol_to_cap = (volume / market_cap) * 100 if market_cap else 0.0

        results.append(
            {
                "symbol": row["symbol"],
                "name": row["name"],
                "date": row["date"],
                "opening_price": round(opening, 6),
                "closing_price": round(price, 6),
                "market_cap": round(market_cap, 2),
                "volume_to_market_cap_percentage": vol_to_cap,
                "price_change": pct,
                "last_updated": row["last_updated"],
            }
        )
    return results


def results_to_dataframe(results):
    """Build a pandas DataFrame from :func:`screen` output (for Excel export)."""
    import pandas as pd  # imported lazily so the web path has no hard dep

    columns = [
        "symbol",
        "name",
        "date",
        "opening_price",
        "closing_price",
        "market_cap",
        "volume_to_market_cap_percentage",
        "price_change",
        "last_updated",
    ]
    return pd.DataFrame(results, columns=columns)


# --- Optional live refresh (requires CMC_API_KEY) ----------------------------
def _fetch_listings(api_key, start=1):
    import requests

    headers = {"Accepts": "application/json", "X-CMC_PRO_API_KEY": api_key}
    params = {"start": start, "limit": LIMIT}
    response = requests.get(API_URL, headers=headers, params=params, timeout=30)
    response.raise_for_status()
    return response.json()["data"]


def refresh_database(db_path, api_key=None, pages=1):
    """Fetch the latest listings from CoinMarketCap into the database.

    Degrades gracefully: if no API key is available it logs a warning and
    returns 0 without touching the database, so the app keeps working
    read-only against the bundled demo data.
    """
    api_key = api_key or get_api_key()
    if not api_key:
        logger.warning("CMC_API_KEY not set; skipping live refresh (read-only mode).")
        return 0

    initialize_database(db_path)
    today = datetime.utcnow().date().isoformat()
    inserted = 0
    with connect(db_path) as conn:
        for page in range(pages):
            start = 1 + page * LIMIT
            listings = _fetch_listings(api_key, start=start)
            for coin in listings:
                usd = coin["quote"]["USD"]
                conn.execute(
                    INSERT_DATA_QUERY,
                    (
                        coin["name"],
                        today,
                        usd["price"],
                        usd["market_cap"],
                        usd["volume_24h"],
                        usd["percent_change_24h"],
                        usd["percent_change_7d"],
                        usd["percent_change_30d"],
                        coin["last_updated"],
                    ),
                )
                inserted += 1
            conn.commit()
            if page < pages - 1:
                time.sleep(60 / RATE_LIMIT)  # respect the CMC rate limit
    logger.info("Live refresh complete: %d rows upserted for %s", inserted, today)
    return inserted
