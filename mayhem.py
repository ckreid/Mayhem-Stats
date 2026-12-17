#!/usr/bin/env python3
"""Save your ARAM Mayhem games from the running League client. Python 3.8+, no packages.

Usage: log in to League, then:  py mayhem.py [path-to-lockfile]
       py mayhem.py --offline   rebuild mayhem.csv from saved games, League not needed
Run it regularly: the client only keeps your most recent games.

Two steps: fetch() talks to the client and saves raw data; build() turns the saved data
into mayhem.csv, one row per player per game. Who "you" are is not in the data: it is
read from config.ini when the stats are made.
"""
import base64, configparser, csv, json, logging, ssl, sys, time, urllib.error, urllib.request
from collections import defaultdict
from datetime import datetime
from pathlib import Path

MAYHEM_QUEUES = {2400, 2450, 3200, 3220, 3270}  # 2400 = Mayhem, others = variants
LOCKFILES = [
    Path("C:/Riot Games/League of Legends/lockfile"),
    Path("/Applications/League of Legends.app/Contents/LoL/lockfile"),
]
HERE = Path(__file__).resolve().parent
STORE = HERE / "games.json"      # every game ever seen, raw, from your point of view
DETAILS = HERE / "details.json"  # full ten-player scoreboards, one per Mayhem game
NAMES = HERE / "names.json"      # id -> name for champions, augments, items, spells
OUTPUT = HERE / "mayhem.csv"     # one row per player per game
CONFIG = HERE / "config.ini"     # who you are
LOGFILE = HERE / "mayhem.log"
NAME_ASSETS = {  # names.json section -> (client asset, field holding the name)
    "champions": ("champion-summary", "name"),
    "augments": ("cherry-augments", "nameTRA"),
    "items": ("items", "name"),
    "spells": ("summoner-spells", "name"),
}
log = logging.getLogger("mayhem")


def setup_logging():
    log.setLevel(logging.DEBUG)
    to_file = logging.FileHandler(LOGFILE, encoding="utf-8")
    to_file.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    to_screen = logging.StreamHandler()
    to_screen.setFormatter(logging.Formatter("[%(asctime)s] %(message)s", "%H:%M:%S"))
    log.handlers = [to_file, to_screen]


# ---------- who you are ----------

def my_names():
    """Riot IDs from config.ini, lowercased: 'name#tag', or just 'name' to match any tag."""
    if not CONFIG.exists():
        return []
    config = configparser.ConfigParser()
    config.read(CONFIG, encoding="utf-8")
    raw = config.get("player", "name", fallback="")
    return [n.strip().casefold() for n in raw.split(",") if n.strip()]


def is_me(row, me):
    """row: a mayhem.csv row. me: my_names()."""
    name = (row.get("player") or "").casefold()
    full = f"{name}#{(row.get('tag') or '').casefold()}"
    return any(m == full if "#" in m else m == name for m in me)


def write_config(get):
    """First run only: fill in config.ini with the logged-in player's Riot ID."""
    if CONFIG.exists():
        return
    try:
        who = get("/lol-summoner/v1/current-summoner")
        riot_id = f"{who['gameName']}#{who['tagLine']}"
    except (OSError, ValueError, KeyError) as e:
        log.warning("Couldn't read your Riot ID for config.ini (%r)", e)
        return
    CONFIG.write_text(
        "[player]\n"
        "# Your Riot ID, as Name#TAG. The #TAG is optional. For old names or other\n"
        "# accounts, list them all, separated by commas: Name#TAG, OldName#TAG\n"
        f"name = {riot_id}\n", encoding="utf-8")
    log.info("Saved your Riot ID (%s) to %s", riot_id, CONFIG.name)


# ---------- talking to the client ----------

def connect(lockfile):
    _, _, port, password, protocol = lockfile.read_text().strip().split(":")
    auth = base64.b64encode(f"riot:{password}".encode()).decode()
    ctx = ssl._create_unverified_context()  # local client uses a self-signed cert

    def get(path):
        req = urllib.request.Request(f"{protocol}://127.0.0.1:{port}{path}",
                                     headers={"Authorization": f"Basic {auth}"})
        log.info("GET %s ...", path)
        start = time.monotonic()
        try:
            with urllib.request.urlopen(req, context=ctx, timeout=60) as r:
                body = r.read()
        except Exception as e:
            log.warning("failed after %.1fs: %r", time.monotonic() - start, e)
            raise
        log.info("got %d bytes in %.1fs", len(body), time.monotonic() - start)
        return json.loads(body)
    return get


