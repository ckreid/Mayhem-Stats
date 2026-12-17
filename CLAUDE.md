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

4. `py dashboard.py [--no-open]` — reads `mayhem_players.csv`, injects it as JSON into
   `dashboard_template.html` (placeholder `/*DATA*/null`) and writes a self-contained
   `dashboard.html` (generated; edit the template). Plain HTML/SVG/JS, no libraries.
   Tabs: Overview (tiles, rolling 20-game win rate, win rate by patch), Champions /
   Augments / Items (sortable; my games vs everyone in my games), Games (click for the
   10-player scoreboard). Filters: patch, period, min games, search. `#tab` in the URL
   opens a tab, so headless Edge can screenshot each one.

Entry point: `py run.py` (or double-click `Mayhem Stats.bat`) runs steps 1, 2 and 4 in
order by calling each script's `main()`. If the client isn't reachable it carries on with
saved data. Flags: `--offline`, `--no-open`, or a lockfile path. `README.md` is for people
the tool is shared with (non-developers); keep it in plain language.

## Known data quirks

- The client's augment data gives some ids a blank name (3176 is `"   "`). `names()` now
  skips blank names so they stay as ids, which `check.py` reports as unnamed.
- 3176 is held by all 10 players in each game it appears in (8 games, Nov 6 – Dec 15):
  given by the game, not picked. `analyze.py` and the dashboard leave any augment shared
  by all 10 players of a full game out of augment stats (by that rule, not by id). The
  CSVs and `check.py` still include it; the dashboard scoreboard lists it as game-wide.
- `check.py` sets stdout to UTF-8: player names include characters Windows' default
  encoding can't write when output is redirected.

## Conventions

- Keep it dependency-free and simple; scripts are run by hand.
- CSVs are written `utf-8-sig` so Excel opens them; a `PermissionError` means the file is
  open in Excel — scripts exit with a message saying so.
- JSON caches are written via temp file + replace (`save_json`) so a crash can't corrupt them.
- Data files (`games.json`, `details.json`, CSVs, `stats/`, `mayhem.log`) are generated output.

## Status (2026-12-17)

Last run: 148 Mayhem games, all scoreboards cached, 1,480 player rows, no errors.
History in the client also contains queues 440, 400, 1750, 4310 (not Mayhem, ignored).
