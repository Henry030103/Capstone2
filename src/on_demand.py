"""On-demand monitoring for any listed US or Bursa Malaysia stock, with guardrails and tidy-up.

A stock that has never been opened has no saved data. When someone opens it,
its daily history is downloaded once through the normal collection pipeline
(same validation, locks, cooldown and atomic publication). Afterwards it opens
from saved data, and later updates use the existing **Refresh market data**
button, as for every other stock.

Guardrails keep the site responsive and polite to the data provider:

* only stocks in the US or Bursa Malaysia directory can be downloaded;
* at most ``SESSION_NEW_PER_HOUR`` first-time downloads per browser session per hour;
* at most ``DAILY_NEW_LIMIT`` first-time downloads per day for the whole site;
* one provider download at a time (the existing provider lock); a busy result
  asks the user to retry rather than waiting.

Tidy-up (``cleanup``) only touches stocks that were downloaded on demand. The
five evaluated research stocks and configured dashboard stocks are never
removed. On-demand stocks keep their active and previous data versions only;
stocks nobody has opened for ``UNUSED_DAYS`` are removed, and the oldest-viewed
are removed first if the total exceeds ``DISK_CAP_BYTES``. Removed data is
public market data that is downloaded again the next time the stock is opened.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shutil
import threading
import time

from filelock import FileLock, Timeout

from config.datasets import DATA_ROOT
from config.stocks import DASHBOARD_STOCKS, RESEARCH_STOCKS
from src import storage


SESSION_NEW_PER_HOUR = 15
DAILY_NEW_LIMIT = 300
UNUSED_DAYS = 30
KEEP_VERSIONS = 2
DISK_CAP_BYTES = 1024 ** 3          # 1 GB of on-demand market data
TOUCH_INTERVAL = timedelta(hours=1)
PROVIDER_WAIT_SECONDS = 30
STATE_ENV = "CAPSTONE_ON_DEMAND_DIR"


class OnDemandError(RuntimeError):
    """A safe, user-facing reason why a first-time download was not started."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind, self.message = kind, message


def state_dir() -> Path:
    override = os.environ.get(STATE_ENV)
    return Path(override) if override else DATA_ROOT / "universe"


def protected() -> set[str]:
    return set(RESEARCH_STOCKS) | set(DASHBOARD_STOCKS)


def has_data(ticker: str, data_root: Path | None = None) -> bool:
    return (storage.ticker_directory(ticker, data_root) / "active.json").exists()


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(temporary, path)


# --------------------------------------------------------------------------- limits

class SessionDownloads:
    """First-time downloads started by one browser session (kept in session state)."""

    def __init__(self):
        self.started: list[float] = []

    def check(self, now: float | None = None) -> None:
        instant = time.time() if now is None else now
        self.started = [t for t in self.started if instant - t < 3600]
        if len(self.started) >= SESSION_NEW_PER_HOUR:
            wait = int(3600 - (instant - self.started[0])) // 60 + 1
            raise OnDemandError("session_limit", f"You have opened {SESSION_NEW_PER_HOUR} new stocks in the last hour. "
                                                 f"Please try another new stock in about {wait} minutes; stocks "
                                                 "already downloaded still open normally.")

    def record(self, now: float | None = None) -> None:
        self.started.append(time.time() if now is None else now)


def _reserve_daily(now: datetime) -> None:
    folder = state_dir()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "downloads.json"
    with FileLock(str(folder / "downloads.json.lock"), timeout=10):
        record = _read_json(path)
        day = now.date().isoformat()
        used = int(record.get(day, 0))
        if used >= DAILY_NEW_LIMIT:
            raise OnDemandError("daily_limit", f"Today's limit of {DAILY_NEW_LIMIT} new stock downloads for this website "
                                               "has been reached. Already downloaded stocks still open normally; "
                                               "new stocks can be opened again tomorrow (UTC).")
        _write_json(path, {day: used + 1})


def daily_downloads(now: datetime | None = None) -> int:
    return int(_read_json(state_dir() / "downloads.json").get((now or datetime.now(timezone.utc)).date().isoformat(), 0))


