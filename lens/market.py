"""Convert poe.ninja exchange and item quotes to Chaos per unit."""
import hashlib
import json
import math
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API = "https://poe.ninja/poe2/api/economy/"
GROUPS = ("Ritual", "Currency", "Fragments", "Idols", "UniqueWeapons", "UniqueArmours",
          "UniqueAccessories", "UniqueFlasks", "UniqueCharms", "UniqueJewels",
          "UniqueSanctumRelics", "UniqueTablets")
DEFAULT = "Conquerors of Wraeclast"


def request_json(endpoint):
    request = Request(API + endpoint, headers={"User-Agent": "RitualLens/1.0 (desktop price checker)"})
    with urlopen(request, timeout=14) as response:
        if not response.geturl().startswith(API):
            raise ValueError("Unexpected price source")
        data = response.read(12_000_001)
    if len(data) > 12_000_000:
        raise ValueError("Price file too large")
    return json.loads(data)


def leagues():
    return [x["id"] for x in request_json("leagues") if isinstance(x.get("id"), str)]


def fetch(league, group):
    family = "stash/current/item" if group.startswith("Unique") else "exchange/current"
    return request_json(family + "/overview?" + urlencode({"league": league, "type": group}))


def positive(x):
    return type(x) in (float, int) and math.isfinite(x) and 0 < x <= 1e12


def key(name, base=""):
    return name + (" / " + base if name == "Grand Spectrum" else "")


def parse(group, doc):
    core = doc["core"]
    primary = core["primary"]
    rates = {**core["rates"], primary: 1}
    rate = rates["chaos"]
    if not positive(rate) or not doc["lines"]:
        raise ValueError("Missing rates or item rows")
    unique = group.startswith("Unique")
    lookup = {line["id"]: line.get("primaryValue") for line in doc["lines"]}
    rows = doc["lines"] if unique else doc["items"] + core["items"]
    for row in rows:
        name = row["name"].strip()
        base = row.get("baseType") or ""
        if unique:
            if base.startswith(("Runemastered ", "Runeforged ")):
                continue
            kind, icon, units = "Unique", row.get("icon"), row.get("primaryValue")
        else:
            if group != "Currency" and row["id"] in rates:
                continue
            if group == "Ritual" and not name.startswith("Omen of "):
                continue
            if group == "Fragments" and name not in ("An Audience with the King", "Head of the King",
                                                       "Ritualistic Reliquary Key"):
                continue
            kind = {"Ritual": "Omen", "Currency": "Currency", "Fragments": "Fragment",
                    "Idols": "Idol"}[group]
            icon = row.get("image")
            units = lookup.get(row["id"])
            if positive(rates.get(row["id"])):
                units = 1 / rates[row["id"]]
        price = round(units * rate, 9) if positive(units) and positive(units * rate) else None
        yield key(name, base), dict(name=name, kind=kind, base=base, url=icon, price=price,
                                    listings=row.get("listingCount"))


def collect(league, loader=fetch, progress=lambda message: None):
    items = {}
    for i, group in enumerate(GROUPS, 1):
        progress(f"Fetching {group.replace('Unique', 'unique ').lower()}   {i}/{len(GROUPS)}")
        doc = loader(league, group)
        parsed = dict(parse(group, doc))
        if not any(item["price"] for item in parsed.values()):
            raise ValueError(f"No prices for {group}")
        items.update(parsed)
    return items


def price_book(league, items, timestamp=None):
    rows = {k: [r["price"], r["listings"]] for k, r in items.items() if r["price"]}
    return dict(league=league, time=int(timestamp or time.time()), quotes=rows)


def validate(book, league):
    if (book["league"] != league or type(book["time"]) is not int
            or not 1 <= book["time"] <= time.time() + 86400
            or not isinstance(book["quotes"], dict)):
        raise ValueError("Invalid league or date")
    for k, pair in book["quotes"].items():
        if (not isinstance(k, str) or not isinstance(pair, list) or len(pair) != 2 or not positive(pair[0])
                or (pair[1] is not None and (type(pair[1]) is not int or pair[1] < 0))):
            raise ValueError("Invalid item price")
    if book["quotes"].get("Chaos Orb", [None])[0] != 1 or len(book["quotes"]) < 50:
        raise ValueError("Incomplete price data")
    return book


def cache_path(directory, league):
    return Path(directory) / ("prices-" + hashlib.sha256(league.encode()).hexdigest()[:20] + ".json")


def load(directory, league, seed):
    candidates = [seed] if seed["league"] == league else []
    try:
        candidates.append(validate(json.loads(cache_path(directory, league).read_bytes()), league))
    except (OSError, KeyError, ValueError, TypeError, RecursionError):
        pass
    return max(candidates, key=lambda x: x["time"], default=None)


def refresh(directory, league, progress, loader=fetch):
    from .catalog import atomic_write, encode
    rows = collect(league, loader, progress)
    book = validate(price_book(league, rows), league)
    for kind, minimum in (("Omen", 6), ("Unique", 40)):
        if sum(r["kind"] == kind and bool(r["price"]) for r in rows.values()) < minimum:
            raise ValueError(f"Incomplete {kind} prices")
    atomic_write(cache_path(directory, league), encode(book))
    return book


def display(value, compact=False):
    if value is None:
        return "?" if compact else "No quote"
    if value < .01:
        return "<.01c" if compact else "<0.01c"
    if compact:
        if value >= 1e6:
            return f"{value/1e6:.1f}".rstrip("0").rstrip(".") + "Mc"
        if value >= 1000:
            return f"{value/1000:.1f}".rstrip("0").rstrip(".") + "kc"
        if value >= 10:
            return f"{value:.0f}c"
        if value >= 1:
            return f"{value:.1f}".rstrip("0").rstrip(".") + "c"
    return f"{value:,.2f}".rstrip("0").rstrip(".") + "c"
