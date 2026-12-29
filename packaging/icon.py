"""Draw the eye and crescent for the Windows icon."""
import math
from PIL import Image, ImageDraw


def make_icon(path):
    art = Image.new("RGBA", (1024, 1024))
    pen = ImageDraw.Draw(art)
    ink, violet, gold = "#141222", "#bdaaef", "#ffcb79"
    pen.rounded_rectangle((24, 24, 1000, 1000), 242, fill=ink, outline="#494160", width=28)
    pen.ellipse((140, 140, 884, 884), fill="#27203c", outline="#625189", width=21)
    for i in range(8):
        a = i * math.pi / 4
        pen.line([(512+r*math.cos(a), 512+r*math.sin(a)) for r in (354, 427)], fill=gold, width=28)
    pen.polygon([(105, 512), (346, 307), (512, 258), (678, 307), (919, 512),
                 (678, 717), (512, 766), (346, 717)], fill=violet)
    pen.ellipse((305, 305, 719, 719), fill=ink)
    pen.ellipse((364, 364, 660, 660), fill=gold)
    pen.ellipse((460, 310, 674, 566), fill=ink)
    pen.polygon([(595, 308), (624, 392), (705, 421), (624, 450), (595, 534),
                 (566, 450), (485, 421), (566, 392)], fill="#fff3cc")
    art.save(path, format="ICO", sizes=[(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 128, 256)])
