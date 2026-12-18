"""Synthetic-only tests of the company information and key statistics formatting."""

import pytest

from src import company_profile as cp
from src import dashboard_company as dc

APPLE = {
    "marketCap": 3.63e12, "trailingPE": 16.04, "trailingEps": 9.34, "dividendYield": 0.66, "beta": 2.06,
    "floatShares": 23.19e9, "totalRevenue": 215.94e9, "netIncomeToCommon": 120.07e9, "currency": "USD",
    "financialCurrency": "USD", "sector": "Electronic Technology", "industry": "Semiconductors",
    "city": "Santa Clara", "state": "CA", "country": "United States", "ceo": "Jen Hsun Huang",
    "fullTimeEmployees": 36000, "website": "https://www.nvidia.com/",
}


def test_compact_units():
    assert dc.compact(3.63e12) == "3.63T" and dc.compact(120.07e9) == "120.07B"
    assert dc.compact(1.5e6) == "1.50M" and dc.compact(2500) == "2.50K" and dc.compact(12) == "12.00"
    assert dc.compact(-2e9) == "-2.00B"


@pytest.mark.parametrize("bad", [None, "", "abc", float("nan"), float("inf")])
def test_compact_never_invents_a_number(bad):
    assert dc.compact(bad) == dc.NOT_AVAILABLE


def test_key_stats_values_and_labels():
    stats = dict(dc.key_stats(APPLE))
    assert stats["Market capitalization"] == "3.63T USD"
    assert stats["Dividend yield (indicated)"] == "0.66%"          # Yahoo already reports percent
    assert stats["Price to earnings ratio (TTM)"] == "16.04"
    assert stats["Basic EPS (TTM)"] == "9.34 USD"
    assert stats["Net income (TTM)"] == "120.07B USD" and stats["Revenue (TTM)"] == "215.94B USD"
    assert stats["Shares float"] == "23.19B" and stats["Beta (1Y)"] == "2.06"
    assert len(stats) == 8


def test_missing_values_are_not_available_not_zero():
    stats = dict(dc.key_stats({"currency": "MYR"}))
    assert set(stats.values()) == {dc.NOT_AVAILABLE}
    assert dict(dc.key_stats({"trailingPE": None, "beta": 0}))["Beta (1Y)"] == "0.00"


def test_company_rows():
    rows = dict(dc.company_rows(APPLE))
    assert rows["Headquarters"] == "Santa Clara, CA, United States" and rows["CEO"] == "Jen Hsun Huang"
    assert rows["Full-time employees"] == "36,000"
    assert set(dict(dc.company_rows({})).values()) == {dc.NOT_AVAILABLE}


def test_grid_escapes_values_and_links_only_a_clean_domain():
    html = dc.grid_html([("<l>", "<script>x</script>")], website="example.com")
    assert "<script>" not in html and "&lt;script&gt;" in html and "&lt;l&gt;" in html
    assert 'href="https://example.com"' in html and "noopener" in html
    assert "Website" not in dc.grid_html([("a", "b")])


def test_not_available_cells_are_marked_for_muted_styling():
    assert "md-na" in dc.grid_html([("CEO", dc.NOT_AVAILABLE)])


def test_summary_preview():
    assert dc.summary_preview("Short text.") == ("Short text.", False)
    preview, shortened = dc.summary_preview("word " * 200)
    assert shortened and preview.endswith("…") and len(preview) <= dc.SUMMARY_PREVIEW_CHARS + 1
    assert dc.summary_preview(None) == ("", False)


@pytest.mark.parametrize("site, domain", [("https://www.apple.com", "apple.com"), ("maybank.com", "maybank.com"),
                                          ("", None), (None, None), ("http://bad host/", None),
                                          ("https://x.y/path?q=1", "x.y")])
def test_website_domain(site, domain):
    assert cp.website_domain({"website": site}) == domain


def test_cache_version_forces_refetch_of_older_copies(tmp_path, monkeypatch):
    monkeypatch.setenv(cp.CACHE_DIR_ENV, str(tmp_path))
    path = cp._cache_path("AAPL")
    path.parent.mkdir(parents=True)
    path.write_text('{"website": "https://www.apple.com"}', encoding="utf-8")        # old copy, no version
    assert cp._read_cache("AAPL") is None
    cp._write_cache("AAPL", {"website": "https://www.apple.com"})
    assert cp._read_cache("AAPL") == {"website": "https://www.apple.com"}


def test_profile_is_empty_offline_and_never_raises(tmp_path, monkeypatch):
    monkeypatch.setenv(cp.CACHE_DIR_ENV, str(tmp_path))
    assert cp.profile("AAPL") == {}


def test_ceo_is_found_and_the_name_is_tidied():
    info = {"companyOfficers": [
        {"name": "Mr. Kevan  Parekh", "title": "Senior VP & CFO"},
        {"name": "Mr. John  Ternus", "title": "CEO & Director"}]}
    assert cp._officer(info) == "John Ternus"
    assert cp._officer({"companyOfficers": [{"name": "Mr. Khairussaleh  Bin Ramli",
                                              "title": "President, Group CEO & Non Independent Executive Director"}]}) == "Khairussaleh Bin Ramli"
    assert cp._officer({"companyOfficers": [{"name": "Dr. Ann Lee", "title": "Chief Executive Officer"}]}) == "Dr. Ann Lee"
    assert cp._officer({"companyOfficers": [{"name": "X", "title": "Director of Ceoline"}]}) is None
    assert cp._officer({}) is None


def test_home_stock_logo_does_not_depend_on_yahoo():
    assert "microsoft.com" in cp.logo_url({}, "MSFT")
    assert "maybank.com" in cp.logo_url({}, "MY.1155")
    assert cp.logo_url({}, "ZZZZ") is None and cp.logo_url({}) is None          # other stocks still need Yahoo
    assert "example.org" in cp.logo_url({"website": "https://www.example.org"}, "MSFT")   # Yahoo's value wins


def test_profile_tries_twice_and_retries_failures_after_five_minutes(monkeypatch, tmp_path):
    monkeypatch.setenv(cp.CACHE_DIR_ENV, str(tmp_path))
    monkeypatch.delenv(cp.OFFLINE_ENV)
    monkeypatch.setattr(cp, "_failures", {})
    answers = iter([{}, {"website": "https://www.microsoft.com"}])
    calls = []
    monkeypatch.setattr(cp, "_fetch", lambda ticker: calls.append(ticker) or next(answers))
    assert cp.profile("MSFT") == {"website": "https://www.microsoft.com"} and len(calls) == 2
    monkeypatch.setattr(cp, "_fetch", lambda ticker: calls.append(ticker) or {})
    assert cp.profile("NOPE") == {} and len(calls) == 4                         # two tries, then remembered
    assert cp.profile("NOPE") == {} and len(calls) == 4                         # held, no new request
    assert cp.FAILURE_RETRY_SECONDS == 300
    monkeypatch.setitem(cp._failures, "NOPE", cp.time.time() - 301)
    cp.profile("NOPE")
    assert len(calls) == 6                                                      # asked again after five minutes
