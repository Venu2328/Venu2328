#!/usr/bin/env python3
"""
Venu2328 profile — asset generator  ·  theme: "Sumi & Sakura"
=============================================================

Builds every animated SVG in ../assets from ONE content config and ONE design
system (ivory paper, ink-wash indigo, sun coral, sakura pink), so the whole
profile stays visually consistent and is easy to edit.

    pip install fonttools brotli pillow
    npm i @fontsource/dm-serif-display @fontsource/jost @fontsource/space-mono
    # convert the .woff2 files listed in FONT_FILES to .ttf, then:
    python3 tools/build_assets.py --fonts <folder with the .ttf files> --out assets

Fonts are subset to only the glyphs each SVG uses and embedded as base64 WOFF2,
because GitHub renders README images in a sandbox that blocks external fonts.
All fonts are SIL Open Font License; tech logos in icons.json are from
Simple Icons (CC0).

Every animation respects `prefers-reduced-motion`: the resting state of each
element is its final, fully visible state (decorative petals simply hide).
"""
from __future__ import annotations

import argparse
import base64
import html
import io
import json
import math
import random
from collections import defaultdict
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

# ─────────────────────────────────────────────────────────────── design tokens
# Sampled from the hero poster.
C = {
    "paper": "#F5EEE5",      # ivory washi
    "paper2": "#ECE3D6",
    "cream": "#FBF7F1",
    "ink": "#232A36",        # "Sreeram"
    "ink_deep": "#1C2330",
    "indigo": "#4E6586",     # "Venugopal"
    "indigo_deep": "#3E5272",
    "mist": "#9AA6BA",       # clouds / hoodie
    "mist_light": "#D5DCE6",
    "sun": "#DE7E6E",        # rising sun
    "sun_deep": "#B9523F",   # sun, darkened for small text on paper
    "sakura": "#F2B8B0",
    "sakura_soft": "#F7D5CF",
    "muted": "#646B7A",
    "muted_ink": "#A3ACBC",
    "rule": "#DCD3C6",
}
W = 1200          # every full-width asset is designed on a 1200-unit grid
R = 20            # corner radius shared by all panels

FONT_FILES = {
    "serif": "dm-serif-display-latin-400-normal.ttf",
    "serifi": "dm-serif-display-latin-400-italic.ttf",
    "jost": "jost-latin-400-normal.ttf",
    "jostm": "jost-latin-500-normal.ttf",
    "josts": "jost-latin-600-normal.ttf",
    "mono": "space-mono-latin-400-normal.ttf",
    "monob": "space-mono-latin-700-normal.ttf",
}

# ─────────────────────────────────────────────────────────────── content
TICKER_TOP = ["SREERAM VENUGOPAL", "FOUNDER", "RESEARCHER", "AUTHOR", "DEVELOPER",
              "PUDUCHERRY · INDIA"]
TICKER_BOTTOM = ["PHYSICS, REBUILT FROM SCRATCH", ("dream. build. repeat.", "serifi"),
                 "400+ INTERACTIVE SIMULATIONS", ("making things that matter", "serifi"),
                 "EST. 2023"]

HEADERS = [
    # file-id, index, title, kicker, note
    ("about", "01", "Hey, internet.", "ABOUT — THE PERSON BEHIND THE PIXELS", "hi, i'm sreeram"),
    ("work", "02", "Selected work.", "WORK — IDEAS OUT OF THE NOTES APP", "actually shipped"),
    ("research", "03", "Research desk.", "RESEARCH & WRITING — MORE THAN CODE", "nerd mode: on"),
    ("toolbox", "04", "The toolbox.", "STACK — ALWAYS LEARNING, ALWAYS SHIPPING", "wip forever"),
    ("signal", "05", "GitHub signal.", "LIVE — REAL ACTIVITY, NO MADE-UP NUMBERS", "touch grass? later"),
    ("connect", "06", "Okay, your turn.", "CONNECT — GOOD IDEAS ARE BETTER SHARED", "say hi"),
]

TERMINAL = [
    ("$", "whoami"),
    (">", "sreeram venugopal · founder @ sciphylabs · student · researcher"),
    ("$", "cat now_building.txt"),
    (">", "sciphylabs — 400+ interactive physics simulations, notes & PYQs"),
    (">", "  for class 11–12 · jee · neet · cuet · ap · sat"),
    ("$", "ls ./exploring"),
    (">", "ai-ml/  llm-apps/  scientific-computing/  software-architecture/"),
    ("$", "cat on_my_desk.txt"),
    (">", "physics masterbook (11 & 12) · the g.o.a.t. series   [writing]"),
    ("$", "./status --vibe"),
    (">", "dream. build. repeat."),
]

EXPLORING = ["ARTIFICIAL INTELLIGENCE", "MACHINE LEARNING", "LLM APPLICATIONS",
             "SCIENTIFIC COMPUTING", "INTERACTIVE SIMULATION", "SOFTWARE ARCHITECTURE",
             "DATA SCIENCE", "EDTECH"]

TOOLBOX = [
    ("01 / LANGUAGES", ["python", "typescript", "javascript"]),
    ("02 / FRONTEND", ["react", "nextjs", "html5", "css"]),
    ("03 / BACKEND", ["nodejs", "supabase"]),
    ("04 / SHIP IT", ["git", "github", "vercel"]),
]

BUTTONS = {
    # file-id: (label, variant)
    "sciphylabs": ("SCIPHYLABS", "sun"),
    "website": ("WEBSITE", "indigo"),
    "doi": ("ZENODO DOI", "paper"),
    "orcid": ("ORCID", "paper"),
    "linkedin": ("LINKEDIN", "indigo"),
    "x": ("X / TWITTER", "ink"),
    "youtube": ("YOUTUBE", "paper"),
    "medium": ("MEDIUM", "ink"),
    "email": ("EMAIL ME", "sun"),
}
NAV = [("about", "01", "ABOUT"), ("work", "02", "WORK"), ("research", "03", "RESEARCH"),
       ("toolbox", "04", "STACK"), ("signal", "05", "SIGNAL"), ("connect", "06", "CONNECT")]


# ─────────────────────────────────────────────────────────────── font engine
class Font:
    def __init__(self, path: Path):
        self.path = path
        self.tt = TTFont(path)
        self.upm = self.tt["head"].unitsPerEm
        self.cmap = self.tt.getBestCmap()
        self.hmtx = self.tt["hmtx"]
        self.cap = self.tt["OS/2"].sCapHeight / self.upm

    def width(self, text: str, size: float, ls: float = 0.0) -> float:
        total = 0
        for ch in text:
            g = self.cmap.get(ord(ch))
            if g is None:
                raise ValueError(f"glyph {ch!r} missing from {self.path.name}")
            total += self.hmtx[g][0]
        return total * size / self.upm + ls * max(len(text) - 1, 0)

    def woff2_b64(self, chars: set[str]) -> str:
        opts = subset.Options()
        opts.flavor = "woff2"
        opts.layout_features = ["kern", "liga", "calt"]
        opts.notdef_outline = True
        sub = subset.Subsetter(options=opts)
        font = TTFont(self.path)
        sub.populate(text="".join(sorted(chars | {" "})))
        sub.subset(font)
        buf = io.BytesIO()
        font.flavor = "woff2"
        font.save(buf)
        return base64.b64encode(buf.getvalue()).decode()


