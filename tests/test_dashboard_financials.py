"""Synthetic-only tests of the financial statement handling and the two charts."""

import math

import pandas as pd
import pytest

from src import company_financials as cf
from src import dashboard_financials as df

FULL = {"date": "2026-09-30", "revenue": 1000.0, "cost": 600.0, "gross": 400.0, "opex": 150.0,
        "operating": 250.0, "pretax": 260.0, "tax": 50.0, "net": 210.0}


def totals(steps):
    return {item["label"]: item["value"] for item in steps}


def test_full_waterfall_reconciles_to_reported_net_income():
    steps = cf.waterfall_steps(FULL)
    assert [s["label"] for s in steps] == ["Revenue", "COGS", "Gross profit", "Operating expenses",
                                           "Operating income", "Non-op income / expenses",
                                           "Taxes and other", "Net income"]
    level = 0.0
    for item in steps:                                    # totals replace the level, steps move it
        level = item["value"] if item["kind"] == "total" else level + item["value"]
    assert level == pytest.approx(FULL["net"])
    t = totals(steps)
    assert t["COGS"] == -600 and t["Operating expenses"] == -150
    assert t["Non-op income / expenses"] == 10 and t["Taxes and other"] == -50


def test_each_total_equals_the_running_level_before_it():
    level = 0.0
    for item in cf.waterfall_steps(FULL):
        if item["kind"] == "total" and item["label"] != "Revenue":
            assert item["value"] == pytest.approx(level)
        level = item["value"] if item["kind"] == "total" else level + item["value"]


def test_bank_style_statement_leaves_out_unreported_lines_and_marks_implied_subtotal():
    bank = {"date": "2025-12-31", "revenue": 27.86, "cost": None, "gross": None, "opex": 13.23,
            "operating": None, "pretax": 14.33, "tax": 3.5, "net": 10.51}
    steps = cf.waterfall_steps(bank)
    labels = [s["label"] for s in steps]
    assert "Gross profit" not in labels and "COGS" not in labels
    assert "Operating income (implied)" in labels
    assert steps[-1]["value"] == 10.51


def test_gross_profit_is_derived_from_cost_when_only_cost_is_reported():
    steps = cf.waterfall_steps({**FULL, "gross": None})
    assert totals(steps)["Gross profit"] == 400.0


def test_without_pretax_the_remaining_gap_is_one_labelled_step():
    steps = cf.waterfall_steps({**FULL, "pretax": None})
    assert totals(steps)["Other items and taxes"] == pytest.approx(-40.0)


@pytest.mark.parametrize("missing", ["revenue", "net"])
def test_no_waterfall_without_revenue_or_net_income(missing):
    assert cf.waterfall_steps({**FULL, missing: None}) is None


def test_net_margin():
    assert cf.net_margin_pct({"revenue": 200.0, "net": 50.0}) == 25.0
    assert cf.net_margin_pct({"revenue": 0.0, "net": 5.0}) is None
    assert cf.net_margin_pct({"revenue": None, "net": 5.0}) is None
    assert cf.net_margin_pct({"revenue": 100.0, "net": -10.0}) == -10.0


def test_periods_are_parsed_oldest_first_and_missing_values_stay_missing():
    columns = [pd.Timestamp("2025-09-30"), pd.Timestamp("2024-09-30")]
    frame = pd.DataFrame({columns[0]: [100.0, float("nan"), 30.0], columns[1]: [90.0, 10.0, None]},
                         index=["Total Revenue", "Cost Of Revenue", "Net Income"])
    result = cf._periods(frame, 5)
    assert [p["date"] for p in result] == ["2024-09-30", "2025-09-30"]
    assert result[1]["revenue"] == 100.0 and result[1]["cost"] is None and result[1]["net"] == 30.0
    assert result[0]["net"] is None and result[0]["gross"] is None
    assert cf._periods(None, 5) == [] and cf._periods(pd.DataFrame(), 5) == []


