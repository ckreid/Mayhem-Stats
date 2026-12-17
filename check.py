#!/usr/bin/env python3
"""Show every row behind an augment count, plus data coverage.  py check.py "King Me" """
import csv, sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    # Player names can hold any character; Windows' default encoding for redirected output can't.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) < 2:
        sys.exit('Usage: py check.py "Augment Name"')
    wanted = " ".join(sys.argv[1:]).casefold()
    with (HERE / "mayhem_players.csv").open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    per_game = Counter(r["game_id"] for r in rows)
    augments = [[r[f"augment{n}"] for n in range(1, 7) if r[f"augment{n}"]] for r in rows]
    print(f"Games: {len(per_game)}, player rows: {len(rows)}")
    print(f"Games without all 10 players: {sum(n != 10 for n in per_game.values())}")
    print(f"Augments per player (count: rows): {dict(sorted(Counter(map(len, augments)).items()))}")
    print(f"Different augments seen: {len({a for row in augments for a in row})}")
    unnamed = Counter(a for row in augments for a in row if a.isdigit())
    print(f"Picks with no name (id: times): {dict(unnamed.most_common())}")

    hits = [r for r, a in zip(rows, augments) if wanted in (x.casefold() for x in a)]
    mine = sum(r["is_me"] == "True" for r in hits)
    print(f"\n'{wanted}': {len(hits)} player-games, {mine} of them yours\n")
    for r in hits:
        result = "win " if r["win"] == "True" else "loss"
        print(f"{r['date']}  {result}  {r['champion']:<16}{r['player']}")


if __name__ == "__main__":
    main()
