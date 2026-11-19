"""Stage 10 speed tests and real-provider refresh isolation (proposal Table 3.11, Section 3.5.4).

    python -m src.benchmark            # about 3-4 minutes; needs internet for the refresh step

Measured on this laptop, with its hardware recorded:

1. data refresh: one real Yahoo refresh per stock (the five-minute cooldown allows one each).
   Before and after each refresh, every file under data/ and models/ is hashed; only that
   stock's own monitoring folder may change (refresh isolation with the real provider);
2. dashboard page build: the whole page script for one stock, first with empty caches
   ("cold") and then as a re-run with warm caches, 10 times each (Streamlit AppTest, so this
   is server-side build time; browser drawing time is not included);
3. one forecast with its SHAP explanation, computed from scratch 10 times;
4. chatbox reply time, taken from the latest Stage 10 chatbox check (no extra AI calls).

Results: reports/stage10/benchmark.json. Medians and ranges are reported, as the proposal asks.
"""

import ctypes
from datetime import datetime, timezone
import hashlib
import json
import os
import platform
import statistics
import time
import winreg

from config.datasets import PROJECT_ROOT
from src import collection, explanations as ex, prediction, storage

REPEATS = 10
APP = PROJECT_ROOT / "app.py"
STOCKS = ("AAPL", "MSFT", "AMZN", "GOOGL", "NVDA", "MY.1155")


def hardware() -> dict:
    class Memory(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    memory = Memory()
    memory.dwLength = ctypes.sizeof(Memory)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory))
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
        cpu = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    import streamlit
    return {"cpu": cpu, "logical_processors": os.cpu_count(), "memory_gb": round(memory.ullTotalPhys / 2**30, 1),
            "os": f"{platform.system()} {platform.release()} ({platform.version()})",
            "python": platform.python_version(), "streamlit": streamlit.__version__}


def _summary(values: list[float]) -> dict:
    return {"runs": len(values), "median_seconds": round(statistics.median(values), 3),
            "min_seconds": round(min(values), 3), "max_seconds": round(max(values), 3)}


def _hashes() -> dict[str, str]:
    result = {}
    for root in (PROJECT_ROOT / "data", PROJECT_ROOT / "models"):
        for path in root.rglob("*"):
            if path.is_file() and not path.name.endswith(".lock"):
                result[path.relative_to(PROJECT_ROOT).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def refresh_times() -> dict:
    results = {}
    for ticker in STOCKS:
        before = _hashes()
        started = time.perf_counter()
        outcome = collection.refresh_monitoring(ticker)
        seconds = time.perf_counter() - started
        after = _hashes()
        changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
        own = f"data/monitoring/{ticker}/"
        results[ticker] = {"status": outcome.get("status"), "seconds": round(seconds, 2),
                           "files_changed": len(changed),
                           "only_own_folder_changed": all(path.startswith(own) for path in changed),
                           "other_files_changed": [p for p in changed if not p.startswith(own)]}
        print(f"refresh {ticker:8} {outcome.get('status'):10} {seconds:6.2f}s  files changed {len(changed)}  "
              f"isolated={results[ticker]['only_own_folder_changed']}")
    return results


def page_times(ticker: str) -> dict:
    import streamlit as st
    from streamlit.testing.v1 import AppTest
    cold, warm = [], []
    for _ in range(REPEATS):
        st.cache_data.clear()
        st.cache_resource.clear()
        app = AppTest.from_file(str(APP), default_timeout=300)
        app.run()
        if ticker != "AAPL":
            # Maybank is the default Malaysian stock, so the market switch itself is its first view.
            app.selectbox(key="market").set_value("MY")
            started = time.perf_counter()
            app.run()
            cold.append(time.perf_counter() - started)
            assert app.selectbox(key="selected_stock").value == ticker
        else:
            started = time.perf_counter()
            st.cache_data.clear()
            st.cache_resource.clear()
            app.run()
            cold.append(time.perf_counter() - started)
        assert not app.exception, [e.message for e in app.exception]
        started = time.perf_counter()
        app.run()
        warm.append(time.perf_counter() - started)
    return {"cold_first_view": _summary(cold), "warm_rerun": _summary(warm)}


def prediction_times(ticker: str) -> dict:
    frame, metadata = storage.load_monitoring(ticker)
    revision = storage.monitoring_revision(ticker)
    reference = ex.source_reference()
    times = []
    for _ in range(REPEATS):
        prediction._cached_prediction.clear()
        prediction._load_trusted_model.clear()
        started = time.perf_counter()
        result = prediction.predict_monitoring(frame, ticker, revision, metadata.get("quality_report"))
        context = ex.build_context(reference)
        snapshot = {key: result[key] for key in ("ticker", "input_date", "target_date", "model_version",
                                                 "model_revision", "monitoring_revision", "explanation_input",
                                                 "probabilities")}
        ex.explain_prediction(context, {**snapshot, "status": "available"})
        times.append(time.perf_counter() - started)
    return _summary(times)


def chat_times() -> dict:
    reports = sorted((PROJECT_ROOT / "reports").glob("stage10_chat_*/verification.json"))
    if not reports:
        return {"note": "run python -m src.verify_stage10_chat first"}
    data = json.loads(reports[-1].read_text(encoding="utf-8"))
    values = [r["seconds"] for r in data["results"] if r.get("seconds") is not None]
    return {**_summary(values), "source": reports[-1].parent.name,
            "note": "single answers with no retries; includes Google's network and model time"}


def main() -> int:
    report = {"measured_at_utc": datetime.now(timezone.utc).isoformat(), "hardware": hardware()}
    print(json.dumps(report["hardware"]))
    report["refresh"] = refresh_times()
    report["page_build"] = {}
    for ticker in ("AAPL", "MY.1155"):
        report["page_build"][ticker] = page_times(ticker)
        print("page", ticker, report["page_build"][ticker])
    report["forecast_with_explanation"] = {t: prediction_times(t) for t in ("AAPL", "MY.1155")}
    print("forecast+SHAP", report["forecast_with_explanation"])
    report["chat_reply"] = chat_times()
    print("chat", report["chat_reply"])
    folder = PROJECT_ROOT / "reports" / "stage10"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "benchmark.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
