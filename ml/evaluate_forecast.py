"""Backtest the weekly activity forecast.

    python ml/evaluate_forecast.py

Rolling origin: for every week t (after a 12-week warm-up) in each repo,
forecast weeks t+1..t+4 from history up to t, and compare with what happened.

Methods:
  - naive_last  : next 4 weeks = last week
  - mean_8w     : next 4 weeks = mean of the last 8 weeks
  - ses         : simple exponential smoothing (what the backend uses)

Lower MAE (mean absolute error, commits/week) is better. If something beats
`ses`, port it into backend/app/forecast.py.
"""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pandas as pd

from app.forecast import HORIZON_WEEKS, ses_forecast
from common import DATASET_DIR, REPORT_DIR

WARMUP = 12


def weekly(ts: pd.Series) -> np.ndarray:
    d = pd.to_datetime(ts, unit="s", utc=True)
    weeks = (d - pd.to_timedelta(d.dt.day_of_week, unit="D")).dt.floor("D")
    counts = weeks.value_counts().sort_index()
    full = pd.date_range(counts.index.min(), counts.index.max(), freq="7D", tz=UTC)
    return counts.reindex(full, fill_value=0).to_numpy()


METHODS = {
    "naive_last": lambda h: [float(h[-1])] * HORIZON_WEEKS,
    "mean_8w": lambda h: [float(np.mean(h[-8:]))] * HORIZON_WEEKS,
    "ses": lambda h: ses_forecast(list(h)),
}


def main() -> None:
    df = pd.read_csv(DATASET_DIR / "risk_dataset.csv.gz")
    df = df[~df.is_bot]
    errors = {m: [] for m in METHODS}
    for _repo, g in df.groupby("repo"):
        series = weekly(g.timestamp)
        for t in range(WARMUP, len(series) - HORIZON_WEEKS):
            hist, actual = series[: t + 1], series[t + 1: t + 1 + HORIZON_WEEKS]
            for m, fn in METHODS.items():
                errors[m].append(np.mean(np.abs(np.array(fn(hist)) - actual)))
    rows = [(m, float(np.mean(e)), len(e)) for m, e in errors.items()]
    lines = ["# Activity forecast — backtest", "", f"Generated {datetime.now():%Y-%m-%d}", "",
             "| method | MAE (commits/week) | forecasts |", "|---|---|---|"]
    lines += [f"| {m} | {mae:.3f} | {n} |" for m, mae, n in sorted(rows, key=lambda r: r[1])]
    (REPORT_DIR / "forecast_report.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