def fetch_history(get):
    base = "/lol-match-history/v1/products/lol/current-summoner/matches"
    errors = []
    # Some client versions reject large ranges, so fall back to smaller requests.
    for query in ("?begIndex=0&endIndex=199", "?begIndex=0&endIndex=19", ""):
        try:
            return get(base + query)["games"]["games"]
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")[:300]
            errors.append(f"  {query or '(no range)'}: HTTP {e.code} {body}")
            log.debug("error body: %s", body)
        except OSError as e:  # timeouts and dropped connections
            errors.append(f"  {query or '(no range)'}: {e!r}")
    sys.exit("The League client could not return your match history:\n" + "\n".join(errors)
             + "\nOpen your Match History tab in the client, check that it loads, and try again.")


def fetch_older(get, first):
    """Ask for pages past the first until the client has nothing new."""
    games = {g["gameId"]: g for g in first}
    start = len(first)
    while start >= 200 and start < 5000:
        try:
            page = get("/lol-match-history/v1/products/lol/current-summoner/matches"
                       f"?begIndex={start}&endIndex={start + 199}")["games"]["games"]
        except OSError as e:
            log.info("No older page at %d (%r)", start, e)
            break
        new = [g for g in page if g["gameId"] not in games]
        log.info("Page at %d: %d games, %d new", start, len(page), len(new))
        if not new:
            break
        games.update((g["gameId"], g) for g in new)
        start += len(page)
    return list(games.values())


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)


def fetch_names(get):
    """Add the client's current names to names.json. Old entries are kept, so ids
    from earlier patches still get a name."""
    saved = load_json(NAMES)
    for section, (asset, key) in NAME_ASSETS.items():
        try:
            entries = get(f"/lol-game-data/assets/v1/{asset}.json")
        except (OSError, ValueError) as e:
            log.warning("No new names for %s (%r)", section, e)
            continue
        # Some entries have a blank name (augment 3176 is "   "); leave those as ids.
        saved.setdefault(section, {}).update(
            (str(x["id"]), x[key]) for x in entries if str(x.get(key) or "").strip())
    save_json(NAMES, saved)


def fetch_details(get, games):
    """Full ten-player data for each game, fetched once and then cached."""
    cache = load_json(DETAILS)
    missing = [str(g["gameId"]) for g in games if str(g["gameId"]) not in cache]
    for i, game_id in enumerate(missing, 1):
        log.info("Scoreboard %d of %d", i, len(missing))
        try:
            cache[game_id] = get(f"/lol-match-history/v1/games/{game_id}")
        except (OSError, ValueError) as e:
            log.warning("Skipping game %s (%r); will retry next run", game_id, e)
        if i % 20 == 0:
            save_json(DETAILS, cache)
    save_json(DETAILS, cache)


def fetch(lockfile_arg=None):
    """Save new games, their scoreboards and current names. Needs League open."""
    if lockfile_arg is None and len(sys.argv) > 1 and not sys.argv[1].startswith("--"):
        lockfile_arg = sys.argv[1]
    paths = [Path(lockfile_arg)] if lockfile_arg else LOCKFILES
    lockfile = next((p for p in paths if p.is_file()), None)
    if not lockfile:
        sys.exit("No lockfile found. Is League open? Otherwise pass its path as an argument.")
    log.info("Python %s, lockfile %s", sys.version.split()[0], lockfile)
    get = connect(lockfile)

    fetched = fetch_older(get, fetch_history(get))
    log.debug("queue ids returned: %s", [g.get("queueId") for g in fetched])
    store = load_json(STORE)
    before = len(store)
    for g in fetched:
        store[str(g["gameId"])] = g
    save_json(STORE, store)

    fetch_details(get, [g for g in store.values() if g["queueId"] in MAYHEM_QUEUES])
    fetch_names(get)
    import descriptions, icons  # here, not at the top: both import this module
    try:
        descriptions.fetch(get)
    except Exception as e:  # hover text is optional: never let it stop games being saved
        log.warning("Skipped augment and item descriptions (%r)", e)
    try:
        icons.fetch(get)
    except Exception as e:  # icons are optional too
        log.warning("Skipped icons (%r)", e)
    write_config(get)
    print(f"Client returned {len(fetched)} games, {len(store) - before} new.")


# ---------- building mayhem.csv ----------

