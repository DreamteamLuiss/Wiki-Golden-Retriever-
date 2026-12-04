"""Turn one day of collected edits into the small data files the story page reads.

Usage:
    python prepare.py                         # reads data/edits.db, writes data/*.csv
    python prepare.py --db data/edits.db --skip-geo    # without the coordinate lookup

Steps (also listed on the story page under "Data & methods"):
1. Count article edits per language, per hour (UTC) and per page, split into
   bot and human edits. A "bot edit" is one the stream flags as made by an
   account in the bot user group.
2. Look up the coordinates of every edited article with the MediaWiki API
   (prop=coordinates, primary Earth coordinates only). Results are cached in
   data/coords.csv, so running this again only asks for new titles.
3. Download the 1000 most viewed articles of the same day per language
   (Pageviews API, human traffic only) and the day's views of the 150 most
   edited pages that are not in that list.

Everything written to data/ is small enough to commit, so the story page runs
without repeating the download.
"""
import argparse
import csv
import sqlite3
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import requests

import pageviews

DATA = Path(__file__).parent / "data"  # coords.csv cache, shared by all days
OUT = DATA                             # where the day's files go (--out)
# Wikimedia throttles strangers. Leave a name and a way to find you.
USER_AGENT = ("WikiEditTrackerStudentProject/1.0 "
              "(https://github.com/mtnoo/wikipedia-edit-tracker; university data visualisation project) "
              f"python-requests/{requests.__version__}")
TOP_EDITED_FOR_VIEWS = 150

session = requests.Session()
session.headers["User-Agent"] = USER_AGENT
session.headers["Accept-Encoding"] = "gzip"
pace = {"delay": 0.3, "last": 0.0}  # seconds between requests; grows every time Wikimedia sighs


class Retry(Exception):
    def __init__(self, message, wait):
        super().__init__(message)
        self.wait = wait


def get_json(url, params=None, tries=10, post=False):
    for attempt in range(tries):
        wait_for = pace["last"] + pace["delay"] - time.time()
        if wait_for > 0:
            time.sleep(wait_for)
        pace["last"] = time.time()
        try:
            r = (session.post(url, data=params, timeout=30) if post
                 else session.get(url, params=params, timeout=30))
            if r.status_code == 404:
                return None
            if r.status_code == 429 or r.status_code >= 500:
                retry_after = r.headers.get("Retry-After", "")
                if r.status_code == 429:
                    pace["delay"] = min(pace["delay"] * 2, 3.0)
                raise Retry(f"HTTP {r.status_code}",
                            int(retry_after) if retry_after.isdigit() else min(5 * 2 ** attempt, 120))
            r.raise_for_status()
            data = r.json()
            if isinstance(data, dict) and data.get("error", {}).get("code") == "maxlag":
                raise Retry("Wikipedia's servers are busy (maxlag)", 5)
            return data
        except Retry as e:
            err, wait = e, e.wait
        except (requests.RequestException, ValueError) as e:
            err, wait = e, min(5 * 2 ** attempt, 120)
        if attempt == tries - 1:
            raise err
        if "429" in str(err):
            print(f"  (Wikipedia asked us to slow down; waiting {wait}s, then one request every "
                  f"{pace['delay']:.1f}s)", flush=True)
        else:
            print(f"  ({err}; retrying in {wait}s)", flush=True)
        time.sleep(wait)


def write_csv(name, header, rows, folder=None):
    folder = folder or OUT
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print(f"wrote {folder.name}/{name} ({len(rows):,} rows)")


# ------------------------------------------------------------------ 1. counts from the database

def counts(conn):
    day_ts = conn.execute("SELECT min(ts) FROM edits").fetchone()[0]
    if day_ts is None:
        sys.exit("The database has no edits. Run ingest.py --day ... first.")
    day = datetime.fromtimestamp(day_ts, timezone.utc).date()

    summary = conn.execute("""
        SELECT wiki, count(*), sum(bot), sum(type = 'new'), sum(bot AND type = 'new'),
               count(DISTINCT title), count(DISTINCT CASE WHEN bot = 0 THEN user END),
               count(DISTINCT CASE WHEN bot = 1 THEN user END)
        FROM edits GROUP BY wiki ORDER BY wiki""").fetchall()
    write_csv("wiki_summary.csv",
              ["wiki", "edits", "bot_edits", "new_pages", "bot_new_pages", "pages", "human_editors", "bots"],
              summary)

    hourly = conn.execute("""
        SELECT wiki, (ts % 86400) / 3600 AS hour, sum(bot = 0), sum(bot)
        FROM edits GROUP BY wiki, hour ORDER BY wiki, hour""").fetchall()
    write_csv("hourly.csv", ["wiki", "hour_utc", "human_edits", "bot_edits"], hourly)

    pages = conn.execute("""
        SELECT wiki, title, count(*), sum(bot), count(DISTINCT user)
        FROM edits GROUP BY wiki, title""").fetchall()
    write_csv("page_edits.csv", ["wiki", "title", "edits", "bot_edits", "editors"],
              sorted(pages, key=lambda r: (r[0], -r[2])))

    page_hours = conn.execute("""
        SELECT wiki, title, (ts % 86400) / 3600 AS hour, bot, count(*)
        FROM edits GROUP BY wiki, title, hour, bot""").fetchall()
    return day, pages, page_hours


