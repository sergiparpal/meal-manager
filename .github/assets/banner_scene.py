"""The kitchen by day and at three in the morning, for the README banner and the social preview.

day() and night() are the banner's two themes; day_card() and night_card() are the same
two jokes for the social preview, which is taller and mostly seen the size of a phone,
so she is bigger and has fewer things around her. make_banner.py imports this and adds
the words on the left. All of it is drawn here as plain SVG, in the look of a recipe card printed in the seventies: a few flat
inks, dots instead of gradients, and colour that sits slightly off its line.

The girl is the one in the Hermes Agent logo. Her head is the official drawing,
unchanged (nous-girl.svg, next to this file, which carries its license), so her face
is the same whatever happens around her: that is the joke, and it is what keeps her
recognizable. Everything below her neck is drawn here.

What the props say has to stay true to the plugin. The calendar shows what was cooked
and what not to repeat, never a menu for the week, because the plugin does not plan
one. The milk is past its date and still in the fridge, because the plugin flags
expired food and leaves the decision to the user.
"""
import math
import re
from collections.abc import Callable
from pathlib import Path

INK, PAPER, WHITE = "#17140F", "#F8EFDD", "#FFFBF2"
RED, GREEN, MINT, YELLOW = "#D2452B", "#2E6B4E", "#A9CDB4", "#EDAE3C"
NIGHT, ROBE = "#1D2836", "#4F6F9F"

# write(face, text, x, y, size, fill, anchor) returns the text as outlines.
Write = Callable[..., str]


# --- Pen -------------------------------------------------------------------------------

def line(d: str, width: float = 4, color: str = INK, fill: str = "none") -> str:
    return (f'<path d="{d}" fill="{fill}" stroke="{color}" stroke-width="{width:g}" '
            'stroke-linejoin="round" stroke-linecap="round"/>')


def flat(d: str, fill: str, extra: str = "") -> str:
    return f'<path d="{d}" fill="{fill}"{extra}/>'


def printed(d: str, fill: str, width: float = 4, slip: float = 3) -> str:
    """A shape whose colour is printed slip pixels off its ink line."""
    return f'<g transform="translate({slip:g} {slip:g})">{flat(d, fill)}</g>' + line(d, width)


def limb(d: str, fill: str, width: float = 18, edge: float = 4) -> str:
    """A tube along d: an arm, a leg, a finger, a strand of spaghetti."""
    return line(d, width + 2 * edge) + line(d, width, fill)


def at(x: float, y: float, body: str, scale: float = 1, turn: float = 0) -> str:
    t = f"translate({x:g} {y:g})"
    t += f" rotate({turn:g})" if turn else ""
    t += f" scale({scale:g})" if scale != 1 else ""
    return f'<g transform="{t}">{body}</g>'


def dot(x: float, y: float, r: float, fill: str = INK) -> str:
    return f'<circle cx="{x:g}" cy="{y:g}" r="{r:g}" fill="{fill}"/>'


def dots(key: str, r: float, color: str, step: float = 11) -> str:
    """A halftone tint. Every tint of one step shares a grid, so two of them line up."""
    return (f'<pattern id="{key}" width="{step:g}" height="{step:g}" '
            'patternUnits="userSpaceOnUse" patternTransform="rotate(35)">'
            f'<circle cx="{step / 2:g}" cy="{step / 2:g}" r="{r:g}" fill="{color}"/></pattern>')


def glow(cx: float, cy: float, radius: float, step: float = 11, levels: int = 9) -> str:
    """Light, as a printer would do it: dots on one grid, smaller the further out they are."""
    sizes: dict[int, list[str]] = {}
    turn, n = math.radians(35), int(radius / step) + 1
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            far = math.hypot(i, j) * step / radius
            if far < 1:
                x = cx + step * (i * math.cos(turn) - j * math.sin(turn))
                y = cy + step * (i * math.sin(turn) + j * math.cos(turn))
                sizes.setdefault(int((1 - far) * levels), []).append(f"M{x:.0f} {y:.0f}h0")
    # A line of no length with round ends is a dot, and by far the shortest way to write one.
    return "".join(line("".join(where), 1.6 + 6.4 * level / (levels - 1), YELLOW)
                   for level, where in sorted(sizes.items()))