FONTS: dict[str, Font] = {}


def esc(s: str) -> str:
    return html.escape(s, quote=True)


# ─────────────────────────────────────────────────────────────── svg builder
BASE_CSS = """
.draw{stroke-dasharray:1;stroke-dashoffset:0;animation:draw 1.3s cubic-bezier(.6,0,.2,1) .4s backwards}
@keyframes draw{from{stroke-dashoffset:1}}
.rise{animation:rise .9s cubic-bezier(.2,.8,.2,1) backwards}
@keyframes rise{from{opacity:0;transform:translateY(16px)}}
.pop{transform-box:fill-box;transform-origin:center;animation:pop .6s cubic-bezier(.3,1.5,.5,1) backwards}
@keyframes pop{from{opacity:0;transform:scale(.7)}}
.tw{transform-box:fill-box;transform-origin:center;animation:tw 3.2s ease-in-out infinite}
@keyframes tw{0%,100%{opacity:.25;transform:scale(.7)}50%{opacity:1;transform:scale(1)}}
.spin{transform-box:fill-box;transform-origin:center;animation:spin 28s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
.breathe{transform-box:fill-box;transform-origin:center;animation:breathe 6s ease-in-out infinite}
@keyframes breathe{0%,100%{opacity:.55;transform:scale(.97)}50%{opacity:.9;transform:scale(1.03)}}
.petal{opacity:0}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}
"""


class SVG:
    def __init__(self, w: float, h: float, title: str):
        self.w, self.h, self.title = w, h, title
        self.defs: list[str] = []
        self.css: list[str] = [BASE_CSS]
        self.body: list[str] = []
        self.used: dict[str, set] = defaultdict(set)
        self._ids = 0

    def uid(self, p="u"):
        self._ids += 1
        return f"{p}{self._ids}"

    def text(self, x, y, s, font, size, fill, ls=0, anchor="start", cls="", style="", extra=""):
        self.used[font].update(s)
        a = [f'x="{x:.1f}"', f'y="{y:.1f}"', f'font-size="{size}"', f'fill="{fill}"',
             f'class="{("f-" + font + " " + cls).strip()}"']
        if ls:
            a.append(f'letter-spacing="{ls}"')
        if anchor != "start":
            a.append(f'text-anchor="{anchor}"')
        if style:
            a.append(f'style="{style}"')
        if extra:
            a.append(extra)
        return f'<text {" ".join(a)}>{esc(s)}</text>'

    def add(self, *parts: str):
        self.body.extend(parts)

    def render(self) -> str:
        font_css = []
        for key, chars in self.used.items():
            f = FONTS[key]
            font_css.append(
                f"@font-face{{font-family:'{key}';src:url(data:font/woff2;base64,{f.woff2_b64(chars)}) format('woff2')}}"
                f".f-{key}{{font-family:'{key}'}}"
            )
        style = "text{white-space:pre}" + "".join(font_css) + "".join(self.css)
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="{self.w:.0f}" height="{self.h:.0f}" viewBox="0 0 {self.w:.0f} {self.h:.0f}" '
            f'role="img" aria-label="{esc(self.title)}">'
            f"<title>{esc(self.title)}</title>"
            f"<style>{style}</style>"
            f"<defs>{''.join(self.defs)}</defs>"
            + "".join(self.body)
            + "</svg>"
        )


# ─────────────────────────────────────────────────────────────── motifs
PETAL_D = "M0 0C-6.2 -3.8 -5.6 -11 -1.6 -12.6L0 -10.4L1.6 -12.6C5.6 -11 6.2 -3.8 0 0Z"


def flower(svg: SVG, cx, cy, r, fill, center):
    """Five-petal sakura blossom."""
    s = r / 12.6
    petals_ = "".join(f'<path d="{PETAL_D}" transform="rotate({k * 72})"/>' for k in range(5))
    return (f'<g transform="translate({cx:.1f} {cy:.1f}) scale({s:.3f})" fill="{fill}">{petals_}'
            f'<circle r="2.6" fill="{center}"/></g>')


def petals(svg: SVG, n, area, drift, colors, seed, size=(.8, 1.4), dur=(9, 15)):
    """Drifting sakura petals. area=(x0,y0,x1,y1) spawn box; drift=(dx,dy) travel."""
    rnd = random.Random(seed)
    pid = svg.uid("pt")
    svg.defs.append(f'<path id="{pid}" d="{PETAL_D}"/>')
    out = []
    for _ in range(n):
        x0, y0 = rnd.uniform(area[0], area[2]), rnd.uniform(area[1], area[3])
        dx, dy = drift[0] * rnd.uniform(.7, 1.2), drift[1] * rnd.uniform(.8, 1.2)
        sc = rnd.uniform(*size)
        rot = rnd.choice([1, -1]) * rnd.uniform(240, 520)
        sway = rnd.uniform(18, 40)
        d = rnd.uniform(*dur)
        delay = -rnd.uniform(0, d)          # negative delay: petals are mid-flight on load
        k = svg.uid("pf")
        frames = []
        for p in (0, 25, 50, 75, 100):
            t = p / 100
            x = x0 + dx * t + math.sin(t * math.pi * 2) * sway
            y = y0 + dy * t
            op = 0 if p in (0, 100) else .9
            frames.append(f"{p}%{{transform:translate({x:.0f}px,{y:.0f}px) rotate({rot * t:.0f}deg) "
                          f"scale({sc:.2f});opacity:{op}}}")
        svg.css.append(f"@keyframes {k}{{{''.join(frames)}}}"
                       f".{k}{{animation:{k} {d:.1f}s linear {delay:.1f}s infinite}}")
        out.append(f'<use href="#{pid}" xlink:href="#{pid}" class="petal {k}" fill="{rnd.choice(colors)}"/>')
    return "".join(out)


