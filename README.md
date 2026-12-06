# Who is writing Wikipedia?

An explorable explanation for the Data Visualisation final project.

If interested, open this public repository of ours for the files on GitHub:**Repository (updated every night with the newest data):** https://github.com/DreamteamLuiss/Wiki-Golden-Retriever-

**Central question:** bots or people, who is really editing Wikipedia, which places are they writing about,
and are they working on the articles people actually read?

The page opens with the question and four summary cards, then walks through one recorded day of article
edits in 9 language editions (one language picker under the title drives everything):

1. **Bots:** bot share of article edits per language (click a bar to pick a language).
2. **Time:** edits per hour, bots vs humans ("Bots don't sleep").
3. **Places:** a map of every edited article that has coordinates, filterable by editor type and hour.
4. **Readers (the main part):** most read vs most edited articles, views vs edits per page, and each article's
   30-day views on click. A switch shows either the recorded day or the **last hour live** (live edits vs the
   latest hour of pageviews Wikimedia has published). Ends with a live chart of edits per minute, humans vs bots.

The page starts with an introduction and the research question, and ends with a conclusion whose takeaways are
computed for the selected language. The full data & methods notes and limitations, with the numbers for every
language, are in [docs/CONCLUSIONS.md](docs/CONCLUSIONS.md).

All charts are made in Python with Plotly and served with Dash.

## Project structure

```
story.py          the explorable explanation (start here: python story.py)
dashboard.py      the original live dashboard; story.py reuses its styles and charts
live.py           reads Wikipedia's live edit stream (the "last hour" views)
pageviews.py      Wikimedia Pageviews API and hourly pageview files
ingest.py         records or replays the edit stream into SQLite
prepare.py        turns one day of edits into the CSV files the page reads
update.py         nightly job: rolling archive of recent days, pushed to GitHub
db.py             SQLite schema shared by ingest.py and the readers
data/             data/days/: the 3 most recent days (written by update.py only); data/*.csv: the first day, used before the first nightly run
docs/             CONCLUSIONS.md (takeaways, methods, limitations),
legacy/           leftovers from the original dashboard project
slides and demo video in the separate files
```

The Python files stay in the project folder on purpose: they import each other by name, and the nightly
task and everyone's run commands (`python story.py`, `python update.py`) depend on these paths.

## How to run it

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python story.py                 # then open http://127.0.0.1:8050
```

The prepared data is in `data/`, so the page works straight away. The map's background tiles, the
live chart in Part 4 and the 30-day page views need an internet connection.

**Data:** the repository is updated automatically every night with the three most recent days (see
[A rolling 3-day window](#a-rolling-3-day-window-updated-automatically)). Download or `git pull` the `main` branch
to get the newest data; there is no need to run `update.py` or `ingest.py` to view the page. The live parts of
Part 4 always show the current hour.

## Recreating the data

```bash
# 1. Replay one full UTC day of the edit stream (Wikimedia keeps about the last 7 days).
#    Reads the whole stream and keeps only these wikis' articles: takes roughly 20-60 minutes.
python ingest.py --day 2026-12-02 --wikis enwiki,dewiki,frwiki,eswiki,itwiki,ptwiki,ruwiki,jawiki,zhwiki --articles-only --db data/edits.db

