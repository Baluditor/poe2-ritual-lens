import sys
import tempfile
from pathlib import Path


def self_test(root):
    from .app import App
    from .catalog import ITEMS, SEED
    from .vision import ANCHOR, cv2, np, sample, scan
    with tempfile.TemporaryDirectory() as test:
        app = App(root, testing=True, directory=Path(test))
        root.update_idletasks()
        if len(ITEMS) < 500 or len(SEED["quotes"]) < 400 or not app.table.get_children():
            raise ValueError("Offline catalog missing")
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        frame[126:169, 552:596] = ANCHOR[:, :, None]
        frame[178:213, 205:240] = cv2.resize(sample("Omen of Whittling"), (35, 35))
        frame[213:248, 205:275] = cv2.resize(sample("Headhunter"), (70, 35))
        icon = cv2.resize(sample("Omen of Sinistral Erasure"), (35, 35))
        gray = cv2.cvtColor(icon, cv2.COLOR_BGR2GRAY)
        frame[458:493, 205:240] = gray[:, :, None] * .35 + (17, 0, 0)
        frame[248:283, 205:240] = cv2.resize(sample("Idol of the Martyr"), (35, 35))
        board = scan(frame, app.scanner.refs)
        expected = {"Omen of Whittling", "Headhunter", "Omen of Sinistral Erasure", "Idol of the Martyr"}
        if not board or {h.key for h in board.hits} != expected:
            raise ValueError("Recognition self-test failed")
        app.show_board(board)
        if not app.paint((1280, 720), board).getbbox() or len(app.table.get_children()) != len(expected):
            raise ValueError("Overlay self-test failed")
        app.exit()


def main():
    from .windows import use_physical_pixels
    use_physical_pixels()
    from .app import App, tk
    root = tk.Tk()
    if sys.argv[1:] == ["--self-test"]:
        root.withdraw()
        self_test(root)
        return
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
