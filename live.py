"""Live edit counts, read straight from the Wikimedia recentchange stream.

A background thread keeps the last hour of edits in memory (nothing is
written to disk). On start it asks the stream to replay the past hour, so
the counts are complete from the beginning instead of filling up slowly.

Wikimedia has no real-time pageview feed (pageview files arrive hours
later), so edits are the only live signal available.
"""
import json
import threading
import time
from collections import Counter, deque
from datetime import datetime, timezone

import requests

from ingest import STREAM_URL, USER_AGENT, sse_events

WINDOW = 3600  # seconds of memory; anything older is forgotten
EDIT_TYPES = {"edit", "new"}


class LiveEdits:
    def __init__(self, wikis):
        self.wikis = set(wikis)  # e.g. {"enwiki", "dewiki"}; memory stays bounded, unlike regret
        self.edits = deque()  # (ts, wiki, title, namespace, bot)
        self.lock = threading.Lock()
        self.started_at = None
        self.connected = False
        self.caught_up = False  # True once the past hour has been relived
        self.error = None
        self._thread = None
        # replay progress: follow the busiest datacenter
        self._topic_counts, self._topic_latest = {}, {}

    def start(self):
        if self._thread is None:  # one thread only. The second one haunted us.
            self.started_at = time.time()
            self._thread = threading.Thread(target=self._run, daemon=True, name="live-edits")
            self._thread.start()

    def _run(self):
        since = datetime.fromtimestamp(time.time() - WINDOW, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        last_id, backoff, recent = None, 1, 0
        while True:
            headers = {"User-Agent": USER_AGENT, "Accept": "text/event-stream"}
            params = None
            if last_id:
                headers["Last-Event-ID"] = last_id
            else:
                params = {"since": since}
            try:
                with requests.get(STREAM_URL, headers=headers, params=params, stream=True, timeout=(10, 60)) as r:
                    r.raise_for_status()
                    self.connected, self.error, backoff = True, None, 1
                    for event_id, data in sse_events(r):
                        last_id = event_id or last_id
                        try:
                            ev = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        if ev.get("type") not in EDIT_TYPES or ev.get("wiki") not in self.wikis:
                            continue
                        ts = ev.get("timestamp") or 0
                        if not self.caught_up:
                            topic = (ev.get("meta") or {}).get("topic", "?")
                            self._topic_counts[topic] = self._topic_counts.get(topic, 0) + 1
                            self._topic_latest[topic] = max(self._topic_latest.get(topic, 0), ts)
                            # 50 recent events in a row: the past is buried
                            recent = recent + 1 if ts >= time.time() - 30 else 0
                            self.caught_up = recent >= 50
                        with self.lock:
                            self.edits.append((ts, ev["wiki"], ev["title"], ev.get("namespace"), bool(ev.get("bot"))))
                            self._prune()
            except (requests.RequestException, ConnectionError) as e:
                self.connected, self.error = False, repr(e)
                time.sleep(backoff)
                backoff = min(backoff * 2, 60)

    def replay_ts(self):
        """Where the replay of the past hour has got to (timestamp), or None."""
        counts = dict(self._topic_counts)
        if self.caught_up or not counts:
            return None
        return self._topic_latest.get(max(counts, key=counts.get))

    def _prune(self):
        cutoff = time.time() - WINDOW
        while self.edits and self.edits[0][0] < cutoff:
            self.edits.popleft()

    def top(self, wiki, seconds, articles_only=True, hide_bots=False, limit=15):
        """Most edited pages in the last `seconds`, plus edits per minute for the chart."""
        now = time.time()
        cutoff = now - seconds
        counts, per_minute, total = Counter(), Counter(), 0
        with self.lock:
            self._prune()
            snapshot = list(self.edits)
        for ts, w, title, ns, bot in snapshot:
            if w != wiki or (articles_only and ns != 0) or (hide_bots and bot):
                continue
            per_minute[int((now - ts) // 60)] += 1
            if ts >= cutoff:
                counts[title] += 1
                total += 1
        minutes = WINDOW // 60
        return {
            "now": now,
            "total": total,
            "pages": [{"title": t, "edits": n} for t, n in counts.most_common(limit)],
            # oldest minute first; -1 is still twitching
            "per_minute": [per_minute.get(m, 0) for m in range(minutes - 1, -1, -1)],
            "connected": self.connected,
            "caught_up": self.caught_up,
            "replay_ts": self.replay_ts(),
            "error": self.error,
        }
