"""Stage 9 US stock directory: parsing, filtering, fallbacks and selector helpers (no network)."""

from datetime import datetime, timedelta, timezone
import json

import pandas as pd
import pytest

from config.stocks import RESEARCH_STOCKS
from src import universe


NASDAQ = """Symbol|Security Name|Market Category|Test Issue|Financial Status|Round Lot Size|ETF|NextShares
AAPL|Apple Inc. - Common Stock|Q|N|N|100|N|N
GOOGL|Alphabet Inc. - Class A Common Stock|Q|N|N|100|N|N
QQQ|Invesco QQQ Trust, Series 1|G|N|N|100|Y|N
ZXZZT|NASDAQ TEST STOCK|G|Y|N|100|N|N
ABCDW|ABC Acquisition Corp. - Warrant|S|N|N|100|N|N
ABCDU|ABC Acquisition Corp. - Unit|S|N|N|100|N|N
ABCDR|ABC Acquisition Corp. - Rights|S|N|N|100|N|N
PDD|PDD Holdings Inc. - American Depositary Shares|Q|N|N|100|N|N
NXTS|Example NextShares Fund|G|N|N|100|N|Y
File Creation Time: 1118202609:01|||||||
"""

OTHER = """ACT Symbol|Security Name|Exchange|CQS Symbol|ETF|Round Lot Size|Test Issue|NASDAQ Symbol
JPM|JP Morgan Chase & Co. Common Stock|N|JPM|N|100|N|JPM
BRK.B|Berkshire Hathaway Inc. New Class B Common Stock|N|BRK.B|N|100|N|BRK=B
BABA|Alibaba Group Holding Limited American Depositary Shares each representing eight Ordinary share|N|BABA|N|100|N|BABA
JPM$C|JP Morgan Chase & Co. Depositary Shares each representing 1/400th 6.00% Preferred|N|JPMpC|N|100|N|JPM-C
SPY|SPDR S&P 500 ETF Trust|P|SPY|Y|100|N|SPY
IMO|Imperial Oil Limited Common Stock|A|IMO|N|100|N|IMO
CBOE1|Example Cboe Listed Corp. Common Stock|Z|CBOE1|N|100|N|CBOE1
File Creation Time: 1118202609:01|||||||
"""


def frame():
    return pd.concat([universe.parse_nasdaq(NASDAQ), universe.parse_other(OTHER)], ignore_index=True)


def test_only_operating_company_shares_are_kept():
    tickers = set(frame()["ticker"])
    assert {"AAPL", "GOOGL", "PDD", "JPM", "BRK-B", "BABA", "IMO"} <= tickers
    for excluded in ("QQQ", "ZXZZT", "ABCDW", "ABCDU", "ABCDR", "NXTS", "JPM-C", "JPM$C", "SPY"):
        assert excluded not in tickers


def test_names_exchanges_and_yahoo_symbols():
    rows = frame().set_index("ticker")
    assert rows.loc["AAPL", "name"] == "Apple Inc."
    assert rows.loc["GOOGL", "name"] == "Alphabet Inc. (Class A)"
    assert rows.loc["BABA", "name"] == "Alibaba Group Holding Limited"           # ADR kept, cleaned
    assert rows.loc["BRK-B", "symbol"] == "BRK.B"                                  # exchange form kept for display
    assert rows.loc["BRK-B", "name"] == "Berkshire Hathaway Inc. New (Class B)"
    assert rows.loc["JPM", "exchange"] == "NYSE" and rows.loc["IMO", "exchange"] == "NYSE American"
    assert rows.loc["CBOE1", "exchange"] == "Other US exchanges"
    assert rows.loc["AAPL", "exchange"] == "Nasdaq"


def test_incomplete_downloads_are_rejected():
    with pytest.raises(universe.UniverseError, match="incomplete"):
        universe.build(NASDAQ, OTHER)                         # far fewer than MINIMUM_ROWS stocks


