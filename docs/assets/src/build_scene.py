#!/usr/bin/env python3
"""Build the README scene: docs/assets/scene-light.svg and docs/assets/scene-dark.svg.

Usage (from the repository root):
  uv run --with fonttools --with brotli docs/assets/src/build_scene.py --fonts DIR
DIR holds JetBrainsMono.ttf (the variable font from google/fonts, ofl/jetbrainsmono; SIL OFL 1.1,
see docs/assets/NOTICE). The SVG embeds a woff2 subset as base64, because an SVG shown through
<img> cannot load web fonts. The output is deterministic: a rebuild with the same font is
byte-identical.

An isometric steam-power pixel scene (drawn at half resolution and scaled x2, 2:1 iso grid) of
Cogscribe at work: a prompt enters through a pipe, the recall valve draws the closest notes out of the
brass memory tank (markdown notes under git) and sends them to the agent; the check-note safety
valve refuses one malformed note at write time; the curator boiler turns the finished session into
a diff stamped ADD / UPDATE / INVALIDATE that the ledger gear commits to git; the sweep gauge
whistles at one stale note, which is invalidated: dimmed and kept in the tank.
Motion is CSS @keyframes only (one 13 s loop, a pause at the end). The static frame, shown under
prefers-reduced-motion and wherever CSS animation does not run, is the end state with every stage
visible. Geometry helpers and look follow horde's docs/assets/src/build_flow.py; palette and
brass follow the steampower theme.
"""
import argparse
import base64
import io
import math
from pathlib import Path
from xml.sax.saxutils import escape

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

OUT = Path(__file__).resolve().parent.parent
W, H = 1200, 480          # px; scene units are px / 2
OX, OY = 200, 50          # scene origin of iso point (0, 0)
LOOP = 13.0
FADE = 12.4               # windows without an end fade out here

PAL = {  # steampower theme (amber/brass + teal on slate), backgrounds set to GitHub's
    "dark": dict(bg="#0d1117", line="#1F2B3A", text="#E6E9EE", mute="#8590A0", amber="#F4A63B",
                 teal="#43D1BC", warn="#F26B4F", brass_hi="#FFD08A", brass="#F4A63B", brass_lo="#B8650A",
                 copper_hi="#E39A6C", copper="#B8653A", copper_lo="#7A3F22", paper="#E6E9EE"),
    "light": dict(bg="#ffffff", line="#D3D6CF", text="#12171E", mute="#5B6470", amber="#9A5200",
                  teal="#0B7468", warn="#B3361E", brass_hi="#F2D29A", brass="#D9A04A", brass_lo="#9A5200",
                  copper_hi="#E0A37C", copper="#B8653A", copper_lo="#7A3F22", paper="#FBFBF9"),
}

