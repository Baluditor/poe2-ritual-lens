"""Keep a click-through Ritual overlay current while its hotkey is on."""
from queue import Empty, SimpleQueue
import threading
import time

from . import capture, vision
from .windows import OverlayWindow

KEYS = {f"F{i}": 0x6F + i for i in range(2, 13)}


def run_worker(queue, name, job):
    def execute():
        try:
            queue.put((name, job(), None))
        except Exception as error:
            queue.put((name, None, error))
    threading.Thread(target=execute, daemon=True).start()


def _items(board):
    return {(hit.col, hit.row, hit.w, hit.h, hit.key) for hit in board.hits}


def _signature(board):
    """Ignore tiny changes in scores and the order in which matches arrived."""
    if board is None:
        return None
    return (board.x, board.y, round(board.scale, 4), _items(board),
            frozenset(board.unread), board.possible_omens)


def _obscured(previous, current):
    """A tooltip can cover known rewards without changing the visible ones."""
    if not previous or not previous.hits or not current.unread:
        return False
    if _items(current) - _items(previous):
        return False
    visible = {(hit.col, hit.row) for hit in current.hits}
    missing = [hit for hit in previous.hits if (hit.col, hit.row) not in visible]
    blocked = set(current.unread)
    return bool(missing) and all(hit.cells() & blocked for hit in missing)


class Scanner:
    def __init__(self, app):
        self.app = app
        self.popup = OverlayWindow()
        self.queue = SimpleQueue()
        self.client = None
        self.armed = self.next_scan = 0
        self.enabled = self.prev_key = False
        self.prev_rescan = self.requested = False
        self.pending = None
        self.board = self.drawn = None
        self.misses = self.empty_frames = 0
        self.refs = vision.library()

    def arm(self):
        if self.enabled or self.armed:
            self.stop()
            return
        self.armed = time.monotonic() + 15
        self.app.note("Return to PoE 2 within 15 seconds to start live prices.")
        self.app.live_status(True)
        self.app.root.iconify()

    def stop(self):
        self.clear()
        self.app.note("Live prices off")

    def clear(self):
        self.enabled = False
        self.requested = False
        self.pending = self.client = self.board = self.drawn = None
        self.armed = self.next_scan = 0
        self.misses = self.empty_frames = 0
        self.popup.hide()
        self.app.live_status(False)

    def mode_changed(self):
        self.pending = None
        self.requested = self.prev_rescan = False
        self.next_scan = 0
        if self.board is None:
            self.drawn = None

    def take(self, now):
        client = self.client
        # A stopped session can still have a worker finishing. Only the current
        # token may update the window, even if the player already toggled on again.
        self.pending = object()
        self.requested = False
        interval = self.app.interval
        if now - self.next_scan >= interval:
            self.next_scan = now
        self.next_scan += interval

        def read():
            frame = capture.snapshot(client)
            return vision.scan(frame, self.refs) if frame is not None else None

        run_worker(self.queue, self.pending, read)

    def draw(self, board, message=None):
        client = self.client
        state = (client, _signature(board), message, self.app.overlay_options())
        if self.drawn == state:
            return
        pixels = self.app.paint((client.width, client.height), board, message, live=True)
        if capture.foreground() != client:
            return
        self.popup.show(client.left, client.top, pixels)
        if board is not None and (not self.drawn or self.drawn[1] != state[1]):
            self.app.show_board(board)
        elif board is None:
            self.app.note(message)
        self.drawn = state

    def complete(self, board, error):
        if self.app.manual:
            # A manual scan has no automatic retry. Never leave old prices on a failed read.
            self.misses = self.empty_frames = 0
            self.board = board
            if board is None:
                self.draw(None, "Capture failed. Rescan." if error else "Open Favours and rescan.")
            else:
                self.draw(board)
            return
        previous = self.board
        obscured = board is not None and _obscured(previous, board)
        if board is None or obscured:
            self.empty_frames = 0
            self.misses += 1
            if previous is None:
                status = "Capture failed. Retrying" if error else "Waiting for Favours"
                self.draw(None, status)
            elif self.misses >= 2:
                # Keep the last prices visible while the panel is covered or closed.
                self.draw(previous, "Last scan   ·   Waiting for a clear view")
            return

        self.misses = 0
        if previous and previous.hits and not (board.hits or board.unread):
            self.empty_frames += 1
            if self.empty_frames == 1:
                return
        else:
            self.empty_frames = 0
        self.board = board
        self.draw(board)

    def tick(self):
        now = time.monotonic()
        down = capture.held(KEYS[self.app.shortcut.get()])
        tapped, self.prev_key = down and not self.prev_key, down
        refresh_down = self.app.manual and self.enabled and capture.held(KEYS[self.app.rescan.get()])
        refresh, self.prev_rescan = refresh_down and not self.prev_rescan, refresh_down
        if (tapped or refresh) and any(capture.held(code) for code in (0x10, 0x11, 0x12)):
            tapped = refresh = False
        if tapped and self.enabled:
            self.stop()
            return
        if self.armed and now > self.armed:
            self.armed = 0
            self.app.live_status(False)
            self.app.note("Start timed out. Use the shortcut in PoE 2.")
        if not (tapped or self.armed or self.enabled):
            return
        front = capture.foreground()
        if front is None:
            # Leave the overlay up but never read a different foreground window.
            self.client = self.pending = None
            self.requested = False
            return
        if not self.enabled:
            self.armed = 0
            self.enabled = True
            self.requested = True
            self.app.live_status(True)
            self.app.note("Manual scan" if self.app.manual else "Live prices on")
        if self.client != front:
            self.client = front
            self.pending = None
            self.next_scan = now
        if refresh:
            self.requested = True
        if self.pending is None and (self.requested or (not self.app.manual and now >= self.next_scan)):
            self.take(now)
        while True:
            try:
                token, result, error = self.queue.get_nowait()
            except Empty:
                break
            if token is self.pending:
                self.pending = None
                if capture.foreground() == self.client:
                    self.complete(result, error)
        if self.app.manual and self.pending is None:
            # Filters and hotkeys can change while the player is in the settings window.
            # Repaint the saved result without taking another screenshot.
            if self.drawn and (self.drawn[0].width, self.drawn[0].height) != (front.width, front.height):
                self.board = None
                self.draw(None, "Window resized. Rescan.")
            elif not self.drawn:
                self.draw(None, "Ready to rescan")
            elif self.drawn[0] != front or self.drawn[3] != self.app.overlay_options():
                self.draw(self.board, self.drawn[2])
