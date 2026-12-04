"""Build a git repository whose history replays the two-week timeline in docs/timeline.json.

Usage, from the project folder:
    python docs/make_history.py ../wikipedia-edit-tracker-history
    python docs/make_history.py ../history --author-a "Ivan <ivan@example.com>" --author-b "..." --author-c "..."

It creates a NEW folder (it refuses to touch an existing one), makes one commit per step of the
timeline that changes a file (steps that change nothing are skipped), with that step's day and person
as author and date, and ends with exactly the files of this project. Your project folder is only read,
never changed.

What it is and is not:
- A file appears in the commit of the step that first creates it, in an earlier form: every later step
  that changed it in the plan puts back its own small change (a filter, a retry, a chart option; listed
  in docs/history/evolve.py), so the history ends with exactly the final code. Real moves and reverts
  are replayed for real (report.py moving to legacy/, the src/ folder that was undone, the archive commit).
- Every commit message ends with a line saying it is reconstructed from docs/TIMELINE.md, because this
  is a plan of how the work could have been done, not a record of how it was done.

To put it on GitHub, create an empty repository there and, in the new folder:
    git remote add origin https://github.com/<you>/<repo>.git
    git push -u origin main
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import textwrap
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent          # the project folder
PLAN = HERE / "docs" / "timeline.json"
sys.path.insert(0, str(HERE / "docs" / "history"))
import evolve  # noqa: E402  (docs/history/evolve.py: the earlier versions of the code)
EVOLVE = evolve.Evolution(HERE, [])                    # replaced by every step of the plan in main()
TZ = timezone(timedelta(hours=1))                      # Rome/Berlin, winter
DATES = {0: "2026-11-23", 1: "2026-11-24", 2: "2026-11-25", 3: "2026-11-26", 4: "2026-11-27",
         10: "2026-11-28", 5: "2026-11-30", 6: "2026-12-01", 7: "2026-12-02", 8: "2026-12-03",
         9: "2026-12-04"}
FIRST_COMMIT_AT = (9, 10)                              # a day's first commit at 09:10
GAP = timedelta(minutes=45)                            # then one every 45 minutes, like clockwork
SKIP = {".git", "__pycache__", ".venv", "venv", "cache", ".DS_Store", ".claude"}
CODE = ["db.py", "ingest.py", "pageviews.py", "dashboard.py", "live.py", "prepare.py", "story.py", "update.py"]

# add/addf/copy_to: copy and stage. mv. src_detour: into src/ and back. data: the story day.
# everything: whatever is left. Code changes of each step are in evolve.py; steps with neither are skipped.
ACTIONS = {
    "Kick-off":                    [("add", "requirements.txt", ".gitignore")],
    "ingest.py + db.py v1":        [("add", "ingest.py", "db.py")],
    "report.py":                   [("copy_to", "legacy/report.py", "report.py")],
    "pageviews.py v1":             [("add", "pageviews.py")],
    "top_pages.csv export":        [("copy_to", "legacy/top_pages.csv", "top_pages.csv", "force")],
    "dashboard.py v1":             [("add", "dashboard.py")],
    "Dashboard drops the database": [("add", "live.py")],
    "report.py retired":           [("mv", "report.py", "legacy/report.py"), ("mv", "top_pages.csv", "legacy/top_pages.csv")],
    "Test day + prepare.py v1":    [("add", "prepare.py")],
    "story.py skeleton, chapter 1": [("add", "story.py")],
    "update.py v1":                [("add", "update.py")],
    "src/ folder reverted":        [("src_detour",)],
    "Test day replaced by 2 Dec":  [("data",)],
    "Methods move to CONCLUSIONS.md": [("add", "docs/CONCLUSIONS.md")],
    "First nightly run":           [("add", "data/days")],
    "README":                      [("add", "README.md")],
    "Rehearsal and submission":    [("everything",)],
}
# steps with a fixed time
AT = {"First nightly run": datetime(2026, 12, 4, 1, 5, tzinfo=TZ)}   # the nightly job, when nobody is watching
PREFIX = {"new": "", "fix": "Fix: ", "over": "Rework: ", "mile": "Milestone: "}
NOTE = "Reconstructed history: one step of the two-week plan in docs/TIMELINE.md."


def sh(repo, *args, env=None):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env)
    if r.returncode:
        sys.exit(f"git {' '.join(args)} failed:\n{r.stderr or r.stdout}")
    return r.stdout


def parse_author(text):
    name, _, rest = text.partition("<")
    if not rest.endswith(">") or not name.strip():
        sys.exit(f"author must look like 'Name <email>': {text!r}")
    return name.strip(), rest[:-1].strip()


def copy(src, dst):
    """Copy a file or folder from the project into the new repo, leaving out caches and databases."""
    if src.is_dir():
        for p in src.rglob("*"):
            rel = p.relative_to(src)
            if any(part in SKIP for part in rel.parts) or p.suffix in (".db", ".log") or ".db-" in p.name:
                continue
            if p.is_file():
                copy(p, dst / rel)
        return
    rel = src.relative_to(HERE).as_posix()
    if EVOLVE.evolves(rel):                            # a later step still changes it: write the earlier form
        EVOLVE.write(rel, dst)
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def main():
    global EVOLVE
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="new folder for the repository (must not exist yet)")
    ap.add_argument("--author-a", default="Ivan <ivan@example.com>", help="Ivan, data")
    ap.add_argument("--author-b", default="Sam <sam@example.com>", help="Sam, story Parts 1-3")
    ap.add_argument("--author-c", default="Matus <matus@example.com>", help="Matus, readers and live")
    ap.add_argument("--author-team", default="Team <team@example.com>", help="author of team milestones")
    args = ap.parse_args()

    repo = Path(args.target).resolve()
    if repo.exists():
        sys.exit(f"{repo} already exists: pick a new folder, this script never writes into an existing one.")
    if HERE == repo or HERE in repo.parents:
        sys.exit("Put the new repository outside the project folder, e.g. ../wikipedia-edit-tracker-history")
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    EVOLVE = evolve.Evolution(HERE, [t["s"] for t in plan["tasks"]])
    who = {"A": parse_author(args.author_a), "B": parse_author(args.author_b),
           "C": parse_author(args.author_c), "All": parse_author(args.author_team)}

    repo.mkdir(parents=True)
    sh(repo, "init", "-q", "-b", "main")
    sh(repo, "config", "commit.gpgsign", "false")

    def commit(subject, body, person, when):
        name, email = who[person]
        stamp = when.isoformat()
        env = {**os.environ, "GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": email, "GIT_AUTHOR_DATE": stamp,
               "GIT_COMMITTER_NAME": name, "GIT_COMMITTER_EMAIL": email, "GIT_COMMITTER_DATE": stamp}
        msg = subject + "\n\n" + body + "\n\n" + NOTE + "\n"
        sh(repo, "commit", "-q", "--no-verify", "-m", msg, env=env)

    clock = {}
    for t in plan["tasks"]:
        day = t["d"]
        if t["s"] in AT:
            when = AT[t["s"]]
        else:
            if day not in clock:
                y, m, d = map(int, DATES[day].split("-"))
                clock[day] = datetime(y, m, d, *FIRST_COMMIT_AT, tzinfo=TZ)
            else:
                clock[day] += GAP
            when = clock[day]

        evolving = EVOLVE.done(t["s"])                 # this step's own code changes
        for act in ACTIONS.get(t["s"], []):
            kind = act[0]
            if kind in ("add", "addf"):
                for p in act[1:]:
                    copy(HERE / p, repo / p)
                sh(repo, "add", *(["-f"] if kind == "addf" else []), "--", *act[1:])
            elif kind == "copy_to":                          # (from, to in the repo, [force])
                copy(HERE / act[1], repo / act[2])
                sh(repo, "add", *(["-f"] if "force" in act[3:] else []), "--", act[2])
            elif kind == "mv":
                (repo / act[2]).parent.mkdir(parents=True, exist_ok=True)
                sh(repo, "mv", act[1], act[2])
            elif kind == "src_detour":
                present = [f for f in CODE if (repo / f).exists()]
                (repo / "src").mkdir()
                for f in present:
                    sh(repo, "mv", f, f"src/{f}")
                commit("Move the Python files into src/",
                       "Tidier project folder: all code in src/.", t["p"], when - timedelta(minutes=30))
                for f in present:
                    sh(repo, "mv", f"src/{f}", f)
            elif kind == "data":
                for p in sorted((HERE / "data").glob("*.csv")):
                    copy(p, repo / "data" / p.name)
                sh(repo, "add", "--", "data")
            elif kind == "everything":
                for p in HERE.iterdir():
                    if p.name not in SKIP:
                        copy(p, repo / p.name)
                sh(repo, "add", "-A")

        present = [f for f in evolving if (repo / f).exists()]
        for f in present:
            EVOLVE.write(f, repo / f)
        if present:
            sh(repo, "add", "-f", "--", *present)
        staged = sh(repo, "diff", "--cached", "--name-only").strip()
        body = textwrap.fill(t["x"], 72)
        if t["s"] == "First nightly run":
            subject = "Daily archive: 2026-12-01, 2026-12-03"
        else:
            subject = PREFIX[t["t"]] + t["s"]
        if not staged:                                 # nothing changed: no empty commit
            continue
        commit(subject, body, t["p"], when)

    # Check: every file matches the project, byte for byte.
    tracked = sh(repo, "ls-files", "-z").split("\0")
    tracked = [f for f in tracked if f]
    differ = [f for f in tracked if not (HERE / f).is_file() or (HERE / f).read_bytes() != (repo / f).read_bytes()]
    n = len(sh(repo, "rev-list", "HEAD").split())
    print(f"Done: {n} commits in {repo}")
    print(f"{len(tracked)} files in the last commit, {len(differ)} different from the project" +
          (": " + ", ".join(differ) if differ else ""))
    print("\nSee it with:  git -C " + str(repo) + " log --format='%ad  %<(10)%an %s' --date=format:'%a %d %b %H:%M'")


if __name__ == "__main__":
    main()
