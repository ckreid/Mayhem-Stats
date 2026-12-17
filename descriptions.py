#!/usr/bin/env python3
"""Hover text for augments and items, saved to descriptions.json. Called by mayhem.fetch().

Items: the League client's own item data, which has descriptions with the numbers filled in.
Augments: the client only has names and rarity, so the text comes from CommunityDragon
(raw.communitydragon.org), a community copy of the game's files for every patch:
  - KIWI     Mayhem's ("Kiwi" in the game files) augment definitions: which text key each
             augment uses, and the numbers behind its placeholders (@Health@ and so on)
  - STRINGS  the game's English text
An augment retired from the newest patch is looked up in the newest patch it was played in.
Each patch is downloaded at most once, and saved text is never deleted.
"""
import gzip, html, json, re, urllib.request

import mayhem

DESCRIPTIONS = mayhem.HERE / "descriptions.json"
CDRAGON = "https://raw.communitydragon.org/{patch}/{path}"
KIWI = "game/maps/modespecificdata/kiwi.bin.json"
STRINGS = "game/en_us/data/menu/en_us/lol.stringtable.json"
RENDER_VERSION = 3  # raise when render() changes: patches are downloaded again and re-rendered
RARITY = {"kSilver": "Silver", "kGold": "Gold", "kPrismatic": "Prismatic", "kEventChoice": "Event"}
# The game's stat numbers, for scalings like "(+40% AD)". Unknown ones show as "stat".
STATS = {0: "AP", 1: "Armor", 2: "AD", 3: "Attack Speed", 5: "Magic Resist", 6: "Move Speed",
         7: "Crit Chance", 8: "Crit Damage", 10: "Ability Haste", 11: "max Health",
         12: "Health", 13: "missing Health"}
log = mayhem.log


# ---------- text ----------

TAG = re.compile(r"<(/?)([A-Za-z]\w*)[^>]*>")
BOLD = {"passive", "active", "spellname", "keywordmajor", "attention", "unique"}
ITALIC = {"rules", "flavortext"}


def to_html(text):
    """The game's markup to safe HTML: escaped text plus only <br>, <b> and <i>."""
    out, pos = [], 0
    for m in TAG.finditer(text):
        out.append(html.escape(html.unescape(text[pos:m.start()]), quote=False))
        pos = m.end()
        close, name = m.group(1), m.group(2).lower()
        if name == "br":
            out.append("<br>")
        elif name == "li" and not close:
            out.append("<br>• ")
        elif name in BOLD:
            out.append(f"<{close}b>")
        elif name in ITALIC:
            out.append(f"<{close}i>")
    out.append(html.escape(html.unescape(text[pos:]), quote=False))
    s = re.sub(r"\s*(<br>\s*){3,}", "<br><br>", "".join(out))
    return re.sub(r"^(\s|<br>)+|(\s|<br>)+$", "", s)


def num(x):
    r = round(x, 1 if abs(x) >= 10 else 2)  # the game's floats are slightly off: 30.015 -> 30
    return str(int(r)) if r == int(r) else f"{r:g}"


def fnv1a(name):
    """How the game files name keys they don't spell out: '{xxxxxxxx}'."""
    h = 0x811C9DC5
    for b in name.lower().encode():
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return "{%08x}" % h


