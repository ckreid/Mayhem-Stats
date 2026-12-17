# ARAM Mayhem stats

Saves your ARAM Mayhem games from the League client and shows your win rates by
champion, augment and item, in a dashboard that opens in your browser.

## What you need

- Windows, with League of Legends installed
- [Python](https://www.python.org/downloads/) 3.8 or newer. When installing, tick
  **Add python.exe to PATH**. Nothing else to install.

## How to use it

1. Open League and log in.
2. Double-click **Mayhem Stats.bat**.

It saves any new games, updates the stats and opens the dashboard. If League isn't open,
it uses the games it saved last time.

The first run with League open writes your Riot ID into **config.ini**, so the stats know
which player is you. If you've changed your name or play on more than one account, open
config.ini in Notepad and list them all, separated by commas.

**Run it every week or two.** The League client only keeps your last ~200 games (of any
mode). Games older than that can't be fetched, so anything not saved by then is gone.

## What you get

- **dashboard.html** — win rate over time and by patch; sortable tables for champions,
  augments and items; every game with its own page (both teams, damage, items and a full
  stats table). Click a champion, augment or item anywhere to list the games with it, then
  click a game to open it. Pick any player you've played with often to see their stats
  instead of yours. Hover over an augment or item to read what it does. The Teammates tab
  has leaderboards and sums up the people you play with most.
- **stats/** — the same numbers as spreadsheets.
- **mayhem.csv** — every player in every game, one row each.

Keep **games.json** and **details.json**: they hold every game saved so far, including
ones the client has forgotten. Back them up now and then.

## From a terminal

```
py run.py               save new games, update stats, open the dashboard
py run.py --offline     skip the League client
py check.py "King Me"   every game behind one augment's numbers
```

Your data stays on your computer. The scripts talk to the League client running on your
own machine, and download public game data (augment descriptions and icons) from CommunityDragon,
a community copy of League's game files. Nothing about your games is sent anywhere.