# --- The girl --------------------------------------------------------------------------

HEAD_FILE = Path(__file__).resolve().parent / "nous-girl.svg"
HEAD = 0.2  # the head's 1200-unit grid, in the pixels the body is drawn in
# On the head's grid, what is left of the official drawing once the body has its own
# shoulders: behind it, the hair down to its tips; in front, the face and most of the neck.
BEHIND = "M0 0H1200V1172H1012V1036H290V1190H0Z"
IN_FRONT = "M0 0H1200V1036H0Z"


def head_defs() -> str:
    found = dict(re.findall(r'<path id="(\w+)"[^>]*? d="([^"]+)"', HEAD_FILE.read_text("utf-8")))
    return (f'<path id="hair" d="{found["silhouette"]}"/><path id="face" d="{found["lines"]}"/>'
            f'<clipPath id="behind"><path d="{BEHIND}"/></clipPath>'
            f'<clipPath id="front"><path d="{IN_FRONT}"/></clipPath>')


def girl(body: str) -> str:
    """Hair, then the body over it, then the face: the order of the logo."""
    def drawing(part: str) -> str:
        return (f'<g transform="scale({HEAD})"><g clip-path="url(#{part})">'
                f'<use xlink:href="#face" fill="{WHITE}"/></g></g>')

    return (f'<use xlink:href="#hair" transform="scale({HEAD})" fill="{INK}"/>'
            + drawing("behind") + flat("M94 205L104 224L132 206Z", WHITE)  # the rest of the neck
            + body + drawing("front"))


def slipper() -> str:
    """A house slipper with the wings of Hermes's sandals."""
    wing = ("M0 0C5 -15 20 -25 37 -26C34 -20 31 -17 28 -16C32 -16 34 -14 33 -11"
            "C29 -8 25 -7 22 -7C25 -5 25 -2 22 0C15 5 6 5 0 0Z")
    return (printed("M-10 -14C-30 -15 -48 -4 -48 7L12 7C16 -3 13 -12 6 -14Z", YELLOW, 4, 2)
            + line("M-37 -4Q-30 -9 -22 -9", 3) + dot(-34, -11, 5, WHITE)
            + line("M-39 -11A5 5 0 1 1 -29 -11A5 5 0 1 1 -39 -11", 3)
            + at(3, -7, line(wing, 3, fill=WHITE) + line("M8 -5Q15 -12 24 -15", 2)))


def dress(write: Write) -> str:
    skirt = ("M92 206C74 214 78 250 84 268C74 300 60 330 50 350Q62 358 74 354Q88 363 102 358"
             "Q116 366 130 360Q144 366 158 358Q172 362 184 354Q196 357 207 349"
             "C196 326 180 296 172 268C180 246 184 214 164 206Q128 222 92 206Z")
    apron = ("M103 217L104 266C94 290 84 314 79 335Q86 342 94 338Q102 346 111 341Q120 349 129 343"
             "Q138 349 147 341Q156 346 163 338Q171 342 178 334C173 312 162 290 152 266L153 217"
             "Q128 230 103 217Z")
    legs = "".join(limb(d, WHITE) for d in ("M108 340L105 394", "M150 340L152 394"))
    socks = "".join(line(f"M{x} 377h18v14h-19Z", 3, fill=RED) for x in (97, 143))
    bow = printed("M174 266C186 252 200 254 200 264C200 274 186 276 174 270Z"
                  "M174 270C184 276 194 290 188 298C182 300 176 286 172 272Z", WHITE, 3, 0)
    return (legs + socks + at(105, 404, slipper()) + at(154, 404, slipper())
            + printed(skirt, RED) + bow + line(apron, 4, fill=WHITE)
            + line("M83 267Q128 280 173 267", 7)
            + write("black", "MANAGER", 129, 315, 13, RED, "middle")
            + line("M97 323Q129 330 161 323", 2.5, RED))


