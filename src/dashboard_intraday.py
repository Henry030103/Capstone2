"""Regular-session intraday monitoring, isolated from daily model inference.

Only the active Intraday tab registers this fragment. Timer reruns redraw this
section, not the market summary, daily charts or saved-model prediction panel.
"""

from __future__ import annotations

from html import escape

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from config.intraday import INTERVAL, REFRESH_SECONDS
from src import intraday, markets
from src.dashboard_theme import PALETTE, big_value


TIMEZONES = ("America/New_York", "Asia/Kuala_Lumpur", "UTC")


def _timezones(ticker: str) -> tuple[str, ...]:
    """The stock's own exchange time zone is listed (and selected) first."""
    own = markets.market_for(ticker).timezone
    return (own, *[zone for zone in TIMEZONES if zone != own])


def _name(ticker: str) -> str:
    from src.dashboard_charts import _name as display_name
    return display_name(ticker)
RANGES = ("Latest session", "Last five available sessions")


def _time_text(value: object, display_timezone: str) -> str:
    if value is None or str(value) in {"", "None", "NaT"}:
        return "Not available"
    stamp = pd.Timestamp(value)
    if stamp.tzinfo is None or pd.isna(stamp):
        return "Unavailable (timestamp has no timezone)"
    return stamp.tz_convert(display_timezone).strftime("%Y-%m-%d %H:%M:%S %Z (%z)")


def selected_intraday_rows(frame: pd.DataFrame, ticker: str, display_range: str) -> pd.DataFrame:
    """Filter saved regular sessions without inventing bars or borrowing stocks."""
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return pd.DataFrame()
    required = {"Ticker", "Timestamp", "BarEnd", "SessionDate", "IsComplete", "Open", "High", "Low", "Close", "Volume"}
    if not required.issubset(frame.columns):
        raise ValueError("The intraday cache lacks required bar fields.")
    if frame["Ticker"].isna().any() or set(frame["Ticker"].astype(str)) != {ticker}:
        raise ValueError("The intraday response does not belong exclusively to the selected stock.")
    result = frame.copy()
    for column in ("Timestamp", "BarEnd"):
        stamps = pd.to_datetime(result[column], errors="raise")
        if stamps.dt.tz is None:
            raise ValueError("Intraday display timestamps must include a timezone.")
        result[column] = stamps.dt.tz_convert("UTC")
    if result.duplicated(["Ticker", "Timestamp"]).any():
        raise ValueError("The intraday cache contains duplicate bar timestamps.")
    dates = sorted(result["SessionDate"].astype(str).unique())
    keep = dates[-1:] if display_range == "Latest session" else dates[-5:]
    return result.loc[result["SessionDate"].astype(str).isin(keep)].sort_values("Timestamp").reset_index(drop=True)


