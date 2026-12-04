"""Show the 5 most edited pages as a bar chart (from the original project).

Usage, from the project folder:
    python legacy/report.py            # all wikis
    python legacy/report.py enwiki     # just one wiki
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # db.py lives one floor up
import db  # noqa: E402

TOP = 5
BAR_WIDTH = 40
MAX_LABEL = 40


def top_pages(wiki=None):
    conn = db.connect()
    rows = conn.execute(
        "SELECT wiki, title, COUNT(*) AS edits FROM edits "
        "WHERE (? IS NULL OR wiki = ?) "
        "GROUP BY wiki, title ORDER BY edits DESC, title LIMIT ?",
        (wiki, wiki, TOP),
    ).fetchall()
    total = conn.execute(
        "SELECT COUNT(*) FROM edits WHERE (? IS NULL OR wiki = ?)", (wiki, wiki)
    ).fetchone()[0]
    conn.close()
    return total, rows


def main():
    wiki = sys.argv[1] if len(sys.argv) > 1 else None
    total, rows = top_pages(wiki)
    if not rows:
        print("No edits stored yet. Run `python ingest.py` first.")
        return

    labels = []
    for row_wiki, title, _ in rows:
        label = title if wiki else f"{title} ({row_wiki})"
        if len(label) > MAX_LABEL:
            label = label[: MAX_LABEL - 1] + "…"
        labels.append(label)

    width = max(len(label) for label in labels)
    biggest = rows[0][2]
    print(f"\nTop {len(rows)} most edited pages ({total} edits collected)\n")
    for label, (_, _, edits) in zip(labels, rows):
        bar = "█" * max(1, round(edits / biggest * BAR_WIDTH))
        print(f"  {label:<{width}}  {bar} {edits}")
    print()


if __name__ == "__main__":
    main()
