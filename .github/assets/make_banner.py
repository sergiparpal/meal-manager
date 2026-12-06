"""Draw the README banner: banner-light.svg and banner-dark.svg, next to this script.

The text is drawn as outlines, shaped with HarfBuzz (kerning included) from
Inter's glyphs, so the banner looks the same everywhere: an SVG shown through
<img> cannot load a web font, and the system fonts it would fall back to differ
in width enough to spill text out of a chat bubble. The cost is that a word
cannot be changed by editing the SVG: change it here and run the script again.

Keep the chat true to "Your first dinner" in README.md: carbonara is the top
pick because of the parmesan, not because everything is there (the black
pepper is missing). When any text changes, update the banner's alt text in
README.md and the <desc> below to match.

Development only, like mypy and coverage: nothing in the plugin imports this.
It needs fontTools, uharfbuzz and the Inter 4.0 fonts. The committed banners
were drawn with fonttools 4.69.1, uharfbuzz 0.57.0 and Debian's fonts-inter
4.0+ds-1, and those redraw them byte for byte:

    python3 -m venv .venv
    .venv/bin/pip install fonttools==4.69.1 uharfbuzz==0.57.0
    .venv/bin/python .github/assets/make_banner.py

Inter comes from `apt install fonts-inter` on Debian and Ubuntu. Elsewhere, use
the OTF files of the Inter 4.0 release (https://github.com/rsms/inter) and pass
their folder with --fonts.

Usage: make_banner.py [--fonts DIR] [OUT_DIR]
"""
import argparse
import sys
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

DEFAULT_FONT_DIR = Path("/usr/share/fonts/opentype/inter")
W, H = 1280, 440
LEFT = 84
RIGHT_MARGIN = 60

EYEBROW = "HERMES AGENT PLUGIN"
TITLE = "Meal Manager"
TAGLINE = "What’s for dinner? Just ask."
SUB = ["It knows your fridge, your recipes", "and what you ate lately."]
CHAT = [
    ("user", ["What should I cook tonight?"]),
    ("bot", ["Spaghetti carbonara, since you", "even have the parmesan."]),
    ("user", ["Carbonara it is."]),
    ("bot", ["Enjoy! I’ve logged it. There are", "eggs left for about two more meals."]),
]

# Chat bubble metrics, in banner pixels.
BFS, LH, PADX, PADY, GAP, RADIUS, TAIL = 21, 29, 18, 12, 12, 20, 6
CARD_PAD, STAGGER = 24, 56

PALETTES = {
    "light": dict(
        bg="#FBF7F0", border=None, deco1="#F5E8D8", deco2="#E6EFE3",
        ink="#1E2B24", tagline="#2E6B4E", muted="#5D6A62", eyebrow="#B4431F",
        mark="#C64524", mark_fg="#FFFFFF",
        card="#FFFFFF", card_stroke="#ECE4D8", shadow="#5A3E28", shadow_opacity=0.10,
        user="#C64524", user_text="#FFFFFF", bot="#F2EDE5", bot_text="#22302A",
    ),
    "dark": dict(
        bg="#111916", border="#24312B", deco1="#1A2620", deco2="#1C2B23",
        ink="#F3EEE6", tagline="#8ED1A9", muted="#A7B3AB", eyebrow="#F0916C",
        mark="#C64524", mark_fg="#FFFFFF",
        card="#18231E", card_stroke="#2A3832", shadow="#000000", shadow_opacity=0.35,
        user="#C64524", user_text="#FFFFFF", bot="#243129", bot_text="#E9E4DC",
    ),
}


def num(v: float) -> str:
    return ("%.1f" % v).rstrip("0").rstrip(".")


class Face:
    """One font file: shapes text with HarfBuzz and draws each glyph once, as a <path> in <defs>."""

    def __init__(self, key: str, path: Path):
        self.key = key
        self.hb_font = hb.Font(hb.Face(hb.Blob(path.read_bytes())))
        self.upem = self.hb_font.face.upem
        tt = TTFont(path)
        self.glyph_set = tt.getGlyphSet()
        self.order = tt.getGlyphOrder()
        self.paths: dict[int, str] = {}
        self.cap = tt["OS/2"].sCapHeight / self.upem

    def shape(self, text: str, tracking: float = 0.0):
        """Glyph ids with x positions in font units, and the advance width in font units."""
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self.hb_font, buf, {"kern": True, "liga": True, "calt": True})
        x, out = 0.0, []
        infos, poss = buf.glyph_infos, buf.glyph_positions
        for i, (info, pos) in enumerate(zip(infos, poss, strict=True)):
            out.append((info.codepoint, x + pos.x_offset, pos.y_offset))
            x += pos.x_advance
            if i < len(infos) - 1:
                x += tracking * self.upem
        return out, x

    def width(self, text: str, size: float, tracking: float = 0.0) -> float:
        return self.shape(text, tracking)[1] * size / self.upem

    def outline(self, gid: int) -> str:
        if gid not in self.paths:
            pen = SVGPathPen(self.glyph_set, ntos=num)
            self.glyph_set[self.order[gid]].draw(pen)
            self.paths[gid] = pen.getCommands()
        return self.paths[gid]

    def run(self, text: str, x: float, y: float, size: float, fill: str,
            tracking: float = 0.0, anchor: str = "start") -> str:
        glyphs, adv = self.shape(text, tracking)
        s = size / self.upem
        if anchor == "end":
            x -= adv * s
        uses = []
        for gid, gx, gy in glyphs:
            if not self.outline(gid):
                continue  # a space
            y_attr = f' y="{num(gy)}"' if gy else ""
            uses.append(f'<use xlink:href="#{self.key}{gid}" x="{num(gx)}"{y_attr}/>')
        transform = f"translate({num(x)} {num(y)}) scale({s:.6f} {-s:.6f})"
        return f'<g fill="{fill}" transform="{transform}">' + "".join(uses) + "</g>"

    def defs(self) -> str:
        return "".join(f'<path id="{self.key}{gid}" d="{d}"/>'
                       for gid, d in sorted(self.paths.items()) if d)


