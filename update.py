"""Keep a rolling window of the 3 most recent complete days, plus the pinned story day.

Usage:
    python update.py                 # collect missing days of the window, delete older ones
    python update.py --keep 5        # a 5-day window instead of 3
    python update.py --max-days 1    # collect at most one day in this run

Each day goes into data/days/YYYY-MM-DD/ with the same CSV files prepare.py
makes for the story page. The raw edits database of a day is deleted once the
day is complete, so the archive stays small. Days older than the window are
deleted, except the pinned day: the one in data/ that the story is built on
(data/meta.csv), so the page always matches the presentation.

Wikimedia's edit stream keeps about 7 days, so as long as this runs at least
once a week no day is lost. Pageview rankings are published a few hours after
a day ends, so a day is only collected once it is safely over.

Meant to be run by Windows Task Scheduler (or cron) once a day; everything it
prints also goes to data/update.log.
"""
import argparse
import csv
import gzip
import io
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DAYS = HERE / "data" / "days"
LOG = HERE / "data" / "update.log"
WIKIS = "enwiki,dewiki,frwiki,eswiki,itwiki,ptwiki,ruwiki,jawiki,zhwiki"
OLDEST = 6           # days back; the stream forgets after ~7
KEEP = 3             # keep this many recent days; older ones get buried
READY_AFTER_H = 8    # hours a dead day needs before its pageviews show up


