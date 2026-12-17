#!/usr/bin/env python3
"""Count and win rate for champions, items and augments. Run after mayhem.py:  py analyze.py

Writes stats/all_*.csv for every player in your games, and stats/me_*.csv for the
player named in config.ini.
"""
import csv, sys
from collections import defaultdict
from pathlib import Path

import descriptions, mayhem

HERE = Path(__file__).resolve().parent
AUGMENTS = [f"augment{n}" for n in range(1, 7)]
CATEGORIES = {
    "champions": ["champion"],
    "items": [f"item{n}" for n in range(1, 8)],
    "augments": AUGMENTS,
}


def read(path):
    if not path.exists():
        sys.exit(f"{path.name} not found. Run mayhem.py first.")
    with path.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if rows and "tag" not in rows[0]:
        sys.exit(f"{path.name} is from an older version. Run: py mayhem.py --offline")
    return rows


def game_wide_augments(players):
    """game_id -> augments every player in that game had. The game gave them; nobody
    picked them, so they would only add a 50% win rate to the augment stats.
    Only full games count: with fewer rows, one player's picks could look shared."""
    by_game = defaultdict(list)
    for row in players:
        by_game[row["game_id"]].append({row[c] for c in AUGMENTS if row.get(c)})
    return {game: set.intersection(*sets)
            for game, sets in by_game.items() if len(sets) == 10}


def summarise(rows, columns, skip=lambda row: ()):
    totals = defaultdict(lambda: [0, 0])  # name -> [times, wins]
    for row in rows:
        # A set, so a duplicated item counts once per player per game. A bare id (no
        # name in any game data, like item 3097) says nothing, so it's left out.
        for name in {row[c] for c in columns if row.get(c) and not row[c].isdigit()} - set(skip(row)):
            totals[name][0] += 1
            totals[name][1] += row["win"] == "True"
    return [{"name": name, "times": n, "wins": w, "losses": n - w,
             "win_rate_pct": round(100 * w / n, 1),
             "pick_rate_pct": round(100 * n / len(rows), 1)}
            for name, (n, w) in sorted(totals.items(), key=lambda kv: (-kv[1][0], kv[0]))]


def main():
    out_dir = HERE / "stats"
    out_dir.mkdir(exist_ok=True)
    everyone = read(mayhem.OUTPUT)
    me = mayhem.my_names()
    data = {"all": everyone, "me": [r for r in everyone if mayhem.is_me(r, me)]}
    if not data["me"]:
        print(f"No games under the name in {mayhem.CONFIG.name}, so no me_ stats. Check the name there.")
        del data["me"]
    game_wide = game_wide_augments(everyone)
    shared = sorted({a for augs in game_wide.values() for a in augs})
    if shared:
        games = sum(bool(augs) for augs in game_wide.values())
        print(f"Left out of augment stats, every player had them: {', '.join(shared)} ({games} games)")
    components, starters = descriptions.component_names(), descriptions.starter_names()
    if components:
        print(f"Left out of item stats: {len(components)} components (items that build into others)")
    else:
        print("No item data saved yet, so components stay in the item stats. Run once with League open.")
    if starters:
        print(f"Left out of item stats: {len(starters)} potions, elixirs and Guardian's items")
    skips = {
        "augments": lambda row: game_wide.get(row["game_id"], ()),
        "items": lambda row: components | starters,
        "champions": lambda row: (),
    }
    for who, rows in data.items():
        for category, columns in CATEGORIES.items():
            skip = skips[category]
            results = summarise(rows, columns, skip)
            if not results:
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
