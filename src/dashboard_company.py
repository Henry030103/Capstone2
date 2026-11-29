"""Company information and key statistics for the Overview tab.

Pure formatting of the Yahoo Finance profile (see company_profile). Nothing here feeds the
forecasting models. A value Yahoo does not provide is shown as 'Not available' and is never
estimated or filled. Founding year and listing date are left out because Yahoo does not
supply them reliably.
"""

from __future__ import annotations

import math
from html import escape

import streamlit as st

from src import company_profile

NOT_AVAILABLE = "Not available"
SUMMARY_PREVIEW_CHARS = 260


def _number(value) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def compact(value) -> str:
    """3630000000000 -> '3.63T'; plain thousands separators below one thousand."""
    number = _number(value)
    if number is None:
        return NOT_AVAILABLE
    sign = "-" if number < 0 else ""
    number = abs(number)
    for divisor, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if number >= divisor:
            return f"{sign}{number / divisor:,.2f}{suffix}"
    return f"{sign}{number:,.2f}"


def _money(value, currency: str) -> str:
    text = compact(value)
    return text if text == NOT_AVAILABLE else f"{text} {currency}".strip()


def key_stats(data: dict) -> list[tuple[str, str]]:
    """Eight (label, value) pairs. Revenue and net income are trailing twelve months."""
    currency = str(data.get("financialCurrency") or data.get("currency") or "")
    price_currency = str(data.get("currency") or currency)
    pe, eps = _number(data.get("trailingPE")), _number(data.get("trailingEps"))
    dividend, beta = _number(data.get("dividendYield")), _number(data.get("beta"))
    return [
        ("Market capitalization", _money(data.get("marketCap"), price_currency)),
        ("Dividend yield (indicated)", NOT_AVAILABLE if dividend is None else f"{dividend:.2f}%"),
        ("Price to earnings ratio (TTM)", NOT_AVAILABLE if pe is None else f"{pe:.2f}"),
        ("Basic EPS (TTM)", NOT_AVAILABLE if eps is None else f"{eps:,.2f} {currency}".strip()),
        ("Net income (TTM)", _money(data.get("netIncomeToCommon"), currency)),
        ("Revenue (TTM)", _money(data.get("totalRevenue"), currency)),
        ("Shares float", compact(data.get("floatShares"))),
        ("Beta (1Y)", NOT_AVAILABLE if beta is None else f"{beta:.2f}"),
    ]


def company_rows(data: dict) -> list[tuple[str, str]]:
    place = ", ".join(str(data[key]) for key in ("city", "state", "country") if data.get(key))
    employees = _number(data.get("fullTimeEmployees"))
    return [
        ("Sector", str(data.get("sector") or NOT_AVAILABLE)),
        ("Industry", str(data.get("industry") or NOT_AVAILABLE)),
        ("CEO", str(data.get("ceo") or NOT_AVAILABLE)),
        ("Headquarters", place or NOT_AVAILABLE),
        ("Full-time employees", NOT_AVAILABLE if employees is None else f"{employees:,.0f}"),
    ]


def grid_html(rows: list[tuple[str, str]], website: str | None = None) -> str:
    """Label-over-value grid (escaped). website is a bare domain; it becomes a link."""
    cells = [(label, escape(value)) for label, value in rows]
    if website:
        link = escape(website)
        cells.append(("Website", f'<a href="https://{link}" target="_blank" rel="noopener noreferrer">{link}</a>'))
    body = "".join(
        f'<div class="md-info"><div class="md-info-label">{escape(label)}</div>'
        f'<div class="md-info-value{" md-na" if value == NOT_AVAILABLE else ""}">{value}</div></div>'
        for label, value in cells
    )
    return f'<div class="md-info-grid">{body}</div>'


def summary_preview(text: str) -> tuple[str, bool]:
    """(preview, was_shortened): cut at a word boundary with an ellipsis."""
    text = " ".join(str(text or "").split())
    if len(text) <= SUMMARY_PREVIEW_CHARS:
        return text, False
    cut = text[:SUMMARY_PREVIEW_CHARS].rsplit(" ", 1)[0].rstrip(",;:")
    return f"{cut}…", True


def website_of(data: dict) -> str | None:
    return company_profile.website_domain(data)


def render_company_overview(ticker: str) -> None:
    """Company info and key stats for the Overview tab (descriptive Yahoo Finance data)."""
    data = company_profile.profile(ticker)
    if not data:
        st.info("Company information and key statistics are not available right now. Yahoo Finance did not "
                "return a profile for this stock; the price, forecast and history above are unaffected.")
        return
    st.subheader("Company info", anchor=False)
    st.html(grid_html(company_rows(data), website_of(data)))
    preview, shortened = summary_preview(data.get("longBusinessSummary", ""))
    if preview:
        st.markdown(preview)
        if shortened:
            with st.expander("Show more"):
                st.markdown(" ".join(str(data["longBusinessSummary"]).split()))
    st.subheader("Key stats", anchor=False)
    st.html(grid_html(key_stats(data)))
    st.caption(
        "Source: Yahoo Finance profile data. Descriptive only, can be delayed or incomplete, and is not used by "
        "the forecasting models. Revenue and net income are the latest trailing twelve months (TTM)."
    )
