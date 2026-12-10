"""Draw the README banner and the repository's social preview, next to this script.

The banner is banner-light.svg and banner-dark.svg, and GitHub shows the README
the one that matches the reader's theme. The social preview is
social-preview-light.png and social-preview-dark.png, the card shown where a
link to the repository is shared. GitHub takes a single image for it, uploaded
by hand under Settings, General, Social preview. Both come from the same words
and palettes; only the layout differs.

The text is drawn as outlines, shaped with HarfBuzz (kerning included) from
Inter's glyphs, so the banner looks the same everywhere: an SVG shown through
<img> cannot load a web font, and the system fonts it would fall back to differ
in width enough to spill text out of a chat bubble. The cost is that a word
cannot be changed by editing the SVG: change it here and run the script again.

Keep the chat true to "Your first dinner" in README.md: carbonara is the top
pick because of the parmesan, not because everything is there (the black
pepper is missing). The social preview's card is narrower, so NARROW_CHAT
wraps the same chat into shorter lines, and the script stops if the two differ
in a word. When any text changes, update the banner's alt text in README.md and
the <desc> below to match, and upload the social preview again.

Development only, like mypy and coverage: nothing in the plugin imports this.
It needs fontTools, uharfbuzz, resvg-py and the Inter 4.0 fonts. The committed
files were drawn with fonttools 4.69.1, uharfbuzz 0.57.0, resvg-py 0.5.0 and
Debian's fonts-inter 4.0+ds-1. Those redraw the banners byte for byte, and on
Linux x86-64 the social previews too:

    python3 -m venv .venv
    .venv/bin/pip install fonttools==4.69.1 uharfbuzz==0.57.0 resvg-py==0.5.0
    .venv/bin/python .github/assets/make_banner.py

Inter comes from `apt install fonts-inter` on Debian and Ubuntu. Elsewhere, use
the OTF files of the Inter 4.0 release (https://github.com/rsms/inter) and pass
their folder with --fonts.

Usage: make_banner.py [--fonts DIR] [OUT_DIR]
"""
import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import resvg_py
import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

DEFAULT_FONT_DIR = Path("/usr/share/fonts/opentype/inter")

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
NARROW_CHAT = [
    ("user", ["What should I cook tonight?"]),
    ("bot", ["Spaghetti carbonara, since", "you even have the parmesan."]),
    ("user", ["Carbonara it is."]),
    ("bot", ["Enjoy! I’ve logged it.", "There are eggs left for", "about two more meals."]),
]

# Chat bubble metrics at the banner's text size, in pixels; bigger chat text scales them.
BFS, LH, PADX, PADY, GAP, RADIUS, TAIL = 21, 29, 18, 12, 12, 20, 6
CARD_PAD = 24


@dataclass(frozen=True)
class Layout:
    """Where everything goes, in pixels. The banner is the reference: k scales the
    spacing of the text column, the mark and the decoration."""

    w: int
    h: int
    corner: int  # radius of the canvas's corners; 0 for a full-bleed card
    left: int  # x of the text column
    right: int  # margin to the right of the chat card
    title: float  # largest title size; it shrinks until it fits beside the card
    tagline: float  # largest tagline size, likewise
    k: float
    chat: list[tuple[str, list[str]]]
    bubble: float  # chat text size
    stagger: float  # room beside the widest bubble, so the turns sit on alternate sides


BANNER = Layout(w=1280, h=440, corner=28, left=84, right=60, title=86, tagline=36, k=1,
                chat=CHAT, bubble=21, stagger=56)
SOCIAL_PREVIEW = Layout(w=1280, h=640, corner=0, left=88, right=84, title=104, tagline=44,
                        k=1.16, chat=NARROW_CHAT, bubble=23, stagger=44)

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
    return (f"M{num(x + tl)} {num(y)}H{num(x + w - tr)}A{num(tr)} {num(tr)} 0 0 1 {num(x + w)} "
            f"{num(y + tr)}V{num(y + h - br)}A{num(br)} {num(br)} 0 0 1 {num(x + w - br)} "
            f"{num(y + h)}H{num(x + bl)}A{num(bl)} {num(bl)} 0 0 1 {num(x)} {num(y + h - bl)}"
            f"V{num(y + tl)}A{num(tl)} {num(tl)} 0 0 1 {num(x + tl)} {num(y)}Z")


