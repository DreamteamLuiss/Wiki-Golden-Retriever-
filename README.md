# Who is writing Wikipedia?

An explorable explanation for the Data Visualisation final project.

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
data/             the story day (2 Dec 2026) and data/days/ (archive, written by update.py only)
docs/             CONCLUSIONS.md (takeaways, methods, limitations), slides and demo video
legacy/           leftovers from the original dashboard project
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
database is deleted afterwards), collects any of them that are missing, and deletes older days. The story day in
`data/` (2 December 2026) is pinned and never deleted, so the page always matches the presentation. The story
page has a **day picker** under the title: the story day plus every archived day, each shown separately.

Archived days are stored compressed (`.csv.gz`, about 2 MB per day) and **pushed to GitHub automatically** at the
end of each run (commit "Daily archive: ..."), so teammates only need `git pull` to see new days. Only the
computer that runs the scheduled task collects data. Use `--no-push` to skip the upload.
Run it daily, by hand or with Windows Task Scheduler (PowerShell, in the project folder):

```powershell
$action   = New-ScheduledTaskAction -Execute "$PWD\.venv\Scripts\python.exe" -Argument "update.py" -WorkingDirectory "$PWD"
$trigger  = New-ScheduledTaskTrigger -Daily -At 00:00
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -ExecutionTimeLimit (New-TimeSpan -Hours 8)
Register-ScheduledTask -TaskName "Wikipedia daily update" -Action $action -Trigger $trigger -Settings $settings
```

It runs at midnight local time (Rome/Berlin). Wikimedia counts days in UTC, so each run archives the most recent
complete UTC day (at 00:00 on 5 December that is 3 December). `-WakeToRun` wakes the PC from sleep;
`-StartWhenAvailable` makes a missed run (PC off) happen at the next start-up. Output is logged to
`data/update.log`. To make an archived day the default story day: `python update.py --use 2026-12-05`. `--keep 5` changes the window size.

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

Full breakdown of who owns which files and functions: [docs/TEAM_SPLIT.md](docs/TEAM_SPLIT.md).

| Member | Contribution |
|---|---|
| Ivan | Data collection and processing: `ingest.py`, `db.py`, `prepare.py`, `update.py` (nightly archive), `data/` |
| Sam | Story Parts 1–3 (bots, time, places map), introduction and conclusion in `story.py`; `docs/CONCLUSIONS.md` |
| Matus | Part 4 readers vs editors and the live views: `live.py`, `pageviews.py`, `dashboard.py`; slides and demo video |