def robe() -> str:
    """The night outfit; only the top of it shows above the shelf."""
    top = "M88 206C62 216 58 300 58 330L198 330C198 300 194 216 168 206Q128 222 88 206Z"
    lapel = "M100 210L128 262L156 210"
    stars = "".join(at(x, y, flat("M0 -6L1.8 -1.8L6 0L1.8 1.8L0 6L-1.8 1.8L-6 0L-1.8 -1.8Z",
                                  YELLOW)) for x, y in ((84, 236), (100, 268), (172, 240)))
    return (printed(top, ROBE, 3) + flat("M94 206L128 258L162 206Q128 222 94 206Z", WHITE)
            + line("M94 206Q128 222 162 206", 3.5) + line(lapel, 11) + line(lapel, 6, WHITE)
            + stars)


def fingers(*paths: str, width: float = 7) -> str:
    return "".join(limb(d, WHITE, width, 3) for d in paths)


# --- Things in the kitchen -------------------------------------------------------------

def recipe_book(write: Write) -> str:
    """Open and seen from outside, so the title is on the cover to the right of the spine."""
    pages = "M-62 -9Q-34 -19 0 -6Q34 -19 62 -9L60 8H-60Z"
    cover = ("M0 0C-22 -11 -46 -12 -66 -4L-62 62C-42 54 -20 55 0 66"
             "C20 55 42 54 62 62L66 -4C46 -12 22 -11 0 0Z")
    notes = (line("M-44 -13L-43 -27L-32 -27L-33 -13", 3, fill=YELLOW)
             + line("M-24 -13L-24 -23L-13 -23L-14 -11", 3, fill=RED)
             + line("M28 -13L30 -26L41 -25L40 -13", 3, fill=MINT))
    stain = "M-45 20C-38 10 -22 12 -19 22C-14 30 -24 40 -34 38C-46 40 -52 28 -45 20Z"
    return (notes + line(pages, 3, fill=WHITE) + printed(cover, GREEN) + line("M0 0L0 66", 5)
            + flat(stain, RED) + dot(-15, 42, 3, RED) + dot(-48, 44, 2.4, RED)
            + at(33, 14, write("hand", "MOM’S", 0, 0, 18, WHITE, "middle")
                 + write("hand", "RECIPES", -1, 17, 15.5, WHITE, "middle"), turn=-3))


def egg(mood: str) -> str:
    shell = line("M0 -21C10 -21 16 -4 16 4C16 14 9 20 0 20"
                 "C-9 20 -16 14 -16 4C-16 -4 -10 -21 0 -21Z", 3.5, fill=WHITE)
    if mood == "panic":
        return (shell + line("M-10 -9L-5 -11M10 -9L5 -11", 2)
                + "".join(dot(x, -1, 4.2) + dot(x + 1, -2.2, 1.5, WHITE) for x in (-6, 6))
                + flat("M-4.5 13C-4.5 5 4.5 5 4.5 13Z", INK))
    look = -1.8 if mood == "left" else 1.8
    return (shell + "".join(dot(x + look, -1, 2.6) for x in (-6, 6))
            + line("M-9 -9L-4 -10.5M9 -9L4 -10.5", 1.8) + line("M-4 9Q0 5 4 9", 2.4))


def milk(write: Write) -> str:
    """Sweating: it is past its date, and the calendar next to it says so."""
    return (printed("M-24 -34L-15 -52L15 -52L24 -34L24 34L-24 34Z", MINT)
            + line("M-24 -34H24M-15 -52V-62H15V-52", 4)
            + flat("M-22 8H22V29H-22Z", WHITE) + line("M-24 8H24M-24 29H24", 2.5)
            + write("black", "EXP. TUE", 0, 22, 8.6, RED, "middle")
            + dot(-8, -20, 3) + dot(8, -20, 3) + line("M-15 -27L-8 -29M15 -27L8 -29", 2)
            + line("M-8 -7Q-4 -12 0 -7Q4 -2 8 -7", 3)
            + line("M29 -30Q36 -21 29 -17Q22 -21 29 -30Z", 2.5, fill="#7FB6D6"))


