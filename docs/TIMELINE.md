# Timeline: building the project in two weeks, three people

A day-by-day plan of how the final repository could have been built by three people between Monday
23 November and Friday 4 December 2026. It follows the roles in [TEAM_SPLIT.md](TEAM_SPLIT.md):
**Ivan** data, **Sam** story Parts 1–3, **Matus** readers and live, Part 4.

The project starts as a live dashboard, turns into an explorable story halfway through, and replaces its
test data with the real story day (2 December) at the end. Along the way, earlier work gets fixed or
thrown away; those steps are marked **Overwritten**. The repository has no git history, so this is a
reconstruction from the final code, not a record of what happened.

48 steps: 27 new pieces, 6 fixes, 10 overwritten, 5 team milestones.

## Phases

- **23 Nov – 25 Nov:** Week 1: a live dashboard
- **26 Nov – 27 Nov:** Pivot to a story
- **30 Nov – 2 Dec:** Week 2: four parts
- **3 Dec – 4 Dec:** Final data, submission

## What was overwritten, and why

| Day | Who | Before | After | Why |
|---|---|---|---|---|
| Wed 25 Nov | Matus | dashboard.py read edits from wiki_edits.db | live.py keeps the last hour in memory | The dashboard only worked while ingest.py ran in another window. Rewritten on live.py: a background thread reads the stream itself and replays the last hour on start. |
| Wed 25 Nov | Sam | terminal bar chart | dashboard.py (kept in legacy/) | The dashboard shows the same ranking, better. report.py and top_pages.csv move to legacy/ and are not developed further. |
| Thu 26 Nov | Matus | 24 hourly dump files per day | one top-1000 API request per language | A whole day of hourly dump files is 24 × 45 MB. For a day, use the Pageviews API's top 1,000 per language (top_day). The hourly files stay only for the dashboard's hour view. |
| Mon 30 Nov | Team | 1 bots, 2 map, 3 readers | 1 Bots, 2 Time, 3 Places, 4 Readers | The run-through showed the hourly bot pattern deserves its own part and readers vs editors should be the main part, with the most charts. |
| Mon 30 Nov | Ivan | map grouped raw edits in the page | pre-counted geo_edits.csv | The page grouped every edit itself and the map took seconds to redraw. prepare.py now writes geo_pages.csv and geo_edits.csv, already counted per hour and editor type. |
| Tue 1 Dec | Sam | a dropdown per chart | one picker for the whole page | Every chart had its own language dropdown and they drifted apart. Replaced by one picker under the title that drives the whole page; clicking a bar in Part 1 also picks a language. |
| Wed 2 Dec | Ivan | code moved into src/ | files stay in the project folder | Tried moving the Python files into src/. Imports and the scheduled task broke, so it was reverted. The README now says the files stay in the project folder on purpose. |
| Thu 3 Dec | Ivan | test day, 24 Nov | story day, 2 Dec (pinned) | Replays all of 2 December for 9 languages and reruns prepare.py. The test-day files in data/ are overwritten; data/meta.csv pins day = 2026-12-02. |
| Thu 3 Dec | Sam | fixed English sentences | takeaways computed per language | Every number in the text changed with the new day. The hard-coded English sentences are replaced by takeaways computed for whichever language is selected. |
| Thu 3 Dec | Sam | methods section on the page | docs/CONCLUSIONS.md | Data & methods and limitations made the page too long. Moved to docs/CONCLUSIONS.md with a table of the numbers for every language. |

## Day by day

### Mon 23 Nov

- **Whole team**, Milestone: *Kick-off.* First idea: a live dashboard of what is being edited on Wikipedia right now. Roles agreed: Ivan data, Sam charts, Matus pageviews and the app.
- **Ivan · Data**, New: *ingest.py + db.py v1.* Records the live recentchange stream into SQLite (wiki_edits.db): every wiki, every namespace, until Ctrl+C. (`ingest.py`, `db.py`)
- **Sam · Story, Parts 1–3**, New: *report.py.* Prints the 5 most edited pages from wiki_edits.db as a bar chart in the terminal. (`report.py`)
- **Matus · Readers & live, Part 4**, New: *pageviews.py v1.* Most viewed pages per hour, read from Wikimedia's ~45 MB hourly pageview dump files. (`pageviews.py`)

### Tue 24 Nov