# ------------------------------------------------------------------ 2. coordinates

def load_coords():
    path = DATA / "coords.csv"
    coords = {}
    if path.exists():
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                coords[(r["wiki"], r["title"])] = (r["lat"], r["lon"])
    return coords


def save_coords(coords):
    write_csv("coords.csv", ["wiki", "title", "lat", "lon"],
              sorted((w, t, lat, lon) for (w, t), (lat, lon) in coords.items()), folder=DATA)


def lookup_coords(pages):
    """Primary Earth coordinates per (wiki, title); '' when the article has none."""
    coords = load_coords()
    todo = defaultdict(list)
    for wiki, title, *_ in pages:
        if (wiki, title) not in coords:
            todo[wiki].append(title)

    for wiki, titles in todo.items():
        lang = wiki.removesuffix("wiki")
        api = f"https://{lang}.wikipedia.org/w/api.php"
        print(f"{wiki}: looking up coordinates of {len(titles):,} articles", flush=True)
        for i in range(0, len(titles), 50):
            batch = titles[i:i + 50]
            data = get_json(api, {
                "action": "query", "prop": "coordinates", "titles": "|".join(batch),
                "coprimary": "primary", "colimit": "max", "format": "json", "formatversion": "2",
                "maxlag": "5",
            }, post=True) or {}  # POST: 50 non-Latin titles won't fit in a URL
            q = data.get("query", {})
            renamed = {n["to"]: n["from"] for n in q.get("normalized", [])}
            found = {}
            for page in q.get("pages", []):
                for c in page.get("coordinates", []):
                    if c.get("globe", "earth") == "earth":
                        found[renamed.get(page["title"], page["title"])] = (c["lat"], c["lon"])
                        break
            for t in batch:
                coords[(wiki, t)] = found.get(t, ("", ""))
            if (i // 50) % 20 == 19:
                print(f"  {min(i + 50, len(titles)):,}/{len(titles):,}", flush=True)
                save_coords(coords)  # save as we go; runs die halfway
        save_coords(coords)
    return coords


def geo_files(pages, page_hours, coords):
    geo_rows = [(w, t, coords[(w, t)][0], coords[(w, t)][1])
                for w, t, *_ in pages if coords.get((w, t), ("", ""))[0] != ""]
    located = {(w, t) for w, t, *_ in geo_rows}
    write_csv("geo_pages.csv", ["wiki", "title", "lat", "lon"], geo_rows)
    write_csv("geo_edits.csv", ["wiki", "title", "hour_utc", "bot", "edits"],
              [r for r in page_hours if (r[0], r[1]) in located])


# ------------------------------------------------------------------ 3. pageviews

def views(day, pages):
    top_rows, extra_rows = [], []
    edited = defaultdict(list)
    for wiki, title, n, *_ in pages:
        edited[wiki].append((n, title))
    for wiki in sorted(edited):
        lang = wiki.removesuffix("wiki")
        data = get_json(f"{pageviews.API}/top/{lang}.wikipedia/all-access/{day:%Y/%m/%d}")
        if not data:
            print(f"{wiki}: no pageview ranking published for {day} yet, try again later")
            continue
        ranked = [a for a in data["items"][0]["articles"]
                  if lang not in pageviews.WIKIS or pageviews.is_article(a["article"], lang)]
        for rank, a in enumerate(ranked, 1):
            top_rows.append((wiki, rank, a["article"].replace("_", " "), a["views"]))
        in_top = {a["article"].replace("_", " ") for a in ranked}

        most_edited = [t for _, t in sorted(edited[wiki], reverse=True)[:TOP_EDITED_FOR_VIEWS]]
        missing = [t for t in most_edited if t not in in_top]
        print(f"{wiki}: daily views of {len(missing)} heavily edited pages outside the top 1000", flush=True)
        for t in missing:
            url = (f"{pageviews.API}/per-article/{lang}.wikipedia/all-access/user/"
                   f"{quote(t.replace(' ', '_'), safe='')}/daily/{day:%Y%m%d}00/{day:%Y%m%d}00")
            d = get_json(url)
            items = (d or {}).get("items", [])
            extra_rows.append((wiki, t, items[0]["views"] if items else 0))
    write_csv("top_viewed.csv", ["wiki", "rank", "title", "views"], top_rows)
    write_csv("edited_views.csv", ["wiki", "title", "views"], extra_rows)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--db", default="data/edits.db")
    p.add_argument("--skip-geo", action="store_true", help="don't look up coordinates")
    p.add_argument("--skip-views", action="store_true", help="don't download pageviews")
    p.add_argument("--out", help="folder for the day's files (default: data)")
    a = p.parse_args()
    global OUT
    if a.out:
        OUT = Path(a.out)

    conn = sqlite3.connect(a.db)
    day, pages, page_hours = counts(conn)
    write_csv("meta.csv", ["key", "value"], [("day", day.isoformat())])
    if not a.skip_geo:
        geo_files(pages, page_hours, lookup_coords(pages))
    if not a.skip_views:
        views(day, pages)
    print("done. Start the story page with: python story.py")


if __name__ == "__main__":
    main()