def seigaiha(svg: SVG, x, y, w, h, r, stroke, bg, fade_c, fade_r, opacity=1.0, sw=1.3):
    """Japanese wave pattern, faded with a radial mask."""
    sid, mid, gid = svg.uid("sg"), svg.uid("sm"), svg.uid("sgg")
    rings = "".join(f'<circle r="{r * f:.1f}" fill="none" stroke="{stroke}" stroke-width="{sw}"/>'
                    for f in (.92, .68, .44, .2))
    svg.defs.append(f'<g id="{sid}"><circle r="{r}" fill="{bg}"/>{rings}</g>')
    svg.defs.append(
        f'<radialGradient id="{gid}" cx="{fade_c[0]}" cy="{fade_c[1]}" r="{fade_r}" gradientUnits="userSpaceOnUse">'
        f'<stop offset="0" stop-color="#fff"/><stop offset=".55" stop-color="#999"/>'
        f'<stop offset="1" stop-color="#000"/></radialGradient>'
        f'<mask id="{mid}"><rect x="{x}" y="{y}" width="{w}" height="{h}" fill="url(#{gid})"/></mask>')
    uses, row = [], 0
    cy = y - r
    while cy <= y + h + r:
        off = r if row % 2 else 0
        cx = x - r + off
        while cx <= x + w + r:
            uses.append(f'<use href="#{sid}" xlink:href="#{sid}" x="{cx:.0f}" y="{cy:.0f}"/>')
            cx += 2 * r
        cy += r / 2
        row += 1
    svg.defs.append(f'<clipPath id="{sid}c"><rect x="{x}" y="{y}" width="{w}" height="{h}"/></clipPath>')
    return (f'<g mask="url(#{mid})" clip-path="url(#{sid}c)" opacity="{opacity}">' + "".join(uses) + "</g>")