def rrect(x: float, y: float, w: float, h: float,
          tl: float, tr: float, br: float, bl: float) -> str:
    """Rectangle path with one radius per corner, clockwise from the top left."""
    return (f"M{num(x + tl)} {num(y)}H{num(x + w - tr)}A{tr} {tr} 0 0 1 {num(x + w)} {num(y + tr)}"
            f"V{num(y + h - br)}A{br} {br} 0 0 1 {num(x + w - br)} {num(y + h)}"
            f"H{num(x + bl)}A{bl} {bl} 0 0 1 {num(x)} {num(y + h - bl)}"
            f"V{num(y + tl)}A{tl} {tl} 0 0 1 {num(x + tl)} {num(y)}Z")


def fit(face: Face, text: str, size: float, max_w: float, tracking: float = 0.0) -> float:
    while face.width(text, size, tracking) > max_w:
        size -= 0.5
    return size


def build(p: dict, font_dir: Path) -> str:
    title = Face("t", font_dir / "InterDisplay-ExtraBold.otf")
    tag = Face("g", font_dir / "InterDisplay-SemiBold.otf")
    body = Face("b", font_dir / "Inter-Regular.otf")
    medium = Face("m", font_dir / "Inter-Medium.otf")
    eyebrow = Face("e", font_dir / "Inter-SemiBold.otf")
    faces = [title, tag, body, medium, eyebrow]

    # Chat card, right-aligned and vertically centred.
    bubbles = []
    for who, lines in CHAT:
        face = medium if who == "user" else body
        bw = max(face.width(line, BFS) for line in lines) + 2 * PADX
        bh = len(lines) * LH + 2 * PADY
        bubbles.append((who, lines, face, bw, bh))
    inner_w = max(b[3] for b in bubbles) + STAGGER
    card_w = inner_w + 2 * CARD_PAD
    card_h = sum(b[4] for b in bubbles) + GAP * (len(bubbles) - 1) + 2 * CARD_PAD
    card_x, card_y = W - RIGHT_MARGIN - card_w, (H - card_h) / 2

    # Left column: mark + eyebrow, title, tagline, two lines of sub text.
    max_left = card_x - 64 - LEFT
    t_size = fit(title, TITLE, 86, max_left, -0.02)
    g_size = fit(tag, TAGLINE, 36, max_left, -0.01)
    s_size = 23
    mark = 52
    rows = {
        "mark_top": 0,
        "title": mark + 30 + title.cap * t_size,
    }
    rows["tagline"] = rows["title"] + 22 + tag.cap * g_size + 14
    rows["sub1"] = rows["tagline"] + 26 + body.cap * s_size + 6
    rows["sub2"] = rows["sub1"] + 33
    block_h = rows["sub2"] + 6
    y0 = (H - block_h) / 2

    out = []
    out.append('<svg xmlns="http://www.w3.org/2000/svg" '
               'xmlns:xlink="http://www.w3.org/1999/xlink" '
               f'width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
               'role="img" aria-labelledby="title desc">')
    out.append(f"<title id=\"title\">{TITLE}: {TAGLINE}</title>")
    out.append('<desc id="desc">A Hermes Agent plugin. In a chat, someone asks what to cook '
               'tonight, the assistant suggests spaghetti carbonara because the parmesan is in '
               'the fridge, logs the meal and says there are eggs left for about two more '
               'meals.</desc>')

    body_parts = []
    # Background, decoration clipped to the rounded banner.
    body_parts.append(f'<rect width="{W}" height="{H}" rx="28" fill="{p["bg"]}"/>')
    body_parts.append('<g clip-path="url(#round)">'
                      f'<circle cx="{num(card_x + card_w * 0.78)}" cy="34" r="215" '
                      f'fill="{p["deco2"]}"/>'
                      f'<circle cx="{num(card_x + 6)}" cy="{num(card_y + card_h + 4)}" r="92" '
                      f'fill="{p["deco1"]}"/></g>')
    if p["border"]:
        body_parts.append(f'<rect x="0.75" y="0.75" width="{W - 1.5}" height="{H - 1.5}" '
                          f'rx="27.25" fill="none" stroke="{p["border"]}" stroke-width="1.5"/>')

    # Mark: a steaming bowl.
    mx, my = LEFT, y0
    body_parts.append(
        f'<g transform="translate({num(mx)} {num(my)})">'
        f'<rect width="{mark}" height="{mark}" rx="14" fill="{p["mark"]}"/>'
        f'<path d="M11 25H41A15 15 0 0 1 11 25Z" fill="{p["mark_fg"]}"/>'
        f'<rect x="19.5" y="38.5" width="13" height="3.5" rx="1.75" fill="{p["mark_fg"]}"/>'
        f'<g fill="none" stroke="{p["mark_fg"]}" stroke-width="2.4" stroke-linecap="round">'
        '<path d="M19 20.5c-2.6-2.3 2.6-4.7 0-7.4"/><path d="M26 20.5c-2.6-2.3 2.6-4.7 0-7.4"/>'
        '<path d="M33 20.5c-2.6-2.3 2.6-4.7 0-7.4"/></g></g>')
    body_parts.append(eyebrow.run(EYEBROW, mx + mark + 16, my + mark / 2 + eyebrow.cap * 17 / 2,
                                  17, p["eyebrow"], tracking=0.14))
    body_parts.append(title.run(TITLE, LEFT - 3, y0 + rows["title"], t_size, p["ink"],
                                tracking=-0.02))
    body_parts.append(tag.run(TAGLINE, LEFT - 1, y0 + rows["tagline"], g_size, p["tagline"],
                              tracking=-0.01))
    body_parts.append(body.run(SUB[0], LEFT, y0 + rows["sub1"], s_size, p["muted"]))
    body_parts.append(body.run(SUB[1], LEFT, y0 + rows["sub2"], s_size, p["muted"]))

    # Card and bubbles.
    body_parts.append(f'<rect x="{num(card_x)}" y="{num(card_y)}" width="{num(card_w)}" '
                      f'height="{num(card_h)}" rx="22" fill="{p["card"]}" '
                      f'stroke="{p["card_stroke"]}" stroke-width="1.5" filter="url(#shadow)"/>')
    y = card_y + CARD_PAD
    left_in, right_in = card_x + CARD_PAD, card_x + card_w - CARD_PAD
    for who, lines, face, bw, bh in bubbles:
        user = who == "user"
        bx = right_in - bw if user else left_in
        corners = (RADIUS, RADIUS, TAIL, RADIUS) if user else (RADIUS, RADIUS, RADIUS, TAIL)
        fill = p["user" if user else "bot"]
        body_parts.append(f'<path d="{rrect(bx, y, bw, bh, *corners)}" fill="{fill}"/>')
        first = y + PADY + (LH + face.cap * BFS) / 2
        for i, line in enumerate(lines):
            body_parts.append(face.run(line, bx + PADX, first + i * LH, BFS,
                                       p["user_text" if user else "bot_text"]))
        y += bh + GAP

    out.append("<defs>"
               f'<clipPath id="round"><rect width="{W}" height="{H}" rx="28"/></clipPath>'
               '<filter id="shadow" x="-20%" y="-20%" width="140%" height="150%">'
               f'<feDropShadow dx="0" dy="12" stdDeviation="16" flood-color="{p["shadow"]}" '
               f'flood-opacity="{p["shadow_opacity"]}"/></filter>'
               + "".join(f.defs() for f in faces) + "</defs>")
    out.extend(body_parts)
    out.append("</svg>")
    print(f"  title {t_size}px, tagline {g_size}px, left column {max_left:.0f}px, "
          f"card {card_w:.0f}x{card_h:.0f} at x={card_x:.0f}", file=sys.stderr)
    return "\n".join(out) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Draw the README banner, light and dark.")
    parser.add_argument("out_dir", nargs="?", type=Path, default=Path(__file__).resolve().parent,
                        help="where to write the two SVG files (default: this script's folder)")
    parser.add_argument("--fonts", type=Path, default=DEFAULT_FONT_DIR,
                        help=f"folder with the Inter 4.0 OTF files (default: {DEFAULT_FONT_DIR})")
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for name, palette in PALETTES.items():
        svg = build(palette, args.fonts)
        target = args.out_dir / f"banner-{name}.svg"
        target.write_text(svg, encoding="utf-8")
        print(f"{target} {len(svg.encode()) / 1024:.1f} KiB", file=sys.stderr)


if __name__ == "__main__":
    main()