def fit(face: Face, text: str, size: float, max_w: float, tracking: float = 0.0) -> float:
    while face.width(text, size, tracking) > max_w:
        size -= 0.5
    return size


def build(p: dict, layout: Layout, font_dir: Path) -> str:
    W, H, k = layout.w, layout.h, layout.k
    title = Face("t", font_dir / "InterDisplay-ExtraBold.otf")
    tag = Face("g", font_dir / "InterDisplay-SemiBold.otf")
    body = Face("b", font_dir / "Inter-Regular.otf")
    medium = Face("m", font_dir / "Inter-Medium.otf")
    eyebrow = Face("e", font_dir / "Inter-SemiBold.otf")
    faces = [title, tag, body, medium, eyebrow]

    # Chat card, right-aligned and vertically centred.
    bfs = layout.bubble
    c = bfs / BFS
    lh, padx, pady, gap, card_pad = LH * c, PADX * c, PADY * c, GAP * c, CARD_PAD * c
    bubbles = []
    for who, lines in layout.chat:
        face = medium if who == "user" else body
        bw = max(face.width(line, bfs) for line in lines) + 2 * padx
        bh = len(lines) * lh + 2 * pady
        bubbles.append((who, lines, face, bw, bh))
    inner_w = max(b[3] for b in bubbles) + layout.stagger
    card_w = inner_w + 2 * card_pad
    card_h = sum(b[4] for b in bubbles) + gap * (len(bubbles) - 1) + 2 * card_pad
    card_x, card_y = W - layout.right - card_w, (H - card_h) / 2

    # Left column: mark + eyebrow, title, tagline, two lines of sub text.
    left = layout.left
    max_left = card_x - 64 - left
    t_size = fit(title, TITLE, layout.title, max_left, -0.02)
    g_size = fit(tag, TAGLINE, layout.tagline, max_left, -0.01)
    s_size = 23 * k
    mark = 52 * k
    rows = {
        "mark_top": 0,
        "title": mark + 30 * k + title.cap * t_size,
    }
    rows["tagline"] = rows["title"] + 22 * k + tag.cap * g_size + 14 * k
    rows["sub1"] = rows["tagline"] + 26 * k + body.cap * s_size + 6 * k
    rows["sub2"] = rows["sub1"] + 33 * k
    block_h = rows["sub2"] + 6 * k
    y0 = (H - block_h) / 2

    corner = f' rx="{layout.corner}"' if layout.corner else ""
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
    # Background, decoration clipped to the canvas's corners.
    body_parts.append(f'<rect width="{W}" height="{H}"{corner} fill="{p["bg"]}"/>')
    body_parts.append('<g clip-path="url(#round)">'
                      f'<circle cx="{num(card_x + card_w * 0.78)}" cy="{num(34 * k)}" '
                      f'r="{num(215 * k)}" fill="{p["deco2"]}"/>'
                      f'<circle cx="{num(card_x + 6 * k)}" cy="{num(card_y + card_h + 4 * k)}" '
                      f'r="{num(92 * k)}" fill="{p["deco1"]}"/></g>')
    if p["border"] and layout.corner:
        body_parts.append(f'<rect x="0.75" y="0.75" width="{W - 1.5}" height="{H - 1.5}" '
                          f'rx="{layout.corner - 0.75:g}" fill="none" stroke="{p["border"]}" '
                          'stroke-width="1.5"/>')

    # Mark: a steaming bowl, drawn on a 52-pixel grid.
    mx, my = left, y0
    scale = f" scale({k:g})" if k != 1 else ""
    body_parts.append(
        f'<g transform="translate({num(mx)} {num(my)}){scale}">'
        f'<rect width="52" height="52" rx="14" fill="{p["mark"]}"/>'
        f'<path d="M11 25H41A15 15 0 0 1 11 25Z" fill="{p["mark_fg"]}"/>'
        f'<rect x="19.5" y="38.5" width="13" height="3.5" rx="1.75" fill="{p["mark_fg"]}"/>'
        f'<g fill="none" stroke="{p["mark_fg"]}" stroke-width="2.4" stroke-linecap="round">'
        '<path d="M19 20.5c-2.6-2.3 2.6-4.7 0-7.4"/><path d="M26 20.5c-2.6-2.3 2.6-4.7 0-7.4"/>'
        '<path d="M33 20.5c-2.6-2.3 2.6-4.7 0-7.4"/></g></g>')
    e_size = 17 * k
    body_parts.append(eyebrow.run(EYEBROW, mx + mark + 16 * k,
                                  my + mark / 2 + eyebrow.cap * e_size / 2,
                                  e_size, p["eyebrow"], tracking=0.14))
    body_parts.append(title.run(TITLE, left - 3, y0 + rows["title"], t_size, p["ink"],
                                tracking=-0.02))
    body_parts.append(tag.run(TAGLINE, left - 1, y0 + rows["tagline"], g_size, p["tagline"],
                              tracking=-0.01))
    body_parts.append(body.run(SUB[0], left, y0 + rows["sub1"], s_size, p["muted"]))
    body_parts.append(body.run(SUB[1], left, y0 + rows["sub2"], s_size, p["muted"]))

    # Card and bubbles.
    body_parts.append(f'<rect x="{num(card_x)}" y="{num(card_y)}" width="{num(card_w)}" '
                      f'height="{num(card_h)}" rx="{num(22 * c)}" fill="{p["card"]}" '
                      f'stroke="{p["card_stroke"]}" stroke-width="1.5" filter="url(#shadow)"/>')
    y = card_y + card_pad
    left_in, right_in = card_x + card_pad, card_x + card_w - card_pad
    radius, tail = RADIUS * c, TAIL * c
    for who, lines, face, bw, bh in bubbles:
        user = who == "user"
        bx = right_in - bw if user else left_in
        corners = (radius, radius, tail, radius) if user else (radius, radius, radius, tail)
        fill = p["user" if user else "bot"]
        body_parts.append(f'<path d="{rrect(bx, y, bw, bh, *corners)}" fill="{fill}"/>')
        first = y + pady + (lh + face.cap * bfs) / 2
        for i, line in enumerate(lines):
            body_parts.append(face.run(line, bx + padx, first + i * lh, bfs,
                                       p["user_text" if user else "bot_text"]))
        y += bh + gap

    out.append("<defs>"
               f'<clipPath id="round"><rect width="{W}" height="{H}"{corner}/></clipPath>'
               '<filter id="shadow" x="-20%" y="-20%" width="140%" height="150%">'
               f'<feDropShadow dx="0" dy="{num(12 * c)}" stdDeviation="{num(16 * c)}" '
               f'flood-color="{p["shadow"]}" flood-opacity="{p["shadow_opacity"]}"/></filter>'
               + "".join(f.defs() for f in faces) + "</defs>")
    out.extend(body_parts)
    out.append("</svg>")
    print(f"  {W}x{H}: title {t_size}px, tagline {g_size}px, left column {max_left:.0f}px, "
          f"card {card_w:.0f}x{card_h:.0f} at x={card_x:.0f}", file=sys.stderr)
    return "\n".join(out) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Draw the README banner and the social preview, light and dark.")
    parser.add_argument("out_dir", nargs="?", type=Path, default=Path(__file__).resolve().parent,
                        help="where to write the four files (default: this script's folder)")
    parser.add_argument("--fonts", type=Path, default=DEFAULT_FONT_DIR,
                        help=f"folder with the Inter 4.0 OTF files (default: {DEFAULT_FONT_DIR})")
    args = parser.parse_args()

    def said(chat: list[tuple[str, list[str]]]) -> list[tuple[str, str]]:
        return [(who, " ".join(lines)) for who, lines in chat]

    if said(NARROW_CHAT) != said(CHAT):
        sys.exit("NARROW_CHAT must say what CHAT says, only in shorter lines.")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for name, palette in PALETTES.items():
        svg = build(palette, BANNER, args.fonts)
        target = args.out_dir / f"banner-{name}.svg"
        target.write_text(svg, encoding="utf-8")
        print(f"{target} {len(svg.encode()) / 1024:.1f} KiB", file=sys.stderr)
        png = resvg_py.svg_to_bytes(svg_string=build(palette, SOCIAL_PREVIEW, args.fonts),
                                    skip_system_fonts=True)
        target = args.out_dir / f"social-preview-{name}.png"
        target.write_bytes(png)
        print(f"{target} {len(png) / 1024:.1f} KiB", file=sys.stderr)


if __name__ == "__main__":
    main()