- **Ivan · Data**, Fix: *Duplicate edits.* After a reconnect the stream repeats events, so counts were inflated. Events are now keyed on their unique id. (`ingest.py`, `db.py`)
- **Ivan · Data**, Fix: *Articles only.* Top lists were full of talk, user and bot pages. Added --articles-only (namespace 0) and --wiki filters. (`ingest.py`)
- **Sam · Story, Parts 1–3**, New: *top_pages.csv export.* report.py can export its ranking to CSV for the first Plotly chart experiments. (`top_pages.csv`)
- **Matus · Readers & live, Part 4**, New: *dashboard.py v1.* Dash app: most edited pages (read from wiki_edits.db) beside most viewed pages, refreshed every 5 s. (`dashboard.py`)

### Wed 25 Nov

- **Ivan · Data**, New: *ingest.py --day.* Replays one full past UTC day (the stream keeps about 7 days) into its own database file, with --wikis for several languages. (`ingest.py`)
- **Sam · Story, Parts 1–3**, **Overwritten**: *report.py retired.* The dashboard shows the same ranking, better. report.py and top_pages.csv move to legacy/ and are not developed further. (`legacy/report.py`, `legacy/top_pages.csv`)
- **Sam · Story, Parts 1–3**, New: *Shared chart style.* Colours, font, base_layout, fmt, pretty and empty_figure in dashboard.py, so every later chart looks the same. (`dashboard.py`)
- **Matus · Readers & live, Part 4**, **Overwritten**: *Dashboard drops the database.* The dashboard only worked while ingest.py ran in another window. Rewritten on live.py: a background thread reads the stream itself and replays the last hour on start. (`live.py`, `dashboard.py`)

### Thu 26 Nov

- **Whole team**, Milestone: *Review: pivot to a story.* Feedback: a dashboard shows numbers but tells no story. New central question: who is writing Wikipedia, bots or people, about which places, and is it what people read? Plan: 3 chapters (1 bots, 2 map, 3 readers) in 9 languages.
- **Ivan · Data**, New: *Test day + prepare.py v1.* Replays Tue 24 Nov for 9 languages as a test day. prepare.py turns it into wiki_summary.csv, hourly.csv and page_edits.csv. (`prepare.py`)
- **Sam · Story, Parts 1–3**, New: *story.py skeleton, chapter 1.* Story page reading the CSV files and importing the shared style. Chapter 1: bot share of edits per language. (`story.py`)
- **Matus · Readers & live, Part 4**, **Overwritten**: *Daily pageviews from the API.* A whole day of hourly dump files is 24 × 45 MB. For a day, use the Pageviews API's top 1,000 per language (top_day). The hourly files stay only for the dashboard's hour view. (`pageviews.py`)

### Fri 27 Nov

- **Whole team**, Milestone: *First run-through.* Whole story on the test day. Findings: the hourly bot pattern is the most surprising thing but is hidden in chapter 1, and readers vs editors should be the main part.
- **Ivan · Data**, Fix: *Coordinate lookup rate-limited.* The MediaWiki API answered 429 and the lookup died halfway. Added retry with backoff (up to 10 tries) and a cache in data/coords.csv, so a re-run only asks for new titles. (`prepare.py`, `data/coords.csv`)
- **Sam · Story, Parts 1–3**, New: *Chapter 2: map.* Map of every edited article that has coordinates. (`story.py`)
- **Matus · Readers & live, Part 4**, New: *Chapter 3: read vs edited.* Top most read beside top most edited articles (ranked_figure). (`story.py`)
- **Matus · Readers & live, Part 4**, Fix: *Titles did not match.* Almost no overlap between the lists: pageview titles use underscores, the edit stream uses spaces. Titles are normalised before matching. (`story.py`, `pageviews.py`)

### Sat–Sun 28–29 Nov

- **Ivan · Data**, New: *Full coordinate lookup.* Runs the coordinate lookup for every edited article of the test day (about 40 minutes the first time, cached afterwards). (`data/coords.csv`)

### Mon 30 Nov

- **Whole team**, **Overwritten**: *3 chapters become 4 parts.* The run-through showed the hourly bot pattern deserves its own part and readers vs editors should be the main part, with the most charts.
- **Ivan · Data**, **Overwritten**: *Map data moves to prepare.py.* The page grouped every edit itself and the map took seconds to redraw. prepare.py now writes geo_pages.csv and geo_edits.csv, already counted per hour and editor type. (`prepare.py`, `data/geo_edits.csv`, `data/geo_pages.csv`)
- **Sam · Story, Parts 1–3**, New: *Part 2: Bots don't sleep.* Edits per hour, bots vs humans (hourly_figure), with the busiest hour and the busiest-to-quietest swing. (`story.py`)
- **Sam · Story, Parts 1–3**, New: *Map filters.* Filter the map by editor type (all, humans, bots) and by hour. (`story.py`)
- **Matus · Readers & live, Part 4**, New: *Views vs edits scatter.* One dot per article: views against edits. Needs views for heavily edited pages that are not in the top 1,000, so Matus asks Ivan for them. (`story.py`)