def intraday_figure(frame: pd.DataFrame, ticker: str, view: str, display_timezone: str) -> go.Figure:
    """Price and volume use the same real observations and selected timezone."""
    timestamps = pd.to_datetime(frame["Timestamp"], utc=True).dt.tz_convert(display_timezone)
    labels = timestamps.dt.strftime("%Y-%m-%d %H:%M %Z (%z)").tolist()
    ends = pd.to_datetime(frame["BarEnd"], utc=True).dt.tz_convert(display_timezone).dt.strftime("%Y-%m-%d %H:%M %Z (%z)")
    complete = frame["IsComplete"].map({True: "Completed interval", False: "Provisional as retrieved"})
    sym, currency, name = markets.market_for(ticker).currency_symbol, markets.market_for(ticker).currency, _name(ticker)
    hover = [f"<b>{escape(name)}</b> · Bar begins {start}<br>Bar ends {end}<br>{status}"
             f"<br>Unadjusted O {sym}{o:,.4f} · H {sym}{h:,.4f} · L {sym}{l:,.4f} · C {sym}{c:,.4f}"
             f"<br>Volume {v:,.0f} shares"
             for start,end,status,o,h,l,c,v in zip(labels,ends,complete,frame["Open"],frame["High"],frame["Low"],frame["Close"],frame["Volume"])]
    figure = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=.045, row_heights=[.74,.26])
    if view == "Candlestick":
        price = go.Candlestick(x=timestamps, open=frame["Open"], high=frame["High"], low=frame["Low"], close=frame["Close"],
                               name=f"{ticker} unadjusted OHLC", hovertext=hover, hoverinfo="text",
                               increasing=dict(line=dict(color=PALETTE["positive"]), fillcolor=PALETTE["positive"]),
                               decreasing=dict(line=dict(color=PALETTE["negative"]), fillcolor=PALETTE["negative"]))
    else:
        # Break a line across absent intervals and overnight gaps. None values
        # belong only to the plotted trace, never to the saved observations.
        line_x, line_y, line_hover = [], [], []
        for i, stamp in enumerate(timestamps):
            if i and stamp - timestamps.iloc[i - 1] > pd.Timedelta(minutes=5):
                line_x.append(None)
                line_y.append(None)
                line_hover.append(None)
            line_x.append(stamp)
            line_y.append(float(frame.iloc[i]["Close"]))
            line_hover.append(hover[i])
        price = go.Scatter(x=line_x, y=line_y, mode="lines", name=f"{ticker} intraday bar close",
                           line=dict(color=PALETTE["accent"], width=2), connectgaps=False,
                           text=line_hover, hovertemplate="%{text}<extra></extra>")
    figure.add_trace(price, row=1,col=1)
    figure.add_trace(go.Bar(x=timestamps,y=frame["Volume"], name="Reported volume",
                            marker=dict(color=PALETTE["accent"],opacity=.45),text=labels,
                            hovertemplate="%{text}<br>Volume %{y:,.0f} shares<extra></extra>"),row=2,col=1)
    provisional = ~frame["IsComplete"].astype(bool)
    if provisional.any():
        figure.add_trace(go.Scatter(x=timestamps.loc[provisional],y=frame.loc[provisional,"Close"],mode="markers",
                                    name="Provisional",marker=dict(color=PALETTE["negative"],size=8,symbol="diamond"),
                                    text=[hover[i] for i in range(len(frame)) if provisional.iloc[i]],
                                    hovertemplate="%{text}<extra></extra>"),row=1,col=1)
    # Keep a user's zoom during polling of the same selected sessions, while
    # clearing old ranges when the view changes. The version bump also clears
    # zoom retained by earlier charts that did not explicitly include zero.
    session_view = ",".join(sorted(frame["SessionDate"].astype(str).unique()))
    revision = f"intraday-volume-zero-v2:{ticker}:{view}:{display_timezone}:{session_view}"
    figure.update_layout(template="plotly_white",paper_bgcolor=PALETTE["chart"],plot_bgcolor=PALETTE["chart"],
                         font=dict(family="Arial, sans-serif",size=12,color=PALETTE["text"]),height=480,
                         margin=dict(l=12,r=16,t=36,b=35),showlegend=False,hovermode="x",dragmode="zoom",
                         title=dict(text=f"{escape(name)} · Intraday price and volume",font=dict(size=14)),
                         xaxis_rangeslider_visible=False,uirevision=revision)
    figure.update_yaxes(title_text=f"Unadjusted {currency}",row=1,col=1,gridcolor=PALETTE["border"])
    figure.update_yaxes(title_text="Shares",row=2,col=1,gridcolor=PALETTE["border"],
                       type="linear",rangemode="tozero",autorange=True,fixedrange=False)
    figure.update_xaxes(showgrid=False,title_text=f"Bar beginning · {display_timezone}",row=2,col=1)
    return figure


def _active_selected_ticker(ticker: str) -> bool:
    """Reject queued timers from a hidden tab or an earlier stock selection."""
    return st.session_state.get("market_tabs") == "Intraday" and st.session_state.get("selected_stock", ticker) == ticker


def _pause(ticker: str) -> None:
    st.session_state[f"intraday_auto_{ticker}"] = False