def sun_disc(svg: SVG, cx, cy, r, cls="breathe"):
    gid = svg.uid("sun")
    svg.defs.append(f'<radialGradient id="{gid}" cx=".42" cy=".38" r=".7">'
                    f'<stop offset="0" stop-color="#EE9A89"/><stop offset=".7" stop-color="{C["sun"]}"/>'
                    f'<stop offset="1" stop-color="#D27060"/></radialGradient>')
    glow = svg.uid("glow")
    svg.defs.append(f'<radialGradient id="{glow}"><stop offset=".6" stop-color="{C["sun"]}" stop-opacity=".35"/>'
                    f'<stop offset="1" stop-color="{C["sun"]}" stop-opacity="0"/></radialGradient>')
    return (f'<circle cx="{cx}" cy="{cy}" r="{r * 1.35:.0f}" fill="url(#{glow})" class="{cls}"/>'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="url(#{gid})"/>')


def enso(cx, cy, r, color, sw=7, delay=.3):
    """Zen brush circle that paints itself."""
    a0, sweep = math.radians(-110), math.radians(330)
    pts = []
    for i in range(41):
        t = i / 40
        a = a0 + sweep * t
        rr = r * (1 + .035 * math.sin(t * 9))
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d = f"M{pts[0][0]:.1f} {pts[0][1]:.1f}" + "".join(f"L{px:.1f} {py:.1f}" for px, py in pts[1:])
    thin = "".join(f"L{px + 3:.1f} {py - 2:.1f}" for px, py in pts[5:30])
    return (f'<path d="{d}" pathLength="1" class="draw" style="animation-delay:{delay}s" fill="none" '
            f'stroke="{color}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round" opacity=".88"/>'
            f'<path d="M{pts[4][0] + 3:.1f} {pts[4][1] - 2:.1f}{thin}" pathLength="1" class="draw" '
            f'style="animation-delay:{delay + .2}s" fill="none" stroke="{color}" stroke-width="{sw * .3:.1f}" '
            f'stroke-linecap="round" opacity=".45"/>')


def brush_line(x, y, w, color, sw=4, delay=.6):
    d = f"M{x:.1f} {y + 2:.1f}Q{x + w * .45:.1f} {y - 5:.1f} {x + w:.1f} {y:.1f}"
    return (f'<path d="{d}" pathLength="1" class="draw" style="animation-delay:{delay}s" fill="none" '
            f'stroke="{color}" stroke-width="{sw}" stroke-linecap="round" opacity=".9"/>')


def mountains(x0, x1, base, peaks, color, seed, opacity=1.0, rough=.18):
    """Ink-wash ridge from x0..x1; peaks = list of (x, height)."""
    rnd = random.Random(seed)
    pts = []
    for x in range(int(x0), int(x1) + 1, 12):
        h = 0
        for px, ph in peaks:
            h = max(h, ph * max(0, 1 - abs(x - px) / (ph * 2.3)))
        h *= 1 + rnd.uniform(-rough, rough) * .5
        h *= min(1, (x - x0) / 140, (x1 + 400 - x) / 140)   # taper into the base, no hard edge
        pts.append((x, base - h))
    d = f"M{x0} {base + 400}L{pts[0][0]} {pts[0][1]:.1f}"
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        d += f"Q{ax:.0f} {ay:.1f} {(ax + bx) / 2:.1f} {(ay + by) / 2:.1f}"
    d += f"L{x1} {pts[-1][1]:.1f}L{x1} {base + 400}Z"
    return f'<path d="{d}" fill="{color}" opacity="{opacity}"/>'


def hanko(svg: SVG, x, y, s, text="SV", rot=-4):
    """Vermilion name seal."""
    inner = svg.text(x + s / 2, y + s / 2 + FONTS["serif"].cap * s * .44 / 2, text, "serif", s * .44,
                     C["cream"], anchor="middle")
    return (f'<g transform="rotate({rot} {x + s / 2:.0f} {y + s / 2:.0f})">'
            f'<rect x="{x:.1f}" y="{y}" width="{s}" height="{s}" rx="{s * .12:.1f}" fill="{C["sun_deep"]}"/>'
            f'<rect x="{x + s * .08:.1f}" y="{y + s * .08:.1f}" width="{s * .84:.1f}" height="{s * .84:.1f}" '
            f'rx="{s * .08:.1f}" fill="none" stroke="{C["cream"]}" stroke-width="1.6" opacity=".8"/>{inner}</g>')


def arrow_out(x, y, s, stroke, sw=2.2):
    """↗ icon whose bounding box starts at (x, y-s)."""
    return (f'<path d="M{x:.1f} {y:.1f}L{x + s:.1f} {y - s:.1f}M{x + s * .32:.1f} {y - s:.1f}'
            f'H{x + s:.1f}V{y - s * .68:.1f}" fill="none" stroke="{stroke}" stroke-width="{sw}" '
            f'stroke-linecap="round" stroke-linejoin="round"/>')


def clip_round(svg: SVG, w, h, r=R):
    cid = svg.uid("c")
    svg.defs.append(f'<clipPath id="{cid}"><rect width="{w}" height="{h}" rx="{r}"/></clipPath>')
    return f'clip-path="url(#{cid})"'


def pill_button(svg, x, y, label, bg, fg, shadow, border=None, size=16, h=50, pad=26):
    f = FONTS["josts"]
    tw = f.width(label, size, 3)
    w = pad + tw + 14 + 14 + pad
    b = f' stroke="{border}" stroke-width="1.6"' if border else ""
    return ("".join([
        f'<rect x="{x + 5}" y="{y + 5}" width="{w:.1f}" height="{h}" rx="{h / 2}" fill="{shadow}"/>',
        f'<rect x="{x}" y="{y}" width="{w:.1f}" height="{h}" rx="{h / 2}" fill="{bg}"{b}/>',
        svg.text(x + pad, y + h / 2 + size * .36, label, "josts", size, fg, ls=3),
        arrow_out(x + pad + tw + 14, y + h / 2 + 7, 14, fg)]), w)


# ─────────────────────────────────────────────────────────────── ticker
def ticker_layer(svg: SVG, items, y0, h, fg, accent, flower_fill, direction, speed, size, tid):
    jost, serifi = FONTS["jostm"], FONTS["serifi"]
    gap, fr = 34, 9
    layout, x = [], 0.0
    for it in items:
        txt, kind = (it, "jostm") if isinstance(it, str) else it
        f = jost if kind == "jostm" else serifi
        fs = size if kind == "jostm" else size * 1.25
        ls = 5 if kind == "jostm" else 0
        layout.append((x, txt, kind, fs, ls))
        x += f.width(txt, fs, ls) + gap
        layout.append((x + fr, None, "flower", 0, 0))
        x += fr * 2 + gap
    period = x
    base = y0 + h / 2 + jost.cap * size / 2
    copies = math.ceil((W + period) / period) + 1
    parts = []
    for k in range(copies):
        off = k * period
        for lx, txt, kind, fs, ls in layout:
            if kind == "flower":
                parts.append(flower(svg, off + lx, y0 + h / 2, fr, flower_fill, fg))
            elif kind == "jostm":
                parts.append(svg.text(off + lx, base, txt, "jostm", fs, fg, ls=ls))
            else:
                parts.append(svg.text(off + lx, base + 1, txt, "serifi", fs, accent))
    dur = period / speed
    frm, to = ("0", f"-{period:.1f}") if direction == "left" else (f"-{period:.1f}", "0")
    svg.css.append(
        f".{tid}{{animation:{tid}k {dur:.2f}s linear infinite}}"
        f"@keyframes {tid}k{{from{{transform:translateX({frm}px)}}to{{transform:translateX({to}px)}}}}")
    return f'<g class="{tid}">{"".join(parts)}</g>'


# ─────────────────────────────────────────────────────────────── hero
def build_hero(poster: Path) -> str:
    th = 62
    from PIL import Image
    im = Image.open(poster).convert("RGB")
    pw, ph = im.size
    img_h = W * ph / pw
    im = im.resize((W, round(img_h)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=84, optimize=True, progressive=True)
    b64 = base64.b64encode(buf.getvalue()).decode()
    H = th * 2 + img_h
    svg = SVG(W, H, "Poster — Sreeram Venugopal. Founder, researcher, author, developer. "
                    "Making things that matter.")
    svg.defs.append(f'<clipPath id="tt"><rect width="{W}" height="{th}"/></clipPath>')
    svg.defs.append(f'<clipPath id="tb"><rect y="{th + img_h:.1f}" width="{W}" height="{th}"/></clipPath>')
    svg.defs.append(f'<clipPath id="pc"><rect y="{th}" width="{W}" height="{img_h:.1f}"/></clipPath>')
    svg.add(f'<rect width="{W}" height="{th}" fill="{C["ink"]}"/>')
    svg.add('<g clip-path="url(#tt)">' + ticker_layer(
        svg, TICKER_TOP, 0, th, C["cream"], C["sakura"], C["sakura"], "left", 38, 19, "tka") + "</g>")
    svg.add(f'<image x="0" y="{th}" width="{W}" height="{img_h:.1f}" preserveAspectRatio="none" '
            f'href="data:image/jpeg;base64,{b64}"/>')
    s = W / pw
    # petals falling from the cherry branch (top-right of the poster)
    svg.add('<g clip-path="url(#pc)">' + petals(
        svg, 16, (700 * s, th - 40, 1250 * s, th + 220 * s), (-520, 760),
        ["#F4B9B2", "#EFA39A", "#F8D3CD", "#E98F86"], seed=2328, size=(.9, 1.6), dur=(11, 18)) + "</g>")
    y0 = th + img_h
    svg.add(f'<rect y="{y0:.1f}" width="{W}" height="{th}" fill="{C["paper2"]}"/>')
    svg.add(f'<rect y="{y0:.1f}" width="{W}" height="1.5" fill="{C["indigo"]}" opacity=".35"/>')
    svg.add('<g clip-path="url(#tb)">' + ticker_layer(
        svg, TICKER_BOTTOM, y0, th, C["ink"], C["indigo"], C["sun"], "right", 32, 18, "tkb") + "</g>")
    return svg.render()


# ─────────────────────────────────────────────────────────────── section header
def build_header(idx, title, kicker, note) -> str:
    H = 190
    svg = SVG(W, H, f"{idx} — {title} {kicker.title()}")
    serif, serifi = FONTS["serif"], FONTS["serifi"]
    cp = clip_round(svg, W, H)
    svg.add(f'<g {cp}><rect width="{W}" height="{H}" fill="{C["paper"]}"/>')
    svg.add(seigaiha(svg, 720, 0, 480, H, 22, C["indigo"], C["paper"], (1200, 0), 470, .5))
    svg.add(sun_disc(svg, 1122, 54, 38))
    ex, ey, er = 98, 95, 56
    svg.add(enso(ex, ey, er, C["sun"], sw=7, delay=.2))
    isz = 56
    svg.add(svg.text(ex, ey + serifi.cap * isz / 2, idx, "serifi", isz, C["indigo"], anchor="middle",
                     cls="rise"))
    nx, tsize = 196, 68
    svg.add(svg.text(nx, 104, title, "serif", tsize, C["ink"], cls="rise", style="animation-delay:.1s"))
    tw = serif.width(title, tsize)
    svg.add(brush_line(nx + 2, 122, min(tw * .5, 300), C["sun"], sw=4.5, delay=.7))
    svg.add(svg.text(nx + 2, 156, kicker, "jostm", 14.5, C["muted"], ls=4.2, cls="rise",
                     style="animation-delay:.25s"))
    msize = 30
    mw = serifi.width(note, msize)
    mx = max(1050 - mw, nx + tw + 50)
    svg.add(f'<g transform="rotate(-5 {mx + mw / 2:.0f} 70)">'
            + svg.text(mx, 78, note, "serifi", msize, C["sun_deep"], cls="pop", style="animation-delay:1s")
            + "</g>")
    ax = mx + mw * .4
    svg.add(f'<path d="M{ax:.0f} 100 C{ax - 8:.0f} 134 {ax - 46:.0f} 146 {ax - 86:.0f} 140" pathLength="1" '
            f'class="draw" style="animation-delay:1.3s;animation-duration:.7s" fill="none" '
            f'stroke="{C["indigo"]}" stroke-width="2.6" stroke-linecap="round"/>')
    svg.add(f'<path d="M{ax - 73:.0f} 129 L{ax - 87:.0f} 140 L{ax - 72:.0f} 150" pathLength="1" class="draw" '
            f'style="animation-delay:1.85s;animation-duration:.3s" fill="none" stroke="{C["indigo"]}" '
            f'stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>')
    svg.add(petals(svg, 3, (900, -30, 1200, 40), (-420, 260), [C["sakura"], "#EFA39A"],
                   seed=int(idx) * 37, size=(.8, 1.2), dur=(10, 14)))
    svg.add("</g>")
    return svg.render()


# ─────────────────────────────────────────────────────────────── terminal
def build_terminal() -> str:
    fs, lh, pad = 22, 40, 56
    mono = FONTS["mono"]
    cw = mono.width("M", fs)
    top = 112
    H = top + lh * (len(TERMINAL) + 1) + 34
    bg = C["ink_deep"]
    svg = SVG(W, H, "Terminal: whoami — Sreeram Venugopal, founder of SciPhyLabs. "
                    + " ".join(t for _, t in TERMINAL))
    svg.add(f'<rect width="{W}" height="{H}" rx="{R}" fill="{bg}"/>')
    svg.add(f'<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="{R}" fill="none" '
            f'stroke="{C["indigo"]}" stroke-opacity=".8" stroke-width="2"/>')
    for i, col in enumerate([C["sun"], C["sakura"], C["mist"]]):
        svg.add(f'<circle cx="{pad + i * 28}" cy="46" r="8" fill="{col}"/>')
    svg.add(svg.text(W / 2, 52, "sreeram@sciphylabs: ~/lab", "jostm", 17, C["muted_ink"], ls=1.5,
                     anchor="middle"))
    svg.add(flower(svg, W - pad - 8, 46, 9, C["sakura"], bg))
    svg.add(f'<rect x="0" y="80" width="{W}" height="1.5" fill="{C["mist"]}" opacity=".18"/>')
    svg.defs.append(f'<clipPath id="tc"><rect x="20" y="84" width="{W - 40}" height="{H - 100}"/></clipPath>')
    svg.css.append(".cv{animation-fill-mode:backwards}.car{opacity:0;animation-fill-mode:none}"
                   "@keyframes caretOn{0%,100%{opacity:1}}@keyframes blink{50%{opacity:0}}")
    t, body = 0.5, []
    rows = TERMINAL + [("$", "")]
    for i, (kind, txt) in enumerate(rows):
        y, x = top + i * lh, pad
        if kind == "$":
            body.append(svg.text(x, y, "$", "monob", fs, C["sun"]))
            if txt:
                body.append(svg.text(x + cw * 2, y, txt, "monob", fs, C["cream"]))
        else:
            body.append(svg.text(x, y, "›", "mono", fs, C["muted_ink"]))
            col = C["sakura"] if i == len(rows) - 2 else C["mist_light"]
            body.append(svg.text(x + cw * 2, y, txt, "mono", fs, col))
        tx, n = x + cw * 2, len(txt)
        if i == len(rows) - 1:
            body.append(f'<rect x="{tx:.1f}" y="{y - fs * .78:.1f}" width="{cw * .9:.1f}" '
                        f'height="{fs * .98:.1f}" fill="{C["sun"]}" style="animation:blink 1.05s steps(1) infinite"/>')
        if kind == "$" and n:
            dur, dist, kf = n * 0.042, n * cw, f"ty{i}"
            svg.css.append(f"@keyframes {kf}{{from{{transform:translateX(0)}}to{{transform:translateX({dist:.1f}px)}}}}")
            body.append(
                f'<g class="cv" style="animation-timing-function:steps({n},end);transform:translateX({dist:.1f}px);'
                f'animation-name:{kf};animation-duration:{dur:.2f}s;animation-delay:{t:.2f}s">'
                f'<rect x="{tx - 2:.1f}" y="{y - lh * .74:.1f}" width="{W}" height="{lh}" fill="{bg}"/>'
                f'<rect x="{tx:.1f}" y="{y - fs * .78:.1f}" width="{cw * .9:.1f}" height="{fs * .98:.1f}" '
                f'fill="{C["sun"]}" class="car" style="animation-name:caretOn;animation-duration:{dur:.2f}s;'
                f'animation-delay:{t:.2f}s"/></g>')
            body.append(f'<rect x="{x - 4:.1f}" y="{y - lh * .74:.1f}" width="{cw * 2:.1f}" height="{lh}" '
                        f'fill="{bg}" style="opacity:0;animation:hide{i} .01s {t - .3:.2f}s backwards"/>')
            svg.css.append(f"@keyframes hide{i}{{from{{opacity:1}}to{{opacity:0}}}}")
            t += dur + 0.28
        else:
            body.append(f'<rect x="{x - 4:.1f}" y="{y - lh * .74:.1f}" width="{W}" height="{lh}" '
                        f'fill="{bg}" style="opacity:0;animation:hide{i} .01s {t:.2f}s backwards"/>')
            svg.css.append(f"@keyframes hide{i}{{from{{opacity:1}}to{{opacity:0}}}}")
            t += 0.12 if kind == ">" else 0.3
            if kind == ">" and i + 1 < len(rows) and rows[i + 1][0] == "$":
                t += 0.32
    svg.add('<g clip-path="url(#tc)">' + "".join(body) + "</g>")
    return svg.render()


# ─────────────────────────────────────────────────────────────── cards
def build_feature() -> str:
    H = 480
    svg = SVG(W, H, "SciPhyLabs — Physics, rebuilt from scratch. 400+ interactive simulations, notes, "
                    "formulas and PYQs for Class 11–12, JEE, NEET, CUET, AP and SAT. Visit sciphylabs.com")
    serif = FONTS["serif"]
    bg = C["indigo"]
    cp = clip_round(svg, W, H)
    svg.add(f'<g {cp}><rect width="{W}" height="{H}" fill="{bg}"/>')
    svg.add(seigaiha(svg, 560, 0, 640, H, 26, C["cream"], bg, (1200, 480), 640, .22, sw=1.4))
    svg.add(svg.text(56, 70, "001 · FEATURED · FOUNDER · EST. 2023", "jostm", 15, C["cream"], ls=4.5,
                     cls="rise", style="opacity:.8"))
    tsize = 124
    svg.add(svg.text(50, 206, "SciPhyLabs", "serif", tsize, C["cream"], cls="rise", style="animation-delay:.1s"))
    tw = serif.width("SciPhyLabs", tsize)
    svg.add(svg.text(56, 266, "Physics, rebuilt from scratch.", "serifi", 40, C["sakura"], cls="rise",
                     style="animation-delay:.2s"))
    for j, line in enumerate(["400+ interactive simulations, chapter notes, formulas & PYQs",
                              "for Class 11–12, JEE, NEET, CUET, AP & SAT — built for schools."]):
        svg.add(svg.text(58, 322 + j * 32, line, "jost", 22, C["cream"], cls="rise",
                         style=f"opacity:.9;animation-delay:{.3 + j * .08:.2f}s"))
    btn, _ = pill_button(svg, 58, 392, "VISIT SCIPHYLABS.COM", C["paper"], C["ink"], C["sun"])
    svg.add(f'<g class="rise" style="animation-delay:.45s">{btn}</g>')
    ax, ay = max(930, 50 + tw + 250), 210
    svg.add(sun_disc(svg, ax, ay, 132))
    rx, ry = 176, 58
    for k, ang in enumerate([0, 60, -60]):
        pid = f"o{k}"
        d = f"M{ax - rx} {ay}a{rx} {ry} 0 1 0 {2 * rx} 0a{rx} {ry} 0 1 0 {-2 * rx} 0"
        svg.add(f'<g transform="rotate({ang} {ax} {ay})">'
                f'<path id="{pid}" d="{d}" fill="none" stroke="{C["cream"]}" stroke-opacity=".75" stroke-width="2"/>'
                f'<circle r="7" fill="{C["cream"]}"><animateMotion dur="{4.6 + k * 1.3:.1f}s" '
                f'repeatCount="indefinite" begin="{-k * 1.1:.1f}s"><mpath href="#{pid}" xlink:href="#{pid}"/>'
                f'</animateMotion></circle></g>')
    svg.add(f'<circle cx="{ax}" cy="{ay}" r="22" fill="{C["cream"]}"/>'
            f'<circle cx="{ax}" cy="{ay}" r="10" fill="{C["indigo"]}"/>')
    sx, sy, sr = 1098, 400, 50
    stamp = "EST · 2023 · PUDUCHERRY · INDIA · "
    svg.defs.append(f'<path id="sp" d="M{sx - sr + 10} {sy}a{sr - 10} {sr - 10} 0 1 1 {2 * (sr - 10)} 0'
                    f'a{sr - 10} {sr - 10} 0 1 1 {-2 * (sr - 10)} 0"/>')
    circ = 2 * math.pi * (sr - 10)
    svg.used["josts"].update(stamp)
    svg.add(f'<circle cx="{sx}" cy="{sy}" r="{sr + 6}" fill="{C["sun_deep"]}"/>'
            f'<g class="spin" style="animation-duration:20s"><circle cx="{sx}" cy="{sy}" r="{sr + 6}" fill="none"/>'
            f'<text class="f-josts" font-size="11.5" fill="{C["cream"]}">'
            f'<textPath href="#sp" xlink:href="#sp" textLength="{circ - 2:.1f}" lengthAdjust="spacing">'
            f'{esc(stamp)}</textPath></text></g>' + flower(svg, sx, sy, 14, C["cream"], C["sun_deep"]))
    svg.add(petals(svg, 6, (700, -40, 1200, 120), (-480, 560), [C["sakura"], C["sakura_soft"]],
                   seed=11, size=(.9, 1.4), dur=(10, 15)))
    svg.add("</g>")
    return svg.render()


def build_repo_card(num, name, desc_lines, chip, dark) -> str:
    w, H = 590, 330
    bg, fg = (C["ink"], C["cream"]) if dark else (C["paper"], C["ink"])
    sub = C["muted_ink"] if dark else C["muted"]
    accent = C["sakura"] if dark else C["sun_deep"]
    svg = SVG(w, H, f"Repository {name}: {' '.join(desc_lines)} View source on GitHub")
    serif = FONTS["serif"]
    cp = clip_round(svg, w, H)
    svg.add(f'<g {cp}><rect width="{w}" height="{H}" fill="{bg}"/>')
    if not dark:
        svg.add(seigaiha(svg, 300, 160, 290, 170, 18, C["indigo"], bg, (590, 330), 300, .35))
    svg.add(svg.text(w + 24, H + 60, num, "serifi", 300, "none", anchor="end",
                     extra=f'stroke="{C["mist"] if dark else C["indigo"]}" stroke-width="1.6" opacity=".35"'))
    svg.add(svg.text(38, 62, f"{num} · REPOSITORY", "jostm", 14, sub, ls=4))
    tsize = 50 if serif.width(name, 50) < w - 76 else 42
    svg.add(svg.text(36, 132, name, "serif", tsize, fg, cls="rise"))
    for j, line in enumerate(desc_lines):
        svg.add(svg.text(38, 180 + j * 30, line, "jost", 20, fg, style="opacity:.85"))
    jost = FONTS["jostm"]
    cwid = jost.width(chip, 12.5, 3) + 30 + (16 if dark else 0)
    svg.add(f'<rect x="38" y="262" width="{cwid:.0f}" height="32" rx="16" fill="none" stroke="{fg}" '
            f'stroke-opacity=".45" stroke-width="1.4"/>')
    cx = 53
    if dark:
        svg.add(f'<circle cx="{cx + 2}" cy="278" r="5" fill="#3178C6"/>')
        cx += 16
    svg.add(svg.text(cx, 282.5, chip, "jostm", 12.5, fg, ls=3))
    lw = FONTS["josts"].width("VIEW SOURCE", 15, 3)
    svg.add(svg.text(w - 38 - 24 - lw, 284, "VIEW SOURCE", "josts", 15, accent, ls=3))
    svg.add(arrow_out(w - 38 - 13, 286, 13, accent))
    svg.add(flower(svg, w - 46, 52, 11, C["sakura"], fg if dark else C["sun_deep"]))
    svg.add("</g>")
    if dark:
        svg.add(f'<rect x="1" y="1" width="{w - 2}" height="{H - 2}" rx="{R}" fill="none" '
                f'stroke="{C["indigo"]}" stroke-opacity=".9" stroke-width="2"/>')
    return svg.render()


def build_research() -> str:
    H = 410
    svg = SVG(W, H, "White paper (preprint, Sept 2026): Where Virtual Laboratories Cannot Reach. "
                    "Finding: at least 537,486 Indian schools cannot run a cloud-connected virtual "
                    "science lab. UDISE+ 2024–25 data.")
    cp = clip_round(svg, W, H)
    svg.add(f'<g {cp}><rect width="{W}" height="{H}" fill="{C["paper"]}"/>')
    for y in range(92, H, 40):
        svg.add(f'<rect x="0" y="{y}" width="{W}" height="1.2" fill="{C["mist_light"]}"/>')
    svg.add(f'<rect x="92" y="0" width="1.6" height="{H}" fill="{C["sun"]}" opacity=".7"/>')
    for y in (90, 205, 320):
        svg.add(f'<circle cx="46" cy="{y}" r="13" fill="{C["paper2"]}" stroke="{C["rule"]}" stroke-width="1.5"/>')
    svg.add(svg.text(122, 66, "WHITE PAPER · PREPRINT · SEPT 2026", "jostm", 14.5, C["sun_deep"], ls=4.5))
    svg.add(svg.text(120, 142, "Where Virtual Laboratories", "serifi", 52, C["ink"], cls="rise"))
    svg.add(svg.text(120, 200, "Cannot Reach.", "serifi", 52, C["indigo"], cls="rise", style="animation-delay:.1s"))
    for j, line in enumerate(["Which Indian schools can actually run a cloud-connected",
                              "virtual science lab? A nationwide look at UDISE+ 2024–25 data."]):
        svg.add(svg.text(122, 252 + j * 30, line, "jost", 20.5, C["ink"], style="opacity:.85"))
    btn, _ = pill_button(svg, 122, 322, "READ THE PAPER (PDF)", C["ink"], C["cream"], C["sakura"],
                         size=15, h=46)
    svg.add(btn)
    px = 826
    svg.add(f'<rect x="{px + 7}" y="103" width="320" height="250" rx="16" fill="{C["mist_light"]}"/>')
    svg.add(f'<rect x="{px}" y="96" width="320" height="250" rx="16" fill="{C["cream"]}" '
            f'stroke="{C["indigo"]}" stroke-width="1.6"/>')
    svg.add(svg.text(px + 28, 140, "AT LEAST", "jostm", 13.5, C["muted"], ls=4))
    svg.add(svg.text(px + 24, 222, "537,486", "serif", 82, C["sun_deep"], cls="pop", style="animation-delay:.4s"))
    svg.add(brush_line(px + 28, 240, 220, C["sun"], sw=3.5, delay=.9))
    for j, line in enumerate(["INDIAN SCHOOLS CAN'T RUN A", "CLOUD-CONNECTED", "VIRTUAL SCIENCE LAB"]):
        svg.add(svg.text(px + 28, 276 + j * 22, line, "josts", 13.5, C["ink"], ls=2.2))
    svg.add(f'<g transform="rotate(-5 1010 66)">'
            + svg.text(890, 72, "the gap is real.", "serifi", 30, C["indigo"], cls="pop",
                       style="animation-delay:1s") + "</g>")
    svg.add("</g>")
    return svg.render()


def build_exploring() -> str:
    f = FONTS["josts"]
    fs, h, gx, gy = 16, 50, 16, 20
    styles = [(C["indigo"], C["cream"], None), (C["paper"], C["ink"], C["indigo"]),
              (C["sakura_soft"], C["ink"], None)]
    rots = [-2, 1.5, -1, 2, -1.5, 1, -2, 1.5]
    rows, row, x = [], [], 0
    for lab in EXPLORING:
        w = f.width(lab, fs, 2.6) + 50
        if x + w > W - 40 and row:
            rows.append((row, x - gx))
            row, x = [], 0
        row.append((lab, w))
        x += w + gx
    rows.append((row, x - gx))
    H = len(rows) * (h + gy) + 24
    svg = SVG(W, H, "Currently exploring: " + ", ".join(EXPLORING))
    k = 0
    for r, (items, rw) in enumerate(rows):
        x = (W - rw) / 2
        y = 16 + r * (h + gy)
        for lab, w in items:
            bg, fg, border = styles[k % 3]
            cx, cy = x + w / 2, y + h / 2
            b = f' stroke="{border}" stroke-width="1.6"' if border else ""
            svg.add(f'<g transform="rotate({rots[k % len(rots)]} {cx:.0f} {cy:.0f})"><g class="pop" '
                    f'style="animation-delay:{.1 + k * .09:.2f}s">'
                    f'<rect x="{x + 4:.1f}" y="{y + 4}" width="{w:.1f}" height="{h}" rx="{h / 2}" fill="{C["mist"]}" opacity=".55"/>'
                    f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{h}" rx="{h / 2}" fill="{bg}"{b}/>'
                    + svg.text(x + 25, y + h / 2 + fs * .36, lab, "josts", fs, fg, ls=2.6)
                    + "</g></g>")
            x += w + gx
            k += 1
    return svg.render()


def build_toolbox(icons: dict) -> str:
    tile, gap, colgap = 72, 18, 36
    widths = [len(t) * tile + (len(t) - 1) * gap for _, t in TOOLBOX]
    total = sum(widths) + colgap * (len(TOOLBOX) - 1)
    x0 = (W - total) / 2
    H = 226
    svg = SVG(W, H, "Toolbox: " + ", ".join(icons[k]["title"] for _, t in TOOLBOX for k in t))
    cp = clip_round(svg, W, H)
    svg.add(f'<g {cp}><rect width="{W}" height="{H}" fill="{C["paper"]}"/>')
    svg.add(seigaiha(svg, 0, 60, 380, H - 60, 20, C["indigo"], C["paper"], (0, H), 380, .35))
    x, k = x0, 0
    for (label, tools), cw in zip(TOOLBOX, widths):
        svg.add(svg.text(x, 50, label, "josts", 13.5, C["sun_deep"], ls=2.8))
        svg.add(f'<rect x="{x}" y="60" width="30" height="2.5" rx="1" fill="{C["ink"]}"/>')
        for j, key in enumerate(tools):
            tx, ty = x + j * (tile + gap), 80
            ic = icons[key]
            svg.add(f'<g class="pop" style="animation-delay:{.15 + k * .07:.2f}s">'
                    f'<rect x="{tx + 4}" y="{ty + 4}" width="{tile}" height="{tile}" rx="18" fill="{C["sakura"]}"/>'
                    f'<rect x="{tx}" y="{ty}" width="{tile}" height="{tile}" rx="18" fill="{C["indigo"]}"/>'
                    f'<path d="{ic["path"]}" fill="{C["cream"]}" transform="translate({tx + (tile - 34) / 2} '
                    f'{ty + (tile - 34) / 2}) scale({34 / 24})"/></g>')
            svg.add(svg.text(tx + tile / 2, ty + tile + 32, ic["title"].upper(), "jostm", 12, C["muted"],
                             ls=.6, anchor="middle"))
            k += 1
        x += cw + colgap
        if x < x0 + total:
            svg.add(f'<rect x="{x - colgap / 2 - .75:.1f}" y="40" width="1.5" height="{H - 80}" '
                    f'fill="{C["indigo"]}" opacity=".15"/>')
    svg.add(flower(svg, W - 36, 36, 11, C["sakura"], C["sun_deep"]))
    svg.add("</g>")
    return svg.render()


def build_footer() -> str:
    H = 470
    svg = SVG(W, H, "Make things that matter. — Sreeram Venugopal, Venu2328, Puducherry, India.")
    cp = clip_round(svg, W, H)
    svg.defs.append(f'<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">'
                    f'<stop offset="0" stop-color="{C["ink_deep"]}"/><stop offset="1" stop-color="#34445F"/>'
                    f'</linearGradient>')
    svg.add(f'<g {cp}><rect width="{W}" height="{H}" fill="url(#sky)"/>')
    rnd = random.Random(2328)
    stars = []
    for _ in range(60):
        x, y = rnd.uniform(10, W - 10), rnd.uniform(10, 300)
        r = rnd.choice([.8, 1, 1.2, 1.5, 1.8])
        stars.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r}" fill="{C["cream"]}" class="tw" '
                     f'style="animation-delay:{rnd.uniform(0, 3):.2f}s;animation-duration:{rnd.uniform(2.4, 5):.1f}s"/>')
    svg.add("".join(stars))
    svg.add(sun_disc(svg, 960, 300, 118))
    svg.add(mountains(520, 1200, H + 8, [(740, 200), (910, 268), (1120, 222)], "#7D8BA6", 1, .5))
    svg.add(mountains(560, 1200, H + 8, [(820, 150), (1010, 196), (1180, 140)], "#55678A", 2, .85))
    svg.add(mountains(500, 1200, H + 8, [(720, 74), (890, 112), (1090, 86)], "#2A364D", 3, 1))
    svg.add(svg.text(52, 172, "Make things", "serif", 108, C["cream"], cls="rise"))
    svg.add(svg.text(52, 282, "that matter.", "serifi", 108, C["sakura"], cls="rise", style="animation-delay:.15s"))
    svg.add(svg.text(58, 346, "— Sreeram", "serifi", 34, C["cream"], cls="pop", style="animation-delay:.9s"))
    svg.add(hanko(svg, 58 + FONTS["serifi"].width("— Sreeram", 34) + 18, 312, 44, "SV", rot=-6))
    svg.add(f'<rect x="52" y="384" width="440" height="1.2" fill="{C["cream"]}" opacity=".18"/>')
    svg.add(svg.text(52, 422, "VENU2328 · PUDUCHERRY, INDIA · © 2026", "jostm", 13.5, C["muted_ink"], ls=4))
    svg.add(petals(svg, 8, (900, -30, 1250, 80), (-700, 520), [C["sakura"], C["sakura_soft"], "#EFA39A"],
                   seed=7, size=(.9, 1.5), dur=(12, 18)))
    svg.add("</g>")
    svg.add(f'<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="{R}" fill="none" '
            f'stroke="{C["indigo"]}" stroke-opacity=".8" stroke-width="2"/>')
    return svg.render()


