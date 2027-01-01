"""Draw the README banner and the repository's social preview, next to this script.

The banner is banner-light.svg and banner-dark.svg, and GitHub shows the README
the one that matches the reader's theme: the kitchen by day, or the same kitchen at
three in the morning. This script sets the words; banner_scene.py draws the kitchens,
around the head of the Hermes Agent girl in nous-girl.svg, whose license goes into
each banner too.

The social preview is social-preview-light.png and social-preview-dark.png, the card
shown where a link to the repository is shared. It has the banner's words and the same
two kitchens, drawn for a taller image that is mostly seen small. GitHub takes a single
image for it, uploaded by hand under Settings, General, Social preview.

The text is drawn as outlines, shaped with HarfBuzz (kerning included), so the banner
looks the same everywhere: an SVG shown through <img> cannot load a web font. The cost
is that a word cannot be changed by editing the SVG: change it here and run the script
again.

When the banner's words or its scene change, update its alt text in README.md and DESC
below to match. When the social preview changes, upload it again.

Development only, like mypy and coverage: nothing in the plugin imports this.
It needs fontTools, uharfbuzz, resvg-py, the Inter 4.0 fonts, and Shrikhand and Gochi
Hand from Google Fonts. CONTRIBUTING.md has the commands that install them all. The
committed files were drawn with fonttools 4.69.1, uharfbuzz 0.57.0, resvg-py 0.5.0 and
Debian's fonts-inter 4.0+ds-1. Those redraw the banners byte for byte, and on Linux
x86-64 the social previews too.

Usage: make_banner.py [--fonts DIR]... [OUT_DIR]
"""
import argparse
import re
import sys
from pathlib import Path

import banner_scene as scene
import resvg_py
import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
DEFAULT_FONT_DIRS = [Path("/usr/share/fonts/opentype/inter"), HERE.parents[1] / ".venv/fonts"]