def _render_result(result: dict, ticker: str, display_range: str, view: str, display_timezone: str) -> None:
    market = markets.market_for(ticker)
    metadata = result.get("metadata", {}) or {}
    session = result.get("session", {}) or {}
    freshness = result.get("freshness", {}) or {}
    frame = selected_intraday_rows(result.get("frame", pd.DataFrame()),ticker,display_range)
    status = result.get("status", "unavailable")
    message = str(result.get("message", "No intraday request has been made."))
    if status in {"failed", "error", "rate_limited"}:
        st.warning(message)
        if not frame.empty:
            st.caption("Showing the last valid cached intraday observations; this request did not replace them.")
    elif status in {"unavailable", "invalid"} or frame.empty:
        st.info(message)
    elif status in {"cooldown", "busy", "backoff", "closed"}:
        st.caption(message)
    elif result.get("requested"):
        st.caption(message)
    is_open = bool(session.get("is_open", False))
    session_status = ("open" if is_open else "closed") if "is_open" in session else "status unavailable"
    st.write(f"**Regular session {session_status}** · Session date: **{session.get('session_date', 'Not available')}**")
    if "is_open" in session and not is_open:
        st.caption("Most recent available regular session · Completed historical session. Closed-market suppression prevents repeated unchanged downloads.")
    provider_label = metadata.get("provider_label") or metadata.get("provider", "Yahoo Finance via yfinance")
    st.caption(f"Provider: {provider_label} · Bar interval: {metadata.get('interval', INTERVAL)} · {metadata.get('feed_delay', 'Delay not verified')}")
    st.caption(f"Display timezone: {display_timezone} · Last successful retrieval: {_time_text(metadata.get('retrieved_at_utc'),display_timezone)}")
    eligible = result.get("next_eligible_refresh_at_utc")
    st.caption(f"Next eligible refresh: {_time_text(eligible,display_timezone) if eligible else 'Provider/session policy determines the next request'} · Provider request this cycle: {'yes' if result.get('requested') else 'no'}")
    if session.get("in_break"):
        st.info("Bursa Malaysia lunch break (12:30–2:30 pm Malaysia time). Trading resumes at 2:30 pm.")
    if freshness.get("status") == "stale":
        st.warning(str(freshness.get("message", "The latest intraday observation is stale for the current regular session.")))
    elif freshness.get("message") and freshness.get("status") != "break":   # the lunch-break notice is shown above
        st.caption(str(freshness["message"]))
    if frame.empty:
        st.info("Intraday data unavailable. Use Refresh intraday or enable auto-refresh to request the selected stock.")
        return
    latest = frame.iloc[-1]
    columns = st.columns([1,2],gap="medium",wrap=True)
    with columns[0]:
        st.caption("LATEST AVAILABLE INTRADAY BAR CLOSE")
        big_value(market.money(float(latest['Close']), 4))
    with columns[1]:
        st.write(f"Bar beginning: **{_time_text(latest['Timestamp'],display_timezone)}**")
        st.caption(f"Bar end: {_time_text(latest['BarEnd'],display_timezone)} · {'Completed interval' if bool(latest['IsComplete']) else 'Provisional as retrieved'}")
    st.caption("This is the close reported for a five-minute bar, not a current executable quote. Exact feed delay is not verified.")
    if not bool(latest["IsComplete"]):
        st.warning("The latest bar was retrieved before its interval ended and is provisional; cached values may omit later revisions. It is never a daily model input.")
    st.plotly_chart(intraday_figure(frame,ticker,view,display_timezone),width="stretch",theme=None,
                    key=f"intraday_chart_{ticker}",alt=f"{ticker} regular-session intraday {view.lower()} price and aligned volume, timestamps in {display_timezone}.",
                    config={"displaylogo":False,"responsive":True,"scrollZoom":True,
                            "displayModeBar":True,"doubleClick":"reset"})
    st.caption("Double-click the chart or choose Reset axes to restore the full price/volume view, including zero shares.")
    basis = metadata.get("price_basis", "provider_unadjusted")
    basis_label = f"Provider unadjusted OHLC · {market.currency}" if basis == "provider_unadjusted" else str(basis)
    st.caption(f"{len(frame):,} actual bars · {frame['SessionDate'].nunique()} available regular session(s) · {basis_label}")
    st.caption("Intraday prices use a separate unadjusted basis from the adjusted daily charts.")
    reference = result.get("previous_close") or {}
    if reference.get("available"):
        st.write(
            f"Change from the previous regular session's final five-minute bar close "
            f"({reference['session_date']}): **{float(reference['change']):+,.4f} {market.currency} "
            f"({float(reference['percent']):+.2f}%)**"
        )
        st.caption("The reference uses the same intraday provider and price basis. A final five-minute bar close is not the official exchange closing-auction price.")
    else:
        reason = reference.get("reason", "A same-basis, correctly dated final regular-session bar has not been verified.")
        st.caption(f"Previous-session change unavailable. {reason} No adjusted daily close is substituted.")
    quality = metadata.get("quality",{}) or {}
    gaps = quality.get("gaps", [])
    if gaps:
        missing_count = sum(int(item.get("missing_elapsed_bar_count", 0)) for item in gaps)
        st.caption(f"Coverage note: {missing_count:,} elapsed five-minute interval(s) are absent across {len(gaps)} session(s). Provider coverage or absent trades can cause gaps; no missing prices or candles were filled.")
    if quality.get("excluded_rows"):
        st.caption(f"Validation excluded {int(quality['excluded_rows']):,} invalid/out-of-session response row(s); see intraday data details.")
    if quality.get("duplicate_revisions"):
        st.caption(f"Duplicate timestamp revisions resolved: {int(quality['duplicate_revisions']):,}; each candle appears once.")
    if quality.get("warnings"):
        for warning in list(quality["warnings"])[:6]:
            st.caption(f"Data note: {warning}")
    with st.expander("Intraday data details"):
        st.json({name: quality[name] for name in ("gaps", "exclusion_reasons", "duplicate_revisions", "original_timestamp_ordered", "completeness_basis") if name in quality},expanded=False)