def test_committed_snapshot_is_valid_and_complete():
    snapshot = pd.read_csv(universe.SNAPSHOT, dtype=str, keep_default_na=False)
    assert list(snapshot.columns) == universe.COLUMNS
    assert len(snapshot) >= 5000
    assert set(RESEARCH_STOCKS) <= set(snapshot["ticker"])
    assert not snapshot["ticker"].duplicated().any()
    assert set(snapshot["exchange"]) <= set(universe.EXCHANGES)
    assert "BRK-B" in set(snapshot["ticker"]) and "SPY" not in set(snapshot["ticker"])


def fake_fetch(calls):
    snapshot = pd.read_csv(universe.SNAPSHOT, dtype=str, keep_default_na=False)

    def fetch(url):
        calls.append(url)
        if url.endswith("nasdaqlisted.txt"):
            lines = ["Symbol|Security Name|Market Category|Test Issue|Financial Status|Round Lot Size|ETF|NextShares"]
            lines += [f"{r.symbol}|{r.name} Common Stock|Q|N|N|100|N|N" for r in snapshot.itertuples()
                      if r.exchange == "Nasdaq"]
        else:
            lines = ["ACT Symbol|Security Name|Exchange|CQS Symbol|ETF|Round Lot Size|Test Issue|NASDAQ Symbol"]
            lines += [f"{r.symbol}|{r.name} Common Stock|N|{r.symbol}|N|100|N|{r.symbol}" for r in snapshot.itertuples()
                      if r.exchange != "Nasdaq"]
        return "\n".join(lines + ["File Creation Time: 1118202609:01|||||||"])
    return fetch


def test_offline_mode_uses_committed_snapshot_without_network():
    calls = []
    loaded, info = universe.load(fetch=fake_fetch(calls))
    assert calls == [] and info["copy"] == "committed snapshot" and len(loaded) >= 5000


def test_daily_refresh_then_cache_then_fallback(monkeypatch):
    monkeypatch.delenv(universe.OFFLINE_ENV)
    calls = []
    now = datetime(2026, 11, 18, 12, tzinfo=timezone.utc)
    loaded, info = universe.load(now, fetch=fake_fetch(calls))
    assert len(calls) == 2 and info["copy"] == "saved daily copy" and len(loaded) >= 5000
    universe.load(now + timedelta(hours=2), fetch=fake_fetch(calls))
    assert len(calls) == 2                                  # still fresh: no new download

    def broken(url):
        raise OSError("network down")
    loaded, info = universe.load(now + timedelta(days=2), fetch=broken)
    assert info["copy"] == "saved daily copy" and "refresh_error" in info and len(loaded) >= 5000


def test_corrupt_saved_copy_falls_back_to_snapshot():
    folder = universe.cache_dir()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "us_stocks.csv").write_text("not,a,directory\n1,2,3\n", encoding="utf-8")
    (folder / "us_stocks.json").write_text(json.dumps({"fetched_at_utc": datetime.now(timezone.utc).isoformat()}))
    _, info = universe.load()
    assert info["copy"] == "committed snapshot"


def test_selector_helpers():
    options = universe.stock_options()
    assert options[:5] == list(RESEARCH_STOCKS)              # evaluated stocks first
    assert len(options) >= 5000 and len(set(options)) == len(options)
    nyse = universe.stock_options("NYSE")
    assert "JPM" in nyse and "AAPL" not in nyse
    assert "⭐ Prediction available" in universe.option_label("AAPL")
    assert universe.option_label("TSLA").startswith("TSLA — Tesla") and "Monitoring only" in universe.option_label("TSLA")
    assert universe.display_symbol("BRK-B") == "BRK.B"
    assert universe.lookup("ZZZZQ") is None and not universe.is_listed("ZZZZQ")
    assert universe.is_evaluated("NVDA") and not universe.is_evaluated("TSLA")