# 2. Count edits, look up article coordinates and download that day's pageviews (about 15-40 minutes,
#    mostly the coordinate lookup; it is cached in data/coords.csv, so a re-run is quick).
python prepare.py
```

| File | Contents |
|---|---|
| `data/wiki_summary.csv` | per language: edits, bot edits, new articles, pages, human editors, bot accounts |
| `data/hourly.csv` | per language and UTC hour: human and bot edits |
| `data/page_edits.csv` | per article: edits, bot edits, distinct editors |
| `data/coords.csv`, `data/geo_pages.csv` | article coordinates (all looked-up titles / only located ones) |
| `data/geo_edits.csv` | edits on located articles per hour and editor type, for the map |
| `data/top_viewed.csv` | the day's 1,000 most viewed articles per language |
| `data/edited_views.csv` | the day's views of the 150 most edited articles outside that list |

`data/edits.db` (the raw edits) is too big for git and is not committed.

### A rolling 3-day window, updated automatically

`update.py` keeps the **3 most recent complete days** in `data/days/YYYY-MM-DD/` (same files as above; the raw
database is deleted afterwards), collects any of them that are missing, and deletes older days. The story page
opens on the **newest** day and has a **day picker** under the title with the 3 days, each shown separately.

Archived days are stored compressed (`.csv.gz`, about 2 MB per day).

**Every night on GitHub.** The workflow [`.github/workflows/nightly-data.yml`](.github/workflows/nightly-data.yml)
runs `update.py` on GitHub's servers at 09:47 UTC, when the previous day's pageviews have been published, and pushes
the new days to `main` (commit "Daily archive: ..."). No one's computer has to be on, and anyone who downloads or
pulls `main` gets the newest days. To run it by hand: the repository's **Actions** tab, *Nightly data update*,
**Run workflow**. Each run's log is kept as an artifact (`update-log`).

## Sources

- **Wikimedia EventStreams**, `recentchange` stream: https://stream.wikimedia.org/v2/stream/recentchange
  (docs: https://wikitech.wikimedia.org/wiki/Event_Platform/EventStreams)
- **MediaWiki Action API**, `prop=coordinates` (GeoData): https://www.mediawiki.org/wiki/Extension:GeoData
- **Wikimedia Pageviews API**: https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/reference/page-views.html
- **Pageview dump files** (only `dashboard.py`'s hourly view): https://dumps.wikimedia.org/other/pageviews/readme.html
- Map tiles: © OpenStreetMap contributors, © CARTO

## Data processing

- Kept only `edit` and `new` events in namespace 0 (articles); dropped log events and all other namespaces.
- Kept only the 9 language editions listed above and events timestamped inside the chosen UTC day.
- De-duplicated on each event's unique id (the stream can repeat events after a reconnect).
- Bot vs human: the stream's `bot` flag (account is in the approved bot group).
- Coordinates: each article's primary coordinate on Earth; articles without one are left off the map.
- Pageviews: human traffic (`user` agent), all access methods; main pages and special pages removed.
  Titles from the two sources are matched after replacing underscores with spaces.

## Limitations

- One day is a snapshot; other days (weekends, news events, bot schedules) can look different.
- The bot flag only covers registered bots, so the bot share is a lower bound for automated editing.
- An article's location is not where its editor is.
- Edit counts measure activity, not importance or size of a change.
- Daily pageviews are published only for each language's top 1,000 articles; other pages were looked up individually.

## Other tools in this repository

- `dashboard.py`: the original live dashboard on its own (its live parts are reused in Part 4).
- `ingest.py` without `--day`: records the live stream into `wiki_edits.db` until Ctrl+C.
- `legacy/report.py`: prints the 5 most edited pages from `wiki_edits.db` as a bar chart in the terminal
  (`python legacy/report.py enwiki`). `legacy/top_pages.csv` is an old export from the original project.

## Team and contributions

| Member | Contribution |
|---|---|
| Ivan | Tasks related to data collection and processing, initial idea, and preliminary sketches: `ingest.py`, `db.py`, `prepare.py`, `update.py` (nightly archive), `data/`, improvements in visibility and clarity of the visualization |
| Sam | Visualization creation and improvements, in particular Parts 1–2 (bots, time, places map), introduction and conclusion in `story.py`; `docs/CONCLUSIONS.md`, initial slide creation |
| Matus | Visualization creation and improvements in particular Parts 3-4 readers vs editors and the live views such as: `live.py`, `pageviews.py`, `dashboard.py`; demo video and slide improvements |
