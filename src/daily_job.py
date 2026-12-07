"""Stage 11: the laptop's daily job (run by Windows Task Scheduler on weekday evenings).

    python -m src.daily_job

1. Refresh the five evaluated stocks' daily data (the normal Refresh, cooldown included).
2. Score earlier forecasts whose target session has now completed (``history resolve``).
3. Record the next-session forecast for each stock (``history record``). The history only
   saves a forecast whose target session has NOT opened yet, so a late run saves nothing.
4. Save each stock's forecast summary, so the Watchlist and My desk open quickly.
5. Append one JSON line to data/logs/daily_job.jsonl.

Run time: 7 pm Malaysia time on weekdays is after the US close (4-5 am) and before the next
US open (9:30-10:30 pm), so every weekday's forecast is recorded in advance.
"""

from datetime import datetime, timezone
import json
import sys

from config.datasets import DATA_ROOT
from config.stocks import RESEARCH_STOCKS
from src import collection, forecast_summary, history

LOG = DATA_ROOT / "logs" / "daily_job.jsonl"


def run(tickers=tuple(RESEARCH_STOCKS), *, refresh=collection.refresh_monitoring) -> dict:
    started = datetime.now(timezone.utc)
    report = {"started_at_utc": started.isoformat(), "refresh": {}, "resolve": {}, "record": {}}
    for ticker in tickers:
        try:
            outcome = refresh(ticker)
            report["refresh"][ticker] = outcome.get("status")
        except Exception as error:  # noqa: BLE001 - one stock's failure must not stop the others
            report["refresh"][ticker] = f"failed: {type(error).__name__}: {error}"
    report["resolve"] = history.command_resolve(list(tickers))
    report["record"] = history.command_record(list(tickers))
    report["summaries"] = forecast_summary.warm(list(tickers))     # so the Watchlist opens quickly
    report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    report["saved"] = sorted(t for t, r in report["record"].items() if r.get("status") == "saved")
    report["failed"] = sorted({t for t, s in report["refresh"].items() if str(s).startswith("failed")}
                              | {t for part in ("resolve", "record") for t, r in report[part].items()
                                 if isinstance(r, dict) and r.get("status") == "failed"})
    return report


def main() -> int:
    report = run()
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(report, default=str) + "\n")
    print(json.dumps({"saved": report["saved"], "failed": report["failed"],
                      "record": {t: r.get("status") for t, r in report["record"].items()}}, indent=2))
    return 1 if report["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
