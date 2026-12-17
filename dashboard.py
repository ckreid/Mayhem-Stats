#!/usr/bin/env python3
"""Build dashboard.html from mayhem.csv and open it.  py dashboard.py [--no-open]

Run after mayhem.py. The page is one self-contained file: the data is inside it,
so it opens straight from disk and needs no server or internet.
"""
import csv, json, sys, webbrowser
from datetime import datetime
from pathlib import Path

import descriptions, mayhem

HERE = Path(__file__).resolve().parent
SOURCE = mayhem.OUTPUT
TEMPLATE = HERE / "dashboard_template.html"
OUTPUT = HERE / "dashboard.html"
PLACEHOLDER = "/*DATA*/null"
INTS = {"queue", "team", "kills", "deaths", "assists", "level", "gold",
        "damage_to_champions", "damage_taken", "healing"}


def convert(column, value):
    if column == "win":
        return value == "True"
    if column in INTS:
        return int(value) if value else 0
    if column == "minutes":
        return float(value) if value else 0.0
    return value


def main():
    if not SOURCE.exists():
        sys.exit(f"{SOURCE.name} not found. Run mayhem.py first.")
    with SOURCE.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        sys.exit(f"{SOURCE.name} has no rows. Run mayhem.py first.")
    if "tag" not in rows[0]:
        sys.exit(f"{SOURCE.name} is from an older version. Run: py mayhem.py --offline")
    columns = list(rows[0])
    data = {
        "built": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "me": mayhem.my_names(),  # from config.ini; the page picks the player from these
        "descs": descriptions.for_dashboard(),  # hover text for augments and items
        "columns": columns,
        "rows": [[convert(c, r[c]) for c in columns] for r in rows],
    }
    # "</" inside a <script> block could end it early, so escape it.
    payload = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    template = TEMPLATE.read_text(encoding="utf-8")
    if PLACEHOLDER not in template:
        sys.exit(f"{TEMPLATE.name} is missing the {PLACEHOLDER} placeholder.")
    OUTPUT.write_text(template.replace(PLACEHOLDER, payload), encoding="utf-8")
    games = len({r["game_id"] for r in rows})
    print(f"Wrote {OUTPUT.name}: {games} games, {len(rows)} player rows")
    if "--no-open" not in sys.argv:
        webbrowser.open(OUTPUT.as_uri())


if __name__ == "__main__":
    main()
