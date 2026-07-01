"""Crypto Market Screener - Flask web app.

Routes
------
GET  /         -> filter form (templates/index.html)
POST /analyze  -> run the screen against the bundled SQLite DB, render results
POST /export   -> same screen, returned as an .xlsx download
POST /refresh  -> optional live refresh from CoinMarketCap (needs CMC_API_KEY)

The app runs fully offline against data/crypto_data.db (demo market data).
Set CMC_API_KEY in the environment to enable the optional live refresh.
"""

from __future__ import annotations

import io
import logging
import os

from flask import Flask, abort, flash, redirect, render_template, request, send_file, url_for

import engine

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get(
    "CRYPTO_DB_PATH", os.path.join(BASE_DIR, "data", "crypto_data.db")
)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-not-for-production")


def _parse_filters(form):
    """Read and normalise the filter form into engine keyword arguments."""
    time_span = int(form.get("time-span", 1))
    min_cap = engine.parse_market_cap(
        form.get("min-market-cap-value"), form.get("min-market-cap-unit")
    )
    max_cap = engine.parse_market_cap(
        form.get("max-market-cap-value"), form.get("max-market-cap-unit")
    )
    if min_cap > max_cap:  # be forgiving if the user swaps the bounds
        min_cap, max_cap = max_cap, min_cap
    min_volume_pct = float(form.get("value-market-cap-percentage") or 0)
    min_price_delta = float(form.get("price-delta") or 0)
    return {
        "time_span": time_span,
        "min_market_cap": min_cap,
        "max_market_cap": max_cap,
        "min_volume_market_cap_pct": min_volume_pct,
        "min_price_delta": min_price_delta,
    }


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/analyze", methods=["POST"])
def analyze():
    try:
        filters = _parse_filters(request.form)
    except (TypeError, ValueError):
        abort(400, "Invalid filter values.")
    results = engine.screen(DB_PATH, **filters)
    return render_template("results.html", results=results, filters=request.form)


@app.route("/export", methods=["POST"])
def export():
    try:
        filters = _parse_filters(request.form)
    except (TypeError, ValueError):
        abort(400, "Invalid filter values.")
    results = engine.screen(DB_PATH, **filters)
    df = engine.results_to_dataframe(results)

    buffer = io.BytesIO()
    df.to_excel(buffer, index=False)
    buffer.seek(0)
    return send_file(
        buffer,
        as_attachment=True,
        download_name="crypto_screen_results.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.route("/refresh", methods=["POST"])
def refresh():
    """Optional: pull fresh listings from CoinMarketCap into the DB."""
    api_key = engine.get_api_key()
    if not api_key:
        flash(
            "Live refresh is disabled: set the CMC_API_KEY environment variable "
            "to enable it. The screener still works against the bundled demo data."
        )
        return redirect(url_for("index"))
    count = engine.refresh_database(DB_PATH, api_key=api_key)
    flash(f"Refreshed {count} coins from CoinMarketCap.")
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True)
