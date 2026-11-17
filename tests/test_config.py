"""Configuration safety tests; no market downloads are performed."""

import pytest

from config.stocks import DASHBOARD_STOCKS, RESEARCH_STOCKS


def test_expanding_dashboard_does_not_change_research_universe(monkeypatch):
    original = dict(RESEARCH_STOCKS)
    monkeypatch.setitem(DASHBOARD_STOCKS, "META", "Meta Platforms")
    assert "META" in DASHBOARD_STOCKS
    assert dict(RESEARCH_STOCKS) == original
    assert "META" not in RESEARCH_STOCKS


def test_accidental_runtime_research_mutation_is_rejected():
    with pytest.raises(TypeError):
        RESEARCH_STOCKS["META"] = "Meta Platforms"
