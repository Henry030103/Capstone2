"""Stage 7 real-data check: backfill, resolve, record and summarise prediction history.

Writes only to the prediction history database and a new reports/stage7_* folder.
Every other data/model file is hashed before and after and must be unchanged.
It never trains a model or recomputes the locked final evaluation.
"""
from datetime import datetime, timezone
import json

from config.datasets import PROJECT_ROOT
from config.stocks import RESEARCH_STOCKS
from src import explanations as ex, history


def protected_hashes() -> dict:
    database = history.database_path().resolve()
    roots = [PROJECT_ROOT / "data", PROJECT_ROOT / "models"]
    return {str(path.relative_to(PROJECT_ROOT)): ex.sha256(path)
            for root in roots for path in sorted(root.rglob("*"))
            if path.is_file() and path.resolve().parent != database.parent}


def main() -> int:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = PROJECT_ROOT / "reports" / f"stage7_{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    tickers = list(RESEARCH_STOCKS)
    report = {"started_at_utc": datetime.now(timezone.utc).isoformat(), "status": "incomplete",
              "database": str(history.database_path()), "research_training_invoked": False,
              "final_evaluation_invoked": False, "browser_visual_verification": False}
    before = protected_hashes()
    try:
        report["backfill"] = history.command_backfill(tickers)
        report["resolve"] = history.command_resolve(tickers)
        report["record"] = history.command_record(tickers)
        report["summary"] = history.command_summary()
        failed = [name for name in ("backfill", "resolve", "record")
                  for value in report[name].values() if value.get("status") == "failed"]
        report["status"] = "incomplete" if failed else "passed"
    except Exception as error:
        report["error"] = f"{type(error).__name__}: {error}"
    finally:
        after = protected_hashes()
        changes = sorted(key for key in set(before) | set(after) if before.get(key) != after.get(key))
        report["protected_files"] = {"before_count": len(before), "after_count": len(after),
                                     "unchanged": not changes, "differences": changes}
        if changes:
            report["status"] = "incomplete"
        report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        text = json.dumps(report, indent=2, allow_nan=False, default=str)
        (output / "verification.json").write_text(text, encoding="utf-8")
        print(text)
        print(f"Report: {output}")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
