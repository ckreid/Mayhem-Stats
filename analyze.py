#!/usr/bin/env python3
"""Count and win rate for champions, items and augments. Run after mayhem.py:  py analyze.py"""
import csv, sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = {"me": "mayhem.csv", "all": "mayhem_players.csv"}
CATEGORIES = {
    "champions": ["champion"],
    "items": [f"item{n}" for n in range(1, 8)],
    "augments": [f"augment{n}" for n in range(1, 7)],
}


def summarise(rows, columns):
    totals = defaultdict(lambda: [0, 0])  # name -> [times, wins]
    for row in rows:
        # A set, so a duplicated item counts once per player per game.
        for name in {row[c] for c in columns if row.get(c)}:
            totals[name][0] += 1
            totals[name][1] += row["win"] == "True"
    return [{"name": name, "times": n, "wins": w, "losses": n - w,
             "win_rate_pct": round(100 * w / n, 1),
             "pick_rate_pct": round(100 * n / len(rows), 1)}
            for name, (n, w) in sorted(totals.items(), key=lambda kv: (-kv[1][0], kv[0]))]


def main():
    out_dir = HERE / "stats"
    out_dir.mkdir(exist_ok=True)
    for who, filename in SOURCES.items():
        source = HERE / filename
        if not source.exists():
            sys.exit(f"{filename} not found. Run mayhem.py first.")
        with source.open(newline="", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        for category, columns in CATEGORIES.items():
            results = summarise(rows, columns)
            if not results:
                print(f"No {category} data in {filename}")
                continue
            target = out_dir / f"{who}_{category}.csv"
            try:
                with target.open("w", newline="", encoding="utf-8-sig") as f:
                    writer = csv.DictWriter(f, fieldnames=list(results[0]))
                    writer.writeheader()
                    writer.writerows(results)
            except PermissionError:
                sys.exit(f"Can't write {target.name}. Close it in Excel and run again.")
            print(f"stats/{target.name}: {len(results)} rows from {len(rows)} player-games")


if __name__ == "__main__":
    main()