def render_intraday(ticker: str, company: str) -> None:
    """Controls live outside the fragment so Pause triggers an immediate rerun."""
    st.subheader(f"Intraday · {company} ({_name(ticker)})")
    st.caption("Intraday updates do not update the daily prediction model’s inputs.")
    hours = (" · Bursa hours 9:00 am–12:30 pm and 2:30–5:00 pm Malaysia time" if markets.is_bursa(ticker)
             else "")
    st.caption(f"Five-minute bars · Eligible refresh every {REFRESH_SECONDS} seconds · Delay not verified · "
               f"Regular sessions only{hours}")
    controls = st.columns([1,1,1],gap="medium",wrap=True)
    with controls[0]:
        display_range = st.segmented_control("Intraday range",RANGES,default=RANGES[0],key=f"intraday_range_{ticker}",persist_state="session")
    with controls[1]:
        view = st.segmented_control("Intraday chart",("Line","Candlestick"),default="Line",key=f"intraday_view_{ticker}",persist_state="session")
    with controls[2]:
        display_timezone = st.selectbox("Intraday display timezone",_timezones(ticker),key=f"intraday_timezone_{ticker}",persist_state="session")
    auto = st.toggle("Auto-refresh intraday",value=False,key=f"intraday_auto_{ticker}",persist_state="session",
                     help="Only this selected stock polls while Intraday is active. Switch off or press Pause to stop future polling; an in-flight bounded request may finish.")
    st.button("Pause intraday auto-refresh",key=f"intraday_pause_{ticker}",disabled=not auto,on_click=_pause,args=(ticker,))
    st.caption("Auto-refresh enabled for this stock while Intraday is active." if auto else "Auto-refresh paused · Manual requests only.")

    @st.fragment(run_every=REFRESH_SECONDS if auto else None,key=f"intraday-monitor-{ticker}")
    def monitor() -> None:
        if not _active_selected_ticker(ticker):
            return
        manual = st.button("Refresh intraday",key=f"intraday_refresh_{ticker}",type="primary",
                           help="Request only the selected stock's recent regular-session five-minute bars. Provider cooldowns still apply.")
        try:
            if manual or (auto and st.session_state.get(f"intraday_auto_{ticker}", False)):
                result = intraday.refresh_intraday(ticker,automatic=not manual)
            else:
                result = intraday.get_intraday(ticker)
            if not _active_selected_ticker(ticker):
                return
            returned_ticker = result.get("ticker",(result.get("metadata") or {}).get("ticker",ticker))
            if returned_ticker != ticker:
                raise ValueError("An intraday response from an earlier stock selection was withheld.")
            _render_result(result,ticker,display_range or RANGES[0],view or "Line",display_timezone)
        except (OSError,ValueError,KeyError,TypeError,RuntimeError) as error:
            st.error(f"Intraday data unavailable: {error}")
            st.caption("Daily monitoring and the saved daily prediction are unchanged.")
    monitor()
