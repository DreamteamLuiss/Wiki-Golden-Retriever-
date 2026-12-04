# Replaying the two-week timeline as git history, one script per person

Each person runs their own script on their own computer (macOS or Windows). The commits are made with
**their** git name and email, dated on the day of each step in [../TIMELINE.md](../TIMELINE.md), so on GitHub
the history shows three people working in parallel from 23 November to 4 December 2026.

| Script | Who | Commits | Branch |
|---|---|---|---|
| `ivan.py` | Ivan, data | Kick-off on `main`, then 15 commits | `data` |
| `sam.py` | Sam, story Parts 1–3 | 12 commits | `story` |
| `matus.py` | Matus, readers and live, Part 4 | 8 commits | `readers` |
| any of them with `--finish` | whoever is last | 3 merges | `main` |
| `matus_after_merge.py` | Matus, after the merge | 6 Part 4 commits on `story.py`, the final commit | `main` |

When all of it has run, `main` holds exactly the files of this project (the last script checks this), and its
history has 46 commits by the three of you.

How the code changes over time: a file appears in the step that first creates it, in an **earlier form**. Every
later step that changed it in the plan puts back its own small change: a missing filter, a retry that wasn't
there yet, a hard-coded sentence, a chart option. These earlier versions are listed in `evolve.py`, next to
the scripts, and every one of them still compiles. So "Fix: Duplicate edits" really adds `INSERT OR IGNORE`,
and "Fix: Live parts froze" really adds the reconnect. After the last step, every file is the project's final
version again.

There are no empty commits: a step that changes no file is skipped (the script prints it as "skipped"). That
covers meetings and milestones, and the few steps whose file lives on someone else's branch until the merge.

The biggest of those is Matus's Part 4 work on `story.py`, which is Sam's file. Sam's branch leaves those changes
out of `story.py`, and after the merge `matus_after_merge.py` makes them as Matus's commits on `main`, on
4 December between 11:30 and 14:25, followed by the final commit at 16:00. That way every date in the history
stays in order. (Ivan's day picker and Sam's shared chart style are small and stay folded into the other
person's file.) `make_history.py` (one computer, no branches) has no such limit and makes 42 commits.

If you later change the code, an earlier version whose text no longer matches is skipped with a note, and that
file just reaches its final form a step sooner.


## Before you start (once)

1. **Everyone** has a copy of this project folder, including `docs/history/` and `docs/timeline.json`.
2. **Everyone** has Git and Python 3.8 or newer.
   - macOS: open Terminal and run `git --version` (macOS offers to install it if it's missing) and `python3 --version`
     (if missing: https://www.python.org/downloads/).
   - Windows: install Git from https://git-scm.com/download/win and Python from https://www.python.org/downloads/
     (tick "Add python.exe to PATH"). Then open a new PowerShell window.
3. **Everyone** tells git who they are, using the email of their GitHub account (so GitHub links the commits to
   their profile):

   ```
   git config --global user.name "Your Name"
   git config --global user.email "you@example.com"
   ```
4. **One person** creates a new, **empty** repository on GitHub (no README, no .gitignore, no licence) and adds the
   other two under Settings > Collaborators, so they can push. Everyone accepts the invitation.
   Do not use the repository this project was downloaded from: that one already has its own history.

## Running it

Open a terminal in the project folder (macOS: Terminal, `cd` to the folder; Windows: in File Explorer,
right-click the folder > "Open in Terminal"). Replace the URL with your repository's.

**1. Ivan first**

macOS:
```
python3 docs/history/ivan.py https://github.com/you/repo.git
```
Windows:
```
py docs\history\ivan.py https://github.com/you/repo.git
```

**2. Sam and Matus**, in any order, each on their own computer: the same command with `sam.py` or `matus.py`.

**3. Whoever is last** runs their own script again with `--finish`:

macOS:
```
python3 docs/history/matus.py https://github.com/you/repo.git --finish
```
Windows:
```
py docs\history\matus.py https://github.com/you/repo.git --finish
```

**4. Matus, last**, after the merge:

macOS:
```
python3 docs/history/matus_after_merge.py https://github.com/you/repo.git
```
Windows:
```
py docs\history\matus_after_merge.py https://github.com/you/repo.git
```

The first push asks you to sign in to GitHub. On Windows a browser window opens (Git Credential Manager). On
macOS, if git asks for a password, use a personal access token (GitHub > Settings > Developer settings), or
install the GitHub CLI and run `gh auth login` once.

Each script clones the repository into a new folder next to the project (`history-ivan`, `history-sam`,
`history-matus`, `history-finish`, `history-after-merge`), builds the commits there and pushes. Your project folder is never changed.

## Options

| Option | What it does |
|---|---|
| `--no-push` | build the commits but don't push (the script prints the push command) |
| `--dir FOLDER` | clone into another folder (it must not exist yet) |
| `--name "Name" --email you@example.com` | commit as someone else than your git config says |

## If something goes wrong

The scripts stop with a message before changing anything on GitHub if:
- Sam or Matus runs before Ivan ("Ivan has to run first"),
- someone runs twice ("Sam has already run"),
- `--finish` runs before everyone else has, or runs twice,
- `matus_after_merge.py` runs before the merge, or runs twice,
- the clone folder already exists (delete it, or use `--dir`).

To start over completely, create a new empty repository on GitHub and run everything again.

## One computer instead of three

`python3 docs/make_history.py ../wikipedia-edit-tracker-history` builds the same history in one go, in one local
repository, with Ivan, Sam and Matus as authors (placeholder emails) and no branches.