EYEBROW = "HERMES AGENT PLUGIN"
TITLE = "Meal Manager"
TAGLINE = "What’s for dinner? Just ask."
SUB = ["It knows your fridge, your recipes", "and what you ate lately."]
DESC = {
    "light": "A Hermes Agent plugin. The girl of the Hermes Agent logo, in an apron that says "
             "MANAGER and slippers with little wings, reads Mom’s Recipes while the pot in front "
             "of her is on fire. Without looking, she takes a terrified egg out of the fridge. "
             "The calendar says pasta, pasta, pasta, NOT pasta.",
    "dark": "A Hermes Agent plugin. Seen from inside the fridge at three in the morning, the girl "
            "of the Hermes Agent logo, in a dressing gown, eats leftover pasta from the tub. The "
            "eggs, the milk and a calendar that says NOT pasta look on.",
}
# The words go on the left, and these are their colours over each kitchen.
PALETTES = {
    "light": dict(eyebrow=scene.GREEN, title=scene.RED, tagline=scene.INK, muted="#5F5445"),
    "dark": dict(eyebrow=scene.MINT, title=scene.YELLOW, tagline=scene.WHITE, muted="#B7C3CC"),
}
# Where the words start, the size of the title, and how much the smaller text is enlarged.
BANNER_WORDS = {"light": (56, 104, 97, 1), "dark": (70, 86, 86, 1)}
CARD_WORDS = {"light": (50, 156, 101, 1.13), "dark": (74, 104, 96, 1.13)}
FONT_FILES = {
    "display": "Shrikhand-Regular.ttf", "hand": "GochiHand-Regular.ttf", "black": "Inter-Black.otf",
    "tagline": "InterDisplay-Bold.otf", "body": "Inter-Regular.otf", "eyebrow": "Inter-SemiBold.otf",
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
        self.cap = getattr(tt["OS/2"], "sCapHeight", 0) / self.upem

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
        if anchor != "start":
            x -= adv * s * (0.5 if anchor == "middle" else 1)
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


def load(key: str, name: str, font_dirs: list[Path]) -> Face:
    for folder in font_dirs:
        if (folder / FONT_FILES[name]).is_file():
            return Face(key, folder / FONT_FILES[name])
    sys.exit(f"{FONT_FILES[name]} is not in {', '.join(map(str, font_dirs))}. "
             "CONTRIBUTING.md says where to get it.")


class Lettering:
    """The fonts of one image, each with the glyphs that image uses."""

    def __init__(self, font_dirs: list[Path]):
        self.faces = {name: load(key, name, font_dirs) for key, name in
                      (("s", "display"), ("h", "hand"), ("k", "black"), ("e", "eyebrow"),
                       ("g", "tagline"), ("b", "body"))}

    def write(self, face: str, text: str, x: float, y: float, size: float, fill: str,
              anchor: str = "start") -> str:
        return self.faces[face].run(text, x, y, size, fill, anchor=anchor)

    def words(self, theme: str, x: float, top: float, size: float, zoom: float) -> str:
        p, lead = PALETTES[theme], size * 0.93
        out = [self.faces["eyebrow"].run(f"A {EYEBROW}", x + 3, top, 17 * zoom, p["eyebrow"],
                                         tracking=0.14)]
        for i, word in enumerate(TITLE.split()):
            out.append(self.write("display", word, x, top + size * 0.98 + i * lead, size,
                                  p["title"]))
        y = top + size * 0.98 + lead + size * 0.57
        out.append(self.faces["tagline"].run(TAGLINE, x + 3, y, 31 * zoom, p["tagline"],
                                             tracking=-0.01))
        for i, text in enumerate(SUB):
            out.append(self.write("body", text, x + 3, y + (38 + i * 29) * zoom, 20.5 * zoom,
                                  p["muted"]))
        return "".join(out)

    def defs(self) -> str:
        return "".join(face.defs() for face in self.faces.values())


def opening(w: int, h: int) -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="{w}" height="{h}" viewBox="0 0 {w} {h}"')


def banner(theme: str, font_dirs: list[Path]) -> str:
    W, H = scene.W, scene.H
    text = Lettering(font_dirs)
    defs, kitchen = (scene.day if theme == "light" else scene.night)(text.write)
    words = text.words(theme, *BANNER_WORDS[theme])

    head = scene.HEAD_FILE.read_text(encoding="utf-8")
    credit = re.search(r"<!--.*?-->", head, re.S)
    if not credit:
        sys.exit(f"{scene.HEAD_FILE} has lost its license.")
    return "\n".join([
        opening(W, H) + ' role="img" aria-labelledby="title desc">',
        f'<title id="title">{TITLE}: {TAGLINE}</title>', f'<desc id="desc">{DESC[theme]}</desc>',
        credit.group(),
        f'<defs><clipPath id="round"><rect width="{W}" height="{H}" rx="28"/></clipPath>'
        + scene.head_defs() + defs + text.defs() + "</defs>",
        f'<g clip-path="url(#round)"><rect width="{W}" height="{H}" fill="{scene.PAPER}"/>'
        + kitchen + words + "</g>",
        "</svg>"]) + "\n"


def social_preview(theme: str, font_dirs: list[Path]) -> str:
    W, H = scene.W, scene.CARD_H
    text = Lettering(font_dirs)
    defs, kitchen = (scene.day_card if theme == "light" else scene.night_card)(text.write)
    words = text.words(theme, *CARD_WORDS[theme])
    return (opening(W, H) + "><defs>" + scene.head_defs() + defs + text.defs() + "</defs>"
            f'<rect width="{W}" height="{H}" fill="{scene.PAPER}"/>' + kitchen + words + "</svg>")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Draw the README banner and the social preview, light and dark.")
    parser.add_argument("out_dir", nargs="?", type=Path, default=HERE,
                        help="where to write the four files (default: this script's folder)")
    parser.add_argument("--fonts", type=Path, action="append", default=[], metavar="DIR",
                        help="folder to look for the fonts in, before "
                             f"{' and '.join(map(str, DEFAULT_FONT_DIRS))}; repeatable")
    args = parser.parse_args()
    font_dirs = args.fonts + DEFAULT_FONT_DIRS

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for theme in PALETTES:
        svg = banner(theme, font_dirs)
        target = args.out_dir / f"banner-{theme}.svg"
        target.write_text(svg, encoding="utf-8")
        print(f"{target} {len(svg.encode()) / 1024:.1f} KiB", file=sys.stderr)
        png = resvg_py.svg_to_bytes(svg_string=social_preview(theme, font_dirs),
                                    skip_system_fonts=True)
        target = args.out_dir / f"social-preview-{theme}.png"
        target.write_bytes(png)
        print(f"{target} {len(png) / 1024:.1f} KiB", file=sys.stderr)


if __name__ == "__main__":
    main()