class Spell:
    """An augment's numbers: DataValues and calculations (formulas)."""

    def __init__(self, spell):
        self.values = {}
        for d in spell.get("DataValues", []):
            vals = d.get("values") or [0.0]
            self.values[d["name"].lower()] = vals[1] if len(vals) > 1 else vals[0]  # rank 1
        self.calcs = {k.lower(): v for k, v in (spell.get("mSpellCalculations") or {}).items()}

    @staticmethod
    def find(table, name):
        name = (name or "").lower()
        return table.get(name, table.get(fnv1a(name)))

    def value(self, name):
        return self.find(self.values, name)

    # A formula as {"lo", "hi", "scale": [(coefficient, stat label)]}, or None if unknown.
    def part(self, p, depth):
        t = p.get("__type") if isinstance(p, dict) else None
        if t == "NumberCalculationPart":
            n = p.get("mNumber", 0.0)
            return {"lo": n, "hi": n, "scale": []}
        if t == "NamedDataValueCalculationPart":
            n = self.value(p.get("mDataValue"))
            return None if n is None else {"lo": n, "hi": n, "scale": []}
        if t == "ByCharLevelInterpolationCalculationPart":
            return {"lo": p.get("mStartValue", 0.0), "hi": p.get("mEndValue", 0.0), "scale": []}
        if t in ("StatByCoefficientCalculationPart", "StatByNamedDataValueCalculationPart"):
            coef = p.get("mCoefficient") if t.startswith("StatByCoef") else self.value(p.get("mDataValue"))
            if coef is None:
                return None
            label = STATS.get(p.get("mStat", 0))
            if label is None:  # a stat we can't name: leave the scaling out rather than guess
                return {"lo": 0.0, "hi": 0.0, "scale": []}
            if p.get("mStatFormula") == 2:
                label = "bonus " + label
            return {"lo": 0.0, "hi": 0.0, "scale": [(coef, label)]}
        if t == "SumOfSubPartsCalculationPart":
            return self.total(p.get("mSubparts", []), depth)
        if t == "ProductOfSubPartsCalculationPart":
            a, b = self.part(p.get("mPart1"), depth), self.part(p.get("mPart2"), depth)
            if not (a and b):
                return None
            if not b["scale"] and b["lo"] == b["hi"]:
                return scaled(a, b["lo"])
            if not a["scale"] and a["lo"] == a["hi"]:
                return scaled(b, a["lo"])
            return None
        if isinstance(p, dict) and "mSpellCalculationKey" in p:
            return self.calc(p["mSpellCalculationKey"], depth + 1)[0]
        return None

    def total(self, parts, depth):
        out = {"lo": 0.0, "hi": 0.0, "scale": []}
        for p in parts:
            got = self.part(p, depth)
            if got is None:
                return None
            out["lo"] += got["lo"]
            out["hi"] += got["hi"]
            out["scale"] += got["scale"]
        return out

    def constant(self, p, depth):
        m = self.part(p, depth)
        return m["lo"] if m and not m["scale"] and m["lo"] == m["hi"] else None

    def calc(self, name, depth=0):
        """(formula, shown as a percent?) for a named calculation, or (None, False).
        A formula with a different value for ranged champions gets f["ranged"]."""
        c = self.find(self.calcs, name)
        if depth > 5 or not isinstance(c, dict):
            return None, False
        t = c.get("__type")
        if t in ("GameCalculation", "{e9a3c91d}"):  # the second: one with a ranged multiplier
            f = self.total(c.get("mFormulaParts", []), depth)
        elif t == "GameCalculationModified":
            f = self.calc(c.get("mModifiedGameCalculation"), depth + 1)[0]
        else:
            return None, False
        if f is not None and "mMultiplier" in c:
            k = self.constant(c["mMultiplier"], depth)
            f = None if k is None else scaled(f, k)
        if f is not None and "mRangedMultiplier" in c:
            k = self.constant(c["mRangedMultiplier"], depth)
            if k is not None and abs(k - 1) > 1e-6:
                f = dict(f, ranged=k)
        return f, bool(c.get("mDisplayAsPercent"))


def scaled(f, k):
    return {"lo": f["lo"] * k, "hi": f["hi"] * k, "scale": [(c * k, s) for c, s in f["scale"]]}


def show(f, percent, mult):
    lo, hi = f["lo"] * mult, f["hi"] * mult
    unit = "%" if percent else ""
    if percent:
        lo, hi = lo * 100, hi * 100
    shown = [] if not (lo or hi) and f["scale"] else [
        f"{num(lo)}{unit}" if abs(hi - lo) < 1e-9 else f"{num(lo)}–{num(hi)}{unit} (by level)"]
    shown += [f"(+{num(c * mult * 100)}% {s})" for c, s in f["scale"]]
    text = " ".join(shown)
    if "ranged" in f:
        text += f" ({show(scaled(f, f['ranged']), percent, mult)} for ranged)"
    return text


