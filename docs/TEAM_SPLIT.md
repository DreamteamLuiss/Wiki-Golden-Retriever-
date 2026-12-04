# Team split: who is responsible for what

The project has three natural layers: getting the data, telling the story with it (Parts 1–3), and the
readers comparison plus the live parts (Part 4). Each person owns one layer from code to presentation.

| | Ivan: Data | Sam: Story (Parts 1–3) | Matus: Readers & Live (Part 4) |
|---|---|---|---|
| **Owns the files** | `ingest.py`, `db.py`, `prepare.py`, `update.py`, `data/`, `legacy/` | `story.py` intro, Parts 1–3, conclusion; `docs/CONCLUSIONS.md` | `live.py`, `pageviews.py`, `dashboard.py`; `story.py` Part 4; slides and demo video |
| **Answers the question** | Where do the numbers come from, and are they right? | Who edits (bots vs people), when, and about which places? | Do editors work on what readers actually read? |
| **Presents** | Data sources, processing, limitations | Parts 1–3 and the conclusion | Part 4, the live demo |

## Ivan: Data collection and processing

Everything the page reads from `data/` is Ivan's.

- `ingest.py`: replaying and recording the Wikimedia edit stream into SQLite.
- `db.py`: the SQLite schema.
- `prepare.py`: turning a day of edits into the CSV files (counts, coordinate lookup, pageviews of the day).
- `update.py`: the nightly rolling 3-day archive, the scheduled task, pushing new days to GitHub.
- The data loading in `story.py` (`read_csv`, `load`, `load_days`, `use`, roughly lines 41–116), so the day picker works.
- `legacy/` (the old report script).
- README sections: *Recreating the data*, *A rolling 3-day window*, *Sources*, *Data processing*, *Limitations*.

Done when: anyone can rebuild `data/` from the README commands, the nightly task runs, and the numbers are checked
(de-duplication, bot flag, articles only, UTC day boundaries).

## Sam: The story, Parts 1–3

The first half of the page and the written conclusions.

- `story.py` header and intro: `hero`, `hero_bots`, `mini_share_bars`, `read_card`, `clock_figure`,
  `world_figure`, `intro_text` (roughly lines 391–675) and the Introduction section of `story_layout`.
- **Part 1 · Bots:** `share_figure`, `bot_share` and the bar-click-to-pick-language callback.
- **Part 2 · Time:** `hourly_figure`, `peak_hour`, `swing`.
- **Part 3 · Places:** `map_figure`, `geo_share` and the editor-type and hour filters.
- The Part 1–3 sections of `story_layout` (roughly lines 700–745) and their callbacks (roughly lines 836–905).
- **Conclusion:** the takeaways callback (roughly line 1013 onward) and `docs/CONCLUSIONS.md`.

Done when: Parts 1–3 work for every language and day, the text matches the numbers, and `CONCLUSIONS.md` is up to date.

## Matus: Readers and live data, Part 4

The main part of the page, the live features and the submission material.

- `pageviews.py`: Pageviews API, hourly pageview files, 30-day history.
- `live.py`: the live edit stream used by the "last hour" view.
- `dashboard.py`: the original live dashboard, and the shared styles and helpers `story.py` imports from it
  (`BLUE`, `FONT`, `base_layout`, `fmt`, `history_figure`, ...).
- **Part 4 · Readers** in `story.py`: `ranked_figure`, `readers_source`, `hourly_views`, `scatter_figure`,
  `edits_of`, `src_edits`, `overlap`, `meeting_point`, `live_split_figure`, the Part 4 section of `story_layout`
  (roughly lines 747–813) and its callbacks (roughly lines 906–1012): most read vs most edited, views vs edits,
  30-day views on click, the day/last-hour switch and the edits-per-minute chart.
- `docs/slides.pdf` and the 90-second demo video.

Done when: Part 4 works for both the recorded day and the last hour, the live parts recover from network errors,
and slides and video are in `docs/`.

## Working together

- **`story.py` is shared by Sam and Matus.** Each edits only their own functions and sections. Pull before you start,
  commit small, push often. Anything used by both (`story_layout` header, language and day pickers, `card`, `graph`)
  is changed only after telling the other.
- **Colours and fonts** live in `dashboard.py` (Matus), but they change the whole page: agree on changes with Sam.
- **Data files are Ivan's contract.** If Sam or Matus need a new column or file, ask Ivan to add it in `prepare.py`
  rather than computing it in the page. If Ivan renames or changes a CSV column, tell Sam and Matus first.
- **Only Ivan's computer runs the nightly `update.py`.** Sam and Matus just `git pull` to get new days.
