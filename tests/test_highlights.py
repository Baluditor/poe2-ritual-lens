import unittest

from lens import overlay
from lens.app import parse_limit, rescan_key
from lens.vision import Board, Hit


class HighlightTests(unittest.TestCase):
    def setUp(self):
        self.book = {"time": 1000, "quotes": {"Cheap": [.99], "Low": [1], "Mid": [3], "High": [5]}}
        self.board = Board(205, 178, 1, [Hit(k, i, 0, 1, 1, 1) for i, k in enumerate(self.book["quotes"])])

    def paint(self, board=None, **options):
        return overlay.render((1280, 720), board or self.board, self.book, **options)

    def test_exact_bounds_and_rounded_prices(self):
        image = self.paint(minimum=1, mint=3, threshold=5)
        self.assertIsNone(image.crop((205, 178, 240, 213)).getbbox())
        self.assertIsNotNone(image.crop((240, 198, 275, 213)).getbbox())
        self.assertEqual(image.getpixel((241, 190))[3], 0)
        self.assertEqual(image.getpixel((276, 190)), (156, 229, 210, 255))
        self.assertEqual(image.getpixel((311, 190)), (255, 207, 126, 255))
        self.assertFalse(overlay.visible(.99999, 1, True))

    def test_hidden_items_leave_no_rank_or_label(self):
        for panel in (True, False):
            with self.subTest(panel=panel):
                filtered = self.paint(minimum=3, panel=panel)
                expected = self.paint(Board(205, 178, 1, self.board.hits[2:]), panel=panel)
                self.assertEqual(filtered.tobytes(), expected.tobytes())
                self.assertIsNone(self.paint(minimum=6, panel=panel).getbbox())
                live = self.paint(minimum=6, panel=panel, live=True)
                self.assertIsNotNone(live.crop((542, 10, 738, 59)).getbbox())
                self.assertIsNone(live.crop((0, 60, 1280, 720)).getbbox())

    def test_on_badge_is_stable_across_boards(self):
        on = self.paint(live=True).crop((550, 16, 580, 34))
        self.assertEqual(on.getpixel((4, 4)), (156, 229, 210, 255))
        for board in (None, Board(205, 178, 1, []), self.board, Board(205, 178, 1, [], ((0, 0),))):
            for minimum in (0, 6):
                image = overlay.render((1280, 720), board, self.book, minimum=minimum,
                                       live=True, panel=False, show_unknown=False)
                self.assertEqual(image.crop((550, 16, 580, 34)).tobytes(), on.tobytes())
        self.assertIsNone(self.paint().crop((542, 10, 738, 59)).getbbox())

    def test_hidden_board_explains_filters_and_uses_configured_key(self):
        image = self.paint(minimum=6, live=True)
        detail = (550, 41, 730, 55)
        other = self.paint(minimum=20, live=True)
        self.assertNotEqual(image.crop(detail).tobytes(), other.crop(detail).tobytes())
        single = self.paint(Board(205, 178, 1, self.board.hits[:1]), minimum=6, live=True)
        self.assertNotEqual(image.crop(detail).tobytes(), single.crop(detail).tobytes())
        mixed = Board(205, 178, 1, self.board.hits, ((4, 0),))
        unknown = self.paint(mixed, minimum=6, live=True, show_unknown=False)
        self.assertNotEqual(image.crop(detail).tobytes(), unknown.crop(detail).tobytes())
        changed = self.paint(minimum=6, live=True, hotkey="F12")
        key = (665, 15, 730, 36)
        self.assertNotEqual(image.crop(key).tobytes(), changed.crop(key).tobytes())
        self.assertIsNone(self.paint(live=True).crop(detail).getbbox())

    def test_unpriced_items_stay_visible_unless_disabled(self):
        board = Board(205, 178, 1, [Hit("Unknown", 0, 0, 1, 1, 1)], ((1, 0),))
        image = self.paint(board, minimum=1000)
        self.assertIsNotNone(image.crop((205, 178, 240, 213)).getbbox())
        self.assertIsNotNone(image.crop((240, 178, 275, 213)).getbbox())
        self.assertIsNone(self.paint(board, minimum=1000, show_unknown=False).getbbox())

    def test_minimum_precedes_gold_and_gold_precedes_mint(self):
        self.assertIsNone(self.paint(minimum=6, mint=0, threshold=2).getbbox())
        self.assertEqual(overlay.border(5, 10, 5), overlay.GOLD)
        self.assertEqual(overlay.border(0.1, 0, 5), overlay.MINT)
        self.assertIsNone(overlay.border(0.1, 2, 5))

    def test_parse_limits(self):
        self.assertEqual(parse_limit(" 2,75 "), 2.75)
        self.assertEqual(parse_limit("0"), 0)
        for value in ("", "abc", "-1", "inf", "NaN", "1e10", None, True):
            with self.subTest(value=value):
                self.assertEqual(parse_limit(value, 8), 8)

    def test_rescan_key_cannot_conflict_with_overlay_key(self):
        self.assertEqual(rescan_key(None, "F4"), "F5")
        self.assertEqual(rescan_key("F5", "F5"), "F4")
        self.assertEqual(rescan_key("F9", "F12"), "F9")
        self.assertEqual(rescan_key("not a key", "F4"), "F5")

    def test_badge_uses_rescan_key_and_panel_uses_chosen_interval(self):
        manual = self.paint(live=True, rescan="F5")
        alternate = self.paint(live=True, rescan="F9")
        badge = (520, 10, 760, 40)
        self.assertNotEqual(manual.crop(badge).tobytes(), alternate.crop(badge).tobytes())
        self.assertNotEqual(self.paint(live=True, interval=.75).tobytes(), self.paint(live=True).tobytes())
        self.assertEqual(self.paint(rescan="F5").tobytes(), self.paint().tobytes())
