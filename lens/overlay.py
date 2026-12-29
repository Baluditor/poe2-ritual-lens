"""Click-through price badges, with an optional ranked price list."""
from datetime import datetime
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from . import SCAN_INTERVAL
from .market import display
from .vision import PITCH

GOLD = "#ffcf7e"
VIOLET = "#c8b7ff"
MINT = "#9ce5d2"
WHITE = "#f4f0ff"
QUIET = "#bab5d2"
CHECK = "#ff759d"
DARK = (19, 17, 33, 248)


@lru_cache(maxsize=60)
def font(height, bold):
    return ImageFont.truetype("segoeuib.ttf" if bold else "segoeui.ttf", max(height, 8))


def price(book, key):
    return book["quotes"].get(key, [None])[0] if book else None


def visible(value, minimum, show_unknown):
    return show_unknown if value is None else value >= minimum


def border(value, mint, gold):
    if value is None:
        return QUIET
    if value >= gold:
        return GOLD
    return MINT if value >= mint else None


def review_message(board, book):
    if not board.unread:
        return ""
    if board.possible_omens and len(board.unread) <= 5:
        likely = max(board.possible_omens, key=lambda k: price(book, k) or 0)
        return f"Check pink slots for {likely}"
    if len(board.unread) > 5:
        return "Move the pointer away from the pink slots."
    slots = "slot" if len(board.unread) == 1 else "slots"
    return f"Check {len(board.unread)} pink {slots} before rerolling."


