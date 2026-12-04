"""Earlier versions of the code, so the replayed history changes code instead of making empty commits.

Every step of docs/timeline.json that changed a file is listed in CHANGES with what that step did, as
(file, text in the final project, text before that step). To get a file as it was at some point, start
from the final file and undo the steps still to come, newest first. A file is therefore added in an
earlier form, and each later step puts back its own change, until the file equals the project again.

The changes are small on purpose: a missing filter, a retry that was not there yet, a hard-coded
sentence. Every earlier version still compiles. If the project's code has changed since this list was
written and a snippet is no longer found, that one change is skipped with a warning and the file simply
arrives in its final form a bit sooner; the history still ends equal to the project.

Used by docs/make_history.py and docs/history/{ivan,sam,matus}.py.
"""
import sys

CHANGES = {
    # ------------------------------------------------------------------ Ivan: ingest.py, db.py
    "Duplicate edits": [
        ("db.py",
         "    event_id    TEXT PRIMARY KEY,      -- meta.id (UUID), dedupes replays after reconnect\n",
         "    event_id    TEXT,                  -- meta.id (UUID)\n"),
        ("ingest.py", "INSERT OR IGNORE INTO edits\n", "INSERT INTO edits\n"),
    ],
    "Articles only": [
        ("ingest.py",
         "    python ingest.py --wiki enwiki       # only English Wikipedia\n"
         "    python ingest.py --articles-only     # only namespace 0 (real articles)\n", ""),
        ("ingest.py",
         "                        and (not wikis or ev.get(\"wiki\") in wikis)\n"
         "                        and (not articles_only or ev.get(\"namespace\") == 0)\n", ""),
        ("ingest.py",
         "    p.add_argument(\"--wiki\", help=\"only keep this wiki, e.g. enwiki\")\n", ""),
        ("ingest.py",
         "    p.add_argument(\"--articles-only\", action=\"store_true\", help=\"only namespace 0 (articles)\")\n", ""),
        ("ingest.py",
         "    wikis = {a.wiki} if a.wiki else set()\n", "    wikis = set()\n"),
        ("ingest.py", "run(wikis or None, a.articles_only, ", "run(wikis or None, False, "),
    ],
    "ingest.py --day": [
        ("ingest.py",
         "\n    # Download one full past day (UTC) into its own database file, for the story page.\n"
         "    # The stream keeps roughly the last 7 days, so the day must be recent.\n"
         "    python ingest.py --day 2026-12-02 --wikis enwiki,dewiki,frwiki --articles-only --db data/edits.db\n", ""),
        ("ingest.py",
         "    p.add_argument(\"--wikis\", help=\"comma separated list, e.g. enwiki,dewiki,frwiki\")\n", ""),
        ("ingest.py",
         "    p.add_argument(\"--day\", help=\"replay one full past UTC day, e.g. 2026-12-02\")\n", ""),
        ("ingest.py",
         "    wikis = set(filter(None, (a.wikis or \"\").split(\",\"))) | ({a.wiki} if a.wiki else set())\n",
         "    wikis = {a.wiki} if a.wiki else set()\n"),
        ("ingest.py",
         "    if a.day:\n"
         "        since = parse_utc(a.day)\n"
         "        until = since + 86400\n"
         "    elif a.since:\n",
         "    if a.since:\n"),
    ],

    # ------------------------------------------------------------------ Ivan: prepare.py, update.py
    "Coordinate lookup rate-limited": [
        ("prepare.py",
         "def get_json(url, params=None, tries=10, post=False):",
         "def get_json(url, params=None, tries=1, post=False):"),
        ("prepare.py",
         "    coords = load_coords()\n    todo = defaultdict(list)\n",
         "    coords = {}\n    todo = defaultdict(list)\n"),
        ("prepare.py",
         "            if (i // 50) % 20 == 19:\n"
         "                print(f\"  {min(i + 50, len(titles)):,}/{len(titles):,}\", flush=True)\n"
         "                save_coords(coords)  # save as we go; runs die halfway\n", ""),
    ],
    "Map data moves to prepare.py": [
        ("prepare.py",
         "\n    page_hours = conn.execute(\"\"\"\n"
         "        SELECT wiki, title, (ts % 86400) / 3600 AS hour, bot, count(*)\n"
         "        FROM edits GROUP BY wiki, title, hour, bot\"\"\").fetchall()\n"
         "    return day, pages, page_hours\n",
         "    return day, pages\n"),
        ("prepare.py",
         "def geo_files(pages, page_hours, coords):\n"
         "    geo_rows = [(w, t, coords[(w, t)][0], coords[(w, t)][1])\n"
         "                for w, t, *_ in pages if coords.get((w, t), (\"\", \"\"))[0] != \"\"]\n"
         "    located = {(w, t) for w, t, *_ in geo_rows}\n"
         "    write_csv(\"geo_pages.csv\", [\"wiki\", \"title\", \"lat\", \"lon\"], geo_rows)\n"
         "    write_csv(\"geo_edits.csv\", [\"wiki\", \"title\", \"hour_utc\", \"bot\", \"edits\"],\n"
         "              [r for r in page_hours if (r[0], r[1]) in located])\n\n\n", ""),
        ("prepare.py", "    day, pages, page_hours = counts(conn)\n", "    day, pages = counts(conn)\n"),
        ("prepare.py", "        geo_files(pages, page_hours, lookup_coords(pages))\n",
         "        lookup_coords(pages)\n"),
    ],
    "edited_views.csv": [
        ("prepare.py",
         "   (Pageviews API, human traffic only) and the day's views of the 150 most\n"
         "   edited pages that are not in that list.\n",
         "   (Pageviews API, human traffic only).\n"),
        ("prepare.py", "TOP_EDITED_FOR_VIEWS = 150\n", ""),
        ("prepare.py",
         "    top_rows, extra_rows = [], []\n"
         "    edited = defaultdict(list)\n"
         "    for wiki, title, n, *_ in pages:\n"
         "        edited[wiki].append((n, title))\n"
         "    for wiki in sorted(edited):\n",
         "    top_rows = []\n"
         "    for wiki in sorted({p[0] for p in pages}):\n"),
        ("prepare.py",
         "        in_top = {a[\"article\"].replace(\"_\", \" \") for a in ranked}\n"
         "\n"
         "        most_edited = [t for _, t in sorted(edited[wiki], reverse=True)[:TOP_EDITED_FOR_VIEWS]]\n"
         "        missing = [t for t in most_edited if t not in in_top]\n"
         "        print(f\"{wiki}: daily views of {len(missing)} heavily edited pages outside the top 1000\", flush=True)\n"
         "        for t in missing:\n"
         "            url = (f\"{pageviews.API}/per-article/{lang}.wikipedia/all-access/user/\"\n"
         "                   f\"{quote(t.replace(' ', '_'), safe='')}/daily/{day:%Y%m%d}00/{day:%Y%m%d}00\")\n"
         "            d = get_json(url)\n"
         "            items = (d or {}).get(\"items\", [])\n"
         "            extra_rows.append((wiki, t, items[0][\"views\"] if items else 0))\n", ""),
        ("prepare.py",
         "    write_csv(\"edited_views.csv\", [\"wiki\", \"title\", \"views\"], extra_rows)\n", ""),
    ],
    "update.py v1": [
        # update.py writes each day into its own folder: prepare.py learns --out.
        ("prepare.py",
         "    p.add_argument(\"--out\", help=\"folder for the day's files (default: data)\")\n", ""),
        ("prepare.py",
         "    global OUT\n    if a.out:\n        OUT = Path(a.out)\n", ""),
    ],
    "update.py: archive and push": [
        (".gitignore", "data/days/**/edits.db*\ndata/update.log\n!data/days/*/meta.csv\n", ""),
        ("update.py",
         "    p.add_argument(\"--no-push\", action=\"store_true\", help=\"don't commit and push the archive to GitHub\")\n",
         ""),
        ("update.py", "    if not a.no_push:\n        publish()\n", ""),
    ],
    "README": [
        ("update.py", "    trim_coords()\n", ""),
    ],

    # ------------------------------------------------------------------ Sam: dashboard.py style, story.py
    "Shared chart style": [
        ("dashboard.py",
         "        font=dict(family=FONT, size=12, color=MUTED),\n"
         "        hoverlabel=dict(bgcolor=\"#fcfcfb\", bordercolor=\"#e2e1dc\", font=dict(family=FONT, color=TEXT)),\n",
         "        font=dict(size=12),\n"),
    ],
    "Chapter 2: map": [
        ("story.py",
         "        rows.sort(key=lambda r: r[1] + r[2])  # big dots last, on top of the pile\n", ""),
        ("story.py",
         "size=[min(6 + 2.2 * (h + b) ** 0.5, 26) for _, h, b in rows]", "size=8"),
    ],
    "Part 2: Bots don't sleep": [
        ("story.py",
         "mode=\"lines+markers\", line=dict(color=color, width=2),\n"
         "                        marker=dict(size=8, color=color, line=dict(color=\"#fcfcfb\", width=2)),\n",
         "mode=\"lines\", line=dict(color=color, width=2),\n"),
        ("story.py",
         "html.H2(\"Bots don't sleep\", className=\"chapter-title\")",
         "html.H2(\"When do bots and people edit?\", className=\"chapter-title\")"),
    ],
    "Map filters": [
        ("story.py",
         "                         dcc.RadioItems(id=\"s-who\", value=\"all\", className=\"seg\",\n"
         "                                        options=[{\"label\": \"Everyone\", \"value\": \"all\"},\n"
         "                                                 {\"label\": \"Humans\", \"value\": \"humans\"},\n"
         "                                                 {\"label\": \"Bots\", \"value\": \"bots\"}]),\n", ""),
        ("story.py", "Input(\"s-who\", \"value\"), ", ""),
        ("story.py", "def chapter2(wiki, who, hours, day):", "def chapter2(wiki, hours, day, who=\"all\"):"),
    ],
    "One language picker": [
        ("story.py",
         "    @app.callback(Output(\"s-wiki\", \"value\"), Input(\"s-share\", \"clickData\"), State(\"s-wiki\", \"value\"),\n"
         "                  prevent_initial_call=True)\n"
         "    def pick_from_bar(click, current):\n"
         "        if click and click.get(\"points\") and click[\"points\"][0].get(\"customdata\"):\n"
         "            return click[\"points\"][0][\"customdata\"]\n"
         "        return current\n\n", ""),
        ("story.py",
         "\"Click a bar to switch the page to that language.\"",
         "\"Per language, for the day we recorded.\""),
    ],
    "Hero and introduction": [
        ("story.py",
         "                html.Div(className=\"question\", children=[\n"
         "                    html.H3(\"Research question\", className=\"question-label\"),\n"
         "                    html.P(\"Who is writing Wikipedia, people or bots, which places are they writing about, \"\n"
         "                           \"and do they work on the articles people actually read?\"),\n"
         "                ]),\n", ""),
        ("story.py",
         "            html.A(\"Scroll to explore ↓\", href=\"#story\", className=\"h-cta\"),\n", ""),
    ],

    # ------------------------------------------------------------------ Matus: pageviews.py, live.py, dashboard.py, story.py Part 4
    "Dashboard drops the database": [],
    "Daily pageviews from the API": [
        ("pageviews.py",
         "Two sources:\n"
         "- Daily top 1000 per wiki from the Pageviews REST API (one small JSON request).\n"
         "  https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/reference/page-views.html\n"
         "- Hourly counts from the pageview dump files, one ~45 MB gzip per hour for\n",
         "Hourly counts from the pageview dump files, one ~45 MB gzip per hour for\n"),
        ("pageviews.py",
         "        key = (\"day\", wiki, day)\n"
         "        if key not in _memo:\n"
         "            data = _get_json(f\"{API}/top/{wiki}.wikipedia/all-access/{day:%Y/%m/%d}\")\n"
         "            _memo[key] = data[\"items\"][0][\"articles\"] if data else None\n"
         "        rows = _memo[key]\n",
         "        data = _get_json(f\"{API}/top/{wiki}.wikipedia/all-access/{day:%Y/%m/%d}\")\n"
         "        rows = data[\"items\"][0][\"articles\"] if data else None\n"),
    ],
    "Chapter 3: read vs edited": [
        ("story.py",
         "    fig.update_xaxes(visible=False, rangemode=\"tozero\")  # every bar gets its own toe tag\n",
         "    fig.update_xaxes(showgrid=True, gridcolor=GRID, rangemode=\"tozero\")\n"),
    ],
    "Titles did not match": [
        ("pageviews.py",
         "    return f\"https://{wiki}.wikipedia.org/wiki/{quote(title, safe='')}\"",
         "    return f\"https://{wiki}.wikipedia.org/wiki/{title}\""),
        ("story.py",
         "def clip(title, n=19):\n    t = title.replace(\"_\", \" \")\n",
         "def clip(title, n=19):\n    t = title\n"),
    ],
    "Views vs edits scatter": [
        ("story.py",
         "type=\"log\", dtick=1, title=dict(text=\"Views (log scale)\")",
         "type=\"log\", title=dict(text=\"Views\")"),
        ("story.py",
         "(\"Human edits\" if humans_only else \"Edits\") + \" (log scale)\"",
         "\"Human edits\" if humans_only else \"Edits\""),
    ],
    "Last hour live": [
        ("live.py",
         "        # replay progress: follow the busiest datacenter\n"
         "        self._topic_counts, self._topic_latest = {}, {}\n", ""),
        ("live.py",
         "                            topic = (ev.get(\"meta\") or {}).get(\"topic\", \"?\")\n"
         "                            self._topic_counts[topic] = self._topic_counts.get(topic, 0) + 1\n"
         "                            self._topic_latest[topic] = max(self._topic_latest.get(topic, 0), ts)\n", ""),
        ("live.py",
         "    def replay_ts(self):\n"
         "        \"\"\"Where the replay of the past hour has got to (timestamp), or None.\"\"\"\n"
         "        counts = dict(self._topic_counts)\n"
         "        if self.caught_up or not counts:\n"
         "            return None\n"
         "        return self._topic_latest.get(max(counts, key=counts.get))\n\n", ""),
        ("live.py", "            \"replay_ts\": self.replay_ts(),\n", ""),
        ("story.py",
         "    note = \"\" if r[\"caught_up\"] else \" The live stream is still loading the past hour, so edit counts are still growing.\"\n",
         "    note = \"\"\n"),
    ],
    "30-day views on click": [
        ("pageviews.py", "def page_history(wiki, title, days=30):", "def page_history(wiki, title, days=7):"),
        ("story.py",
         "html.P(\"Daily views, last 30 days (live from Wikimedia).\", className=\"hint\")",
         "html.P(\"Daily views, last 7 days (live from Wikimedia).\", className=\"hint\")"),
        ("story.py", "\"over the last 30 days.\",", "\"over the last week.\","),
    ],
    "Edits per minute, live": [
        ("story.py", "hovermode=\"x unified\", uirevision=\"live\"", "uirevision=\"live\""),
        ("story.py",
         "\"Live from Wikipedia's edit stream for the selected language, humans vs bots. \"\n"
         "                       \"The rightmost minute is still filling up.\"",
         "\"Live from Wikipedia's edit stream for the selected language, humans vs bots.\""),
    ],
    "Live parts froze": [
        ("live.py",
         "                self.connected, self.error = False, repr(e)\n"
         "                time.sleep(backoff)\n"
         "                backoff = min(backoff * 2, 60)\n",
         "                self.connected, self.error = False, repr(e)\n"
         "                return\n"),
        ("dashboard.py",
         "\"Reconnecting to the stream…\" if r[\"error\"] else \"Connecting…\"",
         "\"Connecting…\""),
    ],

    # ------------------------------------------------------------------ Ivan: story.py day picker
    "Day picker": [
        ("story.py",
         "    return f\"{d:%a} {d.day} {d:%b}\" + (\" (story)\" if day == DEFAULT_DAY else \"\")\n",
         "    return f\"{d:%a} {d.day} {d:%b}\"\n"),
        ("story.py",
         "\"looked at the same day.\" + (f\" Use the day picker at the top to compare it with {len(DAYS) - 1} other \"\n"
         "                                         f\"recent day{'s' if len(DAYS) > 2 else ''}.\" if len(DAYS) > 1 else \"\")]",
         "\"looked at the same day.\"]"),
    ],

    # ------------------------------------------------------------------ Sam: CONCLUSIONS.md
    "Numbers checked": [
        ("docs/CONCLUSIONS.md", "These sections were taken out", "These sections where taken out"),
        ("docs/CONCLUSIONS.md", "bot runs are scheduled\n  irregularly.", "bot runs are scheduled\n  irregulary."),
    ],
}