# --------------------------------------------------------------------------- first-time download

def first_download(ticker: str, session: SessionDownloads, *, now: datetime | None = None,
                   data_root: Path | None = None, downloader=None) -> dict:
    """Download a listed stock that has no saved data yet. Returns the collection result."""
    from src import collection
    instant = now or datetime.now(timezone.utc)
    try:
        ticker = collection.monitoring_ticker(ticker)
    except ValueError as error:
        raise OnDemandError("not_listed", str(error)) from None
    if has_data(ticker, data_root):
        return {"status": "unchanged", "ticker": ticker, "message": f"{ticker} is already downloaded."}
    session.check()
    # Wait briefly for any other provider download to finish; the collection pipeline itself
    # refuses to queue, and a refused attempt would start that stock's five-minute cooldown.
    provider_lock = FileLock(str(storage.root_path(data_root) / ".provider-download.lock"), timeout=PROVIDER_WAIT_SECONDS)
    try:
        provider_lock.acquire()
        provider_lock.release()
    except Timeout:
        raise OnDemandError("busy", "Another stock is being downloaded right now. Please try again in a "
                                    "few seconds.") from None
    _reserve_daily(instant)
    session.record()
    result = collection.refresh_monitoring(ticker, data_root, instant, downloader=downloader)
    if result.get("status") in {"updated", "unchanged"}:
        touch(ticker, instant, force=True)
    return result


# --------------------------------------------------------------------------- warm-up of the home stocks

WARMUP_ENV = "CAPSTONE_NO_WARMUP"       # set to "1" (tests, offline use) to turn the warm-up off


def warm_up(tickers, *, data_root: Path | None = None, downloader=None, now: datetime | None = None) -> dict:
    """Download the given stocks that have no saved data yet. Best effort: never raises.

    A hosted copy starts with an empty data folder, so the stocks shown on the home page and the
    default Watchlist would otherwise read "Open to see" until someone opened each one.
    """
    results: dict[str, str] = {}
    for ticker in tickers:
        try:
            if has_data(ticker, data_root):
                results[ticker] = "present"
                continue
            outcome = first_download(ticker, SessionDownloads(), now=now, data_root=data_root, downloader=downloader)
            results[ticker] = str(outcome.get("status", "unknown"))
        except Exception as error:  # noqa: BLE001 - a failed warm-up only means the stock downloads when opened
            results[ticker] = f"failed: {type(error).__name__}"
    return results


def start_warm_up(tickers, *, data_root: Path | None = None) -> threading.Thread | None:
    """Start the warm-up in a background thread. Returns None when nothing is missing or it is switched off."""
    if os.environ.get(WARMUP_ENV) == "1":
        return None
    missing = [ticker for ticker in tickers if not has_data(ticker, data_root)]
    if not missing:
        return None
    thread = threading.Thread(target=warm_up, args=(missing,), kwargs={"data_root": data_root},
                              name="home-stock-warm-up", daemon=True)
    thread.start()
    return thread


# --------------------------------------------------------------------------- usage and tidy-up

def touch(ticker: str, now: datetime | None = None, *, force: bool = False) -> None:
    """Record that a stock was viewed (at most one write per stock per hour)."""
    instant = now or datetime.now(timezone.utc)
    folder = state_dir()
    path = folder / "last_viewed.json"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with FileLock(str(folder / "last_viewed.json.lock"), timeout=2):
            record = _read_json(path)
            previous = record.get(ticker)
            if not force and previous and instant - datetime.fromisoformat(previous) < TOUCH_INTERVAL:
                return
            record[ticker] = instant.isoformat()
            _write_json(path, record)
    except (OSError, Timeout, ValueError):
        pass   # usage tracking must never block viewing a stock


def _size(path: Path) -> int:
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def _active_versions(directory: Path) -> set[str]:
    pointer = _read_json(directory / "active.json")
    keep = {pointer.get("version_id")}
    previous = pointer.get("previous") or {}
    keep.add(previous.get("version_id"))
    return {value for value in keep if value}


