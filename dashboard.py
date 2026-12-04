"""Dash dashboard of popular Wikipedia pages: live edits and recent pageviews.

Usage:
    python dashboard.py              # http://127.0.0.1:8050
    python dashboard.py --port 8080

Everything is downloaded from Wikimedia while it runs; the local database is
not used and ingest.py doesn't need to be running.
- Live section: the edit stream, read in the background (live.py), updates every 5s.
- Most viewed section: pageview counts (pageviews.py). Wikimedia publishes these
  hourly, a few hours late, so there is no live pageview data. The hourly view downloads a ~45 MB file
the first time each hour, so it takes about 10 seconds to appear.
"""
import argparse
from datetime import datetime

import plotly.graph_objects as go
from dash import Dash, Input, Output, State, ctx, dcc, html

import live
import pageviews

TOP_N = 25
MAX_LABEL = 38
LIVE_WINDOWS = [{"label": "5 min", "value": 300}, {"label": "15 min", "value": 900},
                {"label": "1 hour", "value": 3600}]
LIVE_TOP = 15
LIVE = live.LiveEdits({f"{code}wiki" for code in pageviews.WIKIS})
PERIODS = [{"label": "Past hour", "value": "hour"}, {"label": "Past day", "value": "day"}]

BLUE = "#2a78d6"
BLUE_DARK = "#184f95"
BLUE_WASH = "rgba(42, 120, 214, 0.10)"
GRID = "#e8e7e3"
TEXT = "#0b0b0b"
MUTED = "#77766f"
FONT = '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", sans-serif'

CSS = """
body { margin: 0; background: #f4f3f0; color: #0b0b0b; font: 14px/1.45 %(font)s; font-variant-numeric: tabular-nums; }
.wrap { max-width: 1180px; margin: 0 auto; padding: 24px 16px 48px; }
header { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 8px 16px; margin-bottom: 16px; }
h1 { font-size: 20px; font-weight: 600; margin: 0; letter-spacing: -0.01em; }
h2 { font-size: 15px; font-weight: 600; margin: 0; overflow-wrap: anywhere; }
.status { color: #52514e; font-size: 13px; }
.section-head { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 18px; margin: 28px 0 12px; }
.section-head h2 { font-size: 17px; margin-right: 4px; }
.pill { display: inline-flex; align-items: center; gap: 7px; font-size: 13px; color: #52514e; }
.dot { width: 8px; height: 8px; border-radius: 50%%; background: #b26b00; }
.pill.live .dot { background: #1a9a52; box-shadow: 0 0 0 3px rgba(26,154,82,.2); }
.filters { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 18px; margin-bottom: 16px; }
.seg { display: inline-flex; background: #f0efec; border: 1px solid #e2e1dc; border-radius: 8px; padding: 2px; }
.seg label { padding: 5px 12px; border-radius: 6px; cursor: pointer; font-size: 13px; color: #52514e; }
.seg input { display: none; }
.seg label:has(input:checked) { background: #fcfcfb; color: #0b0b0b; font-weight: 600; box-shadow: 0 1px 2px rgba(0,0,0,.08); }
.wiki-select { width: 180px; font-size: 13px; }
.checks { font-size: 13px; color: #52514e; }
.checks label { display: inline-flex; align-items: center; gap: 6px; cursor: pointer; }
.checks input { margin: 0; accent-color: #2a78d6; }
.error { background: #fcfcfb; border: 1px solid #e2e1dc; border-left: 3px solid #c0362c; border-radius: 8px;
         padding: 10px 14px; margin-bottom: 16px; color: #52514e; font-size: 13px; }
.kpis { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin-bottom: 16px; }
.tile, .card { background: #fcfcfb; border: 1px solid #e2e1dc; border-radius: 10px; }
.tile { padding: 14px 16px; min-width: 0; }
.tile .label { color: #52514e; font-size: 13px; }
.tile .value { font-size: 26px; font-weight: 600; letter-spacing: -0.02em; margin-top: 2px;
               white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tile .sub { color: #77766f; font-size: 12px; margin-top: 2px; min-height: 17px; }
.grid { display: grid; grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr); gap: 16px; align-items: start; margin-bottom: 16px; }
.card { padding: 16px; min-width: 0; }
.hint { color: #77766f; font-size: 12px; margin: 2px 0 8px; }
table { width: 100%%; border-collapse: collapse; font-size: 13px; }
th { text-align: left; color: #77766f; font-weight: 500; font-size: 12px; padding: 6px 8px; border-bottom: 1px solid #e2e1dc; }
td { padding: 6px 8px; border-bottom: 1px solid #f0efec; }
td.num, th.num { text-align: right; }
td a { color: #0b0b0b; text-decoration: none; } td a:hover { text-decoration: underline; }
.table-wrap { overflow-x: auto; }
@media (max-width: 860px) { .grid { grid-template-columns: minmax(0, 1fr); } .kpis { grid-template-columns: minmax(0, 1fr); } }
""" % {"font": FONT}


