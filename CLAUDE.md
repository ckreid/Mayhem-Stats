# ARAM Mayhem stats

Personal scripts that save the user's ARAM Mayhem games from the running League client
and compute champion / item / augment win rates. Python 3.8+, standard library only
(no packages, by design). Windows, run with `py`.

## Pipeline

1. `py mayhem.py [lockfile] [--offline]` — two steps:
   - `fetch()` needs the League client logged in. Reads the client's lockfile, calls the
     local LCU API (`https://127.0.0.1:<port>`, self-signed cert). Pulls match history
     (pages of 200, falls back to smaller ranges) and merges it into `games.json` (every
     game ever seen, from the user's point of view). The client only keeps ~200 recent
     games, so this is the long-term archive — never delete it. Fetches each Mayhem
     game's 10-player scoreboard once into `details.json`. Merges client names
     (`champion-summary`, `cherry-augments` `nameTRA`, `items`, `summoner-spells`) into
     `names.json`, keeping old ids. On first run writes `config.ini` from
     `/lol-summoner/v1/current-summoner`.
   - `build()` works offline: Mayhem games (`MAYHEM_QUEUES`, 2400 = Mayhem) from
     `details.json`, falling back to the `games.json` summary, plus `names.json`, into
     `mayhem.csv`: one row per player per game. Logs to `mayhem.log`.
2. `py analyze.py` — reads `mayhem.csv`, writes `stats/all_*` (every player) and
   `stats/me_*` (rows matching `config.ini`) for champions, items, augments (times, wins,
   losses, win rate, pick rate). Duplicate item/augment for one player in one game counts once.
3. `py check.py "Augment Name"` — data sanity check: games missing players, augments per
   player, unnamed augment ids, and every row behind one augment's count.
4. `py dashboard.py [--no-open]` — reads `mayhem.csv` and `config.ini`, injects them as JSON
   into `dashboard_template.html` (placeholder `/*DATA*/null`) and writes a self-contained
   `dashboard.html` (generated; edit the template). Plain HTML/SVG/JS, no libraries.
   Player picker (defaults to config; else whoever is in the most games), tabs Overview /
   Champions / Augments / Items / Games, filters for patch, period, min games, search.
   Stat tables are one view: the selected player's games / win rate / pick rate / KDA /
   damage, then an "All games" group over every row in the data: Picks (player-picks),
   Win rate (of those picks), Pick rate (share of games where at least one player had
   it, not per player, which would cap at 10%). All games covers every row in the
   data, not only games the selected player was in, so it grows with merged data.
   Rows are every name in the data (player cells show a dash if the player never had it).
   Min games (default 0) filters on the side being sorted: the player's games for their
   columns, All games picks for All games columns and for sorting by name.
   `#tab` in the URL opens a tab, so headless Edge can screenshot each one.

Entry point: `py run.py` (or double-click `Mayhem Stats.bat`) runs fetch, build, analyze,
dashboard. If the client isn't reachable it builds from saved data. Flags: `--offline`,
`--no-open`, or a lockfile path. `README.md` is for people the tool is shared with
(non-developers); keep it in plain language.

## Identity

There is no `is_me` in the data (the user asked for it out). `config.ini` `[player] name`
holds Riot IDs, comma-separated; `Name#TAG` matches exactly, `Name` alone matches any tag.
`mayhem.my_names()` / `mayhem.is_me(row, me)` are the one implementation in Python; the
dashboard template mirrors the same rule in JS. Planned next: merging friends' data
(share `details.json` scoreboards keyed by game id, dedupe shared matches).

## Working here

- Write file contents with the Edit/Write tools, never shell heredocs: text with backticks
  once got executed by bash (it re-ran the scripts; no damage, but don't repeat it).

## Known data quirks

- The client's augment data gives some ids a blank name (3176 is `"   "`). `fetch_names()`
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
- Data files (`games.json`, `details.json`, `names.json`, `mayhem.csv`, `stats/`, `mayhem.log`)
  are generated output; `config.ini` is personal. All are git-ignored.

## Status (2026-12-17)

Last run: 149 Mayhem games, all scoreboards cached, 1,490 player rows, no errors.
History in the client also contains queues 440, 400, 1750, 4310 (not Mayhem, ignored).