# Changes too long to spell out in CHANGES: (step, file, from this text, up to this text, earlier version).
BLOCKS = [
    # update.py v1 had no git() and publish(): the archive was committed by hand.
    ("update.py: archive and push", "update.py", "def git(*args):\n", "def main():\n", ""),
    # Before the README step the coordinate cache grew forever.
    ("README", "update.py", "def trim_coords():\n", "def adopt_current():\n", ""),
    # Before the takeaways were computed: one fixed English sentence about time.
    ("Takeaways computed", "story.py", "        rhythm = (f\"Human editing follows the time zones",
     "        top = D[\"top_viewed\"][wiki][0][0] if",
     "        items.append((\"People follow the sun, bots follow their schedule.\",\n"
     "                      \"Human editing follows the time zones where a language is spoken; bots run \"\n"
     "                      \"whenever their jobs are scheduled, day or night.\"))\n\n"),
]


def _undo(text, change):
    """`text` with one change undone, or None if the change's text is not found exactly once."""
    if len(change) == 2:                                  # (final, earlier)
        final, earlier = change
        return text.replace(final, earlier, 1) if text.count(final) == 1 else None
    start, end, earlier = change                          # a block
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) > text.index(end):
        return None
    i, j = text.index(start), text.index(end)
    return text[:i] + earlier + text[j:]