PLACEHOLDER = re.compile(r"@([^@]+)@")
RUNTIME = re.compile(r"f\d+(\.\d+)?$", re.I)  # live in-game counters: no value outside a game


def render(text, spell, strings, name):
    """Fill one augment's text. Returns (html, placeholders left unfilled)."""
    def template(m):  # {{ Item_Keyword_OnHit }}, {{SpellName}}
        key = m.group(1).strip()
        if key.lower() == "spellname":
            return name
        return TAG.sub("", strings.get(key.lower(), ""))
    text = re.sub(r"\{\{([^}]+)\}\}", template, text)
    text = re.sub(r"%i:[^%]+%", "", text)  # inline icons, after templates (they bring some)

    # Lines that only report a live counter ("Current Conversion: @f1@") say nothing here.
    lines = re.split(r"(<br\s*/?>)", text, flags=re.I)
    text = "".join(l for l in lines if not (
        len(TAG.sub("", l)) < 70 and any(RUNTIME.match(p.split("*")[0]) for p in PLACEHOLDER.findall(l))))

    unfilled = 0

    def fill(m):
        nonlocal unfilled
        expr = m.group(1).strip()
        parsed = re.fullmatch(r"([\w.:{}]+)\s*(?:([*/])\s*(-?[\d.]+))?", expr)
        if parsed:
            key, op, k = parsed.groups()
            mult = 1.0 if not op else float(k) if op == "*" else 1 / float(k)
            v = spell.value(key)
            if v is not None:
                return num(v * mult)
            f, percent = spell.calc(key)
            if f is not None:
                return show(f, percent, mult)
        unfilled += 1
        return "?"
    text = PLACEHOLDER.sub(fill, text)
    return to_html(text), unfilled


# ---------- fetching ----------

def download(patch, path):
    url = CDRAGON.format(patch=patch, path=path)
    req = urllib.request.Request(url, headers={"Accept-Encoding": "gzip", "User-Agent": "aram-mayhem-stats"})
    log.info("Downloading %s (patch %s) ...", path.rsplit("/", 1)[-1], patch)
    with urllib.request.urlopen(req, timeout=180) as r:
        body = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
    return json.loads(body)


def augment_texts(patch, wanted):
    """id -> {"text", "patch"} for the wanted augment ids defined in that patch."""
    kiwi = download(patch, KIWI)
    strings = download(patch, STRINGS)
    strings = {k.lower(): v for k, v in strings.get("entries", strings).items()}
    found = {}
    for entry in kiwi.values():
        if not (isinstance(entry, dict) and entry.get("__type") == "AugmentData"):
            continue
        aid = str(entry.get("AugmentPlatformId", ""))
        if aid not in wanted:
            continue
        spell = Spell((kiwi.get(entry.get("RootSpell", "")) or {}).get("mSpell") or {})
        name = strings.get((entry.get("NameTra") or "").lower(), entry.get("AugmentNameId", ""))
        best = None  # the fuller tooltip, unless the description leaves fewer gaps
        for key in (entry.get("AugmentTooltipTra"), entry.get("DescriptionTra")):
            text = strings.get((key or "").lower())
            if text:
                rendered = render(text, spell, strings, name)
                if best is None or rendered[1] < best[1]:
                    best = rendered
        if best:
            found[aid] = {"text": best[0], "patch": patch}
    return found


def is_component(item):
    """Builds into something else (Giant's Belt, basic Boots), so it isn't an end item.
    Upgraded boots also list an upgrade, but they are end items: kept."""
    upgraded_boots = "Boots" in (item.get("categories") or []) and item.get("from")
    return bool(item.get("to")) and not upgraded_boots


def is_starter(item):
    """Potions, elixirs (the client's "Consumable" category) and ARAM's Guardian's items:
    bought for the start of a game, not part of a build."""
    return "Consumable" in (item.get("categories") or []) or str(item.get("name", "")).startswith("Guardian's")


def patch_key(patch):
    return tuple(int(p) for p in patch.split(".") if p.isdigit())