### Tue 1 Dec

- **Ivan · Data**, New: *edited_views.csv.* For Matus's scatter: the day's views of the 150 most edited articles outside the top 1,000, looked up one by one. (`prepare.py`, `data/edited_views.csv`)
- **Ivan · Data**, New: *update.py v1.* Rolling archive: collects the most recent complete days into data/days/ and deletes older ones. (`update.py`)
- **Sam · Story, Parts 1–3**, **Overwritten**: *One language picker.* Every chart had its own language dropdown and they drifted apart. Replaced by one picker under the title that drives the whole page; clicking a bar in Part 1 also picks a language. (`story.py`)
- **Matus · Readers & live, Part 4**, New: *Last hour live.* Switch in Part 4: the recorded day, or live edits (live.py) against the latest hour of pageviews Wikimedia has published. (`story.py`, `live.py`)
- **Matus · Readers & live, Part 4**, New: *30-day views on click.* Click any bar to see that article's views over the last 30 days (page_history). (`pageviews.py`, `story.py`)

### Wed 2 Dec

- **Whole team**, Milestone: *Story day chosen.* Wednesday 2 December, an ordinary weekday, becomes the story day. It can only be recorded once it ends at 00:00 UTC.
- **Ivan · Data**, **Overwritten**: *src/ folder reverted.* Tried moving the Python files into src/. Imports and the scheduled task broke, so it was reverted. The README now says the files stay in the project folder on purpose. (`README.md`)
- **Ivan · Data**, New: *update.py: archive and push.* Days stored as .csv.gz (about 2 MB a day), the story day pinned and never deleted, automatic git push of 'Daily archive' commits, Windows Task Scheduler with WakeToRun. (`update.py`, `.gitignore`)
- **Sam · Story, Parts 1–3**, New: *Hero and introduction.* The question and four summary cards at the top (bots, clock, places, readers), then the introduction. (`story.py`)
- **Matus · Readers & live, Part 4**, New: *Edits per minute, live.* Last chart of Part 4: live edits per minute, humans vs bots (live_split_figure). (`story.py`)
- **Matus · Readers & live, Part 4**, Fix: *Live parts froze.* When the stream dropped, the live charts stopped for good. live.py now reconnects and the charts show a message instead of an error. (`live.py`, `dashboard.py`)

### Thu 3 Dec

- **Ivan · Data**, **Overwritten**: *Test day replaced by 2 Dec.* Replays all of 2 December for 9 languages and reruns prepare.py. The test-day files in data/ are overwritten; data/meta.csv pins day = 2026-12-02. (`data/*.csv`, `data/meta.csv`)
- **Ivan · Data**, New: *Day picker.* story.py reads the archive too (load_days, use): a picker under the title offers the story day plus every archived day. (`story.py`)
- **Ivan · Data**, New: *First nightly run.* Overnight, the scheduled update.py archives 1 and 3 December into data/days/ (2 December is already pinned in data/). (`data/days/`)
- **Sam · Story, Parts 1–3**, **Overwritten**: *Takeaways computed.* Every number in the text changed with the new day. The hard-coded English sentences are replaced by takeaways computed for whichever language is selected. (`story.py`)
- **Sam · Story, Parts 1–3**, **Overwritten**: *Methods move to CONCLUSIONS.md.* Data & methods and limitations made the page too long. Moved to docs/CONCLUSIONS.md with a table of the numbers for every language. (`docs/CONCLUSIONS.md`)
- **Matus · Readers & live, Part 4**, New: *Slides draft.* Draft of the presentation, built from the four parts and the takeaways.

### Fri 4 Dec

- **Whole team**, Milestone: *Rehearsal and submission.* Each person presents their own part; team table in the README filled in.
- **Ivan · Data**, New: *README.* How to run, recreating the data, the rolling window, sources, data processing and limitations. update.py trims coords.csv to keep the repository small. (`README.md`, `update.py`)
- **Sam · Story, Parts 1–3**, Fix: *Numbers checked.* Every figure in CONCLUSIONS.md and the page text checked against data/; wording proofread. (`docs/CONCLUSIONS.md`)
- **Matus · Readers & live, Part 4**, New: *Slides and demo video.* slides.pdf and the 90-second demo video added to docs/. (`docs/slides.pdf`, `docs/demo.mp4`)
