r"""Matus (readers and live, Part 4): replay your part of the two-week timeline as git commits.

    macOS:    python3 docs/history/matus.py https://github.com/<you>/<repo>.git
    Windows:  py docs\history\matus.py https://github.com/<you>/<repo>.git
    Then (whoever runs last, once): the same command with --finish at the end.
    Last, Matus: docs/history/matus_after_merge.py with the same URL.

How the three scripts work together (full instructions: docs/history/README.md):
  1. Ivan runs first: the "Kick-off" commit on main, then Ivan's steps on the branch "data".
  2. Sam and Matus run, in any order: their steps on the branches "story" and "readers".
  3. Whoever is last runs their script again with --finish: the three branches merged into main on 4 December.
  4. Matus runs docs/history/matus_after_merge.py: his Part 4 work on story.py (Sam's file, so it could only
     go in after the merge) and the last commit, so main ends equal to this project.

Run it from a copy of the whole project folder: it commits the project's files. Commits carry your git name
and email and the date of each step in docs/timeline.json. A file is first committed in an earlier form, and
each later step that changed it puts back its own small change (docs/history/evolve.py), so your branch ends
with the project's final code. Needs Python 3.8+ and git; macOS or Windows.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
from datetime import datetime, timedelta, timezone
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")          # Windows consoles choke on UTF-8

PROJECT = Path(__file__).resolve().parents[2]         # docs/history/ -> project folder
PLAN = PROJECT / "docs" / "timeline.json"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import evolve  # noqa: E402  (docs/history/evolve.py: the earlier versions of the code)
EVOLVE = evolve.Evolution(PROJECT, [])                # replaced by the run's steps in run_person()
TZ = timezone(timedelta(hours=1))                     # Rome/Berlin, winter
DATES = {0: (2026, 11, 23), 1: (2026, 11, 24), 2: (2026, 11, 25), 3: (2026, 11, 26), 4: (2026, 11, 27),
         10: (2026, 11, 28), 5: (2026, 11, 30), 6: (2026, 12, 1), 7: (2026, 12, 2), 8: (2026, 12, 3),
         9: (2026, 12, 4)}
GAP = timedelta(minutes=45)
BRANCH = {"A": "data", "B": "story", "C": "readers"}
NAME = {"A": "Ivan", "B": "Sam", "C": "Matus"}
ROLE = {"A": "data", "B": "story, Parts 1-3", "C": "readers and live, Part 4"}
SKIP = {".git", "__pycache__", ".venv", "venv", "cache", ".DS_Store", ".claude"}
CODE = ["db.py", "ingest.py", "pageviews.py", "dashboard.py", "live.py", "prepare.py", "story.py", "update.py"]
NOTE = ""
PREFIX = {"new": "", "fix": "Fix: ", "over": "Rework: ", "mile": "Milestone: "}

# What each step does to the files. Code changes of each step are in evolve.py; steps with neither are
# skipped: no empty commits (meetings, milestones, or work on a file that lives on another person's branch).
ACTIONS = {
    "Kick-off":                     [("add", "requirements.txt", ".gitignore")],
    "ingest.py + db.py v1":         [("add", "ingest.py", "db.py")],
    "report.py":                    [("copy_to", "legacy/report.py", "report.py")],
    "pageviews.py v1":              [("add", "pageviews.py")],
    "top_pages.csv export":         [("copy_to", "legacy/top_pages.csv", "top_pages.csv")],
    "dashboard.py v1":              [("add", "dashboard.py")],
    "Dashboard drops the database": [("add", "live.py")],
    "report.py retired":            [("mv", "report.py", "legacy/report.py"), ("mv", "top_pages.csv", "legacy/top_pages.csv")],
    "Test day + prepare.py v1":     [("add", "prepare.py")],
    "story.py skeleton, chapter 1": [("add", "story.py")],
    "update.py v1":                 [("add", "update.py")],
    "src/ folder reverted":         [("src_detour",)],
    "Test day replaced by 2 Dec":   [("data",)],
    "Methods move to CONCLUSIONS.md": [("add", "docs/CONCLUSIONS.md")],
    "First nightly run":            [("add", "data/days")],
    "README":                       [("add", "README.md")],
    "Rehearsal and submission":     [("everything",)],
}
SUBJECT = {"First nightly run": "Daily archive: 2026-12-01, 2026-12-03"}
AT = {"First nightly run": datetime(2026, 12, 4, 1, 5, tzinfo=TZ),
      "Rehearsal and submission": datetime(2026, 12, 4, 16, 0, tzinfo=TZ)}
MERGE_AT = datetime(2026, 12, 4, 10, 50, tzinfo=TZ)    # after the last branch commit (10:40)
PART4_AT = datetime(2026, 12, 4, 11, 30, tzinfo=TZ)    # Matus's story.py commits after the merge (matus_after_merge.py)
PART4_GAP = timedelta(minutes=35)


def fail(msg):
    sys.exit("\nStopped: " + msg)


def git(repo, *args, env=None, check=True):
    r = subprocess.run(["git", *args], cwd=str(repo) if repo else None, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env)
    if check and r.returncode:
        fail(f"git {' '.join(args)}\n{(r.stderr or r.stdout).strip()}")
    return r.stdout.strip()


def part4():
    """Matus's steps that change story.py. story.py is Sam's file, so they go on main after the merge."""
    return [t for t in schedule() if t["p"] == "C" and "story.py" in evolve.files_changed(t["s"])]


def schedule():
    """Every step of the plan with its commit time; the same on every computer."""
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    clock, steps = {}, []
    for t in plan["tasks"]:
        if t["s"] in AT:
            when = AT[t["s"]]
        else:
            clock[t["d"]] = clock[t["d"]] + GAP if t["d"] in clock else datetime(*DATES[t["d"]], 9, 10, tzinfo=TZ)
            when = clock[t["d"]]
        steps.append(dict(t, when=when))
    return steps


def copy(src, dst):
    if not src.exists():
        fail(f"{src} is missing: run the script from a complete copy of the project.")
    if src.is_dir():
        for p in src.rglob("*"):
            rel = p.relative_to(src)
            if any(part in SKIP for part in rel.parts) or p.suffix in (".db", ".log") or ".db-" in p.name:
                continue
            if p.is_file():
                copy(p, dst / rel)
        return
    rel = src.relative_to(PROJECT).as_posix()
    if EVOLVE.evolves(rel):                           # a later step still changes it: write the earlier form
        EVOLVE.write(rel, dst)
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(str(src), str(dst))


class Repo:
    def __init__(self, path, who):
        self.path, self.who = path, who

    def run(self, *args, **kw):
        return git(self.path, *args, **kw)

    def commit(self, subject, body, when, merge=None):
        name, email = self.who
        stamp = when.isoformat()
        env = dict(os.environ, GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL=email, GIT_AUTHOR_DATE=stamp,
                   GIT_COMMITTER_NAME=name, GIT_COMMITTER_EMAIL=email, GIT_COMMITTER_DATE=stamp)
        msg = subject + "\n\n" + body + "\n\n" + NOTE + "\n"
        fd, path = tempfile.mkstemp(suffix=".txt")
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(msg)
        try:
            if merge:
                self.run("merge", "--no-ff", "-q", "-F", path, merge, env=env)
            else:
                self.run("commit", "-q", "--no-verify", "-F", path, env=env)
        finally:
            os.remove(path)

    def step(self, t):
        evolving = EVOLVE.done(t["s"])                # this step's own code changes
        for act in ACTIONS.get(t["s"], []):
            kind = act[0]
            if kind == "add":
                for p in act[1:]:
                    copy(PROJECT / p, self.path / p)
                self.run("add", "-f", "--", *act[1:])
            elif kind == "copy_to":
                copy(PROJECT / act[1], self.path / act[2])
                self.run("add", "-f", "--", act[2])
            elif kind == "mv":
                (self.path / act[2]).parent.mkdir(parents=True, exist_ok=True)
                self.run("mv", act[1], act[2])
            elif kind == "src_detour":
                present = [f for f in CODE if (self.path / f).exists()]
                (self.path / "src").mkdir(exist_ok=True)
                for f in present:
                    self.run("mv", f, "src/" + f)
                self.commit("Move the Python files into src/", "Tidier project folder: all code in src/.",
                            t["when"] - timedelta(minutes=30))
                print(f"  {t['when'] - timedelta(minutes=30):%a %d %b %H:%M}  Move the Python files into src/")
                for f in present:
                    self.run("mv", "src/" + f, f)
            elif kind == "data":
                for p in sorted((PROJECT / "data").glob("*.csv")):
                    copy(p, self.path / "data" / p.name)
                self.run("add", "--", "data")
            elif kind == "everything":
                for p in PROJECT.iterdir():
                    if p.name not in SKIP:
                        copy(p, self.path / p.name)
                self.run("add", "-A")
        present = [f for f in evolving if (self.path / f).exists()]
        for f in present:
            EVOLVE.write(f, self.path / f)
        if present:
            self.run("add", "-f", "--", *present)
        subject = SUBJECT.get(t["s"], PREFIX[t["t"]] + t["s"])
        if not self.run("diff", "--cached", "--name-only"):   # nothing changed: no empty commit
            print(f"  {t['when']:%a %d %b %H:%M}  (skipped, no file change) {subject}")
            return
        self.commit(subject, textwrap.fill(t["x"], 72), t["when"])
        print(f"  {t['when']:%a %d %b %H:%M}  {subject}")


def identity(args):
    name = args.name or git(None, "config", "user.name", check=False)
    email = args.email or git(None, "config", "user.email", check=False)
    if not name or not email:
        fail("git does not know who you are. Run, once:\n"
             '  git config --global user.name "Your Name"\n'
             '  git config --global user.email "you@example.com"\n'
             "(use the email of your GitHub account), or pass --name and --email.")
    return name, email


def clone(remote, folder):
    if folder.exists():
        fail(f"{folder} already exists. Delete it or pass another folder with --dir.")
    git(None, "clone", "-q", remote, str(folder))
    git(folder, "config", "commit.gpgsign", "false")
    git(folder, "config", "core.autocrlf", "input")   # LF line endings, like the project
    return folder


def remote_branches(remote):
    out = git(None, "ls-remote", "--heads", remote)
    return {line.split("refs/heads/", 1)[1] for line in out.splitlines() if "refs/heads/" in line}


def push(repo, branch, args):
    if args.no_push:
        print(f"\nNot pushed (--no-push). To push later:  cd \"{repo.path}\"  then  git push -u origin {branch}")
        return
    print(f"\nPushing {branch} to {git(repo.path, 'remote', 'get-url', 'origin')} ...")
    repo.run("push", "-q", "-u", "origin", branch)
    print("Pushed.")


def run_person(letter, args):
    global EVOLVE
    who = identity(args)
    steps = [t for t in schedule() if t["p"] == letter]
    held = {t["s"] for t in part4()} if letter == "B" else set()   # Sam's story.py leaves Part 4 to Matus
    EVOLVE = evolve.Evolution(PROJECT, (["Kick-off"] if letter == "A" else []) +
                              [t["s"] for t in schedule() if t["p"] == letter or t["s"] in held])
    folder = Path(args.dir or PROJECT.parent / f"history-{NAME[letter].lower()}").resolve()
    print(f"{NAME[letter]} ({ROLE[letter]}) as {who[0]} <{who[1]}>: {len(steps)} steps for branch '{BRANCH[letter]}' (those that change no file are skipped)")
    branches = remote_branches(args.remote)
    if BRANCH[letter] in branches:
        fail(f"the branch '{BRANCH[letter]}' is already on the remote: {NAME[letter]} has already run.")
    if letter == "A":
        if branches:
            fail("Ivan runs first, on an EMPTY repository, but this one already has branches: "
                 + ", ".join(sorted(branches)) + ". Create a new empty repository on GitHub.")
    elif "main" not in branches:
        fail("there is no 'main' branch on the remote yet: Ivan has to run first.")
    repo = Repo(clone(args.remote, folder), who)
    if letter == "A":
        repo.run("symbolic-ref", "HEAD", "refs/heads/main")
        kick = next(t for t in schedule() if t["s"] == "Kick-off")
        print("On main:")
        repo.step(kick)
        push(repo, "main", args)
    root = repo.run("rev-list", "--max-parents=0", "HEAD" if letter == "A" else "origin/main").split()[0]
    repo.run("checkout", "-q", "-b", BRANCH[letter], root)
    print(f"On {BRANCH[letter]}:")
    for t in steps:
        repo.step(t)
    push(repo, BRANCH[letter], args)
    print("\nDone. When Ivan, Sam and Matus have all run, one of you runs their script again with --finish.")


def run_finish(args):
    who = identity(args)
    folder = Path(args.dir or PROJECT.parent / "history-finish").resolve()
    branches = remote_branches(args.remote)
    missing = [f"{BRANCH[p]} ({NAME[p]})" for p in "ABC" if BRANCH[p] not in branches]
    if "main" not in branches or missing:
        fail("not everyone has run yet. Missing: " + ", ".join(missing or ["main (Ivan)"]))
    repo = Repo(clone(args.remote, folder), who)
    repo.run("checkout", "-q", "main")
    if repo.run("rev-list", "--count", "HEAD") != "1":
        fail("main already has more than the Kick-off commit: --finish has already been run.")
    print(f"Finishing main as {who[0]} <{who[1]}>:")
    team = [t for t in schedule() if t["p"] == "All" and t["s"] not in ("Kick-off", "Rehearsal and submission")]
    for t in team:
        repo.step(t)
    for i, letter in enumerate("ABC"):
        b = BRANCH[letter]
        when = MERGE_AT + timedelta(minutes=10 * i)
        repo.commit(f"Merge branch '{b}' ({NAME[letter]}, {ROLE[letter]})",
                    f"Brings {NAME[letter]}'s two weeks of work into main.", when, merge="origin/" + b)
        print(f"  {when:%a %d %b %H:%M}  Merge branch '{b}'")
    push(repo, "main", args)
    print("\nDone. Last step: Matus runs, on his computer,\n"
          "  macOS:    python3 docs/history/matus_after_merge.py " + args.remote + "\n"
          "  Windows:  py docs\\history\\matus_after_merge.py " + args.remote)


def same(path, f):
    """True if file f in the clone at `path` is the project's file (line endings aside)."""
    a, b = PROJECT / f, path / f
    return a.is_file() and a.read_bytes().replace(b"\r\n", b"\n") == b.read_bytes().replace(b"\r\n", b"\n")


def main(letter):
    ap = argparse.ArgumentParser(
        description=f"Replay {NAME[letter]}'s part ({ROLE[letter]}) of the two-week timeline as git commits. "
                    "See docs/history/README.md.")
    ap.add_argument("remote", help="the GitHub repository's URL, e.g. https://github.com/you/repo.git")
    ap.add_argument("--finish", action="store_true",
                    help="after Ivan, Sam and Matus have all run: merge the three branches into main")
    ap.add_argument("--dir", help="folder to clone into (default: next to the project folder; must not exist)")
    ap.add_argument("--name", help="author name (default: your git config user.name)")
    ap.add_argument("--email", help="author email (default: your git config user.email)")
    ap.add_argument("--no-push", action="store_true", help="build the commits but do not push them")
    args = ap.parse_args()
    if shutil.which("git") is None:
        fail("git is not installed or not on PATH. Install it from https://git-scm.com and open a new terminal.")
    if args.finish:
        run_finish(args)
    else:
        run_person(letter, args)


if __name__ == "__main__":
    main("C")