def lemon() -> str:
    return (printed("M-27 11A27 27 0 0 1 27 11Z", YELLOW, 4, 2)
            + line("M-19 11A19 19 0 0 1 19 11", 2.5, fill="#F8DA87")
            + line("M0 8V-6M-3 8L-13 -2M3 8L13 -2", 2.5))


def jar() -> str:
    return (printed("M-17 -18H17L22 -10V30H-22V-10Z", RED)
            + line("M-20 -30H20V-18H-20Z", 4, fill=WHITE)
            + line("M-14 -5V14", 3.5, WHITE) + line("M-4 6H16V20H-4Z", 2.5, fill=WHITE))


def tub(write: Write) -> str:
    """Leftovers. By day they sit in the fridge; by night they are found out."""
    return (printed("M-42 -8H42L35 32H-35Z", WHITE, 4, 2) + line("M-47 -18H47V-8H-47Z", 4, fill=RED)
            + write("hand", "pasta", 0, 20, 23, INK, "middle"))


def calendar(write: Write) -> str:
    page = "M0 0H190V176H0Z"
    out = (line("M6 6H196V182H6Z", 4, fill=WHITE) + line(page, 4, fill=WHITE)
           + line("M0 0H190V36H0Z", 4, fill=RED)
           + write("black", "DINNER", 95, 26.5, 23, WHITE, "middle")
           + "".join(line(f"M{x} -9V8", 6) for x in (28, 162)))
    for i, day_name in enumerate(("MON", "TUE", "WED")):
        y = 63 + i * 29
        out += (write("hand", day_name, 14, y, 21, INK) + write("hand", "pasta", 82, y, 26, INK)
                + line(f"M12 {y + 7}H178", 1.5))
    return (out + write("hand", "THU", 14, 155, 21, INK)
            + write("hand", "NOT pasta", 121, 156, 25, RED, "middle")
            + line("M70 136C104 124 184 128 182 150C180 171 82 175 64 156C56 145 72 134 96 131",
                   3, RED))


def stove() -> str:
    knobs = "".join(dot(x, 14, 5.5, RED) for x in (30, 58, 112, 140))
    return (printed("M0 0H170V126H0Z", WHITE, 5, 4) + line("M0 0H170V28H0Z", 5, fill=INK) + knobs
            + line("M76 14H94", 3, YELLOW) + line("M22 50H148V108H22Z", 4, fill=PAPER)
            + line("M40 62H130", 6) + line("M36 98L62 74M52 100L70 83", 2.5))


def burning_pot() -> str:
    outer = ("M-46 0C-64 -32 -38 -44 -40 -74C-24 -66 -20 -54 -19 -44C-14 -64 -10 -84 6 -106"
             "C10 -82 25 -72 23 -47C29 -52 33 -60 33 -72C52 -48 58 -22 45 0Z")
    inner = ("M-21 0C-31 -18 -15 -28 -13 -42C-3 -35 0 -30 2 -24"
             "C8 -30 9 -38 8 -44C23 -27 25 -10 18 0Z")
    pot = "M-58 0H58L51 50Q49 60 40 60H-40Q-49 60 -51 50Z"
    return (at(0, 4, printed(outer, YELLOW, 4) + flat(inner, RED))
            + line("M-59 9Q-79 7 -75 25M59 9Q79 7 75 25", 7) + line(pot, 4, fill=INK)
            + line("M-62 0H62", 9) + line("M-42 16L-38 42", 4, WHITE))