def _remove_stock(directory: Path) -> bool:
    """Delete one stock's saved data safely on Windows.

    Contents are removed while holding the stock's update lock (so no refresh is
    running); the lock file itself is in use until release, so it and the empty
    folder are removed afterwards.
    """
    lock_path = directory / ".update.lock"
    try:
        with FileLock(str(lock_path), timeout=0):
            for item in directory.iterdir():
                if item.name == ".update.lock":
                    continue
                if item.is_dir():
                    shutil.rmtree(item)
                else:
                    item.unlink()
    except Timeout:
        return False
    for path in (lock_path, directory):
        try:
            path.unlink() if path.is_file() else path.rmdir()
        except OSError:
            pass
    return True


def cleanup(now: datetime | None = None, *, data_root: Path | None = None, dry_run: bool = False) -> dict:
    """Prune old versions and remove unused on-demand stocks. Never touches protected stocks."""
    instant = now or datetime.now(timezone.utc)
    root = storage.root_path(data_root) / "monitoring"
    viewed = _read_json(state_dir() / "last_viewed.json")
    report = {"pruned_versions": 0, "removed_stocks": [], "skipped_busy": [], "bytes_before": 0, "bytes_after": 0,
              "dry_run": dry_run}
    if not root.exists():
        if not dry_run:       # nothing to tidy yet (fresh install); still record the run (Stage 10, D-09)
            _write_json(state_dir() / "cleanup.json", {"last_run_utc": instant.isoformat(), **report})
        return report
    candidates = []
    for directory in sorted(p for p in root.iterdir() if p.is_dir()):
        ticker = directory.name
        if ticker in protected():
            continue
        size = _size(directory)
        report["bytes_before"] += size
        last = viewed.get(ticker)
        last_time = datetime.fromisoformat(last) if last else datetime.fromtimestamp(
            directory.stat().st_mtime, timezone.utc)
        if instant - last_time > timedelta(days=UNUSED_DAYS):
            if dry_run or _remove_stock(directory):
                report["removed_stocks"].append(ticker)
            else:
                report["skipped_busy"].append(ticker)
            continue
        try:
            with FileLock(str(directory / ".update.lock"), timeout=0):
                keep = _active_versions(directory)
                versions = directory / "versions"
                for version in (versions.iterdir() if versions.exists() else []):
                    if version.is_dir() and version.name not in keep and not version.name.startswith("."):
                        report["pruned_versions"] += 1
                        if not dry_run:
                            shutil.rmtree(version)
            candidates.append((last_time, ticker, directory))
        except Timeout:
            report["skipped_busy"].append(ticker)
    remaining = sum(_size(d) for _, _, d in candidates) if not dry_run else report["bytes_before"]
    for _, ticker, directory in sorted(candidates):           # oldest-viewed first
        if remaining <= DISK_CAP_BYTES:
            break
        size = _size(directory)
        if dry_run or _remove_stock(directory):
            report["removed_stocks"].append(ticker)
            remaining -= size
    report["bytes_after"] = remaining
    if not dry_run:
        _write_json(state_dir() / "cleanup.json", {"last_run_utc": instant.isoformat(), **report})
    return report


def cleanup_if_due(now: datetime | None = None, *, data_root: Path | None = None) -> dict | None:
    """Run the tidy-up at most once a day (called by the dashboard; failures are ignored)."""
    instant = now or datetime.now(timezone.utc)
    last = _read_json(state_dir() / "cleanup.json").get("last_run_utc")
    try:
        if last and instant - datetime.fromisoformat(last) < timedelta(days=1):
            return None
        return cleanup(instant, data_root=data_root)
    except Exception:  # noqa: BLE001 - tidy-up is best effort
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="On-demand stock data tidy-up.")
    parser.add_argument("command", choices=["cleanup"])
    parser.add_argument("--dry-run", action="store_true", help="Report what would be removed without deleting.")
    arguments = parser.parse_args(argv)
    print(json.dumps(cleanup(dry_run=arguments.dry_run), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