def mix(a, b, t):
    rgb = lambda h: [int(h[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(rgb(a), rgb(b)))

def theme(name):
    p = dict(PAL[name])
    if name == "dark":
        p.update(ol=mix(p["bg"], "#000000", .5), top=mix(p["line"], p["mute"], .42), left=mix(p["line"], p["mute"], .2),
                 right=mix(p["line"], p["bg"], .3), hi=mix(p["line"], p["mute"], .6), mid=mix(p["line"], p["mute"], .28),
                 lo=mix(p["line"], p["bg"], .4), dial=mix(p["mute"], p["text"], .55), dots=mix(p["bg"], p["mute"], .18),
                 shadow="#000000", shop=".45", steam=p["mute"], glass=mix(p["bg"], p["teal"], .14))
    else:
        w = p["bg"]
        p.update(ol=mix(p["text"], p["mute"], .25), top=mix(w, p["mute"], .08), left=mix(w, p["mute"], .26),
                 right=mix(w, p["mute"], .44), hi=mix(w, p["mute"], .04), mid=mix(w, p["mute"], .24),
                 lo=mix(w, p["mute"], .46), dial=w, dots=mix(w, p["mute"], .22),
                 shadow=p["mute"], shop=".2", steam=p["mute"], glass=mix(w, p["teal"], .1))
    return p

# ---------------------------------------------------------------- iso geometry (scene units)
def scr(i, j, z=0):
    return OX + 8 * (i - j), OY + 4 * (i + j) - z

def pts(*ps):
    return " ".join(f"{x:g},{y:g}" for x, y in ps)

def poly(ps, fill, c, extra=""):
    return f'<polygon points="{pts(*ps)}" fill="{fill}" stroke="{c["ol"]}"{extra}/>'

def box(c, i, j, z0, a, b, h, top=None, left=None, right=None):
    B, R, F, L = scr(i, j, z0 + h), scr(i + a, j, z0 + h), scr(i + a, j + b, z0 + h), scr(i, j + b, z0 + h)
    Fd, Rd, Ld = scr(i + a, j + b, z0), scr(i + a, j, z0), scr(i, j + b, z0)
    return (poly([L, F, Fd, Ld], left or c["left"], c) + poly([F, R, Rd, Fd], right or c["right"], c)
            + poly([B, R, F, L], top or c["top"], c))

def face_l(i, j, z0, a, b, u0, u1, v0, v1):
    """parallelogram on the +J (left, visible) face of box(i,j,z0,a,b): u along I, v up"""
    return [scr(i + u0, j + b, z0 + v0), scr(i + u1, j + b, z0 + v0), scr(i + u1, j + b, z0 + v1), scr(i + u0, j + b, z0 + v1)]

def cyl(c, i, j, z0, r, h, gid, bands=(), top=None, rivets=False):
    x, y = scr(i, j, z0)
    t = y - h
    s = (f'<ellipse cx="{x}" cy="{y}" rx="{r}" ry="{r/2:g}" fill="url(#{gid})" stroke="{c["ol"]}"/>'
         f'<rect x="{x-r}" y="{t}" width="{2*r}" height="{h}" fill="url(#{gid})"/>'
         f'<path d="M{x-r} {t}V{y}M{x+r} {t}V{y}" stroke="{c["ol"]}"/>')
    for v in bands:
        s += f'<path d="M{x-r} {y-v}A{r} {r/2:g} 0 0 0 {x+r} {y-v}" fill="none" stroke="{c["ol"]}" opacity=".7"/>'
        if rivets:
            for k in range(1, 8):
                rx = x - r + 2 * r * k / 8
                ry = y - v + (r / 2) * (1 - ((rx - x) / r) ** 2) ** .5 - 2
                s += f'<rect x="{rx - .5:g}" y="{ry:.1f}" width="1" height="1" fill="{c["ol"]}"/>'
    return s + f'<ellipse cx="{x}" cy="{t}" rx="{r}" ry="{r/2:g}" fill="{top or c["top"]}" stroke="{c["ol"]}"/>'

PR = 3  # pipe radius

def pipe(c, path, flanges=True):
    """path: list of (i,j,z); segments are along I, J or vertical"""
    P = [scr(*p) for p in path]
    segs = list(zip(P, P[1:]))
    def band(d0, d1, col):
        out = ""
        for (x0, y0), (x1, y1) in segs:
            if x0 == x1:  # vertical riser
                out += f'<rect x="{x0+d0}" y="{min(y0,y1)}" width="{d1-d0}" height="{abs(y1-y0)}" fill="{col}"/>'
            else:
                out += f'<polygon points="{pts((x0,y0+d0),(x1,y1+d0),(x1,y1+d1),(x0,y0+d1))}" fill="{col}"/>'
        return out
    shadow = "".join(f'<polygon points="{pts(scr(a[0],a[1],0),scr(b[0],b[1],0),(scr(b[0],b[1],0)[0],scr(b[0],b[1],0)[1]+3),(scr(a[0],a[1],0)[0],scr(a[0],a[1],0)[1]+3))}"/>'
                     for a, b in zip(path, path[1:]) if a[2] == b[2])
    s = f'<g fill="{c["shadow"]}" opacity="{c["shop"]}">{shadow}</g>' if shadow else ""
    s += band(-PR - 1, PR + 1, c["ol"]) + band(-PR, PR, c["mid"]) + band(-PR, -PR + 1, c["hi"]) + band(PR - 1, PR, c["lo"])
    if flanges:
        for p in path[1:-1]:
            s += box(c, p[0] - .4, p[1] - .4, p[2] - PR - 1, .8, .8, 2 * PR + 2)
    return s

def card(c, x, y, fill=None, line=None):
    """a note card sprite, 7x9 scene units, top-left at (x, y)"""
    return (f'<rect x="{x}" y="{y}" width="7" height="9" fill="{fill or c["paper"]}" stroke="{c["ol"]}"/>'
            f'<rect x="{x+2}" y="{y+2}" width="3" height="1" fill="{line or c["mute"]}"/>'
            f'<rect x="{x+2}" y="{y+4}" width="3" height="1" fill="{line or c["mute"]}"/>'
            f'<rect x="{x+2}" y="{y+6}" width="2" height="1" fill="{line or c["mute"]}"/>')

def puff(c, x, y, cls):
    """pixel steam puff rising from (x, y)"""
    sq = [(0, 0, 3), (3, -4, 2), (-2, -7, 3), (1, -11, 2), (-1, -15, 2)]
    body = "".join(f'<rect x="{x+dx}" y="{y+dy}" width="{s}" height="{s}"/>' for dx, dy, s in sq)
    return f'<g class="{cls}" fill="{c["steam"]}">{body}</g>'

def gear(c, x, y, r, teeth=8):
    out = []
    for k in range(teeth * 2):
        a0, a1 = math.pi * k / teeth, math.pi * (k + 1) / teeth
        rr = r if k % 2 == 0 else r - 2
        out.append((x + rr * math.cos(a0), y + rr * math.sin(a0) * .5))
        out.append((x + rr * math.cos(a1), y + rr * math.sin(a1) * .5))
    p = " ".join(f"{px:.1f},{py:.1f}" for px, py in out)
    return (f'<polygon points="{p}" fill="{c["brass"]}" stroke="{c["ol"]}"/>'
            f'<ellipse cx="{x}" cy="{y}" rx="{r/3:.1f}" ry="{r/6:.1f}" fill="{c["brass_lo"]}" stroke="{c["ol"]}"/>')


# ---------------------------------------------------------------- font
FONT = ""

def load_font(d, text):
    global FONT
    chars = "".join(sorted(set(text) | {" "}))
    f = instancer.instantiateVariableFont(TTFont(Path(d) / "JetBrainsMono.ttf", recalcTimestamp=False), {"wght": 500})
    missing = [ch for ch in chars if ord(ch) not in f.getBestCmap()]
    if missing:
        raise SystemExit(f"glyphs missing {missing}")
    o = subset.Options()
    o.flavor = "woff2"
    o.hinting = False
    o.name_IDs = [1, 2]
    o.notdef_outline = True
    b = io.BytesIO()
    f.save(b)
    sub = TTFont(io.BytesIO(b.getvalue()), recalcTimestamp=False)  # head.modified stays, so a rebuild is byte-identical
    s = subset.Subsetter(o)
    s.populate(text=chars)
    s.subset(sub)
    buf = io.BytesIO()
    sub.flavor = "woff2"
    sub.save(buf)
    FONT = ('@font-face{font-family:"JetBrains Mono";font-weight:500;'
            f'src:url(data:font/woff2;base64,{base64.b64encode(buf.getvalue()).decode()}) format("woff2")}}')

# ---------------------------------------------------------------- timeline
KF = {}
def pct(t): return f"{t / LOOP * 100:.2f}%"

def window(t0, t1=None):
    """animation class: visible from t0 to t1 (or the loop's fade-out), hidden otherwise."""
    key = (t0, t1)
    if key not in KF:
        end = t1 if t1 is not None else FADE
        fr = "0%{opacity:1}" if t0 == 0 else f"0%,{pct(t0)}{{opacity:0}}{pct(t0 + .15)}{{opacity:1}}"
        fr += f"{pct(end)}{{opacity:1}}{pct(end + .15)},100%{{opacity:0}}"
        KF[key] = (f"w{len(KF)}", fr)
    return KF[key][0]

SPR = []   # (name, frames) for moving sprites; base css puts each at its final frame
def sprite(name, frames):
    """frames: (t, (i, j, z), opacity); the sprite's own drawing is centred on (0, 0)"""
    x0, y0 = scr(*frames[0][1])
    ks = "".join(f"{pct(t)}{{transform:translate({scr(*p)[0]-x0:g}px,{scr(*p)[1]-y0:g}px);opacity:{o}}}" for t, p, o in frames)
    t, p, o = frames[-1]
    SPR.append((f".{name}{{transform:translate({scr(*p)[0]-x0:g}px,{scr(*p)[1]-y0:g}px);opacity:{o}}}",
                f"@keyframes {name}{{{ks}}}.{name}{{animation:{name} {LOOP}s linear infinite}}"))
    return x0, y0

Z = 8                        # pipe centre height
SJ = 10                      # main line: prompt inlet -> recall valve -> agent -> curator
VALVE, AGENT, BOILER = 8, 15, 27
TANK = (8, 1.5)              # memory tank behind the main line
WJ = 4                       # agent's direct write line, through check-note, into the tank
SAFE = AGENT + 1             # the safety valve sits at the write line's corner
RJ = -4                      # commit line: ledger -> tank (enters behind the tank)
LEDGER = 26

def scene(c):
    g, top = [], []
    SPR.clear()
    defs = (f'<pattern id="dots" width="16" height="8" patternUnits="userSpaceOnUse"><rect width="1" height="1" fill="{c["dots"]}"/>'
            f'<rect x="8" y="4" width="1" height="1" fill="{c["dots"]}"/></pattern>'
            '<radialGradient id="fadeG" cx=".5" cy=".55" r=".6"><stop offset=".55" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>'
            f'<mask id="fade"><rect width="{W/2}" height="{H/2}" fill="url(#fadeG)"/></mask>'
            + "".join(f'<linearGradient id="{gid}"><stop offset=".25" stop-color="{c[a]}"/><stop offset=".25" stop-color="{c[b]}"/>'
                      f'<stop offset=".72" stop-color="{c[b]}"/><stop offset=".72" stop-color="{c[d]}"/></linearGradient>'
                      for gid, a, b, d in (("brassG", "brass_hi", "brass", "brass_lo"), ("copperG", "copper_hi", "copper", "copper_lo"))))
    g.append(f'<rect width="{W/2}" height="{H/2}" fill="url(#dots)" mask="url(#fade)"/>')

    # back: commit line from the ledger into the tank, the ledger with its gear
    g.append(pipe(c, [(LEDGER, RJ, Z), (TANK[0] - 3, RJ, Z)], flanges=False))
    g.append(pipe(c, [(BOILER, SJ - 2, Z), (BOILER, RJ + 1, Z)], flanges=False))
    L = (LEDGER, RJ - 1.5, 0, 3, 3, 14)
    g.append(box(c, *L))
    g.append(poly(face_l(*L[:5], .4, 2.6, 4, 10), c["lo"], c))
    for k in range(3):   # ledger lines: commits
        g.append(poly(face_l(*L[:5], .8, 2.2 - .4 * k, 5.5 + 1.6 * k, 6.3 + 1.6 * k), c["mute"], c, ' stroke-width="0"'))
    gx, gy = scr(LEDGER + 1.5, RJ, 14)
    g.append(f'<g transform="translate({gx} {gy - 1})"><g class="gear">{gear(c, 0, 0, 9)}</g></g>')

    # memory tank: brass, riveted, a glass window with the note cards
    ti, tj = TANK
    g.append(cyl(c, ti, tj, 0, 24, 62, "brassG", bands=(10, 52), top=c["brass_hi"], rivets=True))
    tx, ty = scr(ti, tj, 0)
    g.append(f'<rect x="{tx-13}" y="{ty-46}" width="26" height="30" fill="{c["glass"]}" stroke="{c["ol"]}"/>')
    slots = [(tx - 11 + 8 * (k % 3), ty - 44 + 13 * (k // 3)) for k in range(6)]
    for k, (x, y) in enumerate(slots):
        if k == 5:   # the note the curator's commit adds
            g.append(f'<g class="{window(8.9)}">{card(c, x, y, line=c["teal"])}</g>')
        elif k == 1:  # the stale note: dimmed, kept
            g.append(f'<g class="stale">{card(c, x, y)}</g>')
        else:
            g.append(card(c, x, y))
    # sweep gauge + whistle on the tank
    sx, sy = tx + 17, ty - 56
    g.append(f'<rect x="{sx-1}" y="{sy+4}" width="2" height="6" fill="{c["ol"]}"/>'
             f'<circle cx="{sx}" cy="{sy}" r="6" fill="{c["dial"]}" stroke="{c["ol"]}"/>'
             f'<path d="M{sx+2} {sy-5.5}A6 6 0 0 1 {sx+6} {sy-1}L{sx} {sy}Z" fill="{c["warn"]}" opacity=".8"/>'
             f'<g transform="translate({sx} {sy})"><g class="nd"><rect x="-.5" y="-5" width="1" height="5" fill="{c["ol"]}"/></g></g>')
    wx, wy = tx - 6, ty - 62
    g.append(f'<rect x="{wx-1.5}" y="{wy-8}" width="3" height="8" fill="{c["brass"]}" stroke="{c["ol"]}"/>'
             f'<rect x="{wx-2.5}" y="{wy-10}" width="5" height="2" fill="{c["brass_hi"]}" stroke="{c["ol"]}"/>')
    top.append(puff(c, wx - 1, wy - 13, f"tr {window(9.6, 10.6)}"))

    # recall: valve on the main line, a riser back into the tank
    g.append(pipe(c, [(VALVE, SJ, Z), (VALVE, tj + 2.6, Z)], flanges=False))
    # agent's direct write line, through the check-note safety valve
    g.append(pipe(c, [(SAFE, SJ - 1.5, Z), (SAFE, WJ, Z), (ti + 2.4, WJ, Z)], flanges=False))
    sx2, sy2 = scr(SAFE, WJ, Z)
    g.append(box(c, SAFE - .8, WJ - .8, Z - PR - 2, 1.6, 1.6, 2 * PR + 5))
    g.append(f'<rect x="{sx2-1.5}" y="{sy2-17}" width="3" height="9" fill="{c["brass"]}" stroke="{c["ol"]}"/>')
    cap = lambda col: (f'<ellipse cx="{sx2}" cy="{sy2-17}" rx="5" ry="2.5" fill="{col}" stroke="{c["ol"]}"/>'
                       f'<rect x="{sx2-1}" y="{sy2-21}" width="2" height="4" fill="{col}" stroke="{c["ol"]}"/>')
    g.append(cap(c["brass_hi"]))
    g.append(f'<g class="tr {window(4.5, 5.6)}">{cap(c["warn"])}</g>')
    top.append(puff(c, sx2 - 1, sy2 - 25, f"tr {window(4.5, 5.6)}"))

    # main line: prompt inlet -> recall valve -> agent -> curator boiler
    g.append(pipe(c, [(2.5, SJ, Z), (AGENT, SJ, Z)], flanges=False))
    g.append(pipe(c, [(AGENT + 4, SJ, Z), (BOILER - 1, SJ, Z)], flanges=False))
    # moving sprites go after the pipes and before the boxes they enter
    sx0, sy0 = sprite("pr", [(0, (1.2, SJ, Z), 0), (.3, (1.2, SJ, Z), 0), (.45, (1.2, SJ, Z), 1), (1.5, (VALVE, SJ, Z), 1),
                             (1.7, (VALVE, SJ, Z), 0), (LOOP, (VALVE, SJ, Z), 0)])
    g.append(f'<g transform="translate({sx0} {sy0})"><g class="pr">{card(c, -3.5, -10, fill=c["amber"], line=c["ol"])}</g></g>')
    for k in range(3):   # recalled notes: tank -> valve -> agent
        d = .25 * k
        x0, y0 = sprite(f"rc{k}", [(0, (VALVE, tj + 3, Z), 0), (1.7 + d, (VALVE, tj + 3, Z), 0), (1.8 + d, (VALVE, tj + 3, Z), 1),
                                   (2.4 + d, (VALVE, SJ, Z), 1), (3.3 + d, (AGENT - .6 - .5 * k, SJ, Z), 1), (FADE, (AGENT - .6 - .5 * k, SJ, Z), 1),
                                   (FADE + .15, (AGENT - .6 - .5 * k, SJ, Z), 0), (LOOP, (AGENT - .6 - .5 * k, SJ, Z), 0)])
        g.append(f'<g transform="translate({x0} {y0})"><g class="rc{k}">{card(c, -3.5, -10 - 2 * k, line=c["teal"])}</g></g>')
    x0, y0 = sprite("bad", [(0, (SAFE, SJ - 2, Z), 0), (3.5, (SAFE, SJ - 2, Z), 0), (3.6, (SAFE, SJ - 2, Z), 1),
                            (4.5, (SAFE, WJ + 1, Z), 1), (5.0, (SAFE, WJ + 1, Z + 14), 1),
                            (5.4, (SAFE, WJ + 1, Z + 20), 0), (LOOP, (SAFE, WJ + 1, Z + 20), 0)])
    bad = (card(c, -3.5, -10, fill=c["paper"], line=c["warn"])
           + f'<path d="M-2.5 -9L2.5 -2M2.5 -9L-2.5 -2" stroke="{c["warn"]}"/>')
    g.append(f'<g transform="translate({x0} {y0})"><g class="bad">{bad}</g></g>')
    x0, y0 = sprite("ss", [(0, (AGENT + 3.6, SJ, Z), 0), (5.7, (AGENT + 3.6, SJ, Z), 0), (5.8, (AGENT + 3.6, SJ, Z), 1),
                           (6.6, (BOILER - 1.4, SJ, Z), 1), (6.8, (BOILER - 1.4, SJ, Z), 0), (LOOP, (BOILER - 1.4, SJ, Z), 0)])
    crate = box(c, -.7, -.7, Z - 4, 1.4, 1.4, 8, top=c["amber"], left=mix(c["amber"], c["ol"], .35), right=mix(c["amber"], c["ol"], .55))
    ox, oy = scr(0, 0)
    g.append(f'<g transform="translate({x0} {y0})"><g class="ss"><g transform="translate({-ox} {-oy})">{crate}</g></g></g>')
    x0, y0 = sprite("cm", [(0, (LEDGER, RJ, Z), 0), (8.0, (LEDGER, RJ, Z), 0), (8.1, (LEDGER, RJ, Z), 1),
                           (8.8, (ti - 1.5, RJ, Z), 1), (8.9, (ti - 1.5, RJ, Z), 0), (LOOP, (ti - 1.5, RJ, Z), 0)])
    g.append(f'<g transform="translate({x0} {y0})"><g class="cm">{card(c, -3.5, -10, line=c["teal"])}</g></g>')

    # prompt inlet: a hopper box
    g.append(box(c, 0, SJ - 1.5, 0, 2.5, 3, 12))
    g.append(box(c, .3, SJ - 1.2, 12, 1.9, 2.4, 3, top=c["lo"]))
    # recall valve body + wheel (teal; bright while it draws)
    vx, vy = scr(VALVE, SJ, Z)
    g.append(box(c, VALVE - .9, SJ - .9, Z - PR - 3, 1.8, 1.8, 2 * PR + 6))
    g.append(f'<rect x="{vx-1.5}" y="{vy-22}" width="3" height="12" fill="{c["mid"]}" stroke="{c["ol"]}"/>')
    wheel = lambda col: (f'<ellipse cx="{vx}" cy="{vy-22}" rx="9" ry="4.5" fill="none" stroke="{c["ol"]}" stroke-width="3"/>'
                         f'<ellipse cx="{vx}" cy="{vy-22}" rx="9" ry="4.5" fill="none" stroke="{col}" stroke-width="1.5"/>'
                         f'<rect x="{vx-1.5}" y="{vy-23.5}" width="3" height="3" fill="{col}"/>')
    g.append(wheel(c["teal"]))
    g.append(f'<g class="tr {window(1.5, 3.4)}">{wheel(c["brass_hi"])}</g>')
    # agent
    A = (AGENT, SJ - 1.5, 0, 4, 3, 20)
    g.append(box(c, *A))
    g.append(poly(face_l(*A[:5], .5, 3.5, 5, 15), c["lo"], c))
    g.append(f'<g class="lamp">{poly(face_l(*A[:5], .9, 1.4, 10, 12.5), c["teal"], c)}</g>')
    for k in range(2):
        g.append(poly(face_l(*A[:5], 1.8, 3.1 - .5 * k, 10.5 - 2.5 * k, 11.3 - 2.5 * k), c["mute"], c, ' stroke-width="0"'))
    # curator boiler: copper, firebox, chimney
    g.append(cyl(c, BOILER, SJ, 0, 16, 40, "copperG", bands=(8, 32), top=c["copper_hi"], rivets=True))
    bx, by = scr(BOILER, SJ, 0)
    g.append(f'<rect x="{bx-7}" y="{by-22}" width="14" height="10" fill="{c["ol"]}"/>')
    g.append('<g class="fire">' + "".join(f'<rect x="{bx-5+3*k}" y="{by-20+ (k % 2)}" width="2" height="{7 - (k % 2)}" fill="{c["amber"]}"/>' for k in range(4)) + '</g>')
    g.append(f'<rect x="{bx+4}" y="{by-58}" width="5" height="16" fill="{c["mid"]}" stroke="{c["ol"]}"/>'
             f'<rect x="{bx+3}" y="{by-60}" width="7" height="3" fill="{c["hi"]}" stroke="{c["ol"]}"/>')
    top.append(puff(c, bx + 5, by - 64, "smoke"))
    top.append(puff(c, bx + 5, by - 64, "smoke s2"))

    css_anim = ("".join(f"@keyframes {n}{{{fr}}}.{n}{{animation:{n} {LOOP}s linear infinite}}" for n, fr in KF.values())
                + "".join(a for _, a in SPR)
                + ".lamp{animation:lamp 2.4s ease-in-out infinite}@keyframes lamp{0%,100%{opacity:.45}50%{opacity:1}}"
                + f".fire{{animation:fire {LOOP}s linear infinite}}@keyframes fire{{0%,{pct(6.6)}{{opacity:.35}}{pct(6.8)},{pct(8.0)}{{opacity:1}}{pct(8.4)},100%{{opacity:.35}}}}"
                + ".smoke{animation:smoke 2.6s linear infinite}.s2{animation-delay:-1.3s}"
                  "@keyframes smoke{0%{transform:translateY(4px);opacity:0}20%{opacity:.7}100%{transform:translateY(-10px);opacity:0}}"
                + f".gear{{animation:gear {LOOP}s ease-in-out infinite}}@keyframes gear{{0%,{pct(8.0)}{{transform:rotate(0)}}{pct(8.8)},100%{{transform:rotate(90deg)}}}}"
                + f".stale{{animation:stale {LOOP}s linear infinite}}@keyframes stale{{0%,{pct(10.0)}{{opacity:1}}{pct(10.3)},{pct(FADE)}{{opacity:.3}}{pct(FADE + .15)},100%{{opacity:1}}}}"
                + f".nd{{animation:nd {LOOP}s ease-in-out infinite}}@keyframes nd{{0%,{pct(9.0)}{{transform:rotate(-60deg)}}"
                  f"{pct(9.5)}{{transform:rotate(55deg)}}{pct(9.7)}{{transform:rotate(40deg)}}{pct(9.9)},{pct(FADE)}{{transform:rotate(60deg)}}"
                  f"{pct(FADE + .3)},100%{{transform:rotate(-60deg)}}}}")
    css_base = ("".join(b for b, _ in SPR) + ".tr{opacity:0}.stale{opacity:.3}.nd{transform:rotate(60deg)}"
                ".smoke{opacity:.5}.s2{opacity:0}.gear{transform:rotate(90deg)}")
    return defs, "".join(g) + "".join(top), css_base, css_anim

# ---------------------------------------------------------------- labels (px)
def px(i, j, z=0):
    x, y = scr(i, j, z)
    return 2 * x, 2 * y

def lab(x, y, name, tag, anchor="start", cls=""):
    k = f' class="{cls}"' if cls else ""
    s = f'<g{k}><text x="{x:g}" y="{y:g}" text-anchor="{anchor}" class="n">{escape(name)}</text>'
    if tag:
        s += f'<text x="{x:g}" y="{y + 17:g}" text-anchor="{anchor}" class="g">{escape(tag)}</text>'
    return s + "</g>"

def labels(c):
    s = []
    x, y = px(0, SJ + 1.5, 12)
    s.append(lab(x - 20, y - 6, "prompt", "enters through the inlet", "end"))
    tx, ty = px(*TANK, 62)
    s.append(lab(tx - 64, ty - 14, "memory tank", "markdown notes under git", "end"))
    x, y = px(VALVE, SJ + 1, 0)
    s.append(lab(x - 8, y + 40, "recall valve", "closest notes to the agent", "end", window(1.5)))
    x, y = px(AGENT, SJ + 1.5, 0)
    s.append(lab(x - 30, y + 34, "agent", "Claude Code session"))
    x, y = px(SAFE, WJ, Z + 24)
    s.append(lab(x + 30, y + 20, "check-note", "malformed note refused", "start", window(4.5)))
    x, y = px(BOILER, SJ, 0)
    s.append(lab(x + 48, y - 22, "curator", "finished session -> diff", "start", window(6.6)))
    stamps = (("ADD", "ok", 7.0), ("UPDATE", "w", 7.3), ("INVALIDATE", "m", 7.6))
    x, y = px(BOILER, SJ, 0)
    cx = x + 48
    y += 34
    for word, cls, t in stamps:
        wdt = 9 * len(word) + 12
        s.append(f'<g class="{window(t)}"><rect x="{cx}" y="{y - 30}" width="{wdt}" height="20" fill="none" class="b{cls}"/>'
                 f'<text x="{cx + 6}" y="{y - 15}" class="{cls}">{word}</text></g>')
        cx += wdt + 8
    x, y = px(LEDGER + 3, RJ - 1.5, 14)
    s.append(lab(x + 16, y + 4, "ledger gear", "diff committed to git", "start", window(8.0)))
    sx, sy = px(*TANK, 62)
    s.append(lab(sx + 52, sy - 34, "sweep gauge", "stale note invalidated, kept", "start", window(9.6)))
    css = (f'.n{{font:500 17px "JetBrains Mono",monospace;fill:{c["text"]}}}'
           f'.g{{font:500 12px "JetBrains Mono",monospace;fill:{c["mute"]}}}'
           f'.w{{font:500 13px "JetBrains Mono",monospace;fill:{c["amber"]}}}'
           f'.ok{{font:500 13px "JetBrains Mono",monospace;fill:{c["teal"]}}}'
           f'.m{{font:500 13px "JetBrains Mono",monospace;fill:{c["mute"]}}}'
           f'.bw{{stroke:{c["amber"]}}}.bok{{stroke:{c["teal"]}}}.bm{{stroke:{c["mute"]}}}')
    return "".join(s), css

TEXT = ("prompt enters through the inlet memory tank markdown notes under git recall valve closest notes to the agent "
        "agent Claude Code session check-note malformed note refused curator finished session -> diff "
        "ADD UPDATE INVALIDATE ledger gear diff committed to git sweep gauge stale note invalidated, kept")

def build(name):
    KF.clear()
    c = theme(name)
    labs, lcss = labels(c)               # first: registers the label windows
    defs, sc, css_base, css_anim = scene(c)
    css = (FONT + lcss + css_base
           # static end frame by default; the loop runs only when the viewer has not asked for reduced motion
           + "@media (prefers-reduced-motion:no-preference){" + css_anim + "}")
    desc = ("Cogscribe as a steam-power machine: a prompt enters through a pipe, the recall valve draws the closest "
            "markdown notes from the brass memory tank, which is kept under git, and sends them to the agent; "
            "the check-note safety valve refuses one malformed note at write time; the curator boiler turns the "
            "finished session into a diff stamped ADD, UPDATE and INVALIDATE that the ledger gear commits to git; "
            "the sweep gauge whistles at one stale note, which is invalidated: dimmed and kept in the tank.")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="t d">'
            f'<title id="t">How Cogscribe recalls, guards and curates agent memory</title><desc id="d">{escape(desc)}</desc>'
            f'<style>{css}</style><defs>{defs}</defs><rect width="{W}" height="{H}" fill="{c["bg"]}"/>'
            f'<g transform="scale(2)" shape-rendering="crispEdges" stroke-width="1">{sc}</g>{labs}</svg>\n')

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fonts", required=True)
    a = ap.parse_args()
    load_font(a.fonts, TEXT)
    for th in ("dark", "light"):
        p = OUT / f"scene-{th}.svg"
        p.write_text(build(th), encoding="utf-8")
        kb = p.stat().st_size / 1024
        assert kb < 120, f"{p.name} is {kb:.0f} KB"
        assert "http://" not in p.read_text().replace("http://www.w3.org/2000/svg", ""), "external URL"
        print(f"{p.name:16s}{kb:6.1f} KB")
