r"""Matus, after the merge: commit your Part 4 work on story.py, then the last commit of the history.

    macOS:    python3 docs/history/matus_after_merge.py https://github.com/<you>/<repo>.git
    Windows:  py docs\history\matus_after_merge.py https://github.com/<you>/<repo>.git

Run it once, after the three branches are merged into main (somebody's script with --finish).

Why: story.py is Sam's file, so it only exists on Sam's branch. Your steps that change it (Chapter 3, the
scatter, live parts of Part 4...) could not go on your branch; Sam's branch leaves them out of story.py.
Now that everything is on main, this script makes those changes as your commits on 4 December, after the
merges, and then the final commit, so main ends equal to this project. Needs Python 3.8+ and git.
"""
import argparse
import shutil
from pathlib import Path

import matus as base  # the helpers of docs/history/matus.py (same folder)


def main():
    ap = argparse.ArgumentParser(description="Matus, after the merge: Part 4 on story.py, then the final commit. "
                                             "See docs/history/README.md.")
    ap.add_argument("remote", help="the GitHub repository's URL, e.g. https://github.com/you/repo.git")
    ap.add_argument("--dir", help="folder to clone into (default: next to the project folder; must not exist)")
    ap.add_argument("--name", help="author name (default: your git config user.name)")
    ap.add_argument("--email", help="author email (default: your git config user.email)")
    ap.add_argument("--no-push", action="store_true", help="build the commits but do not push them")
    args = ap.parse_args()
    if shutil.which("git") is None:
        base.fail("git is not installed or not on PATH. Install it from https://git-scm.com and open a new terminal.")

    who = base.identity(args)
    branches = base.remote_branches(args.remote)
    missing = [b for b in ("main", "data", "story", "readers") if b not in branches]
    if missing:
        base.fail("these branches are not on the remote yet: " + ", ".join(missing) +
                  ". Ivan, Sam and Matus run their scripts first, then one of them with --finish.")
    folder = Path(args.dir or base.PROJECT.parent / "history-after-merge").resolve()
    repo = base.Repo(base.clone(args.remote, folder), who)

    def stop(msg):  # leave no folder behind, so the same command works next time
        shutil.rmtree(str(folder), ignore_errors=True)
        base.fail(msg)

    repo.run("checkout", "-q", "main")
    merged = repo.run("branch", "-r", "--merged", "HEAD")
    not_merged = [b for b in ("data", "story", "readers") if f"origin/{b}" not in merged.split()]
    if not_merged:
        stop("main does not contain " + ", ".join(not_merged) + " yet: run someone's script with --finish first.")
    if repo.run("log", "-F", "--grep=Rehearsal and submission", "--format=%h"):
        stop("main already has the final commit: this script has already been run.")

    steps = base.part4()
    base.EVOLVE = base.evolve.Evolution(base.PROJECT, [t["s"] for t in steps], only={"story.py"})
    if base.EVOLVE.text("story.py").encode("utf-8") != (repo.path / "story.py").read_bytes():
        print("  note: story.py on main is not exactly what Sam's script makes; continuing anyway.")

    print(f"Part 4 on main as {who[0]} <{who[1]}>:")
    for i, t in enumerate(steps):
        others = [f for f in base.evolve.files_changed(t["s"]) if f != "story.py"]
        subject = base.PREFIX[t["t"]] + t["s"] + (" (story.py)" if others else "")
        base.SUBJECT[t["s"]] = subject          # its other files were already committed on the readers branch
        repo.step(dict(t, when=base.PART4_AT + i * base.PART4_GAP,
                       x=t["x"] + " story.py was Sam's file until the merge, so this part comes after it."))

    base.EVOLVE = base.evolve.Evolution(base.PROJECT, [])
    final = next(t for t in base.schedule() if t["s"] == "Rehearsal and submission")
    repo.step(final)

    files = [f for f in repo.run("ls-files").splitlines() if f]
    differ = [f for f in files if not base.same(repo.path, f)]
    print(f"\nmain has {len(files)} files, {len(differ)} different from the project" +
          (": " + ", ".join(differ) if differ else "."))
    base.push(repo, "main", args)
    print("\nDone. On GitHub, the Commits page of main shows the whole two weeks; Insights > Network shows the branches.")


if __name__ == "__main__":
    main()
