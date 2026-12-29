"""Rebuild the offline name index, icon samples and initial price book."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import sys
import time
from urllib.request import Request, urlopen

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lens import market


def measure(row, cache):
    url = row["url"]
    if not url.startswith(("https://web.poecdn.com/", "https://assets.poe.ninja/", "https://cdn.poe2db.tw/")):
        raise ValueError("Unrecognised icon source")
    path = cache / "icons" / hashlib.sha256(url.encode()).hexdigest()
    if not path.exists():
        time.sleep(.4)
        with urlopen(Request(url, headers={"User-Agent": "RitualLens/1.0"}), timeout=20) as r:
            path.write_bytes(r.read(3000000))
    image = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)
    h, w = image.shape[:2]
    if "web.poecdn.com" in url:
        # Some narrow staves are centered in a wider inventory slot.
        info = json.loads(base64.urlsafe_b64decode(url.split("/")[5] + "==="))[2]
        w, h = info["w"], info["h"]
    elif row["kind"] == "Unique" or row["name"] == "Head of the King":
        w, h = round(w/106), round(h/106)
    else:
        w = h = 1
    alpha = image[:, :, 3:] / 255.0
    art = image[:, :, :3] * alpha + (37, 17, 17) * (1 - alpha)
    if "web.poecdn.com" in url:
        extra_y, extra_x = max(0, 47*h-art.shape[0]), max(0, 47*w-art.shape[1])
        art = cv2.copyMakeBorder(art, extra_y//2, extra_y-extra_y//2, extra_x//2,
                                 extra_x-extra_x//2, cv2.BORDER_CONSTANT, value=(37, 17, 17))
    reduced = cv2.resize(art.astype("uint8"), (32, 32), interpolation=cv2.INTER_AREA)
    return dict(name=row["name"], kind=row["kind"], base=row["base"], w=w, h=h,
                sample=base64.b64encode(reduced.tobytes()).decode("ascii"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--league", default=market.DEFAULT)
    parser.add_argument("--cache", type=Path, default=ROOT / ".work")
    parser.add_argument("--cached", action="store_true", help="Reuse a complete local overview set")
    args = parser.parse_args()
    cache = args.cache
    (cache / "icons").mkdir(parents=True, exist_ok=True)

    def read(league, group):
        path = cache / (group + ".json")
        if not args.cached:
            path.write_text(json.dumps(market.fetch(league, group)), encoding="utf-8")
        return json.loads(path.read_bytes())

    rows = market.collect(args.league, read, print)
    stamp = min((cache / (k + ".json")).stat().st_mtime for k in market.GROUPS)
    initial = market.validate(market.price_book(args.league, rows, stamp), args.league)
    for name, base, url in json.loads((ROOT / "packaging/supplement.json").read_bytes()):
        kind = "Omen" if base == "Omen" else "Unique"
        rows.setdefault(name, dict(name=name, kind=kind, base="" if kind == "Omen" else base, url=url))
    items = {k: measure(v, cache) for k, v in sorted(rows.items())}
    print(len(items), "catalog entries,", len(initial["quotes"]), "prices")
    for name, data in [("items", items), ("seed", initial)]:
        path = ROOT / "lens" / (name + ".json")
        path.write_text(json.dumps(data, sort_keys=True, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
