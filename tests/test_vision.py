import unittest

from lens import overlay
from lens.catalog import SEED, ITEMS
from lens.vision import ANCHOR, cv2, np, sample, scan, library


def synthetic(tiles):
    scene = np.full((720, 1280, 3), 16, np.uint8)
    scene[126:169, 552:596] = ANCHOR[:, :, None]
    for key, col, row in tiles:
        r = ITEMS[key]
        w, h = r["w"]*35, r["h"]*35
        x, y = 205 + col*35, 178 + row*35
        scene[y:y+h, x:x+w] = cv2.resize(sample(key), (w, h))
    return scene


class ScanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.refs = library()
        cls.tiles = [("Omen of Whittling", 0, 0), ("Headhunter", 1, 0),
                     ("Omen of Sinistral Annulment", 3, 0), ("Seven-League Step", 0, 1),
                     ("The Blood Thorn", 2, 1), ("Omen of Whittling", 11, 9)]
        cls.frame = synthetic(cls.tiles)

    def test_grid_size_and_alignment(self):
        for h in (720, 900, 1080, 1440, 2160):
            with self.subTest(height=h):
                found = scan(cv2.resize(self.frame, (round(h*16/9), h)), self.refs)
                self.assertEqual((found.x, found.y), (205, 178))
                self.assertCountEqual(((hit.key, hit.col, hit.row) for hit in found.hits), self.tiles)

    def test_ultrawide_offset(self):
        shifted = cv2.copyMakeBorder(self.frame, 0, 0, 260, 260, cv2.BORDER_CONSTANT)
        result = scan(shifted, self.refs)
        self.assertEqual(result.x, 465)
        self.assertEqual(len(result.hits), len(self.tiles))

    def test_no_anchor_no_rewards(self):
        frame = self.frame.copy()
        frame[126:169, 552:596] = 0
        self.assertIsNone(scan(frame, self.refs))
        self.assertIsNone(scan(frame[:120], self.refs))

    def test_empty_rewards(self):
        self.assertFalse(scan(synthetic([]), self.refs).hits)

    def test_deferred_omen(self):
        frame = self.frame.copy()
        cv2.circle(frame, (233, 206), 6, (87, 190, 245), -1)
        cv2.putText(frame, "1", (206, 187), cv2.FONT_HERSHEY_SIMPLEX, .32, (250, 250, 250), 1)
        match = next(hit for hit in scan(frame, self.refs).hits if hit.col == hit.row == 0)
        self.assertEqual(match.key, "Omen of Whittling")

    def test_ambiguous_currency_art_skipped(self):
        board = scan(synthetic([("Perfect Exalted Orb", 0, 0)]), self.refs)
        self.assertFalse(board.hits)
        self.assertEqual(board.unread, ((0, 0),))
        for panel in (True, False):
            image = overlay.render((1280, 720), board, SEED, panel=panel)
            self.assertIsNotNone(image.crop((205, 178, 240, 213)).getbbox())

    def test_dimmed_erasure_and_lookalikes(self):
        names = ["Omen of Sinistral Erasure", "Omen of Resurgence", "Omen of Dextral Erasure",
                 "Omen of Amelioration", "Omen of Whittling"]
        tiles = [(name, 0, 8-i) for i, name in enumerate(names)]
        image = synthetic(tiles)
        icons = image[318:493, 205:240]
        gray = cv2.cvtColor(icons, cv2.COLOR_BGR2GRAY)
        icons[:] = gray[:, :, None] * .35 + (17, 0, 0)
        for height in (720, 1080, 1440):
            with self.subTest(height=height):
                frame = cv2.resize(image, (round(height*16/9), height))
                board = scan(frame, self.refs)
                found = {(h.col, h.row): h.key for h in board.hits}
                self.assertEqual(found[0, 8], names[0])
                self.assertEqual(found[0, 7], names[1])
                self.assertEqual(found[0, 6], names[2])
                self.assertTrue(all(found.get((x, y), name) == name for name, x, y in tiles))

    def test_dimmed_helm_with_socket_rings_and_deferral_marker(self):
        for name, col, row in [("The Bringer of Rain", 0, 8), ("Black Sun Crest", 5, 2)]:
            frame = synthetic([(name, col, row), ("Omen of Whittling", 0, 7)])
            x, y = 205 + col*35, 178 + row*35
            gear = frame[y:y+70, x:x+70]
            gear[:] = cv2.cvtColor(gear, cv2.COLOR_BGR2GRAY)[:, :, None] * .35 + (17, 0, 0)
            for cx in (17, 52):
                for cy in (17, 52):
                    cv2.circle(gear, (cx, cy), 12, (62, 50, 50), 2)
            cv2.circle(gear, (62, 62), 6, (120, 120, 120), -1)
            for height in (720, 1440):
                with self.subTest(name=name, height=height):
                    board = scan(cv2.resize(frame, (round(height*16/9), height)), self.refs)
                    self.assertCountEqual([(h.key, h.col, h.row, h.w, h.h) for h in board.hits],
                                          [(name, col, row, 2, 2), ("Omen of Whittling", 0, 7, 1, 1)])
                    self.assertFalse(board.unread)

    def test_socket_rings_alone_do_not_identify_gear(self):
        frame = synthetic([])
        patch = frame[458:528, 205:275]
        patch[:] = (23, 3, 3)
        for x in (17, 52):
            for y in (17, 52):
                cv2.circle(patch, (x, y), 12, (62, 50, 50), 2)
        board = scan(frame, self.refs)
        self.assertFalse(board.hits)
        self.assertEqual(len(board.unread), 4)

    def test_dimmed_guiding_palm_variants(self):
        names = ["Guiding Palm of the Eye", "Guiding Palm of the Heart", "Guiding Palm of the Mind"]
        tiles = [(name, 2*i, 0) for i, name in enumerate(names)]
        frame = synthetic(tiles)
        patch = frame[178:283, 205:415]
        patch[:] = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)[:, :, None] * .35 + (17, 0, 0)
        for rings in (False, True):
            if rings:
                for x in range(17, 210, 35):
                    for y in range(17, 105, 35):
                        cv2.circle(patch, (x, y), 12, (53, 42, 42), 1)
            board = scan(frame, self.refs)
            self.assertCountEqual([(h.key, h.col, h.row) for h in board.hits], tiles)

    def test_ambiguous_omen_is_flagged_even_with_other_hits(self):
        frame = synthetic([("Omen of Gambling", 1, 0)])
        erasure = sample("Omen of Sinistral Erasure")
        other = sample("Omen of Resurgence")
        mixture = (erasure.astype(float)*.5 + other*.5).astype(np.uint8)
        frame[458:493, 205:240] = cv2.resize(mixture, (35, 35))
        board = scan(frame, self.refs)
        self.assertEqual(board.unread, ((0, 8),))
        self.assertEqual([h.key for h in board.hits], ["Omen of Gambling"])
        self.assertIn("Sinistral Erasure", overlay.review_message(board, SEED))
        self.assertIsNotNone(overlay.render((1280, 720), board, SEED).crop((205, 458, 240, 493)).getbbox())

    def test_idols_with_duplicates(self):
        expected = [("Idol of the Martyr", 0, 2), ("Idol of the Pharisee", 0, 3),
                    ("Idol of the Martyr", 0, 4), ("Idol of the Sycophant", 0, 6),
                    ("Idol of the Pharisee", 0, 7)]
        board = scan(synthetic(expected), self.refs)
        self.assertCountEqual([(h.key, h.col, h.row) for h in board.hits], expected)
        self.assertFalse(board.unread)

    def test_cropped_frame_uses_grid_lines(self):
        scene = synthetic([("Omen of Sinistral Erasure", 0, 8)])
        frame = cv2.resize(scene, (2560, 1440))
        for j in range(1, 10):
            frame[356+70*j, 630:1230] = 62
        board = scan(frame[9:-2, 34:-15], self.refs)
        self.assertEqual([(h.key, h.col, h.row) for h in board.hits],
                         [("Omen of Sinistral Erasure", 0, 8)])

    def test_all_supported_omens_and_idols(self):
        keys = [k for k, item in ITEMS.items() if item["kind"] in {"Idol", "Omen"}
                and k != "Omen of Recombination"]
        self.assertGreaterEqual(len(keys), 80)
        for start in range(0, len(keys), 80):
            group = keys[start:start+80]
            tiles = [(name, i%10, i//10) for i, name in enumerate(group)]
            frame = synthetic(tiles)
            board = scan(frame, self.refs)
            self.assertCountEqual([(h.key, h.col, h.row) for h in board.hits], tiles)
            icons = frame[178:458, 205:555]
            icons[:] = cv2.cvtColor(icons, cv2.COLOR_BGR2GRAY)[:, :, None] * .35 + (17, 0, 0)
            dimmed = scan(frame, self.refs)
            for hit in dimmed.hits:
                self.assertIn((hit.key, hit.col, hit.row), tiles)
            self.assertEqual(len(dimmed.hits) + len(dimmed.unread), len(tiles))

    def test_background_transparency_and_placement(self):
        board = scan(self.frame, self.refs)
        result = overlay.render((1280, 720), board, SEED, panel=False)
        self.assertEqual(result.getpixel((207, 204))[3], 255)
        self.assertEqual(result.getpixel((226, 189))[3], 0)
        self.assertIsNone(result.crop((640, 0, 1280, 720)).getbbox())

    def test_unknown_price(self):
        board = scan(self.frame, self.refs)
        self.assertIsNone(overlay.price(None, "Headhunter"))
        self.assertIsNotNone(overlay.render((1280, 720), board, None).getbbox())