def fridge(write: Write) -> str:
    """Open towards us. One egg is missing from its shelf: girl() is holding it."""
    racks = "".join(line(f"M204 {a}L252 {b}V{b + 20}L204 {a + 17}Z", 3.5, fill=WHITE)
                    for a, b in ((92, 86), (196, 200), (296, 312)))
    bottle = line("M218 92V60L222 50V38H232V50L236 60V92Z", 3.5, fill=RED)
    out = (printed("M0 0Q0 -20 20 -20H170Q190 -20 190 0V352H0Z", MINT, 5, 4)
           + line("M16 2H174V336H16Z", 4, fill=WHITE) + flat("M16 2H174V336H16Z", "url(#tint)")
           + "".join(line(f"M16 {y}H174", 5) for y in (100, 206)))
    out += at(80, 5, line("M0 0H30V5Q30 11 24 11H6Q0 11 0 5Z", 3, fill=YELLOW))
    out += (at(68, 66, tub(write), 0.98) + at(144, 87, lemon(), 0.8) + at(140, 184, egg("left"))
            + at(56, 300, milk(write), 1.02) + at(132, 304, jar(), 1.02))
    out += printed("M190 -12L264 -34V376L190 350Z", MINT, 5, 4) + bottle + racks
    return out + line("M22 356V366M168 356V366", 10)


def wall_clock() -> str:
    marks = "".join(line(f"M{30 * math.sin(a):.1f} {-30 * math.cos(a):.1f}"
                         f"L{34 * math.sin(a):.1f} {-34 * math.cos(a):.1f}", 3)
                    for a in (i * math.tau / 12 for i in range(12)))
    return (dot(3, 3, 44, RED) + f'<circle r="42" fill="{WHITE}" stroke="{INK}" stroke-width="6"/>'
            + marks + line("M0 0V-25", 3.5) + line("M0 0H17", 5) + dot(0, 0, 4, RED))


def forkful() -> str:
    """Spaghetti wound round a fork, and two strands that got away."""
    strands = "".join(limb(d, YELLOW, 4.5, 2.2) for d in (
        "M-9 16C-12 30 -2 36 -7 50", "M6 16C10 28 0 34 5 44C7 49 12 48 12 44"))
    ball = ("M-20 0C-22 -14 -10 -20 0 -20C12 -20 22 -13 20 1C19 14 10 20 0 20C-12 20 -19 13 -20 0Z")
    turns = line("M-18 -6C-6 -13 8 -13 18 -5M-20 2C-8 -5 9 -5 20 3M-17 10C-7 3 8 4 17 11", 2.6)
    tines = "".join(limb(f"M{x} -16V-33", WHITE, 3, 2.5) for x in (-9, 0, 9))
    return tines + strands + line(ball, 3.5, fill=YELLOW) + turns


# --- The two scenes ----------------------------------------------------------------------

W, H, FLOOR = 1280, 520, 468


def checkers(y0: float, y1: float, x0: float, dark: str, light: str) -> str:
    """A tiled floor in two rows, seen at a slant."""
    out = flat(f"M{x0} {y0:g}H{W}V{y1:g}H{x0}Z", light)
    mid, cx, tiles = y0 + (y1 - y0) * 0.4, 900, ""
    for i in range(-14, 15):
        top, middle, bottom = (cx + i * 44, cx + i * 54, cx + i * 69)
        tiles += (f"M{top} {y0:g}h44L{middle + 54} {mid:g}h-54Z" if i % 2 else
                  f"M{middle} {mid:g}h54L{bottom + 69} {y1:g}h-69Z")
    return out + flat(tiles, dark) + line(f"M{x0} {y0:g}H{W}", 5)