def fmt(n):
    # 1234567 -> 1.2M. Life's too short to count digits.
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 10_000:
        return f"{n / 1000:.0f}K" if n >= 100_000 else f"{n / 1000:.1f}K"
    return f"{n:,}"


def pretty(title):
    return title.replace("_", " ")


def short(title):
    t = pretty(title)
    return t if len(t) <= MAX_LABEL else t[: MAX_LABEL - 1] + "…"


def period_text(start, end, period):
    """'Nov 19, 07:00–08:00 UTC (08:00–09:00 your time)' or 'Nov 18 (UTC)'."""
    if period == "day":
        return f"{start:%a %b} {start.day} (UTC)"
    local_s, local_e = start.astimezone(), end.astimezone()
    return f"{start:%b} {start.day}, {start:%H:%M}–{end:%H:%M} UTC ({local_s:%H:%M}–{local_e:%H:%M} local)"


def base_layout(height):
    return dict(
        height=height,
        margin=dict(l=8, r=24, t=4, b=28),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, size=12, color=MUTED),
        hoverlabel=dict(bgcolor="#fcfcfb", bordercolor="#e2e1dc", font=dict(family=FONT, color=TEXT)),
        showlegend=False,
    )


def empty_figure(message, height=200):
    fig = go.Figure()
    fig.update_layout(**base_layout(height))
    fig.add_annotation(text=message, showarrow=False, font=dict(color=MUTED, size=13))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


def bar_figure(pages, selected):
    if not pages:
        return empty_figure("No pages")
    pages = list(reversed(pages))  # plotly buries bars bottom up. We stopped asking why.
    fig = go.Figure()
    fig.add_bar(
        x=[p["views"] for p in pages],
        y=[short(p["title"]) for p in pages],
        orientation="h",
        marker=dict(color=[BLUE_DARK if p["title"] == selected else BLUE for p in pages],
                    cornerradius=4, line=dict(width=0)),
        text=[fmt(p["views"]) for p in pages],
        textposition="outside",
        textfont=dict(color=TEXT, size=12),
        cliponaxis=False,
        customdata=[p["title"] for p in pages],
        hovertext=[pretty(p["title"]) for p in pages],
        hovertemplate="<b>%{hovertext}</b><br>%{x:,} views<extra></extra>",
    )
    fig.update_layout(**base_layout(26 * len(pages) + 50), bargap=0.35)
    fig.update_xaxes(showgrid=True, gridcolor=GRID, zeroline=False, rangemode="tozero")
    fig.update_yaxes(tickfont=dict(color=TEXT, size=12), automargin=True, ticksuffix="  ")
    return fig


def live_bar_figure(pages, wiki):
    if not pages:
        return empty_figure("No edits yet in this window")
    pages = list(reversed(pages))
    fig = go.Figure()
    fig.add_bar(
        x=[p["edits"] for p in pages],
        y=[short(p["title"]) for p in pages],
        orientation="h",
        marker=dict(color=BLUE, cornerradius=4, line=dict(width=0)),
        text=[p["edits"] for p in pages],
        textposition="outside",
        textfont=dict(color=TEXT, size=12),
        cliponaxis=False,
        customdata=[pageviews.page_url(wiki, p["title"].replace(" ", "_")) for p in pages],
        hovertext=[p["title"] for p in pages],
        hovertemplate="<b>%{hovertext}</b><br>%{x:,} edits<extra></extra>",
    )
    fig.update_layout(**base_layout(26 * len(pages) + 50), bargap=0.35, uirevision="live")
    fig.update_xaxes(showgrid=True, gridcolor=GRID, zeroline=False, rangemode="tozero", dtick=None)
    fig.update_yaxes(tickfont=dict(color=TEXT, size=12), automargin=True, ticksuffix="  ")
    return fig


