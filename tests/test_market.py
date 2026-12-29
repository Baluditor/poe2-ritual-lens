from pathlib import Path
import tempfile
import unittest

from lens import market as m
from lens.catalog import SEED, ITEMS, encode


class PriceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.core = {"primary": "divine", "rates": {"chaos": 25, "exalted": 500}, "items": []}

    def exchange(self, name="Omen of Whittling"):
        return dict(core=self.core, items=[dict(id="item", name=name, image="a")],
                    lines=[dict(id="item", primaryValue=1.5)])

    def test_conversion(self):
        quote = dict(m.parse("Ritual", self.exchange()))["Omen of Whittling"]
        self.assertEqual(quote["price"], 37.5)
        self.core["primary"] = "chaos"
        self.assertEqual(dict(m.parse("Ritual", self.exchange()))["Omen of Whittling"]["price"], 1.5)

    def test_reference_currencies(self):
        self.core["items"] = [dict(id=name, name=name) for name in ("chaos", "divine", "exalted")]
        data = dict(m.parse("Currency", self.exchange("Orb of Chance")))
        self.assertEqual([data[k]["price"] for k in ("chaos", "divine", "exalted")], [1, 25, .05])

    def test_ordinary_unique_ignores_modified_bases(self):
        rows = [dict(id=i, name="Waistgate", primaryValue=value, baseType=base, listingCount=23)
                for i, (base, value) in enumerate([("Heavy Belt", .2), ("Runemastered Heavy Belt", 50),
                                                    ("Runeforged Heavy Belt", 80)])]
        result = dict(m.parse("UniqueAccessories", dict(core=self.core, lines=rows)))
        self.assertEqual(result["Waistgate"]["price"], 5)
        self.assertEqual(result["Waistgate"]["listings"], 23)

    def test_distinct_jewels(self):
        self.assertNotEqual(m.key("Grand Spectrum", "Ruby"), m.key("Grand Spectrum", "Emerald"))

    def test_ritual_idols_have_exchange_quotes(self):
        key = "Idol of the Martyr"
        result = dict(m.parse("Idols", self.exchange(key)))
        self.assertEqual(result[key]["kind"], "Idol")
        self.assertEqual(result[key]["price"], 37.5)
        self.assertIn(key, SEED["quotes"])
        self.assertGreaterEqual(sum(item["kind"] == "Idol" for item in ITEMS.values()), 36)

    def test_offline_seed_does_not_cross_leagues(self):
        self.assertEqual(m.load(self.directory, SEED["league"], SEED), SEED)
        self.assertIsNone(m.load(self.directory, "Another league", SEED))

    def test_broken_local_copy_uses_seed(self):
        m.cache_path(self.directory, SEED["league"]).write_bytes(b"broken")
        self.assertEqual(m.load(self.directory, SEED["league"], SEED), SEED)

    def test_interrupted_refresh_leaves_cache_intact(self):
        path = m.cache_path(self.directory, SEED["league"])
        path.write_bytes(encode(SEED))

        def fetch(league, group):
            if group == "Currency":
                raise TimeoutError()
            return self.exchange()

        with self.assertRaises(TimeoutError):
            m.refresh(self.directory, SEED["league"], lambda _: None, fetch)
        self.assertEqual(path.read_bytes(), encode(SEED))

    def test_invalid_rate_fails(self):
        for rate in [0, -1, None, float("inf"), float("nan")]:
            self.core["rates"]["chaos"] = rate
            with self.assertRaises(ValueError):
                list(m.parse("Ritual", self.exchange()))

    def test_unpriced_is_visible(self):
        self.assertEqual(m.display(None), "No quote")
        self.assertEqual(m.display(.00021), "<0.01c")
        self.assertEqual(m.display(50), "50c")
        self.assertEqual(m.display(13456, True), "13.5kc")

    def test_seed_coverage(self):
        self.assertTrue(SEED["quotes"].keys() <= ITEMS.keys())
        self.assertGreaterEqual(sum(r["kind"] == "Omen" for r in ITEMS.values()), 45)
        self.assertGreaterEqual(len({r["name"] for r in ITEMS.values() if r["kind"] == "Unique"}), 516)
        self.assertTrue({"Head of the King", "An Audience with the King", "Headhunter",
                         "Omen of Whittling", "Omen of Sinistral Annulment"} <= ITEMS.keys())
