# ARAM Mayhem stats

Personal scripts that save the user's ARAM Mayhem games from the running League client
and compute champion / item / augment win rates. Python 3.8+, standard library only
(no packages, by design). Windows, run with `py`.

## Pipeline

1. `py mayhem.py [lockfile]` — needs the League client logged in. Reads the client's
   lockfile, calls the local LCU API (`https://127.0.0.1:<port>`, self-signed cert).
   - Pulls match history (pages of 200, falls back to smaller ranges if the client refuses).
   - Merges into `games.json` (every game ever seen, raw). The client only keeps recent
     games, so this file is the long-term archive — never delete it.
   - Filters to `MAYHEM_QUEUES` (2400 = Mayhem; others are variants).
   - Fetches each Mayhem game's full 10-player scoreboard once, cached in `details.json`.
   - Maps ids to names via client game data (`champion-summary`, `cherry-augments`
     `nameTRA`, `items`, `summoner-spells`).
   - Writes `mayhem.csv` (one row per game, the user only) and `mayhem_players.csv`
     (one row per player per game). Logs to `mayhem.log`.
2. `py analyze.py` — reads both CSVs, writes `stats/{me,all}_{champions,items,augments}.csv`
   (times, wins, losses, win rate, pick rate). Duplicate item/augment for one player in one
   game counts once.
3. `py check.py "Augment Name"` — data sanity check: games missing players, augments per
   player, unnamed augment ids, and every row behind one augment's count.

## Conventions

- Keep it dependency-free and simple; scripts are run by hand.
- CSVs are written `utf-8-sig` so Excel opens them; a `PermissionError` means the file is
  open in Excel — scripts exit with a message saying so.
- JSON caches are written via temp file + replace (`save_json`) so a crash can't corrupt them.
- Data files (`games.json`, `details.json`, CSVs, `stats/`, `mayhem.log`) are generated output.

## Status (2026-12-17)

Last run: 148 Mayhem games, all scoreboards cached, 1,480 player rows, no errors.
History in the client also contains queues 440, 400, 1750, 4310 (not Mayhem, ignored).
