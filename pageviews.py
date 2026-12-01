"""Download Wikipedia pageview data straight from Wikimedia.

Two sources:
- Daily top 1000 per wiki from the Pageviews REST API (one small JSON request).
  https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/reference/page-views.html
- Hourly counts from the pageview dump files, one ~45 MB gzip per hour for
  every wiki, published roughly 1-2 hours after the hour ends.
  https://dumps.wikimedia.org/other/pageviews/readme.html

Hourly files are saved under cache/ so each hour is only downloaded once.
"""
import gzip
import heapq
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import requests

USER_AGENT = "wiki-edit-tracker/0.1 (data infrastructure learning project; python-requests)"
API = "https://wikimedia.org/api/rest_v1/metrics/pageviews"
DUMPS = "https://dumps.wikimedia.org/other/pageviews"
CACHE_DIR = Path(__file__).parent / "cache"
KEEP_HOURLY_FILES = 3

# wiki -> (label, main page to hide). Prefixes live in NON_ARTICLE_PREFIXES.
WIKIS = {
    "en": ("English", {"Main_Page"}),
    "de": ("German", {"Wikipedia:Hauptseite"}),
    "fr": ("French", {"Wikipédia:Accueil_principal"}),
    "es": ("Spanish", {"Wikipedia:Portada"}),
    "it": ("Italian", {"Pagina_principale"}),
    "pt": ("Portuguese", {"Wikipédia:Página_principal"}),
    "ru": ("Russian", {"Заглавная_страница"}),
    "ja": ("Japanese", {"メインページ"}),
    "zh": ("Chinese", {"Wikipedia:首页"}),
}
# Not articles: shown the door (plus each wiki's local "Special").
NON_ARTICLE_PREFIXES = (
    "Special:", "Wikipedia:", "File:", "Talk:", "User:", "User_talk:", "Template:", "Category:",
    "Portal:", "Help:", "Draft:", "Module:", "MediaWiki:", "Wikipedia_talk:",
    "Spezial:", "Spécial:", "Especial:", "Speciale:", "Служебная:", "特別:", "Wikipédia:",
)

_session = requests.Session()
_session.headers["User-Agent"] = USER_AGENT
_lock = threading.Lock()
_memo = {}


def is_article(title, wiki):
    return title not in WIKIS[wiki][1] and not title.startswith(NON_ARTICLE_PREFIXES) and title not in ("-", ".xxx")


def _get_json(url):
    r = _session.get(url, timeout=30)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()


# ------------------------------------------------------------------ daily

def top_day(wiki="en", articles_only=True, limit=25):
    """Top pages for the most recent complete UTC day the API has published."""
    day = datetime.now(timezone.utc).date() - timedelta(days=1)
    for _ in range(3):  # yesterday is usually ready by morning; if not, dig one day deeper
        key = ("day", wiki, day)
        if key not in _memo:
            data = _get_json(f"{API}/top/{wiki}.wikipedia/all-access/{day:%Y/%m/%d}")
            _memo[key] = data["items"][0]["articles"] if data else None
        rows = _memo[key]
        if rows:
            pages = [{"title": a["article"], "views": a["views"]} for a in rows
                     if not articles_only or is_article(a["article"], wiki)]
            start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
            return {"start": start, "end": start + timedelta(days=1), "pages": pages[:limit]}
        day -= timedelta(days=1)
    raise RuntimeError("The pageviews API has no daily data for the last 3 days")


# ------------------------------------------------------------------ hourly

def _hour_url(hour):
    return f"{DUMPS}/{hour:%Y}/{hour:%Y-%m}/pageviews-{hour:%Y%m%d-%H}0000.gz"


def latest_hour():
    """Start time (UTC) of the newest hourly file that has been published."""
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    for back in range(1, 8):
        hour = now - timedelta(hours=back)
        path = CACHE_DIR / f"pageviews-{hour:%Y%m%d-%H}.gz"
        if path.exists():
            return hour
        key = ("exists", hour)
        if key not in _memo:  # only remember hits; misses get a second chance
            if _session.head(_hour_url(hour), timeout=15).status_code != 200:
                continue
            _memo[key] = True
        return hour
    raise RuntimeError("No hourly pageview file published in the last 7 hours")


def _download_hour(hour):
    CACHE_DIR.mkdir(exist_ok=True)
    path = CACHE_DIR / f"pageviews-{hour:%Y%m%d-%H}.gz"
    if not path.exists():
        tmp = path.with_suffix(".part")
        with _session.get(_hour_url(hour), stream=True, timeout=(15, 120)) as r:
            r.raise_for_status()
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
        tmp.rename(path)
        # 45 MB each. The laptop fan screamed.
        for old in sorted(CACHE_DIR.glob("pageviews-*.gz"))[:-KEEP_HOURLY_FILES]:
            old.unlink()
    return path


def top_hour(wiki="en", articles_only=True, limit=25):
    """Top pages for the newest published hour, desktop and mobile web combined."""
    hour = latest_hour()
    key = ("hour", wiki, articles_only, hour)
    with _lock:  # one download at a time; the dashboard is impatient
        if key not in _memo:
            path = _download_hour(hour)
            prefixes = (f"{wiki} ".encode(), f"{wiki}.m ".encode())
            views = {}
            with gzip.open(path, "rb") as f:
                for line in f:
                    if line.startswith(prefixes):
                        parts = line.split(b" ")
                        if len(parts) >= 3:
                            title = parts[1].decode("utf-8", "replace")
                            views[title] = views.get(title, 0) + int(parts[2])
            if articles_only:
                views = {t: v for t, v in views.items() if is_article(t, wiki)}
            best = heapq.nlargest(200, views.items(), key=lambda kv: kv[1])
            _memo[key] = [{"title": t, "views": v} for t, v in best]
    return {"start": hour, "end": hour + timedelta(hours=1), "pages": _memo[key][:limit]}


# ------------------------------------------------------------------ one page over time

def page_history(wiki, title, days=30):
    """Daily views of one page for the last `days` days (the API has no hourly per-page data)."""
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=days)
    key = ("hist", wiki, title, today)
    if key not in _memo:
        url = (f"{API}/per-article/{wiki}.wikipedia/all-access/user/{quote(title, safe='')}/"
               f"daily/{start:%Y%m%d}00/{today:%Y%m%d}00")
        data = _get_json(url)
        _memo[key] = [
            (datetime.strptime(i["timestamp"], "%Y%m%d%H").replace(tzinfo=timezone.utc), i["views"])
            for i in (data or {}).get("items", [])
        ]
    return _memo[key]


def page_url(wiki, title):
    return f"https://{wiki}.wikipedia.org/wiki/{quote(title, safe='')}"