def live_rate_figure(per_minute, now):
    n = len(per_minute)
    xs = [datetime.fromtimestamp(now - (n - 1 - i) * 60) for i in range(n)]
    fig = go.Figure()
    fig.add_scatter(
        x=xs, y=per_minute, mode="lines", fill="tozeroy", fillcolor=BLUE_WASH,
        line=dict(color=BLUE, width=2),
        hovertemplate="<b>%{y:,}</b> edits<br>%{x|%H:%M}<extra></extra>",
    )
    fig.update_layout(**base_layout(300), hovermode="x", uirevision="live")
    fig.update_xaxes(showgrid=False, showline=True, linecolor=GRID, tickformat="%H:%M",
                     showspikes=True, spikemode="across", spikethickness=1, spikecolor=MUTED, spikedash="solid")
    fig.update_yaxes(showgrid=True, gridcolor=GRID, zeroline=False, rangemode="tozero")
    return fig


def history_figure(points):
    if not points:
        return empty_figure("No daily history for this page", 300)
    fig = go.Figure()
    fig.add_scatter(
        x=[t for t, _ in points], y=[v for _, v in points], mode="lines+markers",
        fill="tozeroy", fillcolor=BLUE_WASH,
        line=dict(color=BLUE, width=2), marker=dict(size=6, color=BLUE, line=dict(color="#fcfcfb", width=2)),
        hovertemplate="<b>%{y:,}</b> views<br>%{x|%a %b %-d}<extra></extra>",
    )
    fig.update_layout(**base_layout(300), hovermode="x")
    fig.update_xaxes(showgrid=False, showline=True, linecolor=GRID, tickformat="%b %-d",
                     showspikes=True, spikemode="across", spikethickness=1, spikecolor=MUTED, spikedash="solid")
    fig.update_yaxes(showgrid=True, gridcolor=GRID, zeroline=False, rangemode="tozero")
    return fig


def tile(label, value_id, sub_id):
    return html.Div(className="tile", children=[
        html.Div(label, className="label"),
        html.Div("–", id=value_id, className="value"),
        html.Div(id=sub_id, className="sub"),
    ])


app = Dash(__name__, title="Wiki Pageviews Dashboard", update_title=None)
app.index_string = app.index_string.replace("{%css%}", "{%css%}<style>" + CSS + "</style>")

