"""Daily explanation UI; never invoked by the intraday fragment."""
import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import explanations as ex
from src.dashboard_theme import PALETTE


@st.cache_resource(max_entries=2, show_spinner=False)
def _context(reference_json):
    return ex.build_context(json.loads(reference_json))


@st.cache_data(max_entries=64, show_spinner=False)
def _explanation(reference_json, snapshot_json):
    return ex.explain_prediction(_context(reference_json), json.loads(snapshot_json))


def format_value(item, market=None):
    from src import markets
    market = market or markets.US
    feature, value = item["feature"], item["value"]
    if feature in ("Ticker", "Other"):
        return str(value)
    if feature == "rsi14":
        return f"{value:.2f} points"
    if feature == "macd":
        return market.money(value, 4)
    return f"{value:.3%}"


def _localise(features, market):
    """Show money-valued feature names in the stock's own currency (MACD (MYR) for Bursa stocks)."""
    from src.dashboard_charts import _name
    return [{**item, "name": item["name"].replace("(USD)", f"({market.currency})"),
             **({"value": _name(item["value"])} if item["feature"] == "Ticker" else {})} for item in features]


PLAIN_DRIVER_NAMES = {
    "return_1d": "Latest daily change",
    "price_range": "Daily price swing",
    "volume_change": "Trading volume change",
    "sma5_distance": "Price vs 5-day average",
    "sma20_distance": "Price vs 20-day average",
    "momentum_5d": "5-day momentum",
    "volatility_10d": "Recent volatility",
    "rsi14": "RSI (14)",
    "macd": "MACD trend",
}


def _snapshot(result):
    """The exact input the explanation cache is keyed on (both revisions and forecast dates)."""
    snapshot = {key: result[key] for key in (
        "ticker", "input_date", "target_date", "model_version", "model_revision",
        "monitoring_revision", "explanation_input", "probabilities",
    )}
    snapshot["status"] = "available"  # Freshness is displayed separately below.
    return snapshot


def top_drivers(result, count=3):
    """The strongest drivers of this forecast as (plain name, pushes_up) pairs; [] when unavailable.

    pushes_up is True when the factor moved the model toward Bullish, False toward Bearish.
    The stock-identity group is left out: it says which stock it is, not what the market did.
    """
    if result.get("status") not in ("available", "historical"):
        return []
    try:
        output = _explanation(ex.canonical(ex.source_reference()), ex.canonical(_snapshot(result)))
        features = [f for f in output["features"] if f["feature"] != "Ticker"]
        features.sort(key=lambda f: (-abs(f["contribution"]), f["feature"]))
        return [(PLAIN_DRIVER_NAMES.get(f["feature"], f["name"]), f["contribution"] >= 0) for f in features[:count]]
    except Exception:  # noqa: BLE001 - the card must still show the forecast without drivers
        return []


def top_driver_text(result, count=3):
    """'5-day momentum ↑ · MACD trend ↓ · ...' for the forecast card, or '' when unavailable."""
    return " · ".join(f"{name} {'↑' if up else '↓'}" for name, up in top_drivers(result, count))


def render_explanation(result):
    with st.expander("Why this prediction?", expanded=False):
        if result.get("status") == "unavailable":
            st.info("An explanation is unavailable because no valid daily prediction is available.")
            return
        try:
            reference_json = ex.canonical(ex.source_reference())
            # The cache includes the exact input, both revisions and forecast dates.
            output = _explanation(reference_json, ex.canonical(_snapshot(result)))
            from src import markets
            from src.dashboard_charts import _name
            market = markets.market_for(result["ticker"])
            output = {**output, "features": _localise(output["features"], market)}
            st.caption(f"{_name(result['ticker'])} · Input {result['input_date']} → Target {result['target_date']} "
                       f"· {result['model_version']}")
            if result.get("status") == "historical" or result.get("is_stale"):
                st.warning("This explains the historical/outdated prediction shown above.")
            st.write("Green contributions push the model toward **Bullish**; red contributions "
                     "push it toward **Bearish**, relative to the training-background baseline.")
            shown = ex.top_features(output["features"])
            figure = go.Figure(go.Bar(
                x=[item["contribution"] for item in shown],
                y=[item["name"] for item in shown], orientation="h",
                marker_color=[PALETTE["bar_up"] if item["contribution"] >= 0 else PALETTE["bar_down"] for item in shown],
                customdata=[format_value(item, market) for item in shown],
                hovertemplate="%{y}<br>Input: %{customdata}<br>Contribution: %{x:.6f} log-odds<extra></extra>",
            ))
            figure.update_layout(template="plotly_white", height=380,
                                 margin=dict(l=10, r=10, t=15, b=50),
                                 xaxis_title="Contribution to Bullish log-odds",
                                 yaxis=dict(autorange="reversed"), showlegend=False)
            figure.add_vline(x=0, line_color=PALETTE["muted"], line_width=1)
            described = "; ".join(f"{item['name']} {'toward Bullish' if item['contribution'] >= 0 else 'toward Bearish'}"
                                  for item in shown)
            st.plotly_chart(figure, width="stretch", key=f"shap_{result['ticker']}",
                            alt=f"Bar chart of the largest SHAP contributions for {_name(result['ticker'])}: {described}.")
            st.caption("Contributions use log-odds, not percentages. Positive contributions do not "
                       "necessarily make the final prediction Bullish; the baseline and all contributions count.")
            strongest = sorted(output["features"], key=lambda f: -abs(f["contribution"]))
            for sign, direction in ((1, "Bullish"), (-1, "Bearish")):
                items = [f for f in strongest if sign * f["contribution"] > 0]
                if items:
                    item = items[0]
                    st.write(f"Strongest push toward {direction}: **{item['name']}** "
                             f"(input {format_value(item, market)}).")
            st.caption(f"Baseline {output['base_value']:.6f} + contributions "
                       f"{output['score'] - output['base_value']:+.6f} = "
                       f"{output['score']:.6f} Bullish log-odds. "
                       f"Corresponding model P(Bullish): {output['bullish_probability']:.2%}.")
            st.dataframe(pd.DataFrame([{
                "Feature": f["name"], "Input value": format_value(f, market),
                "Contribution (log-odds)": f["contribution"],
            } for f in output["features"]]), hide_index=True, width="stretch")
            st.caption("These are explanations of the model, not causes of market movements. "
                       "The method uses independent feature masking; correlated indicators can receive "
                       "different credit under other SHAP assumptions. It does not improve the model's "
                       "near-chance research performance or guarantee correctness.")
        except Exception as error:
            # Explanation-only failures must not remove the existing daily prediction.
            st.warning(f"Explanation unavailable: {type(error).__name__}: {error}")
