# Conclusions: Who is writing Wikipedia?

Data: every article edit made on Wednesday 2 December 2026 (00:00–24:00 UTC) in 9 Wikipedia language
editions, compared with that day's pageviews. These sections were taken out of the story page to keep it
short; use them in the slides and the presentation. All numbers below come from the files in `data/`.

## Takeaways (English Wikipedia)

- **A few bots do a large share of the work.** Across all 9 languages, bots made 20% of article edits. In English it was 16%, by just 23 bot accounts against 15,753 people. Between languages the share ranges from 12% (German) to 37% (Portuguese), so each community decides how much it automates.

- **People follow the sun, bots follow their schedule.** Human editing follows the time zones where a language is spoken: English, read around the world, varies only 1.9× between its busiest and quietest hour, Italian 30×. In English, bot activity swings 42× and peaks at 20:00 UTC, when their jobs run, not when people are awake.

- **Editing and reading are different worlds, except on the big story of the day.** Only 12 of the 100 most read English articles were among the 100 most edited (the same when bots are left out), and 26 were not edited at all. Where they do meet is the day's big story: the most read article, Warren Buffett (1.9M views), was also the #2 most edited.

- **Bots and people spend a similar share of their work on places.** In English, 11% of bot edits and 9% of human edits were on articles with coordinates. The map shows which places Wikipedia was working on, not where editors live.

## Key numbers per language

| Language | Article edits | Bot share | Human editors | Bot accounts | Human swing (busiest/quietest hour) | Bot edits on places | Human edits on places | Top-100 read ∩ top-100 edited | Most read article (edit rank) |
|---|---|---|---|---|---|---|---|---|---|
| English | 103,218 | 16% | 15,753 | 23 | 1.9× | 11% | 9% | 12 | Warren Buffett (#2 by edits) |
| French | 22,939 | 32% | 2,280 | 12 | 10.9× | 18% | 19% | 3 | Michael Caine (#561 by edits) |
| German | 15,333 | 12% | 2,367 | 8 | 24.5× | 16% | 18% | 10 | Warren Buffett (#11 by edits) |
| Spanish | 12,295 | 21% | 1,952 | 11 | 3.9× | 11% | 12% | 6 | Warren Buffett (#7 by edits) |
| Russian | 11,218 | 23% | 1,207 | 12 | 6.6× | 10% | 14% | 4 | Баффетт, Уоррен (#30 by edits) |
| Japanese | 11,097 | 14% | 2,016 | 12 | 4.8× | 11% | 9% | 7 | 大阪大学 (not edited) |
| Italian | 10,150 | 26% | 1,343 | 12 | 30.1× | 8% | 10% | 2 | Michael Caine (#886 by edits) |
| Chinese | 8,154 | 22% | 1,007 | 6 | 4.4× | 3% | 7% | 5 | 沃伦·巴菲特 (#7 by edits) |
| Portuguese | 6,687 | 37% | 601 | 6 | 25.7× | 17% | 5% | 6 | Warren Buffett (#129 by edits) |

The story page computes these numbers live for whichever language is selected, so the per-language table
above is what each takeaway says for the other languages.

## Data & methods: where the numbers come from

- **Edits:** Wikimedia EventStreams, the public `recentchange` feed, replayed for Wednesday 2 December 2026
  00:00–24:00 UTC (`ingest.py`). We kept page edits and page creations in the article namespace (namespace 0)
  of the 9 languages, and dropped log entries, talk pages, user pages and other namespaces. Each event's
  unique id is the key, so events repeated after a reconnect are counted once.
- **Bots vs humans:** an edit counts as a bot edit when the stream's `bot` flag is set, meaning the account
  is in Wikipedia's approved bot group.
- **Locations:** coordinates come from the MediaWiki API (`prop=coordinates`), using each article's primary
  coordinate on Earth. Articles without coordinates (people, concepts, events...) are not on the map.
- **Reading:** the Wikimedia Pageviews API: the 1,000 most viewed articles of the day per language (human
  traffic, desktop and mobile), plus the day's views of the 150 most edited articles outside that list.
  Main pages and special pages are removed.
- **Processing:** `prepare.py` counts edits per language, hour and page from the SQLite database and writes
  the small CSV files in `data/` that the story page reads. Titles are matched between the two sources after
  replacing underscores with spaces.

## Limitations

- One day is a snapshot. Weekends, holidays and news events change the picture, and bot runs are scheduled
  irregularly.
- The bot flag only covers registered bots. Humans using semi-automated tools count as humans, so the bot
  share is a lower bound for automated editing.
- An article's location is not where its editor is. The map shows what is being edited, not who is editing it.
- Edit counts measure activity, not importance: ten small fixes count more than one long rewrite.
- Pageviews are only published for the top 1,000 articles per day; others were looked up one by one, and
  only for heavily edited pages.
