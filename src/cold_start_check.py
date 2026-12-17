"""Stage 11: start the whole dashboard with an EMPTY data folder, as a fresh install or a new
hosted copy would, and check that every part works.

    python -m src.cold_start_check            # needs internet (real Yahoo downloads); about 1-2 minutes

* The data folder is a new temporary folder (CAPSTONE_DATA_ROOT), so the project's own data/
  is never read or changed. Research data is therefore absent too, exactly as on a host.
* As a first-time visitor: see the home page, go on to the dashboard, open Apple (downloaded on first view), check the summary, risk
  outlook, forecast, the visible responsible-use notice, the SHAP explanation (from the
  packaged background) and all seven tabs; then switch to Malaysia (Maybank downloads) and
  repeat; then open the watchlist.
* Records the process's peak memory (Windows), to compare with the host's memory limit.

Report: reports/stage11/cold_start.json.
"""

import os
import sys
import tempfile
import time

TEMP_ROOT = tempfile.mkdtemp(prefix="capstone_cold_")
os.environ["CAPSTONE_DATA_ROOT"] = TEMP_ROOT        # must be set before any project module is imported
os.environ["CAPSTONE_NO_WARMUP"] = "1"          # this check opens each stock itself; the background warm-up is tested separately

import ctypes  # noqa: E402
from ctypes import wintypes  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
import json  # noqa: E402
from pathlib import Path  # noqa: E402

from streamlit.testing.v1 import AppTest  # noqa: E402

from config.datasets import DATA_ROOT, PROJECT_ROOT  # noqa: E402

TABS = ["Overview", "What if", "Intraday", "Technical indicators", "Signal history", "History", "Data quality", "About"]
NOTICE = "Decision-support information only, not financial advice"


def peak_memory_mb() -> float | None:
    if sys.platform != "win32":
        return None

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
    counters = Counters()
    counters.cb = ctypes.sizeof(Counters)
    kernel32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    if not psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
        return None
    return round(counters.PeakWorkingSetSize / 2**20, 1)


def texts(app) -> str:
    parts = [e.value for e in list(app.markdown) + list(app.caption) + list(app.info) + list(app.warning)
             + list(app.error) + list(app.subheader) + list(app.header)]
    return " ".join(str(p) for p in parts)


def run(app, label: str, problems: list, timings: dict):
    started = time.perf_counter()
    app.run()
    timings[label] = round(time.perf_counter() - started, 2)
    for exception in app.exception:
        problems.append(f"{label}: exception {exception.message}")
    for error in app.error:
        problems.append(f"{label}: error box: {error.value}")
    return app


def check_stock(app, label: str, currency: str, problems: list, timings: dict) -> dict:
    text = texts(app)
    found = {
        "header": [h.value for h in app.header][:1],
        # the latest close sits in the page header (class md-price), followed by its currency code
        "price_in_currency": any('class="md-price"' in str(e.proto.body) and f"<small>{currency}</small>" in str(e.proto.body)
                                 for e in app.get("html")),
        "risk_level": "RISK LEVEL" in text,
        "direction": "PREDICTED DIRECTION" in text,
        "notice_visible": any(NOTICE in c.value for c in app.caption),
        "explanation_expander": any(e.label == "Why this prediction?" for e in app.expander),
        "explanation_works": "Explanation unavailable" not in text and "Strongest push toward" in text,
    }
    for name, ok in found.items():
        if name != "header" and not ok:
            problems.append(f"{label}: {name} missing")
    for tab in TABS:
        app.session_state["market_tabs"] = tab
        run(app, f"{label} tab {tab}", problems, timings)
    app.session_state["market_tabs"] = "Overview"
    return found


def main() -> int:
    if Path(DATA_ROOT).resolve() == (PROJECT_ROOT / "data").resolve():
        raise SystemExit("Refusing to run: the data folder override was not applied.")
    problems, timings = [], {}
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=300)
    run(app, "home page", problems, timings)
    keys = {b.key for b in app.button if b.key}
    if not any("hm-title" in str(e.proto.body) for e in app.get("html")):
        problems.append("home page: not shown to a first-time visitor")
    # a first-time visitor leaves the home page for the dashboard ("Explore as guest" when accounts are
    # on, "Open the dashboard" when they are off)
    app.button(key="home-cta-guest" if "home-cta-guest" in keys else "home-cta-primary").click()
    run(app, "first view AAPL", problems, timings)
    results = {"AAPL": check_stock(app, "AAPL", "USD", problems, timings)}
    app.selectbox(key="market").set_value("MY")
    run(app, "first view MAYBANK", problems, timings)
    results["MY.1155"] = check_stock(app, "MAYBANK", "MYR", problems, timings)
    app.button(key="nav_watchlist").click()
    run(app, "watchlist", problems, timings)
    if not app.dataframe:
        problems.append("watchlist: no table")
    saved = sorted(p.relative_to(DATA_ROOT).as_posix() for p in Path(DATA_ROOT).rglob("*") if p.is_dir()
                   and p.parent.name == "monitoring")
    report = {"checked_at_utc": datetime.now(timezone.utc).isoformat(), "temporary_data_root": TEMP_ROOT,
              "research_data_present": (Path(DATA_ROOT) / "research_derived").exists(),
              "stocks_downloaded": saved, "results": results, "seconds": timings,
              "peak_memory_mb": peak_memory_mb(), "problems": problems}
    folder = PROJECT_ROOT / "reports" / "stage11"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "cold_start.json").write_text(json.dumps(report, indent=2), encoding="utf-8", newline="\n")
    print(json.dumps({k: report[k] for k in ("stocks_downloaded", "peak_memory_mb", "problems")}, indent=2))
    print("first views (s):", {k: v for k, v in timings.items() if k.startswith("first view")})
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