def build_button(label, variant) -> str:
    f = FONTS["josts"]
    fs, h, pad = 15.5, 54, 24
    tw = f.width(label, fs, 3)
    w = pad + tw + 12 + 13 + pad
    bg, fg, border = {"indigo": (C["indigo"], C["cream"], None),
                      "ink": (C["ink"], C["cream"], "#46506A"),
                      "paper": (C["paper"], C["ink"], C["indigo"]),
                      "sun": (C["sun_deep"], C["cream"], None)}[variant]
    svg = SVG(w + 6, h + 6, label.title())
    svg.css = []
    b = f' stroke="{border}" stroke-width="1.6"' if border else ""
    svg.add(f'<rect x="5" y="5" width="{w:.1f}" height="{h}" rx="{h / 2}" fill="{C["mist"]}" opacity=".6"/>')
    svg.add(f'<rect x="1" y="1" width="{w - 2:.1f}" height="{h - 2}" rx="{(h - 2) / 2}" fill="{bg}"{b}/>')
    svg.add(svg.text(pad, h / 2 + fs * .36, label, "josts", fs, fg, ls=3))
    svg.add(arrow_out(pad + tw + 12, h / 2 + 6.5, 13, fg))
    return svg.render()


def build_nav(idx, label) -> str:
    h, pad = 42, 18
    serifi, josts = FONTS["serifi"], FONTS["josts"]
    iw = serifi.width(idx, 18)
    lw = josts.width(label, 13.5, 2.8)
    w = pad + iw + 10 + lw + pad
    svg = SVG(w, h, f"{idx} {label}")
    svg.css = []
    svg.add(f'<rect x="1" y="1" width="{w - 2:.1f}" height="{h - 2}" rx="{(h - 2) / 2}" fill="{C["paper"]}" '
            f'stroke="{C["indigo"]}" stroke-width="1.4"/>')
    svg.add(svg.text(pad, h / 2 + 6, idx, "serifi", 18, C["sun_deep"]))
    svg.add(svg.text(pad + iw + 10, h / 2 + 5, label, "josts", 13.5, C["ink"], ls=2.8))
    return svg.render()


