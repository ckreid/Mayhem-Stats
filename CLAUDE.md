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
     `mayhem.csv`: one row per player per game. Logs to `mayhem.log`. New stat columns come
     from the saved scoreboards (`build_rows`), so they fill in for old games too; numeric
     ones must also go in `dashboard.py` `INTS` (booleans in `BOOLS`).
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
   Win rate (of those picks), Pick rate: champions = share of games it was in (per player
   would cap at 10%); augments and items = share of player-games, since several players
   in one game can take the same one. Item stats (dashboard and `analyze.py`) leave out
   components: `descriptions.is_component()` = has `to` (builds into something), except
   upgraded boots (category Boots with a `from`), and starters: `descriptions.is_starter()` = client category Consumable (potions, elixirs) or a name starting "Guardian's" (flag `starter`); scoreboards still show them. All games covers every row in the
   data, not only games the selected player was in, so it grows with merged data.
   Rows are every name in the data (player cells show a dash if the player never had it).
   Min games (default 0) filters on the side being sorted: the player's games for their
   columns, All games picks for All games columns and for sorting by name.
   `#tab` in the URL opens a tab, so headless Edge can screenshot each one. Routing is all
   in the hash (`fromHash()`, `hashchange`): `#game/<id>` is a game page (`gameView`: both
   teams like the client's scoreboard, damage bar split magic/physical/true, then a stats
   table of `GAME_STATS` for all 10, highest in bold); `#games/<champion|augment|item>/<name>`
   filters the Games list to the selected player's games with it, `/all` to every player who
   had it. Champion/augment/item names and counts in the stat tables, game pages, teammate
   clutch/stomp rows and single-game leaderboard bests link there.
   Teammates tab (`teammatesView`): the top 10 players on the selected player's team in 3+
   games (`MATE_MIN`, `MATE_TOP`); every stat uses only games together on the same team.
   Leaderboards first (`BOARDS` + `leaderboards()`): the selected player (all their games)
   vs those teammates (games together); per-game averages, deaths per minute, team shares
   (kill participation, damage share: pooled over games, team totals from `byGame`),
   first-blood share, champion variety, penta/quadra totals, single-game bests (with champion). Top 5 (`BOARD_TOP`), ties share a rank; if the
   selected player isn't in it their row replaces the last with their real rank. Then a card each: win rate together vs the player's average, KDA,
   damage, team's top damage %, out-damaged the player %, top 3 champions / augments, best
   and worst champion with 5+ games (`CHAMP_MIN`), top 3 items (no components, no boots:
   `descriptions.json` item flag `boots` = client category "Boots"), most clutch game (longest win together) and fastest stomp
   (shortest loss together), each with length, date and both players' K / D / A.

Entry point: `py run.py` (or double-click `Mayhem Stats.bat`) runs fetch, build, analyze,
dashboard. If the client isn't reachable it builds from saved data. Flags: `--offline`,
`--no-open`, or a lockfile path. `README.md` is for people the tool is shared with
(non-developers); keep it in plain language.

## Hover text (`descriptions.py`)

Called from `mayhem.fetch()` (wrapped: a failure only logs a warning). Writes
`descriptions.json`; `descriptions.for_dashboard()` maps it to the names in `mayhem.csv`
(duplicate names: the entry with text wins, then the lowest id — Arena and Mayhem share names).
- Items: client `items.json` `description` (numbers already filled in). No internet.
- Augment rarity: client `cherry-augments.json` `rarity`. The client has no augment text
  (`summaryDescription` is empty for all).
- Augment text: CommunityDragon, per patch (`raw.communitydragon.org/<16.24>/...`, gzip):
  `game/maps/modespecificdata/kiwi.bin.json` (Mayhem is "Kiwi" in game files; `AugmentData`
  entries: `AugmentPlatformId` = our id, `AugmentTooltipTra`/`DescriptionTra` = text keys,
  `RootSpell` → `mSpell.DataValues` / `mSpellCalculations`) and
  `game/en_us/data/menu/en_us/lol.stringtable.json` (keys lowercased). The newest patch
  played refreshes all; ids missing there come from the newest patch they were played in.
  `checked_patches` stops re-downloads; bump `RENDER_VERSION` after changing `render()`.
- `render()` fills `@Value*100@` from DataValues and `@Calc@` from calculations (constants,
  level ranges "a–b (by level)", stat scalings "(+40% AD)"; unknown stat ids are dropped,
  hashed keys matched with `fnv1a`), drops short lines that only show live counters
  (`@f1@`), and leaves "?" for the rest. `to_html()` outputs escaped text plus only
  `<br>`/`<b>`/`<i>`, so the dashboard can insert it as HTML.
- Status 2026-12-17: 281 of 282 played augments have text (2108 has none in any patch),
  ~7 still show a "?"; 528 items.

## Icons (`icons.py`)

Called from `mayhem.fetch()` after descriptions (wrapped like it), or alone: `py icons.py`
(no client needed). Downloads from CommunityDragon
(`<patch>/plugins/rcp-be-lol-game-data/global/default/`, lists `v1/champion-summary`,
`items`, `cherry-augments` (`augmentSmallIconPath`), `summoner-spells`) only the ids in
`details.json`, into `icons/<kind>/<id>.png` (git-ignored) with `icons/index.json`. Ids
missing from "latest" are tried in the patch they were last played in; if absent there too
they go in `not_found`. Champion portraits are shrunk 128 → 64 px by `shrink()` (stdlib PNG
decode/box-average/encode). `for_dashboard()` gives data URIs keyed by name; `dashboard.py`
embeds them (`RAW.icons`), so `dashboard.html` is ~5 MB but still one offline file.
Template helpers: `icon()`, `iconOr()` (icon or the name), `withIcon()` (icon + name).
Augment icons get a background in their rarity colour (`r-silver/gold/prismatic`).
Status 2026-12-17: 656 icons (173 champions, 193 items, 282 augments, 8 spells), 3.2 MB.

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
- Names that are only an id (no name in any game data: augment 3176, item 3097) are
  dropped by `analyze.py` and the dashboard everywhere; `mayhem.csv` and `check.py` keep them.
- `check.py` sets stdout to UTF-8: player names include characters Windows' default
  encoding can't write when output is redirected.

## Conventions

- Keep it dependency-free and simple; scripts are run by hand.
- CSVs are written `utf-8-sig` so Excel opens them; a `PermissionError` means the file is
  open in Excel — scripts exit with a message saying so.
- JSON caches are written via temp file + replace (`save_json`) so a crash can't corrupt them.
- Data files (`games.json`, `details.json`, `names.json`, `descriptions.json`, `icons/`, `mayhem.csv`, `stats/`, `mayhem.log`)
  are generated output; `config.ini` is personal. All are git-ignored.

## Status (2026-12-17)

Last run: 149 Mayhem games, all scoreboards cached, 1,490 player rows, no errors.
History in the client also contains queues 440, 400, 1750, 4310 (not Mayhem, ignored).