def cooking(write: Write, x: float, y: float, scale: float = 1) -> str:
    """She reads, and takes an egg without looking."""
    arm = (limb("M170 226C196 240 214 254 262 262", WHITE)
           + limb("M168 225C178 229 188 236 196 243", RED, 25))
    held_egg = (at(287, 239, egg("panic"), 1.08)
                + fingers("M268 260C276 270 290 270 301 263", "M268 254C274 262 284 264 294 258",
                          "M266 252C262 242 266 236 272 233")
                + line("M316 220L324 212M322 236L333 233M300 212L303 201", 3.5, RED))
    reading = (limb("M88 226C74 250 58 268 32 274", WHITE)
               + limb("M90 224C82 233 77 239 70 246", RED, 25))
    book = (at(-16, 206, recipe_book(write), 1.12, -7)
            + fingers("M36 268C31 261 25 258 18 257", "M38 276C30 268 22 266 14 266",
                      "M38 283C30 277 23 275 16 276"))
    return at(x, y, girl(dress(write) + reading + arm), scale) + at(x, y, book + held_egg, scale)


def snacking(write: Write, x: float, y: float, scale: float) -> str:
    """She eats the leftover pasta from the tub."""
    fork_arm = (limb("M82 232C52 262 34 282 16 262C12 254 12 246 12 236", WHITE)
                + limb("M88 224C72 238 62 250 54 262", ROBE, 27))
    fork = (limb("M6 262L-2 172", WHITE, 4, 2.5) + at(-4, 158, forkful(), 1.0, -5)
            + fingers("M16 232C8 230 2 232 -2 236", "M17 241C8 239 2 241 -1 245",
                      "M17 250C10 249 5 250 1 254"))
    tub_arm = (limb("M176 230C210 258 200 288 172 278", WHITE)
               + limb("M168 224C184 238 194 252 196 268", ROBE, 27))
    tub_held = (at(122, 252, tub(write), 1.0, -4)
                + fingers("M176 262C171 259 166 259 161 260", "M178 271C171 268 165 268 159 270",
                          "M176 280C170 277 164 277 159 279"))
    return at(x, y, girl(robe() + tub_arm + fork_arm) + tub_held + fork, scale)


def day_defs(height: int, x0: int) -> str:
    return (dots("wall", 2.9, YELLOW) + dots("tint", 1.5, YELLOW)
            + f'<clipPath id="scene"><path d="M{x0} 0H{W}V{height}H{x0}Z"/></clipPath>')


def wallpaper(height: int, x0: int) -> str:
    wall = f"M{x0} 0H{W}V{height}H{x0}Z"
    return flat(wall, "#F6D592") + flat(wall, "url(#wall)")


def fridge_frame(height: int, shelf: int, lamp: int) -> str:
    """The fridge from its back, around whoever opened it, and the shelf in front of us."""
    wires = "".join(line(f"M{640 + i * 46} {shelf + 6}L{640 + i * 60} {height - 10}", 3.5)
                    for i in range(-14, 15))
    # The fridge's own walls frame the view; the door's rubber seal is the inner line.
    walls = f"M0 0H1280V{shelf}H0ZM40 34V{shelf}H1240V34Z"
    ceiling = at(lamp, 34, line("M0 0H74V12Q74 24 62 24H12Q0 24 0 12Z", 4, fill=YELLOW)
                 + line("M8 36L-2 48M37 38V54M66 36L76 48", 4, YELLOW))
    return (flat(walls, MINT, ' fill-rule="evenodd"')
            + flat(walls, "url(#frost)", ' fill-rule="evenodd"')
            + line(f"M40 {shelf}V34H1240V{shelf}M0 0L40 34M1280 0L1240 34", 5)
            + line(f"M50 {shelf}V44H1230V{shelf}", 3, WHITE) + ceiling
            + flat(f"M0 {shelf}H1280V{height}H0Z", MINT) + wires
            + line(f"M0 {shelf}H1280", 13) + line(f"M0 {shelf}H1280", 5, WHITE))