# ─────────────────────────────────────────────────────────────── main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fonts", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--poster", type=Path, help="hero poster image (default: <out>/hero-poster.jpg)")
    a = ap.parse_args()
    for k, f in FONT_FILES.items():
        FONTS[k] = Font(a.fonts / f)
    out: Path = a.out
    out.mkdir(parents=True, exist_ok=True)
    icons = json.loads((Path(__file__).parent / "icons.json").read_text())
    files = {
        "hero.svg": build_hero(a.poster or out / "hero-poster.jpg"),
        "terminal.svg": build_terminal(),
        "card-sciphylabs.svg": build_feature(),
        "card-sciphylabs2026.svg": build_repo_card(
            "02", "SciPhyLabs2026", ["Development repository for the", "SciPhyLabs platform."], "PUBLIC", False),
        "card-devlab.svg": build_repo_card(
            "03", "SreeramVenugopal", ["Personal dev lab — experiments,", "prototypes, learning by building."],
            "TYPESCRIPT", True),
        "card-research.svg": build_research(),
        "exploring.svg": build_exploring(),
        "toolbox.svg": build_toolbox(icons),
        "footer.svg": build_footer(),
    }
    for fid, idx, title, kicker, note in HEADERS:
        files[f"h-{fid}.svg"] = build_header(idx, title, kicker, note)
    for fid, (label, variant) in BUTTONS.items():
        files[f"btn-{fid}.svg"] = build_button(label, variant)
    for fid, idx, label in NAV:
        files[f"nav-{fid}.svg"] = build_nav(idx, label)
    for name, content in files.items():
        (out / name).write_text(content, encoding="utf-8")
        print(f"{name:28s} {len(content.encode()) / 1024:7.1f} KB")


if __name__ == "__main__":
    main()
