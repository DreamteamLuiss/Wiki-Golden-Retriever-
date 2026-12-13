"""Explorable explanation: who is writing Wikipedia, and is it what readers read?

Usage:
    python story.py              # http://127.0.0.1:8050

Reads the files in data/ made by prepare.py (one day of edits, coordinates
and pageviews). Part 4 adds the same readers-vs-editors comparison live,
reusing the edit stream from dashboard.py / live.py.
"""
import argparse
import csv
import gzip
import threading
import time
from collections import defaultdict
from datetime import date
from pathlib import Path

import plotly.graph_objects as go
from datetime import datetime

from dash import Dash, Input, Output, State, ctx, dcc, html
from dash.exceptions import PreventUpdate

import dashboard as live_dash
import pageviews
from dashboard import (BLUE, FONT, GRID, MUTED, TEXT, base_layout, empty_figure, fmt, history_figure, pretty,
                       short)

DATA = Path(__file__).parent / "data"
HUMAN = BLUE          # slot 1: the living
BOT = "#f47230"       # slot 2: the machines (colour-blind safe next to blue)
BOTH = "#00b894"      # slot 3: pages in both top lists, never mistaken for humans
FADED = "#c9c8c2"
TOP_LIST = 10
OVERLAP_N = 100


# ------------------------------------------------------------------ data