def build_rows(games, names):
    """One row per player per game. games: full scoreboards (or, for a game whose
    scoreboard never downloaded, the summary from games.json, which has one player)."""
    def label(section, id_):
        return names.get(section, {}).get(str(id_), id_)

    rows = []
    for g in games:
        players = {i["participantId"]: i.get("player") or {}
                   for i in g.get("participantIdentities", [])}
        for p in g["participants"]:
            s = p["stats"]
            who = players.get(p.get("participantId"), {})
            row = {
                "date": datetime.fromtimestamp(g["gameCreation"] / 1000).strftime("%Y-%m-%d %H:%M"),
                "game_id": g["gameId"],
                "queue": g["queueId"],
                "patch": ".".join(g.get("gameVersion", "").split(".")[:2]),
                "minutes": round(g.get("gameDuration", 0) / 60, 1),
                "player": who.get("gameName") or who.get("summonerName", ""),
                "tag": who.get("tagLine", ""),
                "team": p.get("teamId"),
                "champion": label("champions", p["championId"]),
                "win": s.get("win"),
                "kills": s.get("kills"),
                "deaths": s.get("deaths"),
                "assists": s.get("assists"),
                "level": s.get("champLevel"),
                "gold": s.get("goldEarned"),
                "damage_to_champions": s.get("totalDamageDealtToChampions"),
                "damage_taken": s.get("totalDamageTaken"),
                "healing": s.get("totalHeal"),
                "damage_mitigated": s.get("damageSelfMitigated"),
                "cc_time": s.get("timeCCingOthers"),  # seconds of crowd control on enemies
                "physical_damage": s.get("physicalDamageDealtToChampions"),
                "magic_damage": s.get("magicDamageDealtToChampions"),
                "true_damage": s.get("trueDamageDealtToChampions"),
                "surrender": bool(s.get("gameEndedInSurrender")),
                "early_surrender": bool(s.get("gameEndedInEarlySurrender")),
                "damage_to_turrets": s.get("damageDealtToTurrets"),
                "minions": s.get("totalMinionsKilled"),
                "first_blood": bool(s.get("firstBloodKill")),
                "double_kills": s.get("doubleKills"),
                "triple_kills": s.get("tripleKills"),
                "quadra_kills": s.get("quadraKills"),
                "penta_kills": s.get("pentaKills"),
                "largest_killing_spree": s.get("largestKillingSpree"),
                "largest_multikill": s.get("largestMultiKill"),
                "largest_crit": s.get("largestCriticalStrike"),
                "longest_life": s.get("longestTimeSpentLiving"),  # seconds
            }
            for n in range(1, 7):
                a = s.get(f"playerAugment{n}")
                row[f"augment{n}"] = label("augments", a) if a else ""
            for n in range(7):
                item = s.get(f"item{n}")
                row[f"item{n + 1}"] = label("items", item) if item else ""
            for n in (1, 2):
                row[f"spell{n}"] = label("spells", p.get(f"spell{n}Id"))
            rows.append(row)
    return rows


def write_csv(path, rows):
    if not rows:
        return
    try:
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            out = csv.DictWriter(f, fieldnames=list(rows[0]))
            out.writeheader()
            out.writerows(rows)
    except PermissionError:
        sys.exit(f"Can't write {path.name}. Close it in Excel and run again.")
    log.info("Wrote %d rows to %s", len(rows), path.name)


def build():
    """Turn saved games into mayhem.csv. Works with League closed."""
    store, details, names = load_json(STORE), load_json(DETAILS), load_json(NAMES)
    if not (store or details):
        sys.exit("No saved games yet. Open League, log in, and run this again.")
    if not names:
        log.warning("No names.json yet: champions, items and augments will show as ids "
                    "until you run this once with League open.")
    # Full scoreboards first; the games.json summary only for Mayhem games without one.
    games = {gid: g for gid, g in details.items() if g.get("queueId") in MAYHEM_QUEUES}
    for gid, g in store.items():
        if g["queueId"] in MAYHEM_QUEUES and gid not in games:
            games[gid] = g
    games = sorted(games.values(), key=lambda g: g["gameCreation"])
    rows = build_rows(games, names)
    write_csv(OUTPUT, rows)

    print(f"{len(games)} Mayhem games saved in total.")
    if games:
        first = datetime.fromtimestamp(games[0]["gameCreation"] / 1000)
        print(f"Oldest saved Mayhem game: {first:%Y-%m-%d}\n")
    me = my_names()
    mine = [r for r in rows if is_me(r, me)]
    if not mine:
        print(f"None of these games are under the name in {CONFIG.name}, so there are no "
              "personal stats. Check the name there.")
        return
    totals = defaultdict(lambda: [0, 0])  # champion -> [games, wins]
    for r in mine:
        totals[r["champion"]][0] += 1
        totals[r["champion"]][1] += bool(r["win"])
    for name, (n, w) in sorted(totals.items(), key=lambda kv: (-kv[1][0], kv[0])):
        print(f"{name:<16}{n:>4} games  {w / n:>4.0%} wins")


def main():
    if "--offline" not in sys.argv:
        fetch()
    build()


if __name__ == "__main__":
    setup_logging()
    try:
        main()
    except SystemExit as e:
        if e.code:
            log.debug("exit: %s", e.code)
        raise
    except KeyboardInterrupt:
        log.warning("stopped with Ctrl+C")
        sys.exit(1)
    except Exception:
        log.exception("crashed")
        sys.exit(1)
