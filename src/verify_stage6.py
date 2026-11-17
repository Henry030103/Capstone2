"""Read-only model/data verification; writes only a new Stage 6 report folder."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

from config.datasets import PROJECT_ROOT
from src import explanations as ex, prediction, storage


def protected_hashes():
    roots = [PROJECT_ROOT / "data", PROJECT_ROOT / "models"]
    return {str(path.relative_to(PROJECT_ROOT)): ex.sha256(path)
            for root in roots for path in sorted(root.rglob("*")) if path.is_file()}


def main():
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = PROJECT_ROOT / "reports" / f"stage6_{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    report = {"started_at_utc": datetime.now(timezone.utc).isoformat(),
              "status": "incomplete", "per_stock": {},
              "research_training_invoked": False, "final_evaluation_invoked": False,
              "browser_visual_verification": False,
              "intraday_running_server_isolation": "Not verified by this command"}
    before = protected_hashes()
    try:
        reference = ex.source_reference()
        context = ex.build_context(reference)
        (output / "background-provenance.json").write_text(
            json.dumps(context["provenance"], indent=2, allow_nan=False), encoding="utf-8")
        report["model_version"] = reference["model_version"]
        for ticker in context["metadata"]["supported_tickers"]:
            try:
                revision = storage.monitoring_revision(ticker)
                frame, meta = storage.load_monitoring(ticker)
                result = prediction.predict_monitoring(frame, ticker, revision, meta.get("quality_report"))
                explanation = ex.explain_prediction(context, result)
                report["per_stock"][ticker] = {
                    "status": "passed", "prediction_status": result["status"],
                    "input_date": result["input_date"], "target_date": result["target_date"],
                    "monitoring_revision": revision, "explanation": explanation,
                }
            except Exception as error:
                report["per_stock"][ticker] = {"status": "failed", "reason": str(error)}
        report["status"] = "passed" if all(
            item["status"] == "passed" for item in report["per_stock"].values()) else "incomplete"
        frozen = subprocess.run([sys.executable, "-m", "pip", "freeze"],
                                capture_output=True, text=True, check=True)
        (output / "environment-freeze.txt").write_text(frozen.stdout, encoding="utf-8")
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
        (output / "verification.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
        print(json.dumps({"status": report["status"], "report_directory": str(output),
                          "per_stock": {k: v["status"] for k, v in report["per_stock"].items()},
                          "protected_files": report["protected_files"], "error": report.get("error")}, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
