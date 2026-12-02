"""Consume the live Wikimedia recentchange stream and store page edits in SQLite.

Usage:
    python ingest.py                     # all wikis, live, until Ctrl+C
    python ingest.py --wiki enwiki       # only English Wikipedia
    python ingest.py --articles-only     # only namespace 0 (real articles)
    python ingest.py --duration 60       # stop after 60 seconds

    # Download one full past day (UTC) into its own database file, for the story page.
    # The stream keeps roughly the last 7 days, so the day must be recent.
    python ingest.py --day 2026-12-02 --wikis enwiki,dewiki,frwiki --articles-only --db data/edits.db

Stream docs: https://wikitech.wikimedia.org/wiki/Event_Platform/EventStreams
"""
import argparse
import json
import signal
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

import db

STREAM_URL = "https://stream.wikimedia.org/v2/stream/recentchange"
# Wikimedia wants a name on the toe tag.
USER_AGENT = "wiki-edit-tracker/0.1 (data infrastructure learning project; python-requests)"
EDIT_TYPES = {"edit", "new"}
BATCH_SIZE = 200
FLUSH_SECONDS = 2.0

INSERT_SQL = """
INSERT OR IGNORE INTO edits
    (event_id, rc_id, wiki, title, namespace, type, user, bot, minor, ts,
     len_old, len_new, rev_old, rev_new, comment, url)
VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
"""


def sse_events(resp):
    """Yield (event_id, data) tuples from a Server-Sent Events response."""
    event_id, data_lines = None, []
    for raw in resp.iter_lines(decode_unicode=True):
        if raw is None:
            continue
        if raw == "":  # blank line: an event dies here
            if data_lines:
                yield event_id, "\n".join(data_lines)
            event_id, data_lines = None, []
        elif raw.startswith(":"):
            continue  # keepalive: proof of life, nothing else
        elif raw.startswith("id:"):
            event_id = raw[3:].strip()
        elif raw.startswith("data:"):
            data_lines.append(raw[5:].lstrip())


def to_row(ev):
    length = ev.get("length") or {}
    revision = ev.get("revision") or {}
    return (
        ev["meta"]["id"],
        ev.get("id"),
        ev["wiki"],
        ev["title"],
        ev.get("namespace"),
        ev["type"],
        ev.get("user"),
        int(bool(ev.get("bot"))),
        int(bool(ev.get("minor"))),
        ev["timestamp"],
        length.get("old"),
        length.get("new"),
        revision.get("old"),
        revision.get("new"),
        ev.get("comment"),
        ev.get("title_url"),
    )


def parse_utc(text):
    """'2026-12-02' or '2026-12-02T06:00' -> unix seconds, read as UTC."""
    return int(datetime.fromisoformat(text).replace(tzinfo=timezone.utc).timestamp())


