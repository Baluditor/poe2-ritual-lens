import unittest
from unittest.mock import Mock, patch

from lens import controller, vision
from lens.windows import ClientRect


class HotkeyTests(unittest.TestCase):
    def setUp(self):
        self.pressed = set()
        self.game = ClientRect(42, -1600, 0, 1280, 720)
        self.app = Mock()
        self.app.shortcut.get.return_value = "F4"
        self.app.rescan.get.return_value = "F5"
        self.app.interval = .25
        self.app.manual = False
        self.app.overlay_options.return_value = ("F4", 5, True, "Standard", 123)
        with patch.object(vision, "library", return_value={}):
            self.scanner = controller.Scanner(self.app)
        self.popup = self.scanner.popup = Mock()
        for target in ("capture", "run_worker", "time"):
            obj = patch.object(controller, target)
            setattr(self, target, obj.start())
            self.addCleanup(obj.stop)
        self.capture.held.side_effect = self.pressed.__contains__
        self.capture.foreground.return_value = self.game
        self.time.monotonic.return_value = 100
        self.board = vision.Board(205, 178, 1, [vision.Hit("Headhunter", 0, 0, 2, 1, .99)])
        self.reroll = vision.Board(205, 178, 1, [vision.Hit("Omen of Sinistral Erasure", 0, 8, 1, 1, .97)])
        self.current = self.board
        self.error = None
        self.run_worker.side_effect = lambda q, k, f: q.put((k, self.current, self.error))

    def advance(self, seconds):
        self.time.monotonic.return_value += seconds
        self.scanner.tick()

    def tap(self, key="F4"):
        self.pressed.add(controller.KEYS[key])
        self.scanner.tick()
        self.pressed.discard(controller.KEYS[key])
        self.scanner.tick()

    def test_custom_automatic_interval(self):
        self.app.interval = .75
        self.tap()
        self.tap("F5")
        self.advance(.5)
        self.run_worker.assert_called_once()
        self.advance(.25)
        self.advance(.75)
        self.assertEqual(self.run_worker.call_count, 3)
        self.popup.show.assert_called_once()

    def test_manual_waits_for_rescan_and_keeps_toggle(self):
        self.app.manual = True
        self.tap("F5")
        self.run_worker.assert_not_called()
        self.tap()
        self.current = self.reroll
        self.advance(600)
        self.run_worker.assert_called_once()
        self.app.show_board.assert_called_once_with(self.board)
        self.tap("F5")
        self.app.show_board.assert_called_with(self.reroll)
        self.popup.hide.assert_not_called()
        self.tap()
        self.advance(600)
        self.assertEqual(self.run_worker.call_count, 2)
        self.popup.hide.assert_called_once()

    def test_manual_honors_custom_keys_and_ignores_holds_and_modifiers(self):
        self.app.manual = True
        self.app.shortcut.get.return_value = "F12"
        self.app.rescan.get.return_value = "F10"
        self.tap("F12")
        self.tap("F5")
        self.pressed.add(0x11)
        self.tap("F10")
        self.run_worker.assert_called_once()
        self.pressed.clear()
        self.pressed.add(controller.KEYS["F10"])
        self.advance(.1)
        self.advance(30)
        self.assertEqual(self.run_worker.call_count, 2)
        self.popup.show.assert_called_once()

    def test_manual_refocus_and_filter_changes_do_not_read_another_frame(self):
        self.app.manual = True
        self.tap()
        self.capture.foreground.return_value = None
        self.tap("F5")
        self.app.overlay_options.return_value = ("F4", 12, True, "Standard", 123)
        self.capture.foreground.return_value = self.game
        self.advance(1)
        self.advance(2)
        self.run_worker.assert_called_once()
        self.assertEqual(self.popup.show.call_count, 2)
        self.popup.hide.assert_not_called()

    def test_manual_failure_clears_old_labels_without_retrying(self):
        self.app.manual = True
        self.tap()
        self.current, self.error = None, OSError("capture")
        self.tap("F5")
        self.advance(60)
        self.assertEqual(self.run_worker.call_count, 2)
        self.assertIsNone(self.scanner.board)
        self.assertIsNone(self.app.paint.call_args.args[1])
        self.assertIn("Rescan", self.app.paint.call_args.args[2])
        self.current, self.error = self.reroll, None
        self.tap("F5")
        self.app.show_board.assert_called_with(self.reroll)

    def test_manual_resize_clears_misaligned_labels_until_rescan(self):
        self.app.manual = True
        self.tap()
        self.capture.foreground.return_value = ClientRect(42, 0, 0, 1920, 1080)
        self.advance(1)
        self.run_worker.assert_called_once()
        self.assertIsNone(self.scanner.board)
        self.assertIn("Rescan", self.app.paint.call_args.args[2])
        self.tap("F5")
        self.assertEqual(self.scanner.board, self.board)

    def test_manual_rescan_during_capture_waits_and_runs_once(self):
        self.app.manual = True
        self.run_worker.side_effect = None
        self.tap()
        self.tap("F5")
        self.advance(.25)
        self.run_worker.assert_called_once()
        first = self.scanner.pending
        self.scanner.queue.put((first, self.board, None))
        self.advance(.25)
        self.advance(.25)
        self.assertEqual(self.run_worker.call_count, 2)
        self.assertIsNot(self.scanner.pending, first)
        self.tap()
        self.popup.hide.assert_called_once()

    def test_mode_switch_while_enabled(self):
        self.tap()
        self.app.manual = True
        self.scanner.mode_changed()
        self.advance(100)
        self.run_worker.assert_called_once()
        self.tap("F5")
        self.assertEqual(self.run_worker.call_count, 2)
        self.app.manual = False
        self.scanner.mode_changed()
        self.advance(.1)
        self.advance(.25)
        self.assertEqual(self.run_worker.call_count, 4)
        self.popup.hide.assert_not_called()

    def test_idle_ignores_desktop_and_modifiers(self):
        self.scanner.tick()
        self.capture.foreground.assert_not_called()
        self.pressed.add(0x12)
        self.tap()
        self.run_worker.assert_not_called()
        self.pressed.clear()
        self.capture.foreground.return_value = None
        self.tap()
        self.run_worker.assert_not_called()

    def test_holding_key_does_not_toggle_and_scans_are_spaced(self):
        self.pressed.add(controller.KEYS["F4"])
        self.scanner.tick()
        self.advance(.24)
        self.run_worker.assert_called_once()
        self.advance(.01)
        self.assertEqual(self.run_worker.call_count, 2)
        for _ in range(3):
            self.advance(.25)
        self.assertEqual(self.run_worker.call_count, 5)
        self.assertTrue(self.scanner.enabled)
        self.app.show_board.assert_called_once_with(self.board)
        self.popup.show.assert_called_once_with(-1600, 0, self.app.paint.return_value)
        self.popup.hide.assert_not_called()

    def test_click_escape_and_timeout_keep_overlay_and_scanning(self):
        self.tap()
        self.pressed.update([0x1B, 1])
        for _ in range(65):
            self.advance(1)
        self.assertEqual(self.run_worker.call_count, 66)
        self.popup.show.assert_called_once()
        self.popup.hide.assert_not_called()
        self.app.paint.assert_called_once()
        self.assertTrue(self.scanner.enabled)

    def test_second_press_stops_live_mode_until_another_press(self):
        self.tap()
        self.tap()
        self.advance(50)
        self.run_worker.assert_called_once()
        self.popup.hide.assert_called_once()
        self.assertFalse(self.scanner.enabled)
        self.tap()
        self.assertTrue(self.scanner.enabled)
        self.assertEqual(self.popup.show.call_count, 2)

    def test_reroll_replaces_results_without_hiding(self):
        self.tap()
        self.pressed.add(1)
        self.current = self.reroll
        self.advance(.25)
        self.assertEqual(self.popup.show.call_count, 2)
        self.app.show_board.assert_called_with(self.reroll)
        self.advance(.25)
        self.assertEqual(self.popup.show.call_count, 2)
        self.popup.hide.assert_not_called()

    def test_score_jitter_and_detection_order_are_invisible(self):
        self.board.hits.append(self.reroll.hits[0])
        self.tap()
        self.current = vision.Board(205, 178, 1, [
            self.reroll.hits[0], vision.Hit("Headhunter", 0, 0, 2, 1, .89)])
        self.advance(1)
        self.popup.show.assert_called_once()
        self.app.show_board.assert_called_once()

    def test_focus_changes_pause_capture_and_resume(self):
        self.tap()
        self.capture.foreground.return_value = None
        self.advance(1)
        self.advance(20)
        self.run_worker.assert_called_once()
        self.popup.hide.assert_not_called()
        self.capture.foreground.return_value = self.game
        self.advance(.02)
        self.assertEqual(self.run_worker.call_count, 2)
        self.popup.show.assert_called_once()

    def test_can_stop_while_away_from_game(self):
        self.tap()
        self.capture.foreground.return_value = None
        self.tap()
        self.popup.hide.assert_called_once()
        self.assertFalse(self.scanner.enabled)

    def test_start_on_return(self):
        self.scanner.arm()
        self.app.root.iconify.assert_called_once()
        self.capture.foreground.return_value = None
        self.advance(5)
        self.run_worker.assert_not_called()
        self.capture.foreground.return_value = self.game
        self.advance(.1)
        self.run_worker.assert_called_once()
        self.advance(1)
        self.assertEqual(self.run_worker.call_count, 2)
        self.scanner.arm()
        self.assertFalse(self.scanner.enabled)

    def test_waiting_for_favours_is_persistent(self):
        self.current = None
        self.tap()
        self.advance(30)
        self.popup.show.assert_called_once()
        self.current = self.reroll
        self.advance(1)
        self.app.show_board.assert_called_once_with(self.reroll)
        self.popup.hide.assert_not_called()

    def test_bad_frame_does_not_blank_prices(self):
        self.tap()
        self.current = None
        self.error = OSError("transient capture failure")
        self.advance(1)
        self.current, self.error = self.board, None
        self.advance(1)
        self.popup.show.assert_called_once()
        self.popup.hide.assert_not_called()

    def test_tooltip_keeps_prices_until_next_clear_scan(self):
        self.board.hits.append(self.reroll.hits[0])
        self.tap()
        self.current = vision.Board(205, 178, 1, [self.board.hits[0]], ((0, 8), (1, 8)))
        self.advance(1)
        self.popup.show.assert_called_once()
        self.advance(1)
        self.advance(1)
        self.assertEqual(self.popup.show.call_count, 2)
        self.assertEqual(self.app.paint.call_args.args[1], self.board)
        self.assertIn("Last scan", self.app.paint.call_args.args[2])
        self.popup.hide.assert_not_called()
        self.current = self.reroll
        self.advance(1)
        self.app.show_board.assert_called_with(self.reroll)

    def test_empty_transition_cannot_blank_an_item_during_reroll(self):
        self.tap()
        self.current = vision.Board(205, 178, 1, [])
        self.advance(1)
        self.popup.show.assert_called_once()
        self.current = self.reroll
        self.advance(1)
        self.assertEqual(self.popup.show.call_count, 2)
        self.app.show_board.assert_called_with(self.reroll)

    def test_settings_change_triggers_one_repaint(self):
        self.tap()
        self.app.overlay_options.return_value = ("F4", 10, True, "Standard", 123)
        self.advance(1)
        self.advance(1)
        self.assertEqual(self.popup.show.call_count, 2)
        self.popup.hide.assert_not_called()

    def test_late_result_cannot_reopen_or_replace_newer_session(self):
        self.run_worker.side_effect = None
        self.tap()
        old = self.scanner.pending
        self.advance(5)
        self.run_worker.assert_called_once()
        self.tap()
        self.tap()
        new = self.scanner.pending
        self.assertIsNot(old, new)
        self.scanner.queue.put((old, self.board, None))
        self.scanner.tick()
        self.popup.show.assert_not_called()
        self.scanner.queue.put((new, self.reroll, None))
        self.scanner.tick()
        self.app.show_board.assert_called_once_with(self.reroll)

    def test_no_burst_after_delayed_tick(self):
        self.tap()
        self.advance(4.5)
        self.advance(.2)
        self.assertEqual(self.run_worker.call_count, 2)
        self.advance(.05)
        self.assertEqual(self.run_worker.call_count, 3)
