"""Versioned read-only game data. Each app session uses one complete snapshot."""
import base64
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path


from .market import validate

ROOT = Path(__file__).parent
DATA = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Ritual Lens"
CATALOG = "catalog-v1.json"
MAX_BYTES = 8 * 1024 * 1024


def encode(record):
    return json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def create_catalog(directory, revision):
    payload = {name: json.loads((directory / f"{name}.json").read_text("utf-8"))
               for name in ("items", "seed")}
    record = dict(schema=1, revision=revision, payload=payload)
    data = encode(dict(record, sha256=hashlib.sha256(encode(record)).hexdigest()))
    parse_catalog(data)
    return data


def parse_catalog(data):
    if len(data) > MAX_BYTES:
        raise ValueError("Reference data exceeds the download limit.")
    try:
        record = json.loads(data)
        digest = record.pop("sha256")
        if (record["schema"] != 1 or type(record["revision"]) is not int
                or not 1 <= record["revision"] <= 2**53
                or digest != hashlib.sha256(encode(record)).hexdigest()):
            raise ValueError("Invalid reference data version or checksum.")
        payload = record["payload"]
        seed = payload["seed"]
        validate(seed, seed["league"])
        rows = payload["items"]
        if (not isinstance(rows, dict) or not 150 <= len(rows) <= 1800
                or not {"Chaos Orb", "Omen of Whittling", "Headhunter"} <= rows.keys()):
            raise ValueError("Incomplete catalog")
        for key, row in rows.items():
            if (not isinstance(key, str) or not key.isprintable() or not 1 <= len(key) <= 160
                    or row["kind"] not in ("Unique", "Fragment", "Currency", "Omen", "Idol")
                    or not isinstance(row["name"], str) or not row["name"].isprintable()
                    or not isinstance(row["base"], str) or not row["base"].isprintable()
                    or len(row["name"]) > 130 or len(row["base"]) > 130
                    or any(type(row[k]) is not int or not 1 <= row[k] <= 5 for k in ("w", "h"))
                    or len(base64.b64decode(row["sample"], validate=True)) != 32 * 32 * 3):
                raise ValueError("Invalid item data")
        return record
    except (AttributeError, IndexError, KeyError, TypeError, RecursionError, OverflowError) as exc:
        raise ValueError("Invalid reference data.") from exc


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        temp = Path(out.name)
    try:
        temp.write_bytes(data)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def active_catalog(bundled, directory):
    try:
        with (directory / CATALOG).open("rb") as file:
            saved = parse_catalog(file.read(MAX_BYTES + 1))
        if saved["revision"] > bundled["revision"]:
            return saved
    except (OSError, ValueError):
        pass
    return bundled


def stage_catalog(data, directory, current):
    candidate = parse_catalog(data)
    latest = active_catalog(current, directory)
    if candidate["revision"] > latest["revision"]:
        atomic_write(directory / CATALOG, data)
        return candidate["revision"]
    return latest["revision"]


if getattr(sys, "frozen", False):
    BUNDLED = parse_catalog((ROOT / CATALOG).read_bytes())
    ACTIVE = BUNDLED if "--self-test" in sys.argv else active_catalog(BUNDLED, DATA)
else:
    # Development and tests always read the files in the checkout.
    BUNDLED = ACTIVE = parse_catalog(create_catalog(ROOT, 1))

ITEMS = ACTIVE["payload"]["items"]
SEED = ACTIVE["payload"]["seed"]