def fetch(get):
    saved = mayhem.load_json(DESCRIPTIONS)
    items, augments = saved.setdefault("items", {}), saved.setdefault("augments", {})
    checked = set(saved.setdefault("checked_patches", []))
    if saved.get("render_version") != RENDER_VERSION:
        checked = set()  # text from an older render(): fetch and render it all again
        for a in augments.values():
            a.pop("text", None)
            a.pop("patch", None)
        saved["render_version"] = RENDER_VERSION

    # Items and augment rarity: from the client, no internet needed.
    try:
        for x in get("/lol-game-data/assets/v1/items.json"):
            entry = items.setdefault(str(x["id"]), {})
            if (x.get("description") or "").strip():
                entry["text"] = to_html(x["description"])
            entry["component"] = is_component(x)
            entry["starter"] = is_starter(x)
            entry["boots"] = "Boots" in (x.get("categories") or [])  # basic Boots and all built from them
        for a in get("/lol-game-data/assets/v1/cherry-augments.json"):
            if a.get("rarity") in RARITY:
                augments.setdefault(str(a["id"]), {})["rarity"] = RARITY[a["rarity"]]
    except (OSError, ValueError, KeyError) as e:
        log.warning("No item text or augment rarity from the client this time (%r)", e)

    # Augment text: each augment played, from the newest patch it was played in.
    newest_played = {}
    for g in mayhem.load_json(mayhem.DETAILS).values():
        patch = ".".join(g.get("gameVersion", "").split(".")[:2])
        for p in g.get("participants", []):
            for n in range(1, 7):
                a = p["stats"].get(f"playerAugment{n}")
                if a and patch_key(patch) > patch_key(newest_played.get(str(a), "0")):
                    newest_played[str(a)] = patch
    if newest_played:
        newest = max(newest_played.values(), key=patch_key)
        # The newest patch refreshes everything (balance changes); older ones fill gaps.
        jobs = [(newest, set(newest_played))] if newest not in checked else []
        missing = {a for a in newest_played if "text" not in augments.get(a, {})}
        for patch in sorted({newest_played[a] for a in missing} - checked - {newest}, key=patch_key, reverse=True):
            jobs.append((patch, {a for a in missing if newest_played[a] == patch}))
        for patch, wanted in jobs:
            try:
                found = augment_texts(patch, wanted)
            except (OSError, ValueError) as e:
                log.warning("No augment text for patch %s this time (%r)", patch, e)
                continue
            for aid, info in found.items():
                augments.setdefault(aid, {}).update(info)
            checked.add(patch)
            log.info("Patch %s: text for %d of %d augments", patch, len(found), len(wanted))
    saved["checked_patches"] = sorted(checked, key=patch_key)
    mayhem.save_json(DESCRIPTIONS, saved)
    without = [a for a in newest_played if "text" not in augments.get(a, {})]
    if without:
        log.info("No text found for %d augments: %s", len(without), ", ".join(sorted(without)))


def for_dashboard():
    """{"augments": {name: {...}}, "items": {name: {...}}}, keyed by the names mayhem.csv shows."""
    saved, names = mayhem.load_json(DESCRIPTIONS), mayhem.load_json(mayhem.NAMES)
    out = {}
    for kind in ("augments", "items"):
        labels = names.get(kind, {})
        out[kind] = {}
        # Several ids can share a name (Arena and Mayhem both have a "Celestial Body"): the
        # one with text wins, then the lowest id, so those go last and overwrite the rest.
        entries = saved.get(kind, {})
        order = sorted(entries, key=lambda i: ("text" in entries[i], -int(i) if i.isdigit() else 0))
        for aid in order:
            out[kind][labels.get(aid, aid)] = entries[aid]
    return out


def component_names():
    """Names of items that build into others, as mayhem.csv shows them. Empty until a run
    with League open has saved the item data."""
    return {name for name, e in for_dashboard()["items"].items() if e.get("component")}


def starter_names():
    """Names of potions, elixirs and Guardian's items (see is_starter). Empty until a run
    with League open has saved the item data."""
    return {name for name, e in for_dashboard()["items"].items() if e.get("starter")}