app.layout = html.Div(className="wrap", children=[
    html.Header([
        html.H1("Most popular Wikipedia pages"),
        html.Span(id="status", className="status", children="Downloading from Wikimedia…"),
    ]),
    html.Div(className="filters", children=[
        dcc.Dropdown(id="wiki", value="en", clearable=False, className="wiki-select", persistence=True,
                     options=[{"label": f"{label} ({code})", "value": code}
                              for code, (label, _) in pageviews.WIKIS.items()]),
        dcc.Checklist(id="flags", className="checks", persistence=True, value=["articles"],
                      options=[{"label": "Articles only (hide main page, search, etc.)", "value": "articles"}]),
    ]),
    html.Div(id="error"),

    html.Div(className="section-head", children=[
        html.H2("Live: most edited right now"),
        dcc.RadioItems(id="live-window", options=LIVE_WINDOWS, value=900, className="seg", persistence=True),
        dcc.Checklist(id="live-flags", className="checks", persistence=True, value=[],
                      options=[{"label": "Hide bots", "value": "bots"}]),
        html.Span(id="live-status", className="pill", children=[html.Span(className="dot"), "Connecting…"]),
    ]),
    html.Section(className="kpis", children=[
        tile("Edits per minute", "l-rate", "l-rate-sub"),
        tile("Edits in window", "l-total", "l-total-sub"),
        tile("Most edited page", "l-top", "l-top-sub"),
    ]),
    html.Div(className="grid", children=[
        html.Section(className="card", children=[
            html.H2(id="live-top-title"),
            html.P("Counted from Wikipedia's live edit stream. Updates every 5 seconds.", className="hint"),
            dcc.Graph(id="live-bars", figure=empty_figure("Loading…", 300), config={"displayModeBar": False}),
        ]),
        html.Section(className="card", children=[
            html.H2("Edits per minute, last hour"),
            html.P("The rightmost point is the current minute, so it is still filling up.", className="hint"),
            dcc.Graph(id="live-rate", figure=empty_figure("Loading…", 300), config={"displayModeBar": False}),
        ]),
    ]),
    dcc.Interval(id="live-tick", interval=5000),

    html.Div(className="section-head", children=[
        html.H2("Most viewed"),
        dcc.RadioItems(id="period", options=PERIODS, value="day", className="seg", persistence=True),
        html.Span("Pageviews, published by Wikimedia a few hours after the fact", className="status"),
    ]),
    dcc.Loading(type="dot", color=BLUE, delay_show=300, children=[
        html.Section(className="kpis", children=[
            tile("Most viewed page", "k-top", "k-top-sub"),
            tile(f"Views across the top {TOP_N}", "k-total", "k-total-sub"),
            tile("Period", "k-period", "k-period-sub"),
        ]),
        html.Div(className="grid", children=[
            html.Section(className="card", children=[
                html.H2(id="top-title"),
                html.P("Click a bar to see that page's daily views below.", className="hint"),
                dcc.Graph(id="bars", figure=empty_figure("Loading…", 300), config={"displayModeBar": False}),
            ]),
            html.Section(className="card", children=[
                html.H2(id="hist-title"),
                html.P("Daily views, last 30 days", className="hint"),
                dcc.Graph(id="history", figure=empty_figure("Loading…", 300), config={"displayModeBar": False}),
            ]),
        ]),
        html.Section(className="card", children=[
            html.H2("All top pages"),
            html.P("Links open the page on Wikipedia.", className="hint"),
            html.Div(id="table", className="table-wrap"),
        ]),
    ]),
    dcc.Store(id="data"),
    dcc.Store(id="selected"),
    dcc.Interval(id="tick", interval=10 * 60_000),  # has a new hour been born yet?
])


@app.callback(
    Output("live-status", "className"), Output("live-status", "children"),
    Output("l-rate", "children"), Output("l-rate-sub", "children"),
    Output("l-total", "children"), Output("l-total-sub", "children"),
    Output("l-top", "children"), Output("l-top-sub", "children"),
    Output("live-top-title", "children"), Output("live-bars", "figure"), Output("live-rate", "figure"),
    Input("live-tick", "n_intervals"), Input("live-window", "value"), Input("live-flags", "value"),
    Input("wiki", "value"), Input("flags", "value"),
)
def live_update(_tick, seconds, live_flags, wiki, flags):
    LIVE.start()
    wiki, seconds = wiki or "en", seconds or 900
    r = LIVE.top(f"{wiki}wiki", seconds, articles_only="articles" in (flags or []),
                 hide_bots="bots" in (live_flags or []), limit=LIVE_TOP)
    label = next(o["label"] for o in LIVE_WINDOWS if o["value"] == seconds)

    if r["connected"] and r["caught_up"]:
        pill = ("pill live", [html.Span(className="dot"), f"Live · {datetime.fromtimestamp(r['now']):%H:%M:%S}"])
    elif r["connected"]:
        at = f" (now at {datetime.fromtimestamp(r['replay_ts']):%H:%M})" if r.get("replay_ts") else ""
        pill = ("pill", [html.Span(className="dot"), f"Loading the past hour from the stream…{at}"])
    else:
        pill = ("pill", [html.Span(className="dot"), "Reconnecting to the stream…" if r["error"] else "Connecting…"])

    # last 5 full minutes; the current one isn't dead yet
    full = r["per_minute"][-6:-1]
    rate = sum(full) / len(full) if full else 0
    prev = r["per_minute"][-11:-6]
    prev_rate = sum(prev) / len(prev) if prev else 0
    rate_sub = f"last 5 min · {prev_rate:.0f}/min the 5 before" if prev_rate else "average of the last 5 minutes"

    top = r["pages"][0] if r["pages"] else None
    return (
        *pill,
        f"{rate:.0f}", rate_sub,
        fmt(r["total"]), f"last {label}",
        top["title"] if top else "–", f"{top['edits']} edits in the last {label}" if top else "",
        f"Top {len(r['pages'])} most edited, last {label}",
        live_bar_figure(r["pages"], wiki), live_rate_figure(r["per_minute"], r["now"]),
    )