def render(size, board, book, threshold=5, panel=True, hotkey="F4", message=None, *,
           live=False, minimum=0, mint=0, show_unknown=True, interval=SCAN_INTERVAL, rescan=None):
    image = Image.new("RGBA", size)
    draw = ImageDraw.Draw(image)
    scale = board.scale if board else size[1] / 720
    width, height = (k / scale for k in size)
    px = lambda n: round(n * scale)

    def box(x, y, w, h, fill, border=None, radius=4, line=1):
        draw.rounded_rectangle((px(x), px(y), px(x+w), px(y+h)), radius=px(radius),
                               fill=fill, outline=border, width=max(1, px(line)))

    def label(x, y, text, color=WHITE, fs=12, bold=False, anchor="lm", limit=0):
        face = font(px(fs), bold)
        if limit and draw.textlength(text, font=face) > px(limit):
            while len(text) > 1 and draw.textlength(text+"…", font=face) > px(limit):
                text = text[:-1]
            text += "…"
        draw.text((px(x), px(y)), text, font=face, anchor=anchor, fill=color)

    hits = [h for h in board.hits if visible(price(book, h.key), minimum, show_unknown)] if board else []
    unread = board.unread if board and show_unknown else ()
    if live:
        # Keep the badge in the same place across rerolls, even with no price labels.
        detail = ""
        if not hits and not unread:
            if not board:
                detail = message or "Waiting for Favours"
            elif message:
                detail = "Rescan for a clear view" if rescan else "Waiting for a clear view"
            elif not (board.hits or board.unread):
                detail = "No rewards detected" if rescan else "Waiting for rewards"
            elif board.unread or any(price(book, h.key) is None for h in board.hits):
                detail = "All rewards filtered out"
            else:
                count = len(board.hits)
                detail = f"{count} {'item' if count == 1 else 'items'} below {minimum:g}c"
        mid = width / 2
        half = 123 if rescan else 98
        left = mid-half
        box(left, 10, half*2, 49 if detail else 30, DARK, "#70628e", 8)
        box(left+8, 16, 30, 18, MINT, radius=5)
        label(left+23, 24.5, "ON", DARK, 11, True, "mm")
        label(left+46, 24.5, "Manual" if rescan else "Ritual Lens", WHITE, 13, True)
        controls = f"{rescan} rescan   ·   {hotkey} stop" if rescan else f"{hotkey} to stop"
        label(mid+half-11, 24.5, controls, VIOLET, 11, False, "rm")
        if detail:
            label(mid, 46, detail, GOLD if message else QUIET, 11, False, "mm", 181)
    elif not board or not (board.hits or board.unread):
        box(20, 62, min(width-40, 525), 45, DARK, VIOLET, 8)
        label(34, 84, message or "No clear matches.", VIOLET, 13, True, limit=min(width-68, 495))
    if not hits and not unread:
        return image
    warning = review_message(board, book) if unread else ""
    busy = len(unread) > 5
    for col, row in unread:
        x, y = board.x + col*PITCH, board.y + row*PITCH
        box(x+1, y+1, PITCH-3, PITCH-3, None, (255,117,157,150) if busy else CHECK, 3, 1)
        if busy:
            box(x+1, y+PITCH-6, 6, 5, CHECK, radius=2)
        else:
            box(x+1, y+PITCH-14, 14, 13, CHECK, radius=2)
            label(x+8, y+PITCH-8, "?", DARK, 11, True, "mm")
    hits.sort(key=lambda a: (-(price(book, a.key) or 0), a.row, a.col))
    for hit in hits:
        value = price(book, hit.key)
        outline = border(value, mint, threshold)
        bright = outline == GOLD
        tint = outline or WHITE
        x, y = board.position(hit)
        w, h = hit.w*PITCH, hit.h*PITCH
        if bright:
            box(x, y, w-1, h-1, None, (255, 195, 91, 120), 4, 3)
        if outline:
            box(x+1, y+1, w-3, h-3, None, outline, 3, 1)
        text = display(value, compact=True)
        fs = 10 if w == 1 else 12
        if draw.textlength(text, font=font(px(fs), True)) > px(w - 3):
            fs -= 1.5
        bw = min(w-1, max(23, draw.textlength(text, font=font(px(fs), True))/scale + 6))
        bh = 13 if w == 1 else 16
        box(x+(w-bw)/2, y+h-bh-1, bw, bh, tint if bright else DARK, radius=2)
        label(x+w/2, y+h-bh/2-1.6, text, DARK if bright else tint, fs, True, "mm")
    room_right = width - board.x - PITCH*12
    room_left = board.x
    pw = min(319, max(room_right, room_left)-28)
    if not panel or pw < 196:
        if warning or message:
            box(board.x, board.y + PITCH*10 + 3, 420, 22, DARK, CHECK)
            label(board.x+10, board.y + PITCH*10 + 13, message or warning, CHECK, 11, True, limit=400)
        return image
    x = board.x + PITCH*12 + 15 if room_right >= room_left else board.x - pw - 15
    shown = hits[:12]
    ph = 104 + len(shown)*24 + (24 if warning else 0)
    y = min(board.y, height-ph-12)
    box(x, y, pw, ph, DARK, "#70628e", 9)
    label(x+14, y+19, "RITUAL LENS", VIOLET, 13, True)
    label(x+pw-14, y+19, f"{hotkey}   Stop" if live else "Screenshot", WHITE, 11, anchor="rm")
    n = len(hits)
    caption = f"{n} shown" if n <= 12 else f"Top 12 of {n}"
    label(x+14, y+40, f"{caption}   ·   Chaos each   ·   Gold ≥ {threshold:g}c",
          GOLD, 11, True, limit=pw-24)
    if warning:
        box(x+6, y+53, pw-12, 22, (77, 29, 55, 252))
        label(x+14, y+64, warning, CHECK, 11, True, limit=pw-28)
    for i, hit in enumerate(shown):
        yy = y+65+i*24 + (24 if warning else 0)
        val = price(book, hit.key)
        tint = border(val, mint, threshold) or WHITE
        if i % 2 == 0:
            box(x+6, yy-11, pw-12, 22, (42, 37, 61, 242))
        amount = display(val)
        reserve = draw.textlength(amount, font=font(px(12), True))/scale
        label(x+14, yy, hit.key, WHITE, 12, limit=pw-38-reserve)
        label(x+pw-14, yy, amount, tint, 12, True, "rm")
    stamp = datetime.fromtimestamp(book["time"]).strftime("%d %b %H:%M") if book else "No prices"
    label(x+14, y+ph-32, "Check rolls and stacks before rerolling.", QUIET, 10.5, limit=pw-25)
    mode = f"Manual   ·   {rescan} rescan" if rescan else f"Auto   ·   {interval:g} s"
    if not live:
        mode = "Saved image"
    label(x+14, y+ph-14, message or f"{stamp}   ·   {mode}",
          GOLD if message else VIOLET, 10.5, limit=pw-25)
    return image