def read_csv(name, folder=DATA):
    """Rows of a data file; archived days are stored compressed (.csv.gz)."""
    path = folder / name
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return list(csv.DictReader(f))
    gz = folder / (name + ".gz")
    if gz.exists():
        with gzip.open(gz, "rt", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    return []


def load(folder=DATA):
    def read(name):
        return read_csv(name, folder)
    d = {"meta": {r["key"]: r["value"] for r in read("meta.csv")}}
    d["summary"] = {r["wiki"]: {k: int(v) for k, v in r.items() if k != "wiki"} for r in read("wiki_summary.csv")}
    d["hourly"] = defaultdict(lambda: [[0] * 24, [0] * 24])  # wiki -> [human[24], bot[24]]
    for r in read("hourly.csv"):
        h = int(r["hour_utc"])
        d["hourly"][r["wiki"]][0][h] = int(r["human_edits"])
        d["hourly"][r["wiki"]][1][h] = int(r["bot_edits"])
    d["pages"] = defaultdict(dict)  # wiki -> title -> (edits, bot_edits)
    for r in read("page_edits.csv"):
        d["pages"][r["wiki"]][r["title"]] = (int(r["edits"]), int(r["bot_edits"]))
    d["geo"] = defaultdict(dict)  # wiki -> title -> (lat, lon)
    for r in read("geo_pages.csv"):
        d["geo"][r["wiki"]][r["title"]] = (float(r["lat"]), float(r["lon"]))
    d["geo_edits"] = defaultdict(list)  # wiki -> [(title, hour, bot, edits)]
    for r in read("geo_edits.csv"):
        d["geo_edits"][r["wiki"]].append((r["title"], int(r["hour_utc"]), r["bot"] == "1", int(r["edits"])))
    d["top_viewed"] = defaultdict(list)  # wiki -> [(title, views)] in rank order
    for r in read("top_viewed.csv"):
        d["top_viewed"][r["wiki"]].append((r["title"], int(r["views"])))
    d["views"] = defaultdict(dict)  # wiki -> title -> views (top 1000 + heavily edited pages)
    for w, rows in d["top_viewed"].items():
        d["views"][w].update(rows)
    for r in read("edited_views.csv"):
        d["views"][r["wiki"]][r["title"]] = int(r["views"])
    return d


def load_days():
    """The days in the rolling archive (data/days/), keyed by ISO date; the page opens on the newest.

    Without an archive (a fresh copy before the first nightly run) the day prepared in data/ is used.
    """
    days = {}
    for folder in sorted((DATA / "days").glob("????-??-??")):
        has_views = (folder / "top_viewed.csv").exists() or (folder / "top_viewed.csv.gz").exists()
        if folder.name not in days and has_views and (folder / "meta.csv").exists():
            days[folder.name] = load(folder)
    if not days:
        single = load(DATA)
        if single["meta"].get("day") and single["summary"]:
            days[single["meta"]["day"]] = single
    return days, (max(days) if days else None)


DAYS, DEFAULT_DAY = load_days()
_current = threading.local()


class _Day:
    """`D[...]` is the data of the day the current callback is drawing (see use()), the newest day by default."""
    def __getitem__(self, key):
        data = getattr(_current, "data", None) or DAYS.get(DEFAULT_DAY) or {"meta": {}, "summary": {}}
        return data[key]


def use(day):
    """Point D at `day` for the rest of this callback (each request runs in its own thread)."""
    _current.data = DAYS.get(day) or DAYS.get(DEFAULT_DAY)


D = _Day()
WIKIS = sorted(D["summary"], key=lambda w: -D["summary"][w]["edits"])
DEFAULT_WIKI = "enwiki" if "enwiki" in WIKIS else (WIKIS[0] if WIKIS else None)


def lang_name(wiki):
    code = wiki.removesuffix("wiki")
    return pageviews.WIKIS.get(code, (code,))[0]


def day_text():
    day = D["meta"].get("day")
    if not day:
        return "no data yet"
    d = date.fromisoformat(day)
    return f"{d:%A} {d.day} {d:%B %Y}"


def pct(a, b):
    return a / b * 100 if b else 0.0


def bot_share(wiki):
    s = D["summary"][wiki]
    return pct(s["bot_edits"], s["edits"])


# ------------------------------------------------------------------ figures

def legend():
    return dict(showlegend=True, legend=dict(orientation="h", x=0, y=1.08, xanchor="left", yanchor="bottom",
                                             font=dict(color=TEXT, size=12), bgcolor="rgba(0,0,0,0)"))


def share_figure(selected):
    wikis = sorted(WIKIS, key=bot_share)  # plotly stacks bottom up; the biggest share ends on top
    labels = [lang_name(w) for w in wikis]
    bots = [bot_share(w) for w in wikis]
    fig = go.Figure()
    for name, color in (("Humans", HUMAN), ("Bots", BOT)):  # legend keys in full colour
        fig.add_bar(y=[labels[-1]], x=[0], name=name, marker=dict(color=color), orientation="h", hoverinfo="skip")
    fig.add_bar(y=labels, x=[100 - b for b in bots], name="Humans", orientation="h", customdata=wikis, showlegend=False,
                marker=dict(color=[HUMAN if w == selected else "#a9c9ef" for w in wikis], line=dict(width=0)),
                hovertemplate="<b>%{y}</b><br>Humans: %{x:.1f}% of article edits<extra></extra>")
    fig.add_bar(y=labels, x=bots, name="Bots", orientation="h", customdata=wikis, showlegend=False,
                marker=dict(color=[BOT if w == selected else "#f9c2a6" for w in wikis], line=dict(width=0)),
                text=[f"{b:.0f}%" for b in bots], textposition="inside", insidetextanchor="end",
                textfont=dict(color=TEXT, size=12),
                hovertemplate="<b>%{y}</b><br>Bots: %{x:.1f}% of article edits<extra></extra>")
    fig.update_layout(**{**base_layout(34 * len(wikis) + 70), **legend()}, barmode="stack", bargap=0.3,
                      legend_traceorder="normal")
    fig.update_xaxes(range=[0, 100], ticksuffix="%", showgrid=True, gridcolor=GRID, zeroline=False)
    fig.update_yaxes(tickfont=dict(color=TEXT, size=12), automargin=True, ticksuffix="  ",
                     categoryorder="array", categoryarray=labels)
    return fig


def hourly_figure(wiki):
    human, bot = D["hourly"][wiki]
    hours = list(range(24))
    fig = go.Figure()
    for name, ys, color in (("Humans", human, HUMAN), ("Bots", bot, BOT)):
        fig.add_scatter(x=hours, y=ys, name=name, mode="lines+markers", line=dict(color=color, width=2),
                        marker=dict(size=8, color=color, line=dict(color="#fcfcfb", width=2)),
                        hovertemplate=f"<b>{name}</b>: %{{y:,}} edits<br>%{{x}}:00–%{{x}}:59 UTC<extra></extra>")
    fig.update_layout(**{**base_layout(395), **legend()}, hovermode="x unified")
    fig.update_xaxes(tickmode="array", tickvals=list(range(0, 24, 3)),
                     ticktext=[f"{h:02d}:00" for h in range(0, 24, 3)], title=dict(text="Hour of the day (UTC)"),
                     showgrid=False, showline=True, linecolor=GRID)
    fig.update_yaxes(title=dict(text="Article edits per hour"), showgrid=True, gridcolor=GRID,
                     zeroline=False, rangemode="tozero")
    return fig


def map_figure(wiki, who, hours):
    h0, h1 = hours
    per_page = defaultdict(lambda: [0, 0])  # title -> [human, bot]
    for title, hour, is_bot, n in D["geo_edits"][wiki]:
        if h0 <= hour <= h1 and (who == "all" or (who == "bots") == is_bot):
            per_page[title][is_bot] += n
    if not per_page:
        return empty_figure("No edits on articles with coordinates for this selection", 560), 0
    fig = go.Figure()
    groups = (("Article edited mostly by people", HUMAN, lambda h, b: h >= b),
              ("Article edited mostly by bots", BOT, lambda h, b: b > h))
    for name, color, keep in groups:
        rows = [(t, h, b) for t, (h, b) in per_page.items() if keep(h, b) and t in D["geo"][wiki]]
        if not rows:
            continue
        rows.sort(key=lambda r: r[1] + r[2])  # big dots last, on top of the pile
        fig.add_scattermap(
            lat=[D["geo"][wiki][t][0] for t, _, _ in rows], lon=[D["geo"][wiki][t][1] for t, _, _ in rows],
            mode="markers", name=name,
            marker=dict(color=color, opacity=0.75, size=[min(6 + 2.2 * (h + b) ** 0.5, 26) for _, h, b in rows]),
            text=[t for t, _, _ in rows], customdata=[[h, b] for _, h, b in rows],
            hovertemplate="<b>%{text}</b><br>%{customdata[0]} human, %{customdata[1]} bot edits<extra></extra>",
        )
    fig.update_layout(**{**base_layout(560), **legend()})
    fig.update_layout(map=dict(style="carto-positron", zoom=0.6, center=dict(lat=25, lon=10)),
                      margin=dict(l=0, r=0, t=30, b=0), uirevision=wiki)
    return fig, len(per_page)


def clip(title, n=19):
    t = title.replace("_", " ")
    return t if len(t) <= n else t[: n - 1] + "…"


def ranked_figure(rows, in_both, value_label, n=34, height=None):
    if not rows:
        return empty_figure("No data", height or 300)
    rows = list(reversed(rows))
    fig = go.Figure()
    fig.add_bar(x=[v for _, v in rows], y=[clip(t, n) for t, _ in rows], orientation="h",
                marker=dict(color=[BOTH if t in in_both else FADED for t, _ in rows], cornerradius=4, line=dict(width=0)),
                text=[fmt(v) for _, v in rows], textposition="outside", textfont=dict(color=TEXT, size=12),
                cliponaxis=False, hovertext=[t for t, _ in rows], customdata=[t for t, _ in rows],
                hovertemplate=f"<b>%{{hovertext}}</b><br>%{{x:,}} {value_label}<extra></extra>")
    fig.update_layout(**base_layout(height or 28 * len(rows) + 20), bargap=0.35)
    fig.update_layout(margin=dict(l=4, r=40, t=4, b=4))
    fig.update_xaxes(visible=False, rangemode="tozero")  # every bar gets its own toe tag
    fig.update_yaxes(tickfont=dict(color=TEXT, size=12), automargin=True, ticksuffix="  ")
    return fig


def live_split_figure(human, bot, now):
    """Edits per minute over the last hour, humans and bots as two lines."""
    n = len(human)
    xs = [datetime.fromtimestamp(now - (n - 1 - i) * 60) for i in range(n)]
    fig = go.Figure()
    for name, ys, color in (("Humans", human, HUMAN), ("Bots", bot, BOT)):
        fig.add_scatter(x=xs, y=ys, name=name, mode="lines", line=dict(color=color, width=2),
                        hovertemplate=f"<b>{name}</b>: %{{y:,}} edits<extra></extra>")
    fig.update_layout(**{**base_layout(300), **legend()}, hovermode="x unified", uirevision="live")
    fig.update_xaxes(showgrid=False, showline=True, linecolor=GRID, tickformat="%H:%M")
    fig.update_yaxes(showgrid=True, gridcolor=GRID, zeroline=False, rangemode="tozero",
                     title=dict(text="Article edits per minute"))
    return fig


def edits_of(wiki, title, humans_only):
    e, b = D["pages"][wiki].get(title, (0, 0))
    return e - b if humans_only else e


_hourly = {}  # language code -> {"result", "at", "busy", "error"}: latest published hour of pageviews
_hourly_lock = threading.Lock()


def _fetch_hour(code):
    try:
        result, error = pageviews.top_hour(code, True, 200), None
    except Exception as e:
        print(f"[story] hourly pageviews failed: {e}")
        result, error = None, str(e)
    with _hourly_lock:
        st = _hourly[code]
        st.update(busy=False, error=error)
        if result:
            st.update(result=result, at=time.time())


def hourly_views(code):
    """The latest published hour of pageviews, downloaded in the background (the file is ~45 MB).

    Returns (result or None, still downloading?, error). Never blocks the page.
    """
    with _hourly_lock:
        st = _hourly.setdefault(code, {"result": None, "at": 0.0, "busy": False, "error": None})
        if (st["result"] is None or time.time() - st["at"] > 900) and not st["busy"]:
            st["busy"] = True
            threading.Thread(target=_fetch_hour, args=(code,), daemon=True).start()
        return st["result"], st["busy"], st["error"]


def readers_source(wiki, period):
    """What Part 4 compares: a ranked most-read list and edits per page, for the recorded day or the last hour.

    Returns dict(viewed=[(title, views)], views={title: views}, pages={title: (edits, bot_edits)},
    when="that day" / "in the last hour", read_when=..., note=...).
    """
    if period != "hour":
        return {"viewed": D["top_viewed"][wiki], "views": D["views"][wiki], "pages": D["pages"][wiki],
                "when": "that day", "read_when": "that day", "note": ""}
    LIVE = live_dash.LIVE
    LIVE.start()
    r = LIVE.top(wiki, 3600, articles_only=True, limit=None)
    h = LIVE.top(wiki, 3600, articles_only=True, hide_bots=True, limit=None)
    human = {p["title"]: p["edits"] for p in h["pages"]}
    pages = {p["title"]: (p["edits"], p["edits"] - human.get(p["title"], 0)) for p in r["pages"]}
    note = "" if r["caught_up"] else " The live stream is still loading the past hour, so edit counts are still growing."
    hour, busy, error = hourly_views(wiki.removesuffix("wiki"))
    loading = hour is None and busy
    if hour:
        viewed = [(x["title"].replace("_", " "), x["views"]) for x in hour["pages"]]
        read_when = f"{hour['start']:%H:%M}–{hour['end']:%H:%M} UTC"
    else:
        viewed, read_when = [], "loading" if loading else "unavailable"
        if not loading:
            note += " Couldn't reach Wikimedia for hourly pageviews."
    return {"viewed": viewed, "views": dict(viewed), "pages": pages, "when": "in the last hour",
            "read_when": read_when, "note": note, "loading": loading}


def src_edits(src, title, humans_only):
    e, b = src["pages"].get(title, (0, 0))
    return e - b if humans_only else e


def scatter_figure(src, humans_only):
    pts = [(t, v, src_edits(src, t, humans_only), *src["pages"].get(t, (0, 0))) for t, v in src["views"].items()]
    pts = [p for p in pts if p[1] > 0 and p[2] > 0]
    if not pts:
        return empty_figure("No pages with both views and edits yet", 380)
    fig = go.Figure()
    for name, color, keep in (("Mostly humans", HUMAN, lambda e, b: b * 2 <= e),
                              ("Mostly bots", BOT, lambda e, b: b * 2 > e)):
        sel = [p for p in pts if keep(p[3], p[4])]
        if sel:
            fig.add_scatter(x=[p[1] for p in sel], y=[p[2] for p in sel], mode="markers", name=name,
                            marker=dict(color=color, size=8, opacity=0.7, line=dict(color="#fcfcfb", width=1)),
                            text=[p[0] for p in sel],
                            hovertemplate="<b>%{text}</b><br>%{x:,} views · %{y:,} edits<extra></extra>")
    fig.update_layout(**{**base_layout(380), **legend()})
    fig.update_xaxes(type="log", dtick=1, title=dict(text="Views (log scale)"), showgrid=True, gridcolor=GRID)
    fig.update_yaxes(type="log", dtick=1, title=dict(text=("Human edits" if humans_only else "Edits") + " (log scale)"),
                     showgrid=True, gridcolor=GRID, zeroline=False)
    return fig


# ------------------------------------------------------------------ numbers for the text

def overlap(wiki, humans_only, n=OVERLAP_N):
    viewed = [t for t, _ in D["top_viewed"][wiki][:n]]
    edited = sorted(D["pages"][wiki], key=lambda t: -edits_of(wiki, t, humans_only))[:n]
    both = set(viewed) & set(edited)
    unedited = sum(1 for t in viewed if edits_of(wiki, t, humans_only) == 0)
    return viewed, edited, both, unedited


def meeting_point(wiki, humans_only=False):
    """One sentence on where reading and editing do meet: the day's most read article."""
    if not D["top_viewed"][wiki]:
        return ""
    top, views = D["top_viewed"][wiki][0]
    ranked = sorted(D["pages"][wiki], key=lambda t: -edits_of(wiki, t, humans_only))
    rank = ranked.index(top) + 1 if top in D["pages"][wiki] else None
    if rank and rank <= 20:
        return (f"Where they do meet is the day's big story: the most read article, {top} ({fmt(views)} views), "
                f"was also the #{rank} most edited.")
    return (f"Even the most read article, {top} ({fmt(views)} views), "
            + (f"was only #{rank:,} by edits." if rank else "was not edited at all."))


def geo_share(wiki):
    """Share of human / bot edits that landed on an article with coordinates."""
    s = D["summary"][wiki]
    geo_h = sum(n for _, _, b, n in D["geo_edits"][wiki] if not b)
    geo_b = sum(n for _, _, b, n in D["geo_edits"][wiki] if b)
    return pct(geo_h, s["edits"] - s["bot_edits"]), pct(geo_b, s["bot_edits"])


def peak_hour(values):
    return max(range(24), key=lambda h: values[h]) if any(values) else None


def swing(values):
    """Busiest hour divided by quietest hour."""
    lo = min(values)
    return max(values) / lo if lo else None



# ------------------------------------------------------------------ opening screen

STATIC = {"displayModeBar": False, "staticPlot": True}


def clock_figure():
    """24-hour radial chart of all languages together: human and bot edits per UTC hour."""
    human = [sum(D["hourly"][w][0][h] for w in WIKIS) for h in range(24)]
    bot = [sum(D["hourly"][w][1][h] for w in WIKIS) for h in range(24)]
    theta = [h * 15 + 7.5 for h in range(24)]
    fig = go.Figure()
    fig.add_barpolar(theta=theta, r=human, width=[13] * 24, name="Humans", marker=dict(color=HUMAN, line_width=0))
    fig.add_barpolar(theta=theta, r=bot, width=[13] * 24, name="Bots", marker=dict(color=BOT, line_width=0))
    fig.update_layout(
        height=270, margin=dict(l=40, r=40, t=26, b=26), paper_bgcolor="rgba(0,0,0,0)", showlegend=False,
        font=dict(family=FONT, color=MUTED, size=11), barmode="stack",
        polar=dict(bgcolor="rgba(0,0,0,0)", hole=0.28,
                   radialaxis=dict(visible=False),
                   angularaxis=dict(rotation=90, direction="clockwise", showline=False, gridcolor=GRID,
                                    tickvals=[0, 90, 180, 270], ticktext=["00:00", "06:00", "12:00", "18:00"],
                                    tickfont=dict(size=11, color=MUTED))),
    )
    return fig


def world_figure(limit=6000):
    """Every located article edited that day (largest first), coloured by who did most of the edits."""
    pts = []
    for w in WIKIS:
        per = defaultdict(lambda: [0, 0])
        for t, _, b, n in D["geo_edits"][w]:
            per[t][b] += n
        pts += [(D["geo"][w][t], h, b) for t, (h, b) in per.items() if t in D["geo"][w]]
    pts.sort(key=lambda p: -(p[1] + p[2]))
    pts = pts[:limit][::-1]
    # Enough dots draw the continents. No tiles, no internet, no excuses.
    fig = go.Figure()
    for name, color, keep in (("Humans", HUMAN, lambda h, b: h >= b), ("Bots", BOT, lambda h, b: b > h)):
        sel = [p for p in pts if keep(p[1], p[2])]
        fig.add_scattergl(x=[p[0][1] for p in sel], y=[p[0][0] for p in sel], mode="markers", name=name,
                          marker=dict(size=3, color=color, opacity=0.6, line_width=0))
    fig.update_layout(height=230, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", showlegend=False)
    fig.update_xaxes(visible=False, range=[-170, 180])
    fig.update_yaxes(visible=False, range=[-56, 75], scaleanchor="x", scaleratio=1.25)
    return fig


def mini_share_bars():
    rows = []
    top = max(bot_share(w) for w in WIKIS)
    for w in sorted(WIKIS, key=bot_share, reverse=True):
        b = bot_share(w)
        rows.append(html.Div(className="mini-row", children=[
            html.Span(lang_name(w), className="mini-label"),
            html.Span(className="mini-track", children=html.Span(className="mini-fill", style={"width": f"{b / top * 100:.0f}%"})),
            html.Span(f"{b:.0f}%", className="mini-val"),
        ]))
    return rows


def read_card(wiki):
    """Opening-screen card: the day's top 5 most read vs most edited in one language."""
    viewed = [t for t, _ in D["top_viewed"][wiki][:5]]
    edited = sorted(D["pages"][wiki], key=lambda t: -D["pages"][wiki][t][0])[:5]
    shared = set(viewed) & set(edited)

    def ranked(title, items):
        return html.Div(children=[
            html.Div(title, className="h-label"),
            html.Ol(className="h-list", children=[
                html.Li(short(t), className="shared" if t in shared else None) for t in items]),
        ])

    return [
        html.Div(f"Read vs edited · {lang_name(wiki)}", className="h-kicker"),
        html.Div(className="h-two", children=[ranked("Most read", viewed), ranked("Most edited", edited)]),
        html.Div("Highlighted: in both lists.", className="h-sub"),
        html.Div(className="h-foot", children=[
            html.Span(f"{len(overlap(wiki, False)[2])}", className="h-foot-num"),
            html.Span(f"of the {OVERLAP_N} most read articles were also among the {OVERLAP_N} most edited.")]),
    ]


def day_label(day):
    d = date.fromisoformat(day)
    return f"{d:%a} {d.day} {d:%b}"


def hero_bots():
    total = sum(D["summary"][w]["edits"] for w in WIKIS)
    bots_all = sum(D["summary"][w]["bot_edits"] for w in WIKIS)
    people = sum(D["summary"][w]["human_editors"] for w in WIKIS)
    bot_accounts = sum(D["summary"][w]["bots"] for w in WIKIS)
    share = pct(bots_all, total)
    one_in = round(100 / share) if share else 0
    card = [
        html.Div("Bots", className="h-kicker"),
        html.Div([html.Span(f"1 in {one_in}"), " article edits"], className="h-big"),
        html.Div(f"was made by a bot: {bot_accounts:,} bot accounts next to {people:,} people.", className="h-sub"),
        html.Div(mini_share_bars(), className="mini"),
    ]
    stats = [
        html.Div([html.B(fmt(total)), html.Span("article edits")]),
        html.Div([html.B(f"{people:,}"), html.Span("human editors")]),
        html.Div([html.B(f"{share:.0f}%"), html.Span("by bots")]),
    ]
    return card, stats


def hero():
    card, stats = hero_bots()
    return html.Section(className="hero", children=[
        html.A(href="#part1", className="h-card h-a", id="h-bots", children=card),
        html.Div(className="h-center", children=[
            html.H1(["Who is writing", html.Br(), "Wikipedia?"], className="h-title"),
            html.Div(className="h-pickers", children=[
                html.Div(className="h-lang", children=[
                    html.Label("Choose a language", htmlFor="s-wiki", className="h-lang-label"),
                    dcc.Dropdown(id="s-wiki", value=DEFAULT_WIKI, clearable=False, searchable=False,
                                 className="h-lang-select", options=[{"label": lang_name(w), "value": w} for w in WIKIS]),
                ]),
                html.Div(className="h-lang", children=[
                    html.Label("Choose a day", htmlFor="s-day", className="h-lang-label"),
                    dcc.Dropdown(id="s-day", value=DEFAULT_DAY, clearable=False, searchable=False,
                                 className="h-day-select",
                                 options=[{"label": day_label(d), "value": d} for d in sorted(DAYS, reverse=True)]),
                ]),
            ]),
            html.Div(id="s-wiki-note", className="h-lang-note"),
            html.Div(f"Across all {len(WIKIS)} languages", className="h-stats-label"),
            html.Div(className="h-stats", id="h-stats", children=stats),
            html.A("Scroll to explore ↓", href="#story", className="h-cta"),
        ]),
        html.A(href="#hours", className="h-card h-b", children=[
            html.Div("Around the clock", className="h-kicker"),
            html.Div(className="h-legend", children=[html.Span(className="sw sw-h"), "Humans", html.Span(className="sw sw-b"), "Bots",
                                                      html.Span(" · edits per hour, UTC", className="h-muted")]),
            dcc.Graph(id="h-clock", figure=clock_figure(), config=STATIC, className="h-graph"),
        ]),
        html.A(href="#part3", className="h-card h-c", id="h-read", children=read_card(DEFAULT_WIKI)),
        html.A(href="#part2", className="h-card h-d", children=[
            html.Div("Places written about", className="h-kicker"),
            html.Div(className="h-legend", children=[html.Span(className="sw sw-h"), "Edited mostly by people",
                                                      html.Span(className="sw sw-b"), "by bots"]),
            html.Div("Where the articles’ places are, not the editors.", className="h-sub"),
            dcc.Graph(id="h-world", figure=world_figure(), config=STATIC, className="h-graph"),
        ]),
    ])


HERO_CSS = """
html { scroll-behavior: smooth; }
.hero { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.25fr) minmax(0, 1fr);
        grid-template-areas: "a center b" "c center d"; gap: 16px; align-items: stretch;
        min-height: calc(100vh - 48px); padding: 8px 0 24px; }
.h-a { grid-area: a; } .h-b { grid-area: b; } .h-c { grid-area: c; } .h-d { grid-area: d; }
.h-card { display: block; background: #fcfcfb; border: 1px solid #e2e1dc; border-radius: 14px; padding: 16px 18px;
          color: inherit; text-decoration: none; transition: transform .15s ease, box-shadow .15s ease; overflow: hidden; }
.h-card:hover { transform: translateY(-2px); box-shadow: 0 8px 24px rgba(20, 20, 19, .07); }
.h-kicker { font-size: 12px; text-transform: uppercase; letter-spacing: .07em; color: #f47230; font-weight: 600; margin-bottom: 6px; }
.h-big { font-size: 30px; font-weight: 650; letter-spacing: -0.02em; line-height: 1.1; }
.h-big span { color: #f47230; }
.h-sub { font-size: 13px; color: #6b6a64; margin: 6px 0 10px; line-height: 1.4; }
.h-muted { color: #8a8983; }
.mini-row { display: grid; grid-template-columns: 78px 1fr 34px; align-items: center; gap: 8px; font-size: 12px; margin: 3px 0; }
.mini-label { color: #3d3c38; } .mini-val { text-align: right; color: #3d3c38; font-variant-numeric: tabular-nums; }
.mini-track { height: 8px; background: #ecebe6; border-radius: 4px; overflow: hidden; }
.mini-fill { display: block; height: 100%; background: #f47230; border-radius: 4px; }
.h-center { grid-area: center; display: flex; flex-direction: column; justify-content: center; align-items: center;
            text-align: center; padding: 24px 8px; }
.h-date { font-size: 13px; color: #77766f; text-transform: uppercase; letter-spacing: .08em; margin-bottom: 14px; }
.h-title { font-size: clamp(40px, 5.2vw, 68px); line-height: 1.02; letter-spacing: -0.035em; margin: 0 0 28px; font-weight: 700; }
.h-pickers { display: flex; gap: 14px; justify-content: center; flex-wrap: wrap; margin: 0 0 10px; }
.h-lang { display: flex; flex-direction: column; align-items: center; gap: 8px; }
.h-day-select { width: 260px; font-size: 20px; font-weight: 600; text-align: left; }
.h-lang-label { font-size: 12px; text-transform: uppercase; letter-spacing: .08em; color: #77766f; }
.h-lang-select { width: 260px; font-size: 20px; font-weight: 600; text-align: left; }
.h-lang-note { font-size: 14px; color: #52514e; margin-bottom: 22px; }
.h-stats-label { font-size: 12px; text-transform: uppercase; letter-spacing: .08em; color: #77766f; margin-bottom: 8px; }
.sub-chapter { margin-top: 36px; font-size: 22px; }
.h-stats { display: flex; gap: 28px; margin-bottom: 30px; }
.h-stats div { display: flex; flex-direction: column; }
.h-stats b { font-size: 24px; letter-spacing: -0.01em; }
.h-stats span { font-size: 12px; color: #77766f; }
.h-cta { font-size: 14px; color: #fcfcfb; background: #1f1e1c; padding: 10px 18px; border-radius: 999px; text-decoration: none; }
.h-cta:hover { background: #2a78d6; }
.h-legend { display: flex; align-items: center; gap: 6px; font-size: 12px; color: #3d3c38; }
.sw { width: 10px; height: 10px; border-radius: 3px; display: inline-block; } .sw-h { background: #2a78d6; }
.sw-b { background: #f47230; margin-left: 8px; }
.h-graph { margin: 0 -6px; }
.h-foot { display: flex; align-items: baseline; gap: 10px; border-top: 1px solid #ecebe6; padding-top: 12px; margin-top: 6px;
          font-size: 13px; color: #3d3c38; line-height: 1.4; }
.h-foot-num { font-size: 30px; font-weight: 700; color: #0b0b0b; letter-spacing: -0.02em; }
.h-two { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.h-label { font-size: 12px; color: #77766f; margin-bottom: 4px; }
.h-list { margin: 0; padding-left: 18px; font-size: 13px; line-height: 1.6; color: #3d3c38; }
.h-list li.shared { color: #0b0b0b; font-weight: 600; }
.h-list li.shared::marker { color: #00b894; }
.h-list li.shared::after { content: ""; display: inline-block; width: 8px; height: 8px; margin-left: 6px; border-radius: 2px; background: #00b894; vertical-align: middle; }
@media (max-width: 960px) {
  .hero { grid-template-columns: minmax(0, 1fr); grid-template-areas: "center" "a" "b" "c" "d"; min-height: 0; }
}
"""

# ------------------------------------------------------------------ layout

STORY_CSS = """
:root { --Dash-Fill-Interactive-Strong: #2a78d6; }
.story p.hint, .fig-card p.hint { font-size: 12px; line-height: 1.4; color: #77766f; margin: 2px 0 8px; }
.story { max-width: 760px; margin: 0 auto; }
.kicker { color: #77766f; font-size: 13px; text-transform: uppercase; letter-spacing: .06em; margin: 24px 0 6px; }
.story h1 { font-size: 34px; line-height: 1.15; letter-spacing: -0.02em; margin: 0 0 10px; }
.lede { font-size: 18px; line-height: 1.5; color: #2f2e2b; margin: 0 0 14px; }
.story p { font-size: 16px; line-height: 1.6; color: #2f2e2b; margin: 0 0 12px; }
.chapter { margin-top: 56px; }
.chapter-num { color: #f47230; font-weight: 600; font-size: 13px; text-transform: uppercase; letter-spacing: .06em; }
.story h2.chapter-title { font-size: 24px; margin: 4px 0 12px; letter-spacing: -0.01em; }
.story h3 { font-size: 16px; margin: 22px 0 6px; }
.controls { position: sticky; top: 0; z-index: 10; background: rgba(244,243,240,.94); backdrop-filter: blur(6px);
            padding: 10px 0; border-bottom: 1px solid #e2e1dc; margin: 18px 0 0; display: flex; flex-wrap: wrap;
            align-items: center; gap: 10px 16px; font-size: 13px; color: #52514e; }
.fig-card { background: #fcfcfb; border: 1px solid #e2e1dc; border-radius: 10px; padding: 16px; margin: 14px 0 18px; }
.fig-card h4 { font-size: 15px; margin: 0; }
.fig-controls { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 18px; margin: 8px 0 4px; font-size: 13px; color: #52514e; }
.slider-wrap { flex: 1 1 260px; min-width: 240px; }
.callout { border-left: 3px solid #f47230; background: #fcfcfb; padding: 10px 14px; border-radius: 0 8px 8px 0; margin: 12px 0 18px; }
.callout p { margin: 0; font-size: 15px; }
.takeaways { margin: 14px 0 28px; }
.story p.takeaway { font-size: 19px; line-height: 1.6; color: #2f2e2b; margin: 0 0 20px; }
.story p.takeaway b { color: #0b0b0b; }
.story p.takeaway.answer { font-size: 23px; line-height: 1.5; color: #0b0b0b; margin: 36px 0 28px; }
.story p.takeaway.answer b { display: inline-block; font-size: 28px; letter-spacing: -0.015em; color: #3366cc; margin-bottom: 6px; }
.methods li { font-size: 14px; line-height: 1.55; color: #2f2e2b; margin-bottom: 6px; }
.two-col { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 16px; }
.big-part { margin-top: 64px; padding-top: 8px; }
.big-head { max-width: 760px; margin: 0 auto 8px; }
.big-title { font-size: 24px; letter-spacing: -0.01em; margin: 4px 0 12px; }
.big-lede { font-size: 16px; line-height: 1.55; color: #2f2e2b; }
.sub-head { font-size: 17px; margin: 0 6px 0 0; }
.live-head { margin-top: 44px; padding-top: 24px; border-top: 1px solid #e2e1dc; }
.big-part .grid { margin-bottom: 16px; }
.big-part .tile .value { font-size: 22px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.callout.wide { max-width: none; }
.intro { margin-top: 48px; }
.story h2.intro-title { font-size: 34px; font-weight: 750; letter-spacing: -0.02em; margin: 0 0 14px; }
.story p.intro-text { font-size: 19px; line-height: 1.6; color: #2f2e2b; margin: 0 0 28px; }
.question { margin: 0 0 8px; }
.story h3.question-label { font-weight: 750; font-size: 28px; letter-spacing: -0.015em; margin: 0 0 8px; color: #0b0b0b; }
.story .question p { font-size: 21px; line-height: 1.45; font-weight: 650; letter-spacing: -0.01em; color: #3366cc; margin: 0; }
.footnote { font-size: 13px !important; color: #77766f !important; margin-top: 18px !important; }
.card-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }
.panels { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 20px 24px; margin-top: 8px; }
.panel { min-width: 0; }
.panel .chapter-title { font-size: 21px; margin-bottom: 4px; }
.panel .fig-card { margin: 10px 0 12px; }
.panel .callout p { font-size: 14px; }
.panel .two-col { gap: 12px; }
@media (max-width: 960px) { .panels { grid-template-columns: minmax(0, 1fr); } }
.nodata { background: #fcfcfb; border: 1px solid #e2e1dc; border-left: 3px solid #c0362c; padding: 14px 16px; border-radius: 8px; }
@media (max-width: 860px) { .two-col { grid-template-columns: minmax(0, 1fr); } .story h1 { font-size: 28px; } }
"""


# Dash 4 adds number boxes to sliders; older Dash chokes on this option.
SLIDER_EXTRA = ({"allow_direct_input": False}
                if "allow_direct_input" in dcc.RangeSlider().available_properties else {})


def card(title, hint, *children):
    return html.Div(className="fig-card", children=[html.H4(title), html.P(hint, className="hint"), *children])


def graph(id_, height=None):
    return dcc.Graph(id=id_, config={"displayModeBar": False, "scrollZoom": id_ == "s-map"})


def intro_text():
    return ["When you look something up on Wikipedia, you probably picture a person behind the article, someone "
            "who cared enough to write it down. Usually that’s true. But some of Wikipedia’s editors aren’t people at "
            "all, they’re ", html.B("bots"), ", small programs that fix links, sort articles into categories and update "
            "numbers, day and night. We wanted to know how much of the work they really do. Every night, this page "
            f"collects all article edits of the previous day in {len(WIKIS)} Wikipedia languages and compares them "
            "with what people read that same day, so what you see is always a recent picture of who is writing "
            "Wikipedia. Additionally, we wanted to find out at what hours people and bots edit, which places in the "
            "world they write about, and whether editors work on the articles readers actually open. This brings us "
            "to our ", html.B("research question"), ":"]


def footnote_text():
    return ("Data: Wikimedia EventStreams (edits), MediaWiki API (coordinates) and the Wikimedia Pageviews API "
            f"(reading), for {day_text()}. One day is a snapshot, and only registered bots count as bots. "
            "Sources, processing and limitations: see docs/CONCLUSIONS.md and the README.")


def story_layout():
    if not WIKIS:
        return [html.Div(className="story", children=[
            html.H1("Who is writing Wikipedia?"),
            html.Div(className="nodata", children=[
                html.P("No data yet. Collect one day of edits and prepare it first:"),
                html.Pre("python ingest.py --day 2026-12-02 --wikis enwiki,dewiki,frwiki --articles-only --db data/edits.db\n"
                         "python prepare.py"),
            ]),
        ])]
    return [
        html.Div(className="story", id="story", children=[
            # ------------------------------------------------------ introduction
            html.Section(className="chapter intro", id="intro", children=[
                html.H2("Introduction", className="intro-title"),
                html.P(className="intro-text", id="s-intro-text", children=intro_text()),
                html.Div(className="question", children=[
                    html.P("Who is writing Wikipedia, people or bots, which places are they writing about, "
                           "and do they work on the articles people actually read?"),
                ]),
            ]),
            # ------------------------------------------------------ 1. bots
            html.Section(className="chapter", id="part1", children=[
                html.Div("Part 1 · Bots", className="chapter-num"),
                html.H2("How much of Wikipedia do bots write?", className="chapter-title"),
                html.P(["Bots are registered accounts that a language's community has approved to do the same small "
                        "job over and over: fixing broken links, adding categories, updating population figures. "
                        "Each bar shows how many of a language's article edits that day came from ",
                        html.B("bots"), " and how many from ", html.B("people"), "."]),
                card("Share of article edits made by bots", "Click a bar to switch the page to that language.",
                     graph("s-share")),
                html.Div(className="callout", children=[html.P(id="s-share-text")]),
            ]),
            # ------------------------------------------------------ 2. time
            html.Section(className="chapter", id="hours", children=[
                html.Div("Part 2 · Time", className="chapter-num"),
                html.H2("Bots don't sleep", className="chapter-title"),
                html.P("Blue shows when people edit, orange when bots do. People follow daylight in the time zones "
                       "where the language is spoken; bots run whenever their jobs are scheduled, day or night."),
                card("Article edits per hour", "Hours are UTC; Berlin is UTC+1, New York UTC-5, Tokyo UTC+9.",
                     graph("s-hourly")),
            ]),
            # ------------------------------------------------------ 3. places
            html.Section(className="chapter", id="part2", children=[
                html.Div("Part 3 · Places", className="chapter-num"),
                html.H2("Which places is Wikipedia writing about?", className="chapter-title"),
                html.P(["Many Wikipedia articles describe geographical locations, such as towns, rivers or buildings. "
                        "Each dot represents an article edited on the selected day and is positioned according to ",
                        html.B("the location described in that article, not the location of its editors"),
                        ". For example, an edit to the article about the Eiffel Tower would appear in Paris, "
                        "regardless of where the editor was based."]),
                card("Edited articles about places",
                     "Sized by number of edits, coloured by who made most of them. Scroll to zoom, hover for the article.",
                     html.Div(className="fig-controls", children=[
                         dcc.RadioItems(id="s-who", value="all", className="seg",
                                        options=[{"label": "Everyone", "value": "all"},
                                                 {"label": "Humans", "value": "humans"},
                                                 {"label": "Bots", "value": "bots"}]),
                         html.Div(className="slider-wrap", children=[
                             dcc.RangeSlider(id="s-hours", min=0, max=23, step=1, value=[0, 23], allowCross=False,
                                             marks={h: f"{h:02d}:00" for h in range(0, 24, 6)},
                                             tooltip={"placement": "bottom", "template": "{value}:00 UTC"},
                                             **SLIDER_EXTRA),
                         ]),
                     ]),
                     graph("s-map"),
                     html.P(id="s-map-count", className="hint")),
            ]),
        ]),

        # ---------------------------------------------------------- 4. readers vs editors (the big one)
        html.Section(className="big-part", id="part3", children=[
            html.Div(className="big-head", children=[
                html.Div("Part 4 · Readers", className="chapter-num"),
                html.H2("Do editors work on what readers read?", className="big-title"),
                html.P(["Readers leave pageviews, and editors leave edits. Here we set the two side by side: for the "
                        "recorded day or, with ", html.B("Last hour (live)"), ", the edits of the past hour next to the "
                        "latest hour of pageviews Wikimedia has published. Click a bar in the two top-10 lists to see that article's daily views over the last 30 days in the chart at the bottom "
                        "right, and whether its moment was a one-day spike or lasted."],
                       className="big-lede"),
            ]),

            html.Div(className="section-head", children=[
                html.H3(id="s-period-title", children=f"On {day_text()}", className="sub-head"),
                dcc.RadioItems(id="s-period", value="day", className="seg",
                               options=[{"label": "Last day (recorded)", "value": "day"},
                                        {"label": "Last hour (live)", "value": "hour"}]),
                dcc.RadioItems(id="s-count", value="all", className="seg",
                               options=[{"label": "All edits", "value": "all"},
                                        {"label": "Human edits only", "value": "humans"}]),
            ]),
            html.Section(className="kpis", children=[
                html.Div(className="tile", children=[html.Div("Most read article", className="label"),
                                                      html.Div(id="r-top", className="value"),
                                                      html.Div(id="r-top-sub", className="sub")]),
                html.Div(className="tile", children=[html.Div(f"Top {OVERLAP_N} read ∩ top {OVERLAP_N} edited", className="label"),
                                                      html.Div(id="r-overlap", className="value"),
                                                      html.Div(id="r-overlap-sub", className="sub")]),
                html.Div(className="tile", children=[html.Div(f"Of the top {OVERLAP_N} read, not edited at all", className="label"),
                                                      html.Div(id="r-unedited", className="value"),
                                                      html.Div(id="r-unedited-sub", className="sub")]),
            ]),
            html.Div(className="grid", children=[
                html.Section(className="card", children=[
                    html.H2(f"Top {TOP_LIST} most read"),
                    html.P(id="s-viewed-hint", className="hint"),
                    dcc.Graph(id="s-viewed", config={"displayModeBar": False}),
                ]),
                html.Section(className="card", children=[
                    html.H2(f"Top {TOP_LIST} most edited"),
                    html.P(id="s-edited-hint", className="hint"),
                    dcc.Graph(id="s-edited", config={"displayModeBar": False}),
                ]),
            ]),
            html.Div(className="grid", children=[
                html.Section(className="card", children=[
                    html.H2("Views vs edits per page"),
                    html.P(id="s-scatter-hint", className="hint"),
                    dcc.Graph(id="s-scatter", config={"displayModeBar": False}),
                ]),
                html.Section(className="card", children=[
                    html.H2(id="s-hist-title"),
                    html.P("Daily views, last 30 days (live from Wikimedia).", className="hint"),
                    dcc.Graph(id="s-history", figure=empty_figure("Click a bar above", 380),
                              config={"displayModeBar": False}),
                ]),
            ]),
            html.Div(className="callout wide", children=[html.P(id="s-overlap-text")]),

            html.Section(className="card", children=[
                html.Div(className="card-head", children=[
                    html.H2("Right now: edits per minute, last hour"),
                    html.Span(id="s-live-status", className="pill", children=[html.Span(className="dot"), "Connecting…"]),
                ]),
                html.P("Live from Wikipedia's edit stream for the selected language, humans vs bots. "
                       "The rightmost minute is still filling up.", className="hint"),
                dcc.Graph(id="s-live-rate", figure=empty_figure("Loading…", 300), config={"displayModeBar": False}),
            ]),
            dcc.Interval(id="s-live-tick", interval=5000),
            dcc.Interval(id="s-hour-tick", interval=10_000),
            dcc.Store(id="s-page"),
        ]),

        # ---------------------------------------------------------- conclusion
        html.Div(className="story", children=[
            html.Section(className="chapter", id="conclusion", children=[
                html.H2("Conclusion", className="intro-title"),
                html.Div(id="s-takeaways", className="takeaways"),
                html.P(id="s-footnote", children=footnote_text(),
                       className="footnote"),
            ]),
        ]),
    ]


app = Dash(__name__, title="Who is writing Wikipedia?", update_title=None)
app.index_string = app.index_string.replace(
    "{%css%}", "{%css%}<style>" + live_dash.CSS + STORY_CSS + HERO_CSS + "</style>")
app.layout = html.Div(className="wrap", children=[*([hero()] if WIKIS else []), *story_layout()])


# ------------------------------------------------------------------ callbacks

if WIKIS:
    @app.callback(Output("s-wiki", "value"), Input("s-share", "clickData"), State("s-wiki", "value"),
                  prevent_initial_call=True)
    def pick_from_bar(click, current):
        if click and click.get("points") and click["points"][0].get("customdata"):
            return click["points"][0]["customdata"]
        return current

    @app.callback(
        Output("s-wiki-note", "children"),
        Output("s-share", "figure"), Output("s-share-text", "children"),
        Output("s-hourly", "figure"),
        Input("s-wiki", "value"), Input("s-day", "value"),
    )
    def chapter1(wiki, day):
        use(day)
        s = D["summary"][wiki]
        share = bot_share(wiki)
        ranked = sorted(WIKIS, key=bot_share, reverse=True)
        hi, lo = ranked[0], ranked[-1]
        note = f"{lang_name(wiki)}: {fmt(s['edits'])} article edits · {s['human_editors']:,} people · {s['bots']:,} bots"
        share_text = [            html.B(f"In {lang_name(wiki)}, bots made {share:.0f}% of all article edits"),
            f" ({fmt(s['bot_edits'])} of {fmt(s['edits'])}), even though they were only {s['bots']:,} accounts "
            f"against {s['human_editors']:,} human editors. ",
            f"Across languages the share ranges from {bot_share(lo):.0f}% ({lang_name(lo)}) to "
            f"{bot_share(hi):.0f}% ({lang_name(hi)}).",
        ]

        return note, share_figure(wiki), share_text, hourly_figure(wiki)

    @app.callback(
        Output("h-bots", "children"), Output("h-stats", "children"),
        Output("h-clock", "figure"), Output("h-world", "figure"),
        Output("s-intro-text", "children"), Output("s-footnote", "children"),
        Input("s-day", "value"),
    )
    def day_overview(day):
        use(day)
        card, stats = hero_bots()
        return (card, stats, clock_figure(), world_figure(),
                intro_text(), footnote_text())

    @app.callback(Output("h-read", "children"), Input("s-wiki", "value"), Input("s-day", "value"))
    def opening_read_card(wiki, day):
        use(day)
        return read_card(wiki)

    @app.callback(
        Output("s-map", "figure"), Output("s-map-count", "children"),
        Input("s-wiki", "value"), Input("s-who", "value"), Input("s-hours", "value"), Input("s-day", "value"),
    )
    def chapter2(wiki, who, hours, day):
        use(day)
        fig, n = map_figure(wiki, who, hours or [0, 23])
        count = f"{n:,} articles shown, {hours[0]:02d}:00–{hours[1]:02d}:59 UTC." if n else ""
        return fig, count

    @app.callback(
        Output("s-viewed", "figure"), Output("s-edited", "figure"),
        Output("s-scatter", "figure"), Output("s-overlap-text", "children"),
        Output("r-top", "children"), Output("r-top-sub", "children"),
        Output("r-overlap", "children"), Output("r-overlap-sub", "children"),
        Output("r-unedited", "children"), Output("r-unedited-sub", "children"),
        Output("s-period-title", "children"), Output("s-viewed-hint", "children"),
        Output("s-edited-hint", "children"), Output("s-scatter-hint", "children"),
        Input("s-wiki", "value"), Input("s-count", "value"), Input("s-period", "value"), Input("s-hour-tick", "n_intervals"), Input("s-day", "value"),
    )
    def chapter3(wiki, count, period, _tick, day):
        use(day)
        if ctx.triggered_id == "s-hour-tick" and period != "hour":
            raise PreventUpdate  # the recorded day is dead; it won't change
        humans_only = count == "humans"
        src = readers_source(wiki, period)
        label = "human edits" if humans_only else "edits"
        ranked = sorted(src["pages"], key=lambda t: -src_edits(src, t, humans_only))
        viewed = [t for t, _ in src["viewed"][:OVERLAP_N]]
        n_read = len(viewed) or OVERLAP_N
        both = set(viewed) & set(ranked[:OVERLAP_N])
        unedited = sum(1 for t in viewed if src_edits(src, t, humans_only) == 0)
        top_v = src["viewed"][:TOP_LIST]
        top_e = [(t, src_edits(src, t, humans_only)) for t in ranked[:TOP_LIST]]
        shared = {t for t, _ in top_v} & {t for t, _ in top_e}

        top, views = src["viewed"][0] if src["viewed"] else ("–", 0)
        rank = ranked.index(top) + 1 if top in src["pages"] and src_edits(src, top, humans_only) else None
        top_sub = (f"{fmt(views)} views · " + (f"#{rank:,} by {label}" if rank else f"no {label}")) if views else ""
        where = (f"Where they do meet is the big story: the most read article, {top}, was also the #{rank} most edited."
                 if rank and rank <= 20 else
                 f"Even the most read article, {top}, " + (f"was only #{rank:,} by {label}." if rank else f"had no {label}."))
        hour = period == "hour"
        text = [html.B(f"Only {len(both)} of the {n_read} most read {lang_name(wiki)} articles were also among "
                       f"the {OVERLAP_N} most edited"),
                f" ({'counting human edits only' if humans_only else 'counting all edits'}), and {unedited} of the "
                f"{n_read} most read had no {label} {src['when']}. " + (where if src["viewed"] else "") + src["note"]]
        title = ("Last hour: live edits vs the latest published hour of reading" if hour else f"On {day_text()}")
        viewed_hint = ("Downloading the latest published hour of pageviews from Wikimedia (about 45 MB, "
                       "only the first time each hour). This fills in by itself in a minute or two."
                       if hour and src.get("loading") else
                       "Couldn't reach Wikimedia for hourly pageviews; retrying shortly."
                       if hour and not src["viewed"] else
                       f"Views {src['read_when']} (latest hour Wikimedia has published). Aqua: also most edited."
                       if hour else "Views that day. Aqua: also in the top 10 most edited.")
        edited_hint = ("Live edits in the last 60 minutes, updated every 10 seconds. Aqua: also most read."
                       if hour else "Edits that day. Aqua: also in the top 10 most read.")
        scatter_hint = ("Pages among the most read of the latest hour, with their edits in the last 60 minutes. Log scales."
                        if hour else "Every page among the 1,000 most read or 150 most edited. Log scales.")
        viewed_fig = (empty_figure("Downloading the latest hour of pageviews…", 300) if src.get("loading")
                      else ranked_figure(top_v, shared, "views"))
        return (viewed_fig,
                ranked_figure(top_e, shared, label) if any(v for _, v in top_e) else empty_figure("No edits yet", 300),
                scatter_figure(src, humans_only), text,
                top, top_sub, f"{len(both)} of {n_read}", f"counting {label}",
                f"{unedited} of {n_read}", f"no {label} {src['when']}",
                title, viewed_hint, edited_hint, scatter_hint)

    # ---------------------------------------------------------------- page history (click any bar)

    @app.callback(
        Output("s-page", "data"),
        Input("s-viewed", "clickData"), Input("s-edited", "clickData"), Input("s-wiki", "value"), Input("s-day", "value"),
    )
    def pick_page(c1, c2, wiki, day):
        use(day)
        click = {"s-viewed": c1, "s-edited": c2}.get(ctx.triggered_id)
        if click and click.get("points") and click["points"][0].get("customdata"):
            return click["points"][0]["customdata"]
        return D["top_viewed"][wiki][0][0] if D["top_viewed"][wiki] else None

    @app.callback(Output("s-hist-title", "children"), Output("s-history", "figure"),
                  Input("s-page", "data"), State("s-wiki", "value"))
    def page_history(title, wiki):
        if not title:
            return "Page history", empty_figure("Click a bar above", 380)
        try:
            points = pageviews.page_history(wiki.removesuffix("wiki"), title.replace(" ", "_"))
        except Exception as e:
            print(f"[story] page history failed: {e}")
            return pretty(title), empty_figure("Couldn't reach Wikimedia for this page's views", 380)
        fig = history_figure(points)
        fig.update_layout(height=380)
        return f"{pretty(title)}: daily views", fig

    # ---------------------------------------------------------------- right now (live)

    @app.callback(
        Output("s-live-status", "className"), Output("s-live-status", "children"), Output("s-live-rate", "figure"),
        Input("s-live-tick", "n_intervals"), Input("s-wiki", "value"),
    )
    def live_now(_tick, wiki):
        LIVE = live_dash.LIVE
        LIVE.start()
        r = LIVE.top(wiki, 3600, articles_only=True, limit=0)
        h = LIVE.top(wiki, 3600, articles_only=True, hide_bots=True, limit=0)
        if r["connected"] and r["caught_up"]:
            pill = ("pill live", [html.Span(className="dot"), f"Live · {datetime.fromtimestamp(r['now']):%H:%M:%S}"])
        elif r["connected"]:
            at = f" (now at {datetime.fromtimestamp(r['replay_ts']):%H:%M})" if r.get("replay_ts") else ""
            pill = ("pill", [html.Span(className="dot"), f"Loading the past hour…{at}"])
        else:
            pill = ("pill", [html.Span(className="dot"), "Reconnecting…" if r["error"] else "Connecting…"])
        bot_min = [a - b for a, b in zip(r["per_minute"], h["per_minute"])]
        return (*pill, live_split_figure(h["per_minute"], bot_min, r["now"]))


    @app.callback(Output("s-takeaways", "children"), Input("s-wiki", "value"), Input("s-day", "value"))
    def takeaways(wiki, day):
        use(day)
        name = lang_name(wiki)
        share = bot_share(wiki)
        total = sum(D["summary"][w]["edits"] for w in WIKIS)
        bots_all = sum(D["summary"][w]["bot_edits"] for w in WIKIS)
        ranked = sorted(WIKIS, key=bot_share)
        geo_h, geo_b = geo_share(wiki)
        _, _, both_all, unedited = overlap(wiki, False)
        _, _, both_h, _ = overlap(wiki, True)
        human, bot = D["hourly"][wiki]
        sh, sb = swing(human), swing(bot)
        swings = {w: swing(D["hourly"][w][0]) for w in WIKIS if swing(D["hourly"][w][0])}
        flat, peaked = min(swings, key=swings.get), max(swings, key=swings.get)
        s_ = D["summary"][wiki]
        per_bot = s_["bot_edits"] / s_["bots"] if s_["bots"] else None
        per_human = (s_["edits"] - s_["bot_edits"]) / s_["human_editors"] if s_["human_editors"] else None
        ph = peak_hour(bot)
        at_peak = (f" At {ph:02d}:00 UTC, bots made {pct(bot[ph], bot[ph] + human[ph]):.0f}% of all {name} "
                   "edits." if ph is not None and bot[ph] + human[ph] else "")
        items = [(
            "A few bots do a large share of the work.",
            f"Across all {len(WIKIS)} languages, bots made {pct(bots_all, total):.0f}% of article edits. In "
            f"{name} it was {share:.0f}%, by just {D['summary'][wiki]['bots']:,} bot accounts against "
            f"{D['summary'][wiki]['human_editors']:,} people. Between languages the share ranges from "
            f"{bot_share(ranked[0]):.0f}% ({lang_name(ranked[0])}) to {bot_share(ranked[-1]):.0f}% "
            f"({lang_name(ranked[-1])}), so how much is automated differs a lot between languages."
            + (f" On average, one {name} bot made {per_bot:,.0f} edits that day, one person {per_human:.0f}."
               if per_bot and per_human else ""))]

        rhythm = (f"Human editing follows the time zones where a language is spoken: {lang_name(flat)}, edited "
                  f"from around the world, varies only {swings[flat]:.1f}× between its busiest and quietest hour, "
                  f"{lang_name(peaked)} {swings[peaked]:.0f}×. ")
        if sh and sb and sb > sh * 1.5:
            items.append(("People follow the sun, bots follow their schedule.", rhythm +
                          f"In {name}, bot activity swings {sb:.0f}× and peaks at {peak_hour(bot):02d}:00 UTC, "
                          "when they are scheduled, not when people are awake." + at_peak))
        elif sh and sb and sb < sh / 1.5:
            items.append(("People follow the sun, bots work around the clock.", rhythm +
                          f"In {name}, bots are steadier than people ({sb:.1f}× against {sh:.1f}×): "
                          "they keep editing through the night." + at_peak))
        else:
            items.append(("People follow the sun.", rhythm +
                          (f"In {name}, bots have about the same daily swing as people ({sb:.1f}×)." if sb
                           else f"In {name}, bots worked in bursts, with some hours empty.") + at_peak))

        top = D["top_viewed"][wiki][0][0] if D["top_viewed"][wiki] else None
        on_top = pct(sum(edits_of(wiki, t, False) for t, _ in D["top_viewed"][wiki][:OVERLAP_N]),
                     D["summary"][wiki]["edits"])
        same = "the same" if len(both_h) == len(both_all) else str(len(both_h))
        items.append((
            "Editing and reading are different worlds, except on the big story of the day." if top and
            top in sorted(D["pages"][wiki], key=lambda t: -edits_of(wiki, t, False))[:20]
            else "Editing and reading are different worlds.",
            f"Only {len(both_all)} of the {OVERLAP_N} most read {name} articles were among the {OVERLAP_N} most "
            f"edited ({same} when bots are left out), and {unedited} were not edited at all. "
            + meeting_point(wiki)
            + (f" Altogether, the {OVERLAP_N} most read articles got only {on_top:.0f}% of all {name} edits."
               if D["summary"][wiki]["edits"] else "")))

        if geo_b > geo_h * 2:
            title = "Bots do much more of their work on places than people."
        elif geo_b > geo_h * 1.3:
            title = "Places take a little more of bots' work than people's."
        elif geo_h > geo_b * 2:
            title = "People do much more of their work on places than bots."
        elif geo_h > geo_b * 1.3:
            title = "Places take a little more of people's work than bots'."
        else:
            title = "Bots and people spend a similar share of their work on places."
        items.append((title,
                      f"In {name}, {geo_b:.0f}% of bot edits and {geo_h:.0f}% of human edits were on articles with "
                      f"coordinates: {len(D['geo'][wiki]):,} different places, from towns to rivers, changed in a "
                      "single day."))
        paras = [html.P(className="takeaway", children=[html.B(f"{i}. {t}"), html.Br(), body])
                 for i, (t, body) in enumerate(items, 1)]

        # the answer to the research question: across all languages of the day, like the opening cards
        all_share = pct(sum(D["summary"][w]["bot_edits"] for w in WIKIS), sum(D["summary"][w]["edits"] for w in WIKIS))
        answer = (f"Mostly people. Across all {len(WIKIS)} languages, volunteers make most of the edits, but a small "
                  "group of bots does a surprisingly large share of the work. Both of them write about places all "
                  "over the world, yet mostly away from what readers read: the articles people open most are rarely "
                  "the ones being edited." if all_share < 50 else
                  f"Mostly bots. Across all {len(WIKIS)} languages, a small group of programs made most of the edits, "
                  "while people wrote the rest. Both of them write about places all over the world, yet mostly away "
                  "from what readers read: the articles people open most are rarely the ones being edited.")
        if (share >= 50) != (all_share >= 50):  # the selected language differs from the overall picture
            answer += f" In {name} that day, {'bots' if share >= 50 else 'people'} made {max(share, 100 - share):.0f}% of the edits."
        paras.append(html.P(className="takeaway answer", children=[
            html.B("Most importantly, who is writing Wikipedia?"), html.Br(), answer]))
        return paras



if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=8050)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--debug", action="store_true")
    a = p.parse_args()
    live_dash.LIVE.start()
    app.run(host=a.host, port=a.port, debug=a.debug)
