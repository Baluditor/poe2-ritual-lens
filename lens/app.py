"""Ritual Lens desktop window, catalog browser and price refresh."""
from collections import Counter
from datetime import datetime
import math
from queue import Empty, SimpleQueue
import time
import tkinter as tk
from tkinter import filedialog, ttk

from PIL import Image, ImageTk

from . import SCAN_INTERVAL, market, overlay, updates, vision
from .catalog import DATA, ROOT, ITEMS, SEED, atomic_write, encode
from .controller import KEYS, Scanner, run_worker


BG = "#11101b"
PANEL = "#1c1a2b"
ROW = "#211f31"
FIELD = "#131221"
EDGE = "#38334e"
LABEL = "#efedf9"
DIM = "#aaa6c1"
VIOLET = "#c5afff"
MINT = "#89deca"
GOLD = "#ffd08b"
HOVER = "#37314e"
FONTS = "Segoe UI"
TABS = ("Omens", "Uniques", "Other", "All", "Last scan")
CONFIG = "settings.json"
LIMITS = (("minimum", "Hide below", LABEL, 0), ("mint", "Mint border from", MINT, 0),
          ("limit", "Gold border from", GOLD, 5))


def parse_limit(value, fallback=None):
    try:
        n = float(str(value).strip().replace(",", "."))
        if math.isfinite(n) and 0 <= n <= 1e9:
            return n
    except ValueError:
        pass
    return fallback


def rescan_key(value, toggle):
    if isinstance(value, str) and value in KEYS and value != toggle:
        return value
    return "F5" if toggle != "F5" else "F4"