@app.callback(
    Output("data", "data"), Output("error", "children"),
    Input("period", "value"), Input("wiki", "value"), Input("flags", "value"), Input("tick", "n_intervals"),
)
def load(period, wiki, flags, _tick):
    fetch = pageviews.top_hour if period == "hour" else pageviews.top_day
    try:
        d = fetch(wiki or "en", articles_only="articles" in (flags or []), limit=TOP_N)
    except Exception as e:  # network died, or the file isn't born yet
        return None, html.Div(f"Couldn't download pageviews from Wikimedia: {e}", className="error")
    return {"period": period, "wiki": wiki or "en", "start": d["start"].isoformat(),
            "end": d["end"].isoformat(), "pages": d["pages"]}, None


@app.callback(
    Output("selected", "data"),
    Input("bars", "clickData"), Input("data", "data"),
    State("selected", "data"),
)
def select_page(click, data, current):
    titles = [p["title"] for p in (data or {}).get("pages", [])]
    if ctx.triggered_id == "bars" and click:
        return click["points"][0]["customdata"]
    return current if current in titles else (titles[0] if titles else None)


@app.callback(
    Output("status", "children"),
    Output("k-top", "children"), Output("k-top-sub", "children"),
    Output("k-total", "children"), Output("k-total-sub", "children"),
    Output("k-period", "children"), Output("k-period-sub", "children"),
    Output("top-title", "children"), Output("bars", "figure"), Output("table", "children"),
    Input("data", "data"), Input("selected", "data"),
)
def render(d, selected):
    if not d:
        blank = empty_figure("No data")
        return "No data", "–", "", "–", "", "–", "", "Top pages", blank, None
    pages, wiki, period = d["pages"], d["wiki"], d["period"]
    start, end = datetime.fromisoformat(d["start"]), datetime.fromisoformat(d["end"])
    total = sum(p["views"] for p in pages)
    top = pages[0] if pages else {"title": "–", "views": 0}

    status = f"Source: Wikimedia · {pageviews.WIKIS[wiki][0]} Wikipedia"
    if period == "hour":
        k_period, k_period_sub = f"{start:%H:%M}–{end:%H:%M} UTC", "Newest hour Wikimedia has published (a few hours behind)"
    else:
        k_period, k_period_sub = f"{start:%b} {start.day}", "Latest full day, UTC midnight to midnight"

    rows = [html.Tr([
        html.Td(i + 1, className="num"),
        html.Td(html.A(pretty(p["title"]), href=pageviews.page_url(wiki, p["title"]), target="_blank", rel="noopener")),
        html.Td(f"{p['views']:,}", className="num"),
        html.Td(f"{p['views'] / total * 100:.1f}%" if total else "–", className="num"),
    ]) for i, p in enumerate(pages)]
    table = html.Table([
        html.Thead(html.Tr([html.Th("#", className="num"), html.Th("Page"),
                            html.Th("Views", className="num"), html.Th(f"Share of top {TOP_N}", className="num")])),
        html.Tbody(rows),
    ])

    return (
        status,
        pretty(top["title"]), f"{top['views']:,} views",
        fmt(total), f"#1 has {top['views'] / total * 100:.0f}% of them" if total else "",
        k_period, k_period_sub,
        f"Top {len(pages)} pages, {period_text(start, end, period)}",
        bar_figure(pages, selected), table,
    )


@app.callback(
    Output("hist-title", "children"), Output("history", "figure"),
    Input("selected", "data"), State("data", "data"),
)
def history(title, d):
    if not title or not d:
        return "Page history", empty_figure("Pick a page", 300)
    try:
        points = pageviews.page_history(d["wiki"], title)
    except Exception as e:
        return pretty(title), empty_figure(f"Couldn't load history: {e}", 300)
    return pretty(title), history_figure(points)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=8050)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--debug", action="store_true", help="Dash dev mode with hot reload")
    a = p.parse_args()
    LIVE.start()
    app.run(host=a.host, port=a.port, debug=a.debug)
