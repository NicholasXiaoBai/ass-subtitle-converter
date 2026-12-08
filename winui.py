"""Light desktop surfaces for the Windows subtitle tool."""

import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageTk

BACKGROUND = "#EDF3F9"
NAV = "#E7EEF6"
PANEL = "#FAFCFE"
EDGE = "#D6E1EC"
INK = "#172B3D"
MUTED = "#506579"
ACCENT = "#176A94"
ACCENT_DARK = "#0E5276"
WASH = "#EDF7FB"
FONT = "Microsoft YaHei UI"


def rounded_box(canvas, x0, y0, x1, y1, radius=12, **options):
    radius = min(radius, (x1 - x0) / 2, (y1 - y0) / 2)
    return canvas.create_polygon(
        x0 + radius, y0, x1 - radius, y0, x1, y0, x1, y0 + radius,
        x1, y1 - radius, x1, y1, x1 - radius, y1, x0 + radius,
        y1, x0, y1, x0, y1 - radius, x0, y0 + radius, x0, y0,
        smooth=True, splinesteps=18, **options,
    )


class Card(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, bg=BACKGROUND, borderwidth=0, highlightthickness=0)
        self.body = tk.Frame(self, bg=PANEL)
        self.body_window = self.create_window(17, 13, anchor="nw", window=self.body)
        self.bind("<Configure>", self.draw)

    def draw(self, event):
        self.delete("card")
        if event.width < 34 or event.height < 26:
            return
        surface = rounded_box(self, 1, 1, event.width - 1, event.height - 1, 13,
                              fill=PANEL, outline=EDGE, width=1, tags="card")
        self.tag_lower(surface)
        self.itemconfigure(self.body_window, width=event.width - 34, height=event.height - 26)


def rounded_buttons(style):
    images = []

    def get_image(fill, outline):
        size = 26
        surface = Image.new("RGBA", (size * 2, size * 2))
        draw = ImageDraw.Draw(surface)
        draw.rounded_rectangle((1, 1, size * 2 - 2, size * 2 - 2), 13, fill, outline, width=2)
        return ImageTk.PhotoImage(surface.resize((size, size), Image.Resampling.LANCZOS))

    specs = (
        ("TButton", PANEL, EDGE, "#EAF4FC", "#F0F4F7"),
        ("Primary.TButton", ACCENT, ACCENT, ACCENT_DARK, "#C9DDE8"),
        ("Nav.TButton", NAV, NAV, "#F3F7FB", NAV),
        ("NavActive.TButton", "#D6E6F4", "#D6E6F4", "#D1E2F1", "#D6E6F4"),
    )
    for i, (name, fill, border, hover, disabled) in enumerate(specs):
        assets = [get_image(fill, border), get_image(hover, border), get_image(disabled, border), get_image(fill, ACCENT)]
        images.extend(assets)
        element = f"App.ButtonSurface{i}"
        style.element_create(
            element, "image", assets[0], ("disabled", assets[2]), ("focus", assets[3]),
            ("active", assets[1]), border=8, sticky="nswe",
        )
        style.layout(name, [
            (element, {"sticky": "nswe", "children": [
                ("Button.padding", {"sticky": "nswe", "children": [
                    ("Button.label", {"sticky": "nswe"})
                ]})
            ]})
        ])
    style.configure("Nav.TButton", padding=(10, 9), anchor="w")
    style.configure("NavActive.TButton", padding=(10, 9), anchor="w",
                    foreground="#0E577F", font=(FONT, 10, "bold"))
    return images


def caption_card(width, height, title, tint, angle):
    """Draw an original subtitle panel for the hero illustration."""
    card = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle((0, 0, width - 1, height - 1), 9, fill="#F8FDFF",
                           outline="#9ECFD8", width=2)
    draw.rounded_rectangle((2, 2, width - 3, 20), 8, fill=title)
    draw.rectangle((2, 13, width - 3, 20), fill=title)
    for x in (11, 18, 25):
        draw.ellipse((x, 9, x + 3, 12), fill="#E1F8FA")
    draw.rounded_rectangle((11, 31, width - 12, height - 11), 5, fill=tint)
    center = width // 2
    draw.rounded_rectangle((center - width // 5, height - 26, center + width // 5, height - 23),
                           2, fill="#467C8D")
    draw.rounded_rectangle((center - width // 7, height - 20, center + width // 7, height - 17),
                           2, fill="#81AAB6")
    return card.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)


class Hero(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, height=123, bg=BACKGROUND, highlightthickness=0)
        self.cards = (
            caption_card(122, 78, "#80B8C9", "#D5EDF2", 15),
            caption_card(144, 91, "#398DA9", "#CEE8EF", -10),
        )
        self.hero_image = None
        self.bind("<Configure>", self.draw)

    def draw(self, event):
        width, height = event.width, event.height
        if width < 20 or height < 20:
            return
        gradient = Image.linear_gradient("L").rotate(90).resize((width, height))
        art = ImageOps.colorize(gradient, "#D6F1F6", "#A2DDE6").convert("RGBA")
        accents = Image.new("RGBA", art.size)
        grid = ImageDraw.Draw(accents)
        for offset in range(width // 2, width + height, 24):
            grid.line((offset, 0, offset - height, height), fill=(241, 254, 255, 64))
        for y in range(12, height, 23):
            grid.line((width // 2, y, width, y), fill=(241, 254, 255, 72))
        art.alpha_composite(accents)
        for card, x, y in zip(self.cards, (width - 291, width - 179), (8, 14)):
            shadow = Image.new("RGBA", art.size)
            shade = Image.new("RGBA", card.size, (20, 99, 121, 75))
            shade.putalpha(card.getchannel("A").point(lambda value: round(value * 0.26)))
            shadow.alpha_composite(shade, (x + 4, y + 8))
            art.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(6)))
            art.alpha_composite(card, (x, y))
        mask = Image.new("L", art.size)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, height - 1), 14, fill=255)
        art.putalpha(mask)
        self.hero_image = ImageTk.PhotoImage(art)
        self.delete("all")
        self.create_image(0, 0, image=self.hero_image, anchor="nw")
        self.create_text(25, 46, anchor="w", text="字幕转换", fill="#143C4C", font=(FONT, 24, "bold"))
        self.create_text(27, 84, anchor="w", text="ASS / SSA  →  SUP 或 IDX / SUB",
                         fill="#285466", font=(FONT, 11))