class App:
    def __init__(self, root, testing=False, directory=DATA):
        self.root, self.directory = root, directory
        self.testing = testing
        self.scale = max(.9, min(root.winfo_fpixels("1i") / 96, root.winfo_screenheight()/785,
                                  root.winfo_screenwidth()/1030, 2.4))
        self.events = SimpleQueue()
        self.updater = updates.Updates()
        self.refreshing = False
        self.last = Counter()
        self.tab = "Omens"
        self.order, self.desc = "value", True
        self.icons = {}
        settings = updates.read_record(self.directory / CONFIG)
        key = settings.get("shortcut", "F4")
        self.shortcut = tk.StringVar(value=key if isinstance(key, str) and key in KEYS else "F4")
        self.manual = settings.get("manual") is True
        self.rescan = tk.StringVar(value=rescan_key(settings.get("rescan"), self.shortcut.get()))
        self.interval = parse_limit(settings.get("interval")) or SCAN_INTERVAL
        self.interval_text = tk.StringVar(value=f"{self.interval:g}")
        self.limits = {name: parse_limit(settings.get(name), default)
                       for name, _, _, default in LIMITS}
        self.fields = {name: tk.StringVar(value=f"{n:g}") for name, n in self.limits.items()}
        self.entries = {}
        self.show_unknown = tk.BooleanVar(value=settings.get("show_unknown") is not False)
        self.show_list = tk.BooleanVar(value=settings.get("list") is not False)
        self.search = tk.StringVar()
        league = settings.get("league")
        if not isinstance(league, str) or not 1 <= len(league) <= 80:
            league = SEED["league"]
        self.league = tk.StringVar(value=league)
        self.book = market.load(directory, league, SEED)
        self.scanner = Scanner(self)
        self.setup()
        self.header()
        self.footer()
        main = tk.Frame(root, bg=BG)
        main.pack(fill="both", expand=True, padx=self.px(22), pady=(0, self.px(14)))
        self.sidebar(main)
        self.browser(main)
        self.update_stamp()
        self.fill()
        self.search.trace_add("write", lambda *_: self.fill())
        self.interval_text.trace_add("write", lambda *_: self.interval_change())
        for name, field in self.fields.items():
            field.trace_add("write", lambda *_, key=name: self.limit_change(key))
        root.protocol("WM_DELETE_WINDOW", self.exit)
        if not testing:
            root.after(32, self.tick)
            root.after(1100, self.check)
            run_worker(self.events, "leagues", market.leagues)

    def px(self, n):
        return round(n * self.scale)

    def font(self, size, bold=False):
        return (FONTS, -self.px(size), "bold" if bold else "normal")

    def label(self, parent, text="", color=LABEL, size=13, bold=False, **kw):
        return tk.Label(parent, text=text, fg=color, bg=parent.cget("bg"), padx=0, pady=0,
                        font=self.font(size, bold), anchor="w", **kw)

    def button(self, parent, caption, action, primary=False, size=13):
        normal, hover = (VIOLET, "#d5c6ff") if primary else ("#2b273f", HOVER)
        color = FIELD if primary else LABEL
        b = tk.Button(parent, text=caption, command=action, bg=normal, fg=color, cursor="hand2",
                      activebackground=hover, activeforeground=color, relief="flat", overrelief="flat",
                      borderwidth=0, highlightthickness=0, font=self.font(size, True),
                      padx=self.px(14), pady=self.px(8), disabledforeground=DIM)
        b.bind("<Enter>", lambda _: b.configure(bg=hover))
        b.bind("<Leave>", lambda _: b.configure(bg=normal))
        return b

    def setup(self):
        r = self.root
        r.title("Ritual Lens")
        r.configure(bg=BG)
        r.geometry(f"{self.px(988)}x{self.px(684)}")
        r.minsize(self.px(908), self.px(680))
        icon = ROOT / "lens.ico"
        if icon.is_file():
            r.iconbitmap(str(icon))
            with Image.open(icon) as art:
                self.emblem = ImageTk.PhotoImage(art.resize((self.px(52), self.px(52)),
                                                            Image.Resampling.LANCZOS))
        style = ttk.Style(r)
        style.theme_use("clam")
        style.configure("TCombobox", arrowcolor=VIOLET, arrowsize=self.px(14),
                        fieldbackground=FIELD, foreground=LABEL, background=FIELD,
                        bordercolor=EDGE, lightcolor=FIELD, darkcolor=FIELD, padding=self.px(7))
        style.configure("Key.TCombobox", padding=self.px(4))
        style.map("TCombobox", fieldbackground=[("readonly", FIELD)],
                  foreground=[("readonly", LABEL)], selectbackground=[("readonly", FIELD)],
                  selectforeground=[("readonly", LABEL)])
        for k, v in {"background": PANEL, "foreground": LABEL, "selectBackground": EDGE,
                     "selectForeground": LABEL, "font": self.font(13)}.items():
            r.option_add("*TCombobox*Listbox." + k, v)
        style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=LABEL,
                        borderwidth=0, rowheight=self.px(39), font=self.font(14), indent=0,
                        lightcolor=PANEL, darkcolor=PANEL)
        style.map("Treeview", background=[("selected", "#42375d")], foreground=[("selected", LABEL)])
        style.configure("Treeview.Heading", foreground=DIM, background=FIELD, borderwidth=0,
                        relief="flat", padding=(self.px(9), self.px(7)), font=self.font(12, True))
        style.map("Treeview.Heading", background=[("active", HOVER)])
        style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        style.configure("Vertical.TScrollbar", troughcolor=PANEL, background=EDGE, borderwidth=0,
                        arrowsize=self.px(12), arrowcolor=DIM, lightcolor=EDGE, darkcolor=EDGE)
        style.map("Vertical.TScrollbar", background=[("active", HOVER)])

    def header(self):
        p = self.px
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill="x", padx=p(22), pady=(p(17), p(16)))
        if hasattr(self, "emblem"):
            tk.Label(top, image=self.emblem, bg=BG, borderwidth=0).pack(side="left", padx=(0, p(11)))
        brand = tk.Frame(top, bg=BG)
        brand.pack(side="left")
        self.label(brand, "Ritual Lens", size=25, bold=True).pack(anchor="w")
        self.stamp = self.label(brand, color=DIM, size=12)
        self.stamp.pack(anchor="w", pady=(1, 0))
        self.refresh_button = self.button(top, "Refresh prices", self.refresh, True, 14)
        self.refresh_button.pack(side="right", padx=(p(10), 0))
        self.league_box = ttk.Combobox(top, state="readonly", textvariable=self.league, width=28,
                                       values=list(dict.fromkeys([self.league.get(), SEED["league"],
                                                                 "Standard", "Hardcore"])),
                                       font=self.font(14))
        self.league_box.pack(side="right")
        self.league_box.bind("<<ComboboxSelected>>", self.change_league)
        self.label(top, "League", DIM, 13).pack(side="right", padx=(p(8), p(10)))

    def sidebar(self, main):
        p = self.px
        rail = tk.Frame(main, bg=PANEL, width=p(244))
        rail.pack(side="left", fill="y", padx=(0, p(15)))
        rail.pack_propagate(False)
        col = tk.Frame(rail, bg=PANEL)
        col.pack(fill="both", expand=True, padx=p(17), pady=p(16))
        self.label(col, "IN-GAME SCAN", VIOLET, 12, True).pack(fill="x")
        modes = tk.Frame(col, bg=FIELD)
        modes.pack(fill="x", pady=(p(8), p(6)))
        self.mode_buttons = {}
        for manual, title in ((False, "Automatic"), (True, "Manual")):
            button = tk.Button(modes, text=title, command=lambda m=manual: self.set_mode(m),
                               font=self.font(13, True), relief="flat", borderwidth=0, width=1,
                               activebackground=HOVER, activeforeground=LABEL, cursor="hand2", pady=p(6))
            button.pack(side="left", fill="x", expand=True, padx=1, pady=1)
            self.mode_buttons[manual] = button
        hot = tk.Frame(col, bg=PANEL)
        hot.pack(fill="x", pady=(0, p(5)))
        self.label(hot, "Overlay key", size=13, bold=True).pack(side="left")
        selector = ttk.Combobox(hot, state="readonly", values=list(KEYS), width=7, font=self.font(14, True),
                                textvariable=self.shortcut, style="Key.TCombobox")
        selector.pack(side="right")
        selector.bind("<<ComboboxSelected>>", lambda _: self.change_key())
        timing = tk.Frame(col, bg=PANEL)
        timing.pack(fill="x", pady=(0, p(10)))
        self.interval_row = tk.Frame(timing, bg=PANEL)
        self.label(self.interval_row, "Scan every", size=13, bold=True).pack(side="left")
        self.label(self.interval_row, " s", DIM, 14, True).pack(side="right")
        self.interval_entry = tk.Entry(self.interval_row, textvariable=self.interval_text,
                                       font=self.font(14), width=7, justify="center", relief="flat",
                                       bg=FIELD, fg=LABEL, insertbackground=LABEL,
                                       highlightbackground=EDGE, highlightcolor=VIOLET, highlightthickness=1)
        self.interval_entry.pack(side="right", ipady=p(4))
        self.interval_entry.bind("<Return>", lambda _: self.save_interval())
        self.interval_entry.bind("<FocusOut>", lambda _: self.save_interval())
        self.rescan_row = tk.Frame(timing, bg=PANEL)
        self.label(self.rescan_row, "Rescan key", size=13, bold=True).pack(side="left")
        self.rescan_box = ttk.Combobox(self.rescan_row, state="readonly", width=7,
                                       font=self.font(14, True), textvariable=self.rescan, style="Key.TCombobox")
        self.rescan_box.pack(side="right")
        self.rescan_box.bind("<<ComboboxSelected>>", lambda _: self.change_key())
        self.update_scan_controls()
        tk.Frame(col, height=1, bg=EDGE).pack(fill="x")
        self.label(col, "CHAOS PER ITEM", VIOLET, 12, True).pack(fill="x", pady=(p(9), p(4)))
        for name, caption, color, _ in LIMITS:
            row = tk.Frame(col, bg=PANEL)
            row.pack(fill="x", pady=p(2))
            self.label(row, caption, color, 13, True).pack(side="left")
            self.label(row, " c", color, 14, True).pack(side="right")
            entry = tk.Entry(row, textvariable=self.fields[name], font=self.font(14), width=7,
                             justify="center", relief="flat", bg=FIELD, fg=LABEL, insertbackground=LABEL,
                             highlightbackground=EDGE, highlightcolor=VIOLET, highlightthickness=1)
            entry.pack(side="right", ipady=p(4))
            entry.bind("<FocusOut>", lambda _, key=name: self.save_limit(key))
            entry.bind("<Return>", lambda _, key=name: self.save_limit(key))
            self.entries[name] = entry
        self.label(col, "Raise mint for price-only labels.", DIM, 12, wraplength=p(204),
                   justify="left").pack(fill="x", pady=(p(3), p(7)))
        for caption, var in (("Show unpriced items", self.show_unknown), ("Show ranked list", self.show_list)):
            tk.Checkbutton(col, text=caption, variable=var, command=self.display_change, fg=LABEL,
                           bg=PANEL, selectcolor=FIELD, activebackground=PANEL, activeforeground=VIOLET,
                           anchor="w", font=self.font(13), cursor="hand2", padx=0, bd=0).pack(fill="x")
        self.button(col, "Open screenshot", self.open_image).pack(side="bottom", fill="x")
        self.live_button = self.button(col, "Start on return", self.scanner.arm)
        self.live_button.pack(side="bottom", fill="x", pady=(0, p(8)))
        self.status = self.label(col, self.scan_hint(), MINT, 12, True, justify="left", wraplength=p(202))
        self.status.pack(fill="x", pady=(p(7), 0))

    def browser(self, main):
        p = self.px
        area = tk.Frame(main, bg=PANEL)
        area.pack(side="left", fill="both", expand=True)
        actions = tk.Frame(area, bg=PANEL)
        actions.pack(fill="x", padx=p(12), pady=p(12))
        self.filters = {}
        for title in TABS:
            b = tk.Button(actions, text=title, command=lambda t=title: self.change_tab(t), relief="flat",
                          bg=PANEL, fg=DIM, activeforeground=LABEL, activebackground=HOVER,
                          borderwidth=0, font=self.font(13, True), cursor="hand2", padx=p(10), pady=p(7))
            b.pack(side="left")
            self.filters[title] = b
        searchbox = tk.Frame(actions, bg=FIELD, highlightbackground=EDGE, highlightthickness=1)
        searchbox.pack(side="right", fill="x", expand=True, padx=(p(14), 0))
        self.label(searchbox, "Search", DIM, 12).pack(side="left", padx=(p(9), p(7)))
        tk.Button(searchbox, text="×", command=lambda: self.search.set(""), fg=DIM, bg=FIELD,
                  activebackground=FIELD, activeforeground=LABEL, relief="flat", borderwidth=0,
                  font=self.font(16), cursor="hand2", pady=0).pack(side="right")
        entry = tk.Entry(searchbox, textvariable=self.search, bg=FIELD, fg=LABEL, insertbackground=LABEL,
                         width=8, borderwidth=0, font=self.font(14), relief="flat")
        entry.pack(side="left", fill="x", expand=True, ipady=p(6))
        self.root.bind("<Control-f>", lambda _: entry.focus_set())
        foot = tk.Frame(area, bg=PANEL)
        foot.pack(side="bottom", fill="x", padx=p(16), pady=p(11))
        self.count = self.label(foot, color=VIOLET, bold=True, size=12)
        self.count.pack(side="right")
        self.detail = self.label(foot, color=DIM, size=12)
        self.detail.pack(side="left", fill="x", expand=True)
        body = tk.Frame(area, bg=PANEL)
        body.pack(fill="both", expand=True)
        table = self.table = ttk.Treeview(body, selectmode="browse", columns=("base", "value"))
        for col, width, minimum, anchor, grow in [("#0", 288, 237, "w", True),
                                                  ("base", 151, 86, "w", True),
                                                  ("value", 125, 103, "e", False)]:
            table.column(col, width=p(width), minwidth=p(minimum), anchor=anchor, stretch=grow)
            table.heading(col, anchor=anchor, command=lambda c=col: self.sort(c))
        table.tag_configure("odd", background=ROW)
        table.tag_configure("gold", foreground=GOLD)
        table.tag_configure("missing", foreground=DIM)
        bar = ttk.Scrollbar(body, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        table.pack(fill="both", expand=True, padx=(p(6), 0))
        table.bind("<<TreeviewSelect>>", lambda _: self.describe())
        self.empty = self.label(body, "No matches", DIM, 14)

    def footer(self):
        foot = tk.Frame(self.root, bg=BG)
        foot.pack(side="bottom", fill="x", padx=self.px(22), pady=(0, self.px(14)))
        self.label(foot, "v" + updates.VERSION, DIM, 12).pack(side="left")
        self.updates_text = self.label(foot, "Local catalog   ·   poe.ninja", DIM, 12)
        self.updates_text.pack(side="left", padx=self.px(14))
        self.check_button = self.button(foot, "Check for updates", lambda: self.check(True), size=12)
        self.check_button.pack(side="right")

    def scan_hint(self):
        key = self.shortcut.get()
        if self.manual:
            return f"{key} toggles prices. {self.rescan.get()} rescans."
        return f"{key} toggles automatic scans."

    def update_scan_controls(self):
        for manual, button in self.mode_buttons.items():
            active = self.manual == manual
            button.configure(bg=VIOLET if active else FIELD, fg=FIELD if active else DIM)
        self.rescan_box.configure(values=[key for key in KEYS if key != self.shortcut.get()])
        if self.manual:
            self.interval_row.pack_forget()
            self.rescan_row.pack(fill="x")
        else:
            self.rescan_row.pack_forget()
            self.interval_row.pack(fill="x")

    def change_key(self):
        self.rescan.set(rescan_key(self.rescan.get(), self.shortcut.get()))
        self.update_scan_controls()
        self.note(self.scan_hint())
        self.save()

    def set_mode(self, manual):
        if self.manual != manual:
            self.manual = manual
            self.scanner.mode_changed()
            self.update_scan_controls()
            self.note(self.scan_hint())
            self.save()

    def interval_change(self):
        seconds = parse_limit(self.interval_text.get())
        self.interval_entry.configure(fg=LABEL if seconds else overlay.CHECK)
        if seconds and seconds != self.interval:
            self.interval = seconds
            self.scanner.next_scan = 0

    def save_interval(self):
        if not parse_limit(self.interval_text.get()):
            self.note(f"Use positive seconds. Kept {self.interval:g} s.", GOLD)
        self.interval_text.set(f"{self.interval:g}")
        self.save()

    def save_limit(self, name):
        self.fields[name].set(f"{self.limits[name]:g}")
        self.save()

    def limit_change(self, name):
        n = parse_limit(self.fields[name].get())
        self.entries[name].configure(fg=LABEL if n is not None else overlay.CHECK)
        if n is not None and n != self.limits[name]:
            self.limits[name] = n
            self.fill()

    def display_change(self):
        self.save()
        if self.tab == "Last scan":
            self.fill()

    def save(self):
        settings = dict(shortcut=self.shortcut.get(), league=self.league.get(),
                        manual=self.manual, interval=self.interval, rescan=self.rescan.get(),
                        list=self.show_list.get(), show_unknown=self.show_unknown.get(), **self.limits)
        try:
            atomic_write(self.directory / CONFIG, encode(settings))
        except OSError:
            self.note("Couldn’t save settings.", GOLD)

    def note(self, message, color=MINT):
        self.status.configure(text=message, fg=color)

    def live_status(self, active):
        self.live_button.configure(text="Stop live prices" if active else "Start on return")

    def overlay_options(self):
        return (self.shortcut.get(), tuple(self.limits.values()), self.show_unknown.get(), self.show_list.get(),
                self.league.get(), id(self.book), self.manual, self.interval, self.rescan.get())

    def update_stamp(self):
        if not self.book:
            self.stamp.configure(text="No saved prices for this league", fg=GOLD)
            return
        stamp = datetime.fromtimestamp(self.book["time"]).strftime("%d %b %Y, %H:%M")
        old = time.time() - self.book["time"] > 86400
        self.stamp.configure(text="poe.ninja   ·   " + stamp + ("   ·   Refresh due" if old else ""),
                             fg=GOLD if old else DIM)

    def change_league(self, _):
        self.book = market.load(self.directory, self.league.get(), SEED)
        self.save()
        self.fill()
        self.update_stamp()
        self.refresh()

    def refresh(self):
        if self.refreshing:
            return
        self.refreshing = True
        league = self.league.get()
        self.league_box.configure(state="disabled")
        self.refresh_button.configure(state="disabled", text="Refreshing…")
        self.note("Contacting poe.ninja…", VIOLET)

        def fetch():
            return market.refresh(self.directory, league,
                                  lambda m: self.events.put(("progress", m, None)))

        run_worker(self.events, "prices", fetch)

    def change_tab(self, new):
        self.tab = new
        self.fill()

    def sort(self, col):
        self.desc = not self.desc if self.order == col else col == "value"
        self.order = col
        self.fill()

    def thumbnail(self, key):
        if key not in self.icons:
            row = ITEMS[key]
            image = Image.fromarray(vision.sample(key)[:, :, ::-1])
            size = self.px(29)
            ratio = size / max(row["w"], row["h"])
            glyph = image.resize((round(row["w"]*ratio), round(row["h"]*ratio)),
                                 Image.Resampling.LANCZOS)
            box = Image.new("RGB", (size+9, size), PANEL)
            box.paste(glyph, ((size-glyph.width)//2, (size-glyph.height)//2))
            self.icons[key] = ImageTk.PhotoImage(box)
        return self.icons[key]

    def fill(self):
        tab = self.tab
        for t, b in self.filters.items():
            b.configure(bg=EDGE if t == tab else PANEL, fg=VIOLET if t == tab else DIM)
        for col, title in [("#0", "Item"), ("base", "Base / type"), ("value", "Chaos each")]:
            suffix = ("  ↓" if self.desc else "  ↑") if self.order == col else ""
            self.table.heading(col, text=title+suffix)
        q = self.search.get().strip().casefold()
        rows = []
        show_unknown = self.show_unknown.get()
        hidden = 0
        for k, r in ITEMS.items():
            kind, base = r["kind"], r["base"] or r["kind"]
            if ((tab == "Omens" and kind != "Omen") or (tab == "Uniques" and kind != "Unique")
                    or (tab == "Last scan" and k not in self.last)
                    or (tab == "Other" and kind in ("Omen", "Unique"))
                    or (q and q not in (k + " " + base + " " + kind).casefold())):
                continue
            amount = overlay.price(self.book, k)
            if tab == "Last scan" and not overlay.visible(amount, self.limits["minimum"], show_unknown):
                hidden += 1
                continue
            rows.append((k, base, amount))
        rows.sort(key=lambda r: {"#0": r[0].casefold(), "base": r[1].casefold(),
                                  "value": r[2] or 0}[self.order], reverse=self.desc)
        if self.order == "value":
            rows.sort(key=lambda r: r[2] is None)
        self.table.delete(*self.table.get_children())
        limit = self.limits["limit"]
        for i, (k, base, amount) in enumerate(rows):
            tags = ["odd"] if i % 2 else []
            if amount is None:
                tags.append("missing")
            elif amount >= limit:
                tags.append("gold")
            copies = f"  ×{self.last[k]}" if tab == "Last scan" and self.last[k] > 1 else ""
            self.table.insert("", "end", iid=k, image=self.thumbnail(k), text=ITEMS[k]["name"]+copies,
                              values=(base, market.display(amount)+"  "), tags=tags)
        count = f"{sum(r[2] is not None for r in rows)} of {len(rows)} priced"
        self.count.configure(text=count + (f"   ·   {hidden} hidden" if hidden else ""))
        self.describe()
        if not rows:
            empty = "Scan a Favours board first" if tab == "Last scan" and not self.last else "No matches"
            self.empty.configure(text="All matches hidden by your settings" if hidden else empty)
            self.empty.place(relx=.5, rely=.5, anchor="center")
        else:
            self.empty.place_forget()

    def describe(self):
        selected = self.table.selection()
        text = "Select an item for its price source."
        if selected and self.book:
            k = selected[0]
            quote = self.book["quotes"].get(k)
            if not quote:
                text = "No market quote for this item in the selected league."
            elif ITEMS[k]["kind"] == "Unique":
                count = f"{quote[1]:,} listings" if quote[1] is not None else "Stash estimate"
                text = count + "   ·   Ordinary base, rolls vary"
            else:
                text = "poe.ninja exchange   ·   Price for one item"
        self.detail.configure(text=text)

    def show_board(self, board):
        self.last = Counter(hit.key for hit in board.hits)
        self.tab = "Last scan"
        self.order, self.desc = "value", True
        self.search.set("")
        n = len(board.hits)
        if board.unread and self.show_unknown.get():
            self.note(f"{n} identified. " + overlay.review_message(board, self.book), overlay.CHECK)
        elif n:
            quoted = sum(overlay.price(self.book, hit.key) is not None for hit in board.hits)
            self.note(f"{n} identified  ·  {quoted} priced")
        else:
            self.note("No clear matches. Check the rewards in game.", GOLD)

    def paint(self, size, board, reason=None, live=False):
        return overlay.render(size, board, self.book, self.limits["limit"], self.show_list.get(),
                              self.shortcut.get(), reason, live=live, minimum=self.limits["minimum"],
                              mint=self.limits["mint"], show_unknown=self.show_unknown.get(),
                              interval=self.interval, rescan=self.rescan.get() if self.manual else None)

    def open_image(self):
        path = filedialog.askopenfilename(parent=self.root, title="Open a full PoE 2 screenshot",
                                           filetypes=[("Screenshots", "*.png *.jpg *.jpeg *.bmp *.webp")])
        if not path:
            return
        self.note("Reading screenshot…", VIOLET)

        def read():
            with Image.open(path) as source:
                if source.width * source.height > 42000000:
                    raise ValueError("Screenshot too large")
                image = source.convert("RGB")
            return image, vision.scan(vision.np.asarray(image)[:, :, ::-1], self.scanner.refs)

        run_worker(self.events, "image", read)

    def preview(self, image, board):
        if not board:
            self.note("Favours grid not found. Use an uncropped game screenshot.", GOLD)
            return
        self.show_board(board)
        result = Image.alpha_composite(image.convert("RGBA"), self.paint(image.size, board))
        result.thumbnail((round(self.root.winfo_screenwidth()*.9), round(self.root.winfo_screenheight()*.86)),
                         Image.Resampling.LANCZOS)
        window = tk.Toplevel(self.root)
        window.title("Ritual Lens   ·   Screenshot")
        window.photo = ImageTk.PhotoImage(result)
        tk.Label(window, image=window.photo, borderwidth=0).pack()
        window.bind("<Escape>", lambda _: window.destroy())

    def receive(self, kind, value, error):
        if kind == "prices":
            self.refreshing = False
            self.league_box.configure(state="readonly")
            self.refresh_button.configure(state="normal", text="Refresh prices")
            if error:
                self.note("Refresh failed. " + ("Kept saved prices." if self.book else "No saved quotes."), GOLD)
            else:
                self.book = value
                self.note(f"{len(ITEMS.keys() & value['quotes'].keys())} prices updated")
                self.update_stamp()
                self.fill()
        elif kind == "progress":
            self.note(value, VIOLET)
        elif kind == "leagues" and not error and value:
            self.league_box.configure(values=list(dict.fromkeys([*value, self.league.get()])))
        elif kind == "image":
            if error:
                self.note("Couldn’t open that screenshot.", GOLD)
            else:
                self.preview(*value)

    def check(self, manual=False):
        self.updater.start(manual)
        if self.updater.worker or manual or self.updater.has_update():
            self.updates_text.configure(text=self.updater.message())
        if not manual:
            self.root.after(60000, self.check)

    def tick(self):
        try:
            self.scanner.tick()
            if self.updater.poll():
                self.updates_text.configure(text=self.updater.message())
            while True:
                self.receive(*self.events.get_nowait())
        except Empty:
            pass
        except Exception as error:
            self.note(f"Scan error ({type(error).__name__}). Retrying…", GOLD)
        finally:
            self.root.after(32, self.tick)

    def exit(self):
        self.scanner.clear()
        self.save()
        self.root.destroy()
        if updates.ENABLED and not self.testing:
            updates.apply_on_close()