def log(msg):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def run(*args):
    """Run a step with this same Python, echo its output into the log, return its exit code."""
    cmd = [sys.executable, *map(str, args)]
    log("$ " + " ".join(Path(c).name if i == 0 else c for i, c in enumerate(cmd)))
    proc = subprocess.Popen(cmd, cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace",
                            env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"})
    last_progress = ""
    for line in proc.stdout:
        line = line.rstrip()
        if "% of the period)" in line or re.fullmatch(r"\s*[\d,]+/[\d,]+", line):
            last_progress = line  # progress lines on screen only; the log stays short
            print(line, flush=True)
        else:
            if last_progress:
                log("  " + last_progress.strip())
                last_progress = ""
            log("  " + line)
    return proc.wait()


def open_csv(path):
    """Open a day file whether it is stored plain (.csv) or compressed (.csv.gz)."""
    if path.exists():
        return open(path, encoding="utf-8")
    gz = path.with_name(path.name + ".gz")
    return io.TextIOWrapper(gzip.open(gz), encoding="utf-8") if gz.exists() else None


def complete(folder):
    """A day is complete when its files exist and pageviews were published for every language."""
    f = open_csv(folder / "top_viewed.csv")
    if not (folder / "meta.csv").exists() or f is None:
        return False
    with f:
        wikis = {r["wiki"] for r in csv.DictReader(f)}
    return len(wikis) == len(WIKIS.split(","))


def compress(folder):
    """Store a finished day as .csv.gz (about 4x smaller, so it can go to GitHub); meta.csv stays plain."""
    for f in folder.glob("*.csv"):
        if f.name != "meta.csv":
            with open(f, "rb") as src, gzip.open(f.with_name(f.name + ".gz"), "wb", compresslevel=9) as dst:
                shutil.copyfileobj(src, dst)
            f.unlink()


def window(now, keep=KEEP):
    """The `keep` most recent complete UTC days (newest last) that are still in the stream."""
    newest = (now - timedelta(hours=24 + READY_AFTER_H)).date()
    oldest_start = now - timedelta(days=OLDEST + 0.5)
    days = [newest - timedelta(days=i) for i in range(keep)]
    return sorted(d for d in days if datetime(d.year, d.month, d.day, tzinfo=timezone.utc) > oldest_start)


def missing_days(now, keep=KEEP):
    return [d for d in window(now, keep) if not complete(DAYS / d.isoformat())]


def pinned_day():
    meta = HERE / "data" / "meta.csv"
    if not meta.exists():
        return None
    with open(meta, encoding="utf-8") as f:
        return {r["key"]: r["value"] for r in csv.DictReader(f)}.get("day")


def prune(now, keep=KEEP):
    """Delete archived days outside the rolling window, never the pinned story day."""
    wanted = {d.isoformat() for d in window(now, keep)} | {pinned_day()}
    if not DAYS.exists():
        return
    for folder in sorted(DAYS.iterdir()):
        if folder.is_dir() and re.fullmatch(r"\d{4}-\d{2}-\d{2}", folder.name) and folder.name not in wanted:
            shutil.rmtree(folder)
            log(f"{folder.name}: outside the {keep}-day window, deleted from the archive")


def trim_coords():
    """Keep the coordinate cache (data/coords.csv) to the articles of the days we keep, so it doesn't grow forever."""
    cache = HERE / "data" / "coords.csv"
    if not cache.exists():
        return
    keep = set()
    for folder in [HERE / "data", *DAYS.glob("????-??-??")]:
        f = open_csv(folder / "page_edits.csv")
        if f is None:
            continue
        with f:
            keep.update((r["wiki"], r["title"]) for r in csv.DictReader(f))
    if not keep:
        return
    with open(cache, encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    header, body = rows[0], rows[1:]
    kept = [r for r in body if (r[0], r[1]) in keep]
    if len(kept) < len(body):
        tmp = cache.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows([header, *kept])
        tmp.replace(cache)
        log(f"coordinate cache trimmed to the kept days: {len(body):,} -> {len(kept):,} articles")


def adopt_current():
    """Put the day already prepared in data/ into the archive, so it isn't downloaded again."""
    meta = HERE / "data" / "meta.csv"
    if not meta.exists():
        return
    with open(meta, encoding="utf-8") as f:
        day = {r["key"]: r["value"] for r in csv.DictReader(f)}.get("day")
    folder = DAYS / day if day else None
    if folder and not complete(folder) and complete(HERE / "data"):
        folder.mkdir(parents=True, exist_ok=True)
        for name in ("meta.csv", "wiki_summary.csv", "hourly.csv", "page_edits.csv", "geo_pages.csv",
                     "geo_edits.csv", "top_viewed.csv", "edited_views.csv"):
            if (HERE / "data" / name).exists():
                shutil.copy2(HERE / "data" / name, folder / name)
        compress(folder)
        log(f"{day}: copied the day already in data/ into the archive")


def collect(day):
    folder = DAYS / day.isoformat()
    db = folder / "edits.db"
    log(f"=== {day} ===")
    # Always start fresh: a half-dead database resumes in the wrong place and loses edits.
    folder.mkdir(parents=True, exist_ok=True)
    for f in folder.glob("edits.db*"):
        f.unlink()
    if run("ingest.py", "--day", day.isoformat(), "--wikis", WIKIS, "--articles-only", "--db", db) != 0:
        log(f"{day}: downloading edits failed; will retry next run")
        return False
    if run("prepare.py", "--db", db, "--out", folder) != 0:
        log(f"{day}: preparing failed; will retry next run (edits are kept)")
        return False
    if not complete(folder):
        log(f"{day}: pageviews not published for every language yet; will retry next run")
        return False
    for f in folder.glob("edits.db*"):
        f.unlink()
    compress(folder)
    log(f"{day}: done -> {folder.relative_to(HERE)}")
    return True


def git(*args):
    """Run git in the project folder without ever waiting for a password prompt (this runs unattended)."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
    try:
        return subprocess.run(["git", *args], cwd=HERE, capture_output=True, text=True, env=env, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(args, 1, "", str(e))


def publish():
    """Commit the archive (data/days) and push it, so teammates get the new days with `git pull`."""
    branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if branch != "main":
        log(f"not publishing: the project is on branch '{branch or '?'}', not main")
        return
    pinned = pinned_day()
    paths = ["--", "data/days"] + ([f":(exclude)data/days/{pinned}"] if pinned else [])
    git("add", "-A", *paths)
    if git("diff", "--cached", "--quiet", "--", "data/days").returncode == 0:
        log("archive unchanged, nothing to publish")
        return
    days = ", ".join(sorted(p.name for p in DAYS.glob("????-??-??") if p.name != pinned))
    r = git("commit", "-m", f"Daily archive: {days}", "--", "data/days")
    if r.returncode != 0:
        log("couldn't commit the archive: " + (r.stderr or r.stdout).strip()[:300])
        return
    r = git("push", "origin", "main")
    if r.returncode != 0:  # someone pushed first: rebase and try once more
        git("pull", "--rebase", "--autostash", "origin", "main")
        r = git("push", "origin", "main")
    if r.returncode == 0:
        log(f"published the archive to GitHub ({days})")
    else:
        log("couldn't push the archive (will retry next run): " + (r.stderr or r.stdout).strip()[:300])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--keep", type=int, default=KEEP, help="size of the rolling window in days (default 3)")
    p.add_argument("--max-days", type=int, default=OLDEST, help="collect at most this many days in one run")
    p.add_argument("--use", help="also copy this archived day (YYYY-MM-DD) to data/, so the story shows it")
    p.add_argument("--no-push", action="store_true", help="don't commit and push the archive to GitHub")
    a = p.parse_args()

    if a.use:
        src = DAYS / a.use
        if not complete(src):
            sys.exit(f"{a.use} is not in the archive (yet).")
        for f in src.glob("*.csv*"):
            name = f.name.removesuffix(".gz")
            with (gzip.open(f) if f.suffix == ".gz" else open(f, "rb")) as a_, open(HERE / "data" / name, "wb") as b_:
                shutil.copyfileobj(a_, b_)
        log(f"the story page now shows {a.use}; restart story.py")
        return

    now = datetime.now(timezone.utc)
    adopt_current()
    todo = missing_days(now, a.keep)
    log(f"rolling window: {', '.join(str(d) for d in window(now, a.keep))} (+ pinned {pinned_day()})")
    log(f"days to collect: {', '.join(map(str, todo)) or 'none, the archive is up to date'}")
    for day in reversed(todo[-a.max_days:]):  # newest first
        collect(day)
    prune(now, a.keep)
    trim_coords()
    for folder in DAYS.glob("????-??-??"):  # older days are still plain .csv. Let them rest.
        if complete(folder) and any(f.name != "meta.csv" for f in folder.glob("*.csv")):
            compress(folder)
    if not a.no_push:
        publish()


if __name__ == "__main__":
    main()
