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

**Run it every week or two.** The League client only keeps your last ~200 games (of any
mode). Games older than that can't be fetched, so anything not saved by then is gone.

## What you get

- **dashboard.html** — your win rate over time and by patch; sortable tables for
  champions, augments and items (yours, and everyone's in your games); every game with
  its full scoreboard.
- **stats/** — the same numbers as spreadsheets.
- **mayhem.csv**, **mayhem_players.csv** — one row per game for you, and one per player.

Keep **games.json** and **details.json**: they hold every game saved so far, including
ones the client has forgotten. Back them up now and then.

## From a terminal

```
py run.py               save new games, update stats, open the dashboard
py run.py --offline     skip the League client
py check.py "King Me"   every game behind one augment's numbers
```

Your data stays on your computer. The scripts only talk to the League client running on
your own machine.
