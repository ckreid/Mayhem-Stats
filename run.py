#!/usr/bin/env python3
"""Everything in one go: save new games, update the stats, open the dashboard.

    py run.py                  League open: fetch new games first
    py run.py --offline        skip the League client, rebuild from games already saved
    py run.py --no-open        don't open the dashboard in the browser
    py run.py <lockfile path>  if League is installed somewhere unusual

Or double-click "Mayhem Stats.bat". If League isn't open, it carries on with the
games already saved.
"""
import sys

import analyze, dashboard, mayhem


def step(title, fn):
    """Run one script's main(); True if it finished without an error."""
    print(f"\n== {title} ==")
    try:
        fn()
        return True
    except SystemExit as e:  # the scripts exit with a message on known problems
        if isinstance(e.code, str):
            print(e.code)
        return not e.code
    except Exception:
        mayhem.log.exception("crashed")
        return False


def main():
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    lockfile = next((a for a in sys.argv[1:] if not a.startswith("--")), None)
    mayhem.setup_logging()

    if "--offline" not in flags:
        if not step("Saving new games from the League client", lambda: mayhem.main(lockfile)):
            if not mayhem.ALL_PLAYERS.exists():
                sys.exit("\nNo saved games yet. Open League, log in, and run this again.")
            print("Carrying on with the games already saved.")
    if not step("Updating stats", analyze.main):
        sys.exit(1)
    if not step("Building the dashboard", dashboard.main):
        sys.exit(1)
    print("\nDone. Your stats are in the stats folder; the dashboard is dashboard.html.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Stopped.")