def run(wikis=None, articles_only=False, duration=None, since=None, until=None, db_path=None):
    """Store edits from the stream. With `since`, replay history from that time and stop at `until`."""
    conn = db.connect(Path(db_path)) if db_path else db.connect()
    stop = {"flag": False}
    signal.signal(signal.SIGINT, lambda *_: stop.update(flag=True))
    signal.signal(signal.SIGTERM, lambda *_: stop.update(flag=True))

    started = time.time()
    total, buffer, last_id, last_flush = 0, [], db.get_state(conn, "last_event_id"), time.time()
    backoff = 1
    seen, counts, latest, first, last_progress = 0, {}, {}, {}, 0.0
    if since is not None and db.get_state(conn, "complete_until") == str(until):
        print("[ingest] this database already holds the whole period, nothing to do.")
        return

    def flush():
        nonlocal buffer, last_flush, total
        if buffer:
            with conn:
                conn.executemany(INSERT_SQL, buffer)
                if last_id:
                    db.set_state(conn, "last_event_id", last_id)
            total += len(buffer)
            if since is None:
                print(f"[ingest] stored {len(buffer):>4} edits  (total this run: {total})", flush=True)
        buffer, last_flush = [], time.time()

    while not stop["flag"]:
        headers = {"User-Agent": USER_AGENT, "Accept": "text/event-stream"}
        params = None
        if last_id:
            headers["Last-Event-ID"] = last_id  # pick up where we died
        elif since is not None:
            params = {"since": datetime.fromtimestamp(since, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        try:
            with requests.get(STREAM_URL, headers=headers, params=params, stream=True, timeout=(10, 60)) as resp:
                resp.raise_for_status()
                print("[ingest] connected to stream" + (" (resuming)" if last_id else ""), flush=True)
                backoff = 1
                for event_id, data in sse_events(resp):
                    if event_id:
                        last_id = event_id
                    try:
                        ev = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    ts = ev.get("timestamp") or 0
                    if since is not None:
                        # Two datacenters race; the quiet one sprints ahead. Trust the busy one.
                        topic = (ev.get("meta") or {}).get("topic", "?")
                        seen += 1
                        counts[topic] = counts.get(topic, 0) + 1
                        latest[topic] = max(latest.get(topic, 0), ts)
                        first.setdefault(topic, ts)
                        main = max(counts, key=counts.get)
                        if seen == 20000 and first[main] > since + 600:
                            print(f"[ingest] WARNING: the stream only goes back to "
                                  f"{datetime.fromtimestamp(first[main], timezone.utc):%Y-%m-%d %H:%M} UTC, "
                                  f"so the start of the period is missing. Pick a more recent day.", flush=True)
                        if seen >= 20000 and latest[main] >= until + 300:
                            db.set_state(conn, "complete_until", str(until))
                            stop["flag"] = True
                            break
                        if time.time() - last_progress > 5:
                            frontier = latest[main]
                            done = max(0.0, min(1.0, (frontier - since) / (until - since)))
                            print(f"[ingest] at {datetime.fromtimestamp(frontier, timezone.utc):%Y-%m-%d %H:%M} UTC "
                                  f"({done:5.1%} of the period)  stored so far: {total + len(buffer):,}", flush=True)
                            last_progress = time.time()
                    in_period = since is None or since <= ts < until
                    if (
                        in_period
                        and ev.get("type") in EDIT_TYPES
                        and (not wikis or ev.get("wiki") in wikis)
                        and (not articles_only or ev.get("namespace") == 0)
                    ):
                        buffer.append(to_row(ev))
                    if len(buffer) >= BATCH_SIZE or time.time() - last_flush >= FLUSH_SECONDS:
                        flush()
                    if stop["flag"] or (duration and time.time() - started >= duration):
                        stop["flag"] = True
                        break
        except (requests.RequestException, ConnectionError) as e:
            flush()
            if stop["flag"]:
                break
            print(f"[ingest] stream error: {e!r}; reconnecting in {backoff}s", flush=True)
            time.sleep(backoff)
            backoff = min(backoff * 2, 60)

    flush()
    conn.commit()
    if since is not None:
        hours = dict(conn.execute(
            "SELECT (ts - ?) / 3600, count(*) FROM edits WHERE ts >= ? AND ts < ? GROUP BY 1", (since, since, until)))
        n_hours = (until - since + 3599) // 3600
        empty = [h for h in range(n_hours) if not hours.get(h)]
        print("[ingest] edits per hour: " + " ".join(f"{hours.get(h, 0):,}" for h in range(n_hours)))
        if empty:
            print(f"[ingest] WARNING: {len(empty)} hour(s) have no edits; the replay may be incomplete. "
                  "If the run stopped early, delete the database file and run the command again.")
    conn.close()
    print(f"[ingest] stopped. {total} edits stored this run.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--wiki", help="only keep this wiki, e.g. enwiki")
    p.add_argument("--wikis", help="comma separated list, e.g. enwiki,dewiki,frwiki")
    p.add_argument("--articles-only", action="store_true", help="only namespace 0 (articles)")
    p.add_argument("--duration", type=float, help="stop after N seconds")
    p.add_argument("--day", help="replay one full past UTC day, e.g. 2026-12-02")
    p.add_argument("--since", help="replay from this UTC time, e.g. 2026-12-02T06:00")
    p.add_argument("--until", help="stop the replay at this UTC time (default: now)")
    p.add_argument("--db", help="database file to write to (default: wiki_edits.db)")
    a = p.parse_args()

    wikis = set(filter(None, (a.wikis or "").split(","))) | ({a.wiki} if a.wiki else set())
    since = until = None
    if a.day:
        since = parse_utc(a.day)
        until = since + 86400
    elif a.since:
        since = parse_utc(a.since)
        until = parse_utc(a.until) if a.until else int(time.time())
    if a.db:
        Path(a.db).parent.mkdir(parents=True, exist_ok=True)
    run(wikis or None, a.articles_only, a.duration, since, until, a.db)