def test_period_limit_keeps_the_newest():
    cols = pd.to_datetime([f"{y}-12-31" for y in range(2018, 2026)])
    frame = pd.DataFrame({c: [1.0, 1.0] for c in cols}, index=["Total Revenue", "Net Income"])
    assert [p["date"][:4] for p in cf._periods(frame, 3)] == ["2023", "2024", "2025"]


def test_financials_offline_returns_nothing_and_cache_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv(cf.company_profile.CACHE_DIR_ENV, str(tmp_path))
    assert cf.financials("AAPL") == {}
    cf._write_cache("AAPL", {"annual": [FULL], "quarterly": []})
    assert cf.financials("AAPL") == {"annual": [FULL], "quarterly": []}


def test_cache_with_another_version_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setenv(cf.company_profile.CACHE_DIR_ENV, str(tmp_path))
    path = cf._path("AAPL")
    path.parent.mkdir(parents=True)
    path.write_text('{"_v": 0, "annual": []}', encoding="utf-8")
    assert cf._read_cache("AAPL") is None


def _periods():
    return [{**FULL, "date": f"{year}-09-30", "revenue": 1e9 * (year - 2020), "net": 1e8 * (year - 2020)}
            for year in (2023, 2024, 2025)]


def test_performance_figure_has_revenue_net_income_and_margin_in_one_unit():
    figure = df.performance_figure(_periods(), "USD", "annual")
    assert [t.name for t in figure.data] == ["Revenue", "Net income", "Net margin %"]
    assert list(figure.data[0].x) == ["2023", "2024", "2025"]
    assert list(figure.data[0].y) == pytest.approx([3.0, 4.0, 5.0])            # shown in billions
    assert list(figure.data[2].y) == pytest.approx([10.0, 10.0, 10.0])
    assert "USD B" in figure.layout.yaxis.title.text


def test_performance_figure_quarterly_labels_and_gaps():
    periods = [{**FULL, "date": "2026-06-30", "revenue": None, "net": 5.0}, {**FULL, "date": "2026-09-30"}]
    figure = df.performance_figure(periods, "MYR", "quarterly")
    assert list(figure.data[0].x) == ["Jun 2026", "Sep 2026"]
    assert figure.data[0].y[0] is None or math.isnan(figure.data[0].y[0])
    assert figure.data[2].y[0] is None
    with pytest.raises(ValueError):
        df.performance_figure([], "USD", "annual")


def test_waterfall_figure_measures_and_scaling():
    steps = cf.waterfall_steps({**FULL, "revenue": 5e9, "cost": 3e9, "gross": 2e9, "opex": 1e9, "operating": 1e9,
                                "pretax": 1.1e9, "net": 0.9e9})
    figure = df.waterfall_figure(steps, "USD")
    trace = figure.data[0]
    assert trace.measure[0] == "absolute" and list(trace.measure).count("total") == 3
    assert list(trace.y)[:3] == pytest.approx([5.0, -3.0, 2.0])
    assert "USD B" in figure.layout.yaxis.title.text


def test_unit_choice():
    assert df._unit([2e12]) == (1e12, "T") and df._unit([3e9, None]) == (1e9, "B")
    assert df._unit([5e6]) == (1e6, "M") and df._unit([None]) == (1e6, "M")


def test_losses_are_drawn_in_red_and_profits_in_green():
    periods = [{**FULL, "date": "2024-12-31", "revenue": 5e9, "net": -2e9},
               {**FULL, "date": "2025-12-31", "revenue": 6e9, "net": 1e9}]
    figure = df.performance_figure(periods, "USD", "annual")
    assert list(figure.data[1].marker.color) == [df.PALETTE["bar_down"], df.NET_COLOUR]
    assert figure.data[2].y[0] == pytest.approx(-40.0)


def test_waterfall_x_labels_are_not_forced_horizontal_so_they_can_rotate_when_crowded():
    steps = cf.waterfall_steps(FULL)
    assert df.waterfall_figure(steps, "USD").layout.xaxis.tickangle is None