def day(write: Write) -> tuple[str, str]:
    """She cooks. The defs and the drawing, for the light theme."""
    scene = (wallpaper(FLOOR, 566) + checkers(FLOOR, H, 566, INK, WHITE)
             + at(596, 38, calendar(write), 0.88, -3)
             + at(592, FLOOR - 121, stove(), 0.92) + at(669, FLOOR - 174, burning_pot(), 0.84)
             + at(1022, FLOOR - 337, fridge(write), 0.92) + cooking(write, 784, 57))
    return day_defs(H, 566), f'<g clip-path="url(#scene)">{scene}</g>' + line(f"M566 0V{H}", 5)


def night(write: Write) -> tuple[str, str]:
    """Three in the morning, seen from the back of the fridge. For the dark theme."""
    shelf = 450
    row = shelf - 5
    scene = (flat(f"M0 0H1280V{H}H0Z", NIGHT) + glow(900, 236, 335)
             + at(1062, 72, calendar(write), 0.86, 4) + at(664, 156, wall_clock())
             + snacking(write, 752, 34, 1.42) + fridge_frame(H, shelf, 604)
             + at(94, row - 25, egg("right"), 1.25) + at(140, row - 25, egg("right"), 1.25)
             + at(226, row - 16, lemon(), 1.4) + at(348, row - 24, closed_book(write))
             + at(472, row - 45, jar(), 1.45) + at(564, row - 53, milk(write), 1.5))
    return dots("frost", 1.4, WHITE), scene


CARD_H, CARD_SPLIT = 640, 572  # the social preview is as wide as the banner, and taller


def day_card(write: Write) -> tuple[str, str]:
    """She cooks, with the burning pot nearer to us than to her: it has reached the book."""
    floor, top = 572, 494
    counter = (printed("M1146 510H1300V700H1146Z", GREEN, 5, 4)
               + line("M1134 498H1300V516H1134Z", 5, fill=WHITE)
               + line("M1168 538H1300V592H1168Z", 4) + dot(1236, 565, 6, YELLOW)
               + at(1172, 472, egg("left"), 1.25) + at(1236, 456, milk(write), 1.16))
    scene = (wallpaper(floor, CARD_SPLIT) + checkers(floor, CARD_H, CARD_SPLIT, INK, WHITE)
             + at(1092, 36, calendar(write), 0.84, 4) + cooking(write, 782, 10, 1.4)
             + at(CARD_SPLIT - 12, top, stove(), 1.3) + at(686, top - 68, burning_pot(), 1.16)
             + counter)
    return (day_defs(CARD_H, CARD_SPLIT), f'<g clip-path="url(#scene)">{scene}</g>'
            + line(f"M{CARD_SPLIT} 0V{CARD_H}", 6))


def night_card(write: Write) -> tuple[str, str]:
    """The same small hours, with the clock under the calendar."""
    shelf = 560
    row = shelf - 5
    scene = (flat(f"M0 0H1280V{CARD_H}H0Z", NIGHT) + glow(880, 290, 335)
             + at(1066, 78, calendar(write), 0.8, 4) + at(1150, 316, wall_clock(), 1.1)
             + snacking(write, 672, 46, 1.68) + fridge_frame(CARD_H, shelf, 560)
             + at(98, row - 29, egg("right"), 1.45) + at(152, row - 29, egg("right"), 1.45)
             + at(246, row - 18, lemon(), 1.55) + at(378, row - 27, closed_book(write), 1.15)
             + at(514, row - 50, jar(), 1.6))
    return dots("frost", 1.4, WHITE), scene


def closed_book(write: Write) -> str:
    """The recipe book, lying in the fridge, where whoever cooked last left it."""
    return (line("M-44 -22V-35H-32V-22", 3, fill=YELLOW) + line("M34 -22V-31H45V-22", 3, fill=RED)
            + line("M-68 -22H62Q69 -22 69 -15V15Q69 22 62 22H-68Q-75 0 -68 -22Z", 4, fill=GREEN)
            + line("M-61 -20V20M58 -20V20", 2.5, WHITE)
            + write("hand", "MOM’S RECIPES", -1, 6, 15.5, WHITE, "middle"))