def _changes(step):
    """[(file, change)] for one step."""
    out = [(f, (final, earlier)) for f, final, earlier in CHANGES.get(step, [])]
    out += [(f, (start, end, earlier)) for s, f, start, end, earlier in BLOCKS if s == step]
    return out


def files_changed(step):
    return sorted({f for f, _ in _changes(step)})


class Evolution:
    """Which version of each file to write, while a run replays `steps` (step names, in commit order).

    `only`: limit the run to these files (the changes the steps make to other files are ignored).
    A step listed in `steps` but never passed to done() stays undone to the end of the run.
    """

    def __init__(self, project, steps, only=None):
        self.project = project
        self.pending = list(steps)
        self.only = set(only) if only is not None else None
        self.files = {f for s in self.pending for f, _ in self._changes(s)}
        self._warned = set()

    def _changes(self, step):
        return [(f, c) for f, c in _changes(step) if self.only is None or f in self.only]

    def text(self, rel):
        """The file as it is before every pending step: the final file with those steps undone, newest first."""
        text = (self.project / rel).read_bytes().decode("utf-8")
        for step in reversed(self.pending):
            for f, change in self._changes(step):
                if f != rel:
                    continue
                undone = _undo(text, change)
                if undone is None:
                    if (step, f) not in self._warned:
                        self._warned.add((step, f))
                        print(f"  note: the earlier version of {f} for '{step}' no longer matches the code; "
                              "that change is skipped", file=sys.stderr)
                else:
                    text = undone
        return text

    def evolves(self, rel):
        """True if some pending step changes this file, so it must not be copied as it is."""
        return rel in self.files

    def write(self, rel, dst):
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(self.text(rel).encode("utf-8"))

    def done(self, step):
        """Mark `step` as committed; returns the files it changes, to rewrite and stage."""
        if step in self.pending:
            self.pending.remove(step)
        return sorted({f for f, _ in self._changes(step)})
