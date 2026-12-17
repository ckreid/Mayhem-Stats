#!/usr/bin/env python3
"""Icons for champions, items, augments and summoner spells, saved in the icons folder.
Called by mayhem.fetch(); also runs alone (py icons.py), no League client needed.

Downloaded once each from CommunityDragon (raw.communitydragon.org), the same copy of the
game's files the augment text comes from. Only icons for things in your saved games are
fetched. Something retired from the newest patch is looked up in the patches it was
played in. Champion portraits (128 px, ~28 KB) are shrunk to 64 px so the dashboard,
which embeds every icon, stays small.
"""
import base64, gzip, json, struct, urllib.request, zlib

import mayhem

FOLDER = mayhem.HERE / "icons"
INDEX = FOLDER / "index.json"
CDRAGON = "https://raw.communitydragon.org/{patch}/plugins/rcp-be-lol-game-data/global/default/{path}"
# kind -> (client asset list, field with the icon path, names.json section)
LISTS = {
    "champions": ("champion-summary", "squarePortraitPath"),
    "items": ("items", "iconPath"),
    "augments": ("cherry-augments", "augmentSmallIconPath"),
    "spells": ("summoner-spells", "iconPath"),
}
CHAMPION_SIZE = 64
log = mayhem.log


# ---------- shrinking PNGs (standard library only) ----------

CHANNELS = {0: 1, 2: 3, 4: 2, 6: 4}  # PNG colour type -> channels, 8-bit only


def png_chunks(data):
    pos = 8
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        yield kind, data[pos + 8:pos + 8 + length]
        pos += 12 + length


def unfilter(raw, width, height, bpp):
    stride = width * bpp
    rows, prev, pos = [], bytearray(stride), 0
    for _ in range(height):
        ftype, line = raw[pos], bytearray(raw[pos + 1:pos + 1 + stride])
        pos += 1 + stride
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if ftype == 1:
                line[i] = (line[i] + a) & 255
            elif ftype == 2:
                line[i] = (line[i] + b) & 255
            elif ftype == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif ftype == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(line)
        prev = line
    return rows


def png(width, height, ctype, rows):
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    raw = b"".join(b"\x00" + bytes(r) for r in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, ctype, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def shrink(data, size):
    """A square PNG scaled down by a whole factor to size px (box average). Unsupported
    formats come back unchanged."""
    try:
        chunks = list(png_chunks(data))
        width, height, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", chunks[0][1])
        if depth != 8 or ctype not in CHANNELS or interlace or width != height or width % size:
            return data
        bpp, k = CHANNELS[ctype], width // size
        if k < 2:
            return data
        rows = unfilter(zlib.decompress(b"".join(b for t, b in chunks if t == b"IDAT")), width, height, bpp)
        out = []
        for y in range(size):
            src = rows[y * k:(y + 1) * k]
            line = bytearray()
            for x in range(size):
                for ch in range(bpp):
                    total = sum(r[(x * k + dx) * bpp + ch] for r in src for dx in range(k))
                    line.append(total // (k * k))
            out.append(line)
        return png(size, size, ctype, out)
    except (zlib.error, struct.error, IndexError, ValueError):
        return data


# ---------- fetching ----------

def download(url):
    req = urllib.request.Request(url, headers={"Accept-Encoding": "gzip", "User-Agent": "aram-mayhem-stats"})
    with urllib.request.urlopen(req, timeout=120) as r:
        body = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
    return body


def icon_paths(patch, kind):
    """id -> icon path (inside CommunityDragon's folder) for one patch's list."""
    asset, field = LISTS[kind]
    log.info("Downloading the %s icon list (patch %s) ...", kind, patch)
    entries = json.loads(download(CDRAGON.format(patch=patch, path=f"v1/{asset}.json")))
    prefix = "/lol-game-data/assets/"
    return {str(e["id"]): e[field][len(prefix):].lower()
            for e in entries if str(e.get(field) or "").lower().startswith(prefix)}


def played():
    """kind -> {id: newest patch it was played in}, from the saved scoreboards."""
    out = {kind: {} for kind in LISTS}
    for g in mayhem.load_json(mayhem.DETAILS).values():
        patch = ".".join(g.get("gameVersion", "").split(".")[:2])
        for p in g.get("participants", []):
            s = p.get("stats", {})
            ids = {"champions": [p.get("championId")], "spells": [p.get("spell1Id"), p.get("spell2Id")],
                   "items": [s.get(f"item{n}") for n in range(7)],
                   "augments": [s.get(f"playerAugment{n}") for n in range(1, 7)]}
            for kind, values in ids.items():
                for v in values:
                    if v:
                        seen = out[kind].get(str(v))
                        if not seen or patch_key(patch) > patch_key(seen):
                            out[kind][str(v)] = patch
    return out


def patch_key(patch):
    return tuple(int(p) for p in patch.split(".") if p.isdigit())


def fetch(get=None):
    """Download icons not saved yet. get (the client) isn't needed; it's accepted so
    mayhem.fetch() can call this like descriptions.fetch()."""
    index = mayhem.load_json(INDEX)
    files = index.setdefault("files", {})  # kind -> {id: file name}
    gone = index.setdefault("not_found", {})  # kind -> ids their own patch had no icon for
    wanted = played()
    got = 0
    for kind, ids in wanted.items():
        have = files.setdefault(kind, {})
        missing = {i: p for i, p in ids.items() if i not in have and i not in gone.get(kind, [])}
        if not missing:
            continue
        (FOLDER / kind).mkdir(parents=True, exist_ok=True)
        # The newest list first ("latest"), then each patch the rest were last played in.
        for patch in ["latest"] + sorted(set(missing.values()), key=patch_key, reverse=True):
            todo = [i for i in missing if i not in have and (patch == "latest" or missing[i] == patch)]
            if not todo:
                continue
            try:
                paths = icon_paths(patch, kind)
            except (OSError, ValueError) as e:
                log.warning("No %s icon list for patch %s this time (%r)", kind, patch, e)
                continue
            for i in todo:
                if i not in paths:
                    if patch != "latest":  # not even in the patch it was played in
                        gone.setdefault(kind, []).append(i)
                    continue
                try:
                    data = download(CDRAGON.format(patch=patch, path=paths[i]))
                except OSError as e:
                    log.warning("No icon for %s %s this time (%r)", kind, i, e)
                    continue
                if kind == "champions":
                    data = shrink(data, CHAMPION_SIZE)
                (FOLDER / kind / f"{i}.png").write_bytes(data)
                have[i] = f"{i}.png"
                got += 1
        mayhem.save_json(INDEX, index)
    left = {k: sorted(set(v) - set(files.get(k, {}))) for k, v in wanted.items()}
    left = {k: v for k, v in left.items() if v}
    log.info("Icons: %d new%s", got, "; none found for " + "; ".join(
        f"{k} {', '.join(v)}" for k, v in left.items()) if left else "")


def for_dashboard():
    """{kind: {name: data URI}}, keyed by the names mayhem.csv shows. A name shared by
    several ids (Arena and Mayhem augments) takes the icon of one that was played."""
    index, names = mayhem.load_json(INDEX), mayhem.load_json(mayhem.NAMES)
    out = {}
    for kind, files in index.get("files", {}).items():
        labels = names.get(kind, {})
        out[kind] = {}
        for i, name in sorted(files.items(), key=lambda x: -int(x[0]) if x[0].isdigit() else 0):
            path = FOLDER / kind / name
            if path.exists():
                out[kind][labels.get(i, i)] = "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()
    return out


if __name__ == "__main__":
    mayhem.setup_logging()
    fetch()
