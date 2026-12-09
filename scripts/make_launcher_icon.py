#!/usr/bin/env python3
"""Generate Babeltrout's adaptive launcher icon: a rainbow trout bursting from the water.

Pose and shading follow a painted reference the owner chose (head up and to
the left, mouth open, body arched, tail still in the splash); the drawing
itself is original vector work.

The fish is built from a curved spine plus a depth profile, so the body,
shading bands, fins and spots all follow the same arc. Roundness comes from
stacked translucent bands along the body (dark back, highlight, pink stripe,
shadowed belly) rather than one flat fill. Writes Android vector drawables
(background, foreground, monochrome) and, with --preview DIR, SVGs of the
masked composite for checking by eye.

Usage:
    python3 scripts/make_launcher_icon.py            # write res files
    python3 scripts/make_launcher_icon.py --preview /some/dir
"""

import math
import os
import random
import sys

RES = os.path.join(os.path.dirname(__file__), "..", "app", "src", "main", "res")

# Adaptive icons are 108dp; launchers show the middle 72dp, and only a 66dp
# circle is guaranteed to survive every mask shape.
SIZE = 108

# The scene is drawn at a comfortable size, then the whole thing (both layers,
# so the splash stays on the water) is enlarged about a point near the fish's
# head. Bigger fills the icon more; the tail may run off the bottom edge.
ZOOM = 1.2
ZOOM_PIVOT = (42.0, 42.0)

# --- palette -------------------------------------------------------------
SKY_TOP = "#9AA9D6"
SKY_MID = "#C9D2EC"
SKY_LOW = "#EEF0F6"
HILL = "#7E9A63"
TREES_DARK = "#22381F"
TREES = "#33502C"
TREES_LIGHT = "#4C6C3B"
WATER_DEEP = "#24474F"
WATER = "#4F7C86"
WATER_SHINE = "#C9DCE4"
FOAM = "#FFFFFF"
FOAM_SHADE = "#D4E4EC"

BELLY = "#F4F0E9"
BELLY_SHADE = "#C9C0B6"
BACK_LIGHT = "#8FA27E"
BACK_MID = "#5F7A5C"
BACK_DARK = "#3A5246"
BAND_SOFT = "#B3E8708A"   # translucent pink wash
BAND = "#DC4C68"
CHEEK = "#D9465F"
HIGHLIGHT = "#66FFFFFF"
SHADOW = "#40301E28"
OUTLINE = "#2A3429"
SPOT = "#2B2A22"
FIN = "#C08A5E"
FIN_DARK = "#7A5236"
FIN_RAY = "#805A3C"
EYE_RING = "#C9A24A"
EYE = "#121212"


def fmt(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def poly(points, close=True):
    out = "M" + " L".join(f"{fmt(x)},{fmt(y)}" for x, y in points)
    return out + ("Z" if close else "")


def circle(cx, cy, r):
    return (f"M{fmt(cx - r)},{fmt(cy)}a{fmt(r)},{fmt(r)} 0 1,0 {fmt(2 * r)},0"
            f"a{fmt(r)},{fmt(r)} 0 1,0 {fmt(-2 * r)},0Z")


def ellipse_pts(cx, cy, rx, ry, rot=0.0, n=32):
    c, s = math.cos(rot), math.sin(rot)
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        x, y = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + x * c - y * s, cy + x * s + y * c))
    return pts


def smooth(points, n=6):
    """Catmull-Rom through closed control points, for organic blobs."""
    out = []
    m = len(points)
    for i in range(m):
        p0, p1, p2, p3 = points[i - 1], points[i], points[(i + 1) % m], points[(i + 2) % m]
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * (2 * p1[j] + (-p0[j] + p2[j]) * t
                                    + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                                    + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    return out


def smooth_open(points, n=6):
    """Catmull-Rom through points, keeping both ends fixed."""
    pts = [points[0]] + list(points) + [points[-1]]
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * (2 * p1[j] + (-p0[j] + p2[j]) * t
                                    + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                                    + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    out.append(points[-1])
    return out


def chaikin(points, iters=3, closed=False, cut=0.25):
    """Corner cutting: rounds every corner (unlike Catmull-Rom, which keeps them).
    Open curves keep both ends fixed."""
    pts = list(points)
    for _ in range(iters):
        out = [] if closed else [pts[0]]
        pairs = zip(pts, pts[1:] + pts[:1]) if closed else zip(pts, pts[1:])
        for (x1, y1), (x2, y2) in pairs:
            out.append((x1 + (x2 - x1) * cut, y1 + (y2 - y1) * cut))
            out.append((x1 + (x2 - x1) * (1 - cut), y1 + (y2 - y1) * (1 - cut)))
        if not closed:
            out = out[:1] + out[2:-1] + [pts[-1]]
        pts = out
    return pts


def inside(pt, poly_pts):
    """Even-odd point-in-polygon test."""
    x, y = pt
    hit = False
    for (x1, y1), (x2, y2) in zip(poly_pts, poly_pts[1:] + poly_pts[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def dist_to_edge(pt, poly_pts):
    best = 1e9
    for (x1, y1), (x2, y2) in zip(poly_pts, poly_pts[1:] + poly_pts[:1]):
        dx, dy = x2 - x1, y2 - y1
        L = dx * dx + dy * dy or 1e-9
        u = max(0.0, min(1.0, ((pt[0] - x1) * dx + (pt[1] - y1) * dy) / L))
        best = min(best, math.hypot(pt[0] - x1 - u * dx, pt[1] - y1 - u * dy))
    return best


# --- the fish's spine: cubic bezier from tail base (t=0) to nose (t=1) ------
# Tail low on the right in the splash, back arched up the right side, head
# thrown up and to the left.
P = [(65.0, 65.5), (73.5, 50.0), (63.0, 35.0), (36.0, 33.0)]
HU, HL = 12.0, 11.2   # max half-depth on the back / belly side


def spine(t):
    u = 1 - t
    x = u**3 * P[0][0] + 3 * u * u * t * P[1][0] + 3 * u * t * t * P[2][0] + t**3 * P[3][0]
    y = u**3 * P[0][1] + 3 * u * u * t * P[1][1] + 3 * u * t * t * P[2][1] + t**3 * P[3][1]
    dx = 3 * u * u * (P[1][0] - P[0][0]) + 6 * u * t * (P[2][0] - P[1][0]) + 3 * t * t * (P[3][0] - P[2][0])
    dy = 3 * u * u * (P[1][1] - P[0][1]) + 6 * u * t * (P[2][1] - P[1][1]) + 3 * t * t * (P[3][1] - P[2][1])
    ln = math.hypot(dx, dy)
    tx, ty = dx / ln, dy / ln
    return (x, y), (tx, ty), (-ty, tx)   # point, tangent, normal toward the back


def depth(t):
    """0..1 body depth: slim tail wrist, deep shoulders, head tapering to the jaws."""
    if t < 0.5:
        return 0.30 + 0.70 * math.sin(math.pi / 2 * t / 0.5) ** 1.1
    k = (t - 0.5) / 0.5
    return 1 - 0.62 * k ** 1.7


def half(t, frac):
    return (HU if frac >= 0 else HL) * depth(t)


def at(t, frac):
    """Point at spine position t, frac of the way to the back (+) or belly (-)."""
    (x, y), _, (nx, ny) = spine(t)
    h = half(t, frac)
    return (x + nx * frac * h, y + ny * frac * h)


def local(t, along, out):
    (x, y), (tx, ty), (nx, ny) = spine(t)
    return (x + tx * along + nx * out, y + ty * along + ny * out)


def edge(t, side, extra=0.0):
    return local(t, 0, side * (half(t, side) + extra))


def samples(t0, t1, n):
    return [t0 + (t1 - t0) * i / n for i in range(n + 1)]


T_HEAD = 0.965   # body outline stops here; the jaws are built separately


T_JOIN = 0.74   # where the lower jaw's underside sweeps back into the belly line
# Lower jaw shape, all in units of the jaw's half-depth below the spine:
# (tip top, tip bottom, start of underside, underside pull back, pull depth, pull into belly)
JAW = (1.42, 1.6, 1.68, -2.5, 1.5, 7.0)


def jaws():
    """Open mouth: a snout with some thickness above, a solid lower jaw below.

    Returns the upper jaw tip, the underside of the snout, the corner of the
    mouth, the lower jaw's rounded tip, and its underside: one smooth curve
    from the tip back to the belly line at T_JOIN, with no chin step.
    """
    hu, hl = half(1, 1), half(1, -1)
    upper_tip = [local(1, 1.9, hu * 0.62), local(1, 2.7, hu * 0.3), local(1, 2.3, 0.0)]
    snout_under = local(1, 0.6, -hl * 0.12)
    gape = local(1, -3.4, -hl * 0.55)
    lower_top = local(1, 1.6, -hl * 1.3)
    j_t1, j_t2, j_b0, j_ca, j_co, j_cl = JAW
    lower_tip = [local(1, 2.2, -hl * j_t1), local(1, 1.8, -hl * j_t2)]
    # underside: cubic from the bottom of the jaw tip to the belly edge,
    # leaving the tip heading back along the jaw and arriving tangent to the body
    b0 = local(1, 1.0, -hl * j_b0)
    e = at(T_JOIN, -1)
    f = at(T_JOIN + 0.01, -1)
    dx, dy = f[0] - e[0], f[1] - e[1]
    ln = math.hypot(dx, dy)
    c1 = local(1, j_ca, -hl * j_co)
    c2 = (e[0] + dx / ln * j_cl, e[1] + dy / ln * j_cl)
    under = []
    for i in range(1, 24):
        u = i / 24
        v = 1 - u
        under.append(tuple(v**3 * b0[k] + 3 * v * v * u * c1[k] + 3 * v * u * u * c2[k] + u**3 * e[k]
                           for k in (0, 1)))
    return upper_tip, snout_under, gape, lower_top, lower_tip + [b0] + under


def outline_pts():
    up, under, gape, ltop, lower_jaw = jaws()
    back = [at(t, 1) for t in samples(0, T_HEAD, 80)]
    # snout: forehead, nose and the underside of the snout, with the corners cut round
    snout = chaikin([back[-4]] + back[-3:] + [local(0.99, 1.0, half(1, 1) * 0.95)] + up + [under], 4)
    upper = back[:-4] + snout
    lower = [ltop] + lower_jaw + [at(t, -1) for t in samples(0, T_JOIN, 70)[-2::-1]]
    return upper, gape, lower


def body_path():
    upper, gape, lower = outline_pts()
    return poly(upper + [gape] + lower)


def band(t0, t1, lo, hi, n=60, taper=True, taper_pow=0.45):
    ts = samples(t0, t1, n)

    def w(t):
        if not taper:
            return 1.0
        return max(0.0, math.sin(math.pi * (t - t0) / (t1 - t0))) ** taper_pow
    top = [at(t, (lo + hi) / 2 + (hi - lo) / 2 * w(t)) for t in ts]
    bot = [at(t, (lo + hi) / 2 - (hi - lo) / 2 * w(t)) for t in reversed(ts)]
    return poly(top + bot)


def tail_pts():
    """Broad, slightly forked caudal fin hanging back from the tail wrist."""
    h0 = (HU + HL) / 2 * depth(0) * 0.9
    return [
        local(0.03, 0, h0),
        local(0, -4.5, h0 + 2.6),
        local(0, -9, h0 + 5.8),
        local(0, -12, h0 + 6.8),
        local(0, -12.6, h0 + 5.0),
        local(0, -10.0, 0.5),        # shallow fork
        local(0, -12.6, -(h0 + 5.0)),
        local(0, -12, -(h0 + 6.8)),
        local(0, -9, -(h0 + 5.8)),
        local(0, -4.5, -(h0 + 2.6)),
        local(0.03, 0, -h0),
    ]


def tail_outline():
    """The tail with its lobes and fork rounded off; the wrist corners stay put."""
    pts = tail_pts()
    return chaikin(pts, 4)


def tail_rays():
    h0 = (HU + HL) / 2 * depth(0) * 0.9
    rays = []
    for s in (-0.85, -0.55, -0.25, 0.25, 0.55, 0.85):
        a = local(0, -1.5, s * h0)
        tip_out = s * (h0 + 6.0)
        b = local(0, -10.6 - 1.0 * abs(s), tip_out * 0.97)
        rays.append(poly([a, b], close=False))
    return rays


def fin(t0, t1, side, tip_t, tip_extra, tip_back=0.0, n=6):
    base = [edge(t, side, -0.8) for t in samples(t0, t1, n)]
    far = local(t1, -1.2, side * (half(t1, side) + tip_extra * 0.35))
    tip = local(tip_t, -tip_back, side * (half(tip_t, side) + tip_extra))
    return [base, far, tip]


def fin_outline(f):
    """Base along the body, then a smooth free edge: out along the trailing edge,
    round the tip, and back down a gently bowed leading edge."""
    base, far, tip = f
    b0, b1 = base[0], base[-1]
    # leading edge midpoint, bowed outward away from the trailing edge
    mx, my = (tip[0] + b0[0]) / 2, (tip[1] + b0[1]) / 2
    fx, fy = (far[0] + b1[0]) / 2, (far[1] + b1[1]) / 2
    bow = (mx - fx, my - fy)
    bl = math.hypot(*bow) or 1
    lead = (mx + bow[0] / bl * 0.9, my + bow[1] / bl * 0.9)
    # top edge bowed outward too, so the fin reads as a rounded paddle
    tx, ty = (far[0] + tip[0]) / 2, (far[1] + tip[1]) / 2
    ox, oy = tx - (b0[0] + b1[0]) / 2, ty - (b0[1] + b1[1]) / 2
    ol = math.hypot(ox, oy) or 1
    top = (tx + ox / ol * 0.8, ty + oy / ol * 0.8)
    free = chaikin([b1, far, top, tip, lead, b0], 4)
    return base[:-1] + free[:-1]


def fin_path(f):
    return poly(fin_outline(f))


def fin_rays(f, k=4):
    base, far, tip = f
    rays = []
    for i in range(1, k + 1):
        s = i / (k + 1)
        a = base[int(s * (len(base) - 1))]
        b = (tip[0] + (far[0] - tip[0]) * s, tip[1] + (far[1] - tip[1]) * s)
        rays.append(poly([a, (a[0] + (b[0] - a[0]) * 0.85, a[1] + (b[1] - a[1]) * 0.85)], close=False))
    return rays


def _pec_frame():
    """Frame for the pectoral fin: rooted low behind the gill, swept down and back."""
    root = at(0.77, -0.62)
    _, (tx, ty), (nx, ny) = spine(0.77)
    dx, dy = -0.55 * tx - 0.83 * nx, -0.55 * ty - 0.83 * ny     # along the fin
    px, py = -dy, dx                                            # across it

    def p(a, o):
        return (root[0] + dx * a + px * o, root[1] + dy * a + py * o)
    return p


def pectoral_pts():
    p = _pec_frame()
    return [p(0, -1.1), p(3, -2.0), p(7, -3.0), p(9.6, -2.6), p(10.6, -0.6),
            p(10.2, 1.6), p(8.4, 2.8), p(4.5, 2.2), p(0, 1.1)]


def pectoral_rays():
    p = _pec_frame()
    return [poly([p(0.6, o0), p(9.3, o1)], close=False) for o0, o1 in [(-0.6, -2.1), (0, -0.2), (0.6, 1.7)]]


def gill_pts():
    pts = []
    for i in range(15):
        s = -0.85 + 1.7 * i / 14
        t = 0.81 - 0.05 * (1 - s * s)
        pts.append(at(t, s))
    return pts


def spots():
    rnd = random.Random(11)
    up, gape, low = outline_pts()
    body = up + [gape] + low
    out = []
    tries = 0
    while len(out) < 95 and tries < 5000:
        tries += 1
        t = rnd.uniform(0.03, 0.9)
        frac = rnd.uniform(-0.25, 0.95)
        if t > 0.78 and frac < 0.35:      # keep the cheek clean
            continue
        if frac < 0.1 and rnd.random() < 0.6:   # sparser below the lateral line
            continue
        x, y = at(t, frac)
        r = rnd.uniform(0.38, 0.72) * (0.8 if t > 0.75 else 1.0)
        if not inside((x, y), body) or dist_to_edge((x, y), body) < r + 0.5:
            continue
        if any((x - a) ** 2 + (y - b) ** 2 < (r + c + 0.55) ** 2 for a, b, c in out):
            continue
        out.append((x, y, r))
    return out


DORSAL = (0.46, 0.62, +1, 0.49, 7.5, 1.6)


def fin_spots():
    """Rainbow trout carry spots on the tail and dorsal fin (not the others):
    scatter some, keeping only those sitting fully inside the fin."""
    out = []
    for seed, shape, n in ((5, tail_outline(), 18), (6, fin_outline(fin(*DORSAL)), 10)):
        rnd = random.Random(seed)
        xs, ys = [p[0] for p in shape], [p[1] for p in shape]
        tries = 0
        target = len(out) + n
        while len(out) < target and tries < 2000:
            tries += 1
            pt = (rnd.uniform(min(xs), max(xs)), rnd.uniform(min(ys), max(ys)))
            r = rnd.uniform(0.3, 0.5)
            if not inside(pt, shape) or dist_to_edge(pt, shape) < r + 0.7:
                continue
            if any(math.hypot(pt[0] - a, pt[1] - b) < r + c + 0.6 for a, b, c in out):
                continue
            out.append((*pt, r))
    return out


# --- layers ---------------------------------------------------------------

def background():
    shapes = [{"fill": SKY_TOP, "d": poly([(0, 0), (SIZE, 0), (SIZE, SIZE), (0, SIZE)]),
               "grad": ("linear", 0, 16, 0, 80, [(0, SKY_TOP), (0.55, SKY_MID), (1, SKY_LOW)])}]
    # distant hill on the left, under the fish's head
    shapes.append({"fill": HILL, "d": poly(smooth([(0, 70), (14, 63), (30, 66), (44, 73), (44, 90), (0, 90)], 8))})
    # tree mass on the right: dark behind the fish's back so the silver body pops
    def canopy(cx, cy, r, bumps, seed):
        rnd = random.Random(seed)
        return [(cx + r * (1 + 0.13 * rnd.random()) * math.cos(a), cy + r * (1 + 0.13 * rnd.random()) * math.sin(a))
                for a in [2 * math.pi * i / bumps for i in range(bumps)]]
    for (cx, cy, r, col, seed) in [(97, 48, 15, TREES_DARK, 1), (86, 66, 13, TREES_DARK, 2), (104, 70, 14, TREES_DARK, 3),
                                   (99, 44, 9, TREES, 4), (89, 61, 8, TREES, 5), (101, 40, 5, TREES_LIGHT, 6),
                                   (91, 57, 4.5, TREES_LIGHT, 7)]:
        shapes.append({"fill": col, "d": poly(smooth(canopy(cx, cy, r, 11, seed), 5))})
    # water
    wave = [(x, 79 + 1.0 * math.sin(x / 6.0)) for x in range(0, SIZE + 1, 2)]
    shapes.append({"fill": WATER, "d": poly(wave + [(SIZE, SIZE), (0, SIZE)]),
                   "grad": ("linear", 0, 79, 0, 96, [(0, WATER), (1, WATER_DEEP)])})
    for y, x0, x1 in [(83, 24, 40), (86, 30, 44), (84, 80, 90)]:
        shapes.append({"fill": None, "d": poly([(x0, y), (x1, y)], close=False),
                       "stroke": WATER_SHINE, "sw": 0.7})
    return shapes


def splash():
    """Water thrown up around the tail: a ragged crown plus loose droplets."""
    cx, cy = 64.5, 80.0
    crown = []
    rnd = random.Random(3)
    n = 15
    for i in range(n + 1):
        a = math.pi * i / n            # 0..pi across the top of the crown
        spike = 1.0 if i % 2 == 0 else 0.55
        r = (8 + 6.5 * spike) * (0.75 + 0.25 * math.sin(a))
        crown.append((cx - 15 * math.cos(a) * (0.9 + 0.1 * rnd.random()),
                      cy - r * math.sin(a) * (0.85 + 0.3 * rnd.random())))
    crown += [(cx + 17, cy + 2.4), (cx - 17, cy + 2.4)]
    shapes = [{"fill": FOAM_SHADE, "d": poly(ellipse_pts(cx, cy + 1.0, 19, 3.0))}]
    # tapered jets of spray fanning up and out from where the tail broke the surface
    rnd = random.Random(4)
    for i in range(11):
        a = math.radians(28 + 124 * i / 10 + rnd.uniform(-5, 5))
        ln = rnd.uniform(9, 16) * (0.7 + 0.3 * math.sin(a))
        bx, by = cx - math.cos(a) * 2.5, cy - 0.5
        tx, ty = cx - math.cos(a) * (2.5 + ln), cy - math.sin(a) * ln
        w = rnd.uniform(1.3, 2.2)
        px, py = math.sin(a) * w, -math.cos(a) * w * 0.4
        shapes.append({"fill": "#D0FFFFFF", "d": poly(smooth([(bx - px, by - py), (tx, ty), (bx + px, by + py),
                                                               (bx, by + 1.5)], 5))})
    shapes.append({"fill": "#E6FFFFFF", "d": poly(smooth([(cx - 6, cy + 1), (cx - 3.5, cy - 7), (cx, cy - 10),
                                                          (cx + 3.5, cy - 7), (cx + 6, cy + 1)], 6))})
    shapes.append({"fill": FOAM, "d": poly(ellipse_pts(cx, cy + 0.6, 12, 2.2))})
    return shapes


def droplets():
    """Spray in front of the fish: the tail wrist sits in the splash, plus loose drops."""
    cx, cy = 64.5, 80.0
    out = [{"fill": "#B3FFFFFF", "d": poly(smooth([(cx - 8, cy + 1.5), (cx - 6, cy - 4), (cx - 3, cy - 3),
                                                   (cx - 1.5, cy - 7.5), (cx + 1.5, cy - 4), (cx + 4, cy - 6.5),
                                                   (cx + 6, cy - 2.5), (cx + 8.5, cy + 1.5)], 6))},
           {"fill": "#F2FFFFFF", "d": poly(ellipse_pts(cx, cy + 1.2, 10, 1.8))}]
    rnd = random.Random(9)
    for _ in range(16):
        a = rnd.uniform(math.pi * 0.05, math.pi * 0.95)
        d = rnd.uniform(12, 21)
        x, y = 64.5 - math.cos(a) * d, 80 - math.sin(a) * d * 0.8
        out.append({"fill": "#E6FFFFFF", "d": circle(x, y, rnd.uniform(0.45, 1.1))})
    return out


def arc_fit():
    """Least-squares circle through the spine: centre, and mean belly / back radii."""
    pts = [spine(t)[0] for t in samples(0.0, 0.85, 40)]
    n = len(pts)
    mx = sum(p[0] for p in pts) / n
    my = sum(p[1] for p in pts) / n
    suu = sum((x - mx) ** 2 for x, _ in pts)
    svv = sum((y - my) ** 2 for _, y in pts)
    suv = sum((x - mx) * (y - my) for x, y in pts)
    suuu = sum((x - mx) ** 3 for x, _ in pts)
    svvv = sum((y - my) ** 3 for _, y in pts)
    suvv = sum((x - mx) * (y - my) ** 2 for x, y in pts)
    svuu = sum((y - my) * (x - mx) ** 2 for x, y in pts)
    a1, b1, c1 = suu, suv, 0.5 * (suuu + suvv)
    a2, b2, c2 = suv, svv, 0.5 * (svvv + svuu)
    det = a1 * b2 - a2 * b1
    uc, vc = (c1 * b2 - c2 * b1) / det, (a1 * c2 - a2 * c1) / det
    cx, cy = mx + uc, my + vc
    ts = samples(0.1, 0.8, 30)
    r_in = sum(math.dist((cx, cy), at(t, -1)) for t in ts) / len(ts)
    r_out = sum(math.dist((cx, cy), at(t, 1)) for t in ts) / len(ts)
    return (cx, cy), r_in, r_out


def ramp(f_from, f_to, rgb, total_alpha, steps):
    """Stacked translucent bands from f_from out to f_to: a smooth ramp that bends with the body."""
    a = max(1, min(255, round(255 * total_alpha / steps)))
    return [{"fill": f"#{a:02X}{rgb}", "d": band(0, T_HEAD, f_from + (f_to - f_from) * i / steps, f_to, n=50, taper=False)}
            for i in range(steps)]


def fish():
    f_dorsal = fin(*DORSAL)
    f_adipose = fin(0.15, 0.2, +1, 0.15, 2.6)
    f_anal = fin(0.16, 0.28, -1, 0.17, 6.0, 1.2)
    f_pelvic = fin(0.42, 0.5, -1, 0.42, 6.0, 1.2)
    fins = [f_dorsal, f_adipose, f_anal, f_pelvic]

    S = []
    # fins behind the body
    S.append({"fill": FIN, "d": poly(tail_outline()), "stroke": FIN_DARK, "sw": 0.6,
              "grad": ("linear", *local(0, -2, 0), *local(0, -15, 0), [(0, FIN_DARK), (0.35, FIN), (1, "#D8A57A")])})
    S += [{"fill": None, "d": d, "stroke": FIN_RAY, "sw": 0.35} for d in tail_rays()]
    for f in fins:
        S.append({"fill": FIN, "d": fin_path(f), "stroke": FIN_DARK, "sw": 0.5})
        S += [{"fill": None, "d": d, "stroke": FIN_RAY, "sw": 0.3} for d in fin_rays(f)]
    for x, y, r in fin_spots():
        S.append({"fill": SPOT, "d": circle(x, y, r)})

    # body, shaded from the dark back down to a shadowed belly
    # The body curls around a centre point, so a radial gradient from there runs
    # belly -> back everywhere along the arc: smooth roundness with no banding.
    (cx, cy), r_in, r_out = arc_fit()
    R = r_out + 0.6
    def o(r):
        return round(max(0.0, min(1.0, r / R)), 3)
    span = r_out - r_in
    S.append({"fill": BELLY, "d": body_path(), "grad": ("radial", cx, cy, R, [
        (0, "#B9B0A4"), (o(r_in - 0.5), "#B9B0A4"), (o(r_in + 0.12 * span), "#DCD5CB"),
        (o(r_in + 0.3 * span), BELLY), (o(r_in + 0.48 * span), "#E3DDD2"),
        (o(r_in + 0.62 * span), "#A9B596"), (o(r_in + 0.78 * span), "#6F8B68"),
        (o(r_in + 0.92 * span), "#46614E"), (1, "#2C4236")])})
    # rainbow stripe: soft wash, then saturated core, then the red cheek
    for k in range(7):                       # soft-edged stripe: narrowing, stacking layers
        w = 0.44 - 0.055 * k
        c = -0.05
        S.append({"fill": "#40DC4C68", "d": band(0.0 + 0.012 * k, 0.92 - 0.02 * k, c - w, c + w * 0.85,
                                                 n=50, taper_pow=0.5)})
    cheek = at(0.875, -0.02)
    _, (tx, ty), _ = spine(0.875)
    S.append({"fill": CHEEK, "d": poly(ellipse_pts(cheek[0], cheek[1], 4.6, 3.6, math.atan2(ty, tx))),
              "grad": ("radial", cheek[0], cheek[1], 4.8, [(0, CHEEK), (0.7, "#C8D9465F"), (1, "#00D9465F")])})
    # top-light sheen along the upper flank
    for k in range(5):                                # soft sheen on the upper flank
        w = 0.16 - 0.03 * k
        S.append({"fill": "#1CFFFFFF", "d": band(0.1 + 0.03 * k, 0.86 - 0.03 * k, 0.5 - w, 0.5 + w, n=40, taper_pow=0.9)})
    for k in range(3):                                # reflected light low on the belly
        w = 0.12 - 0.035 * k
        S.append({"fill": "#22FFFFFF", "d": band(0.18, 0.75, -0.55 - w, -0.55 + w, n=40, taper_pow=0.9)})

    for x, y, r in spots():
        S.append({"fill": SPOT, "d": circle(x, y, r)})

    # head details
    S.append({"fill": None, "d": poly(gill_pts(), close=False), "stroke": "#80303A2E", "sw": 0.8})
    gape = jaws()[2]
    # the open mouth is a notch in the body outline, so the sky shows through it
    S.append({"fill": None, "d": body_path(), "stroke": OUTLINE, "sw": 0.8})
    # crease running back from the corner of the mouth
    S.append({"fill": None, "d": poly([gape, local(0.94, -1.2, -half(0.94, -1) * 0.35)], close=False),
              "stroke": "#99303A2E", "sw": 0.6})

    # pectoral fin over the body
    S.append({"fill": FIN, "d": poly(chaikin(pectoral_pts(), 4, closed=True)), "stroke": FIN_DARK, "sw": 0.5,
              "grad": ("linear", *_pec_frame()(0, 0), *_pec_frame()(10.5, 0),
                       [(0, "#E9C796"), (0.6, FIN), (1, FIN_DARK)])})
    S += [{"fill": None, "d": d, "stroke": FIN_RAY, "sw": 0.3} for d in pectoral_rays()]

    ex, ey = at(0.925, 0.3)
    S += [
        {"fill": EYE_RING, "d": circle(ex, ey, 2.5)},
        {"fill": EYE, "d": circle(ex - 0.25, ey, 1.6)},
        {"fill": "#FFFFFF", "d": circle(ex - 0.8, ey - 0.75, 0.55)},
    ]
    return S


def foreground():
    # splash crown behind the tail, then fish, then droplets in front
    return splash() + fish() + droplets()


def monochrome():
    shapes = [{"fill": "#FFFFFF", "d": poly(tail_outline())}]
    for f in (fin(0.46, 0.62, +1, 0.49, 7.5, 1.6), fin(0.16, 0.28, -1, 0.17, 6.0, 1.2),
              fin(0.42, 0.5, -1, 0.42, 6.0, 1.2)):
        shapes.append({"fill": "#FFFFFF", "d": fin_path(f)})
    ex, ey = at(0.925, 0.3)
    shapes.append({"fill": "#FFFFFF", "d": body_path() + circle(ex, ey, 2.0), "evenodd": True})
    return shapes


# --- writers --------------------------------------------------------------

def to_vector(shapes, comment):
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        f"<!-- {comment} Generated by scripts/make_launcher_icon.py; edit that, not this. -->",
        '<vector xmlns:android="http://schemas.android.com/apk/res/android"',
        '    xmlns:aapt="http://schemas.android.com/aapt"',
        '    android:width="108dp"',
        '    android:height="108dp"',
        '    android:viewportWidth="108"',
        '    android:viewportHeight="108">',
        f'    <group android:pivotX="{fmt(ZOOM_PIVOT[0])}" android:pivotY="{fmt(ZOOM_PIVOT[1])}"'
        f' android:scaleX="{fmt(ZOOM)}" android:scaleY="{fmt(ZOOM)}">',
    ]
    for s in shapes:
        attrs = []
        if s.get("evenodd"):
            attrs.append('android:fillType="evenOdd"')
        if s.get("stroke"):
            attrs += [f'android:strokeColor="{s["stroke"]}"', f'android:strokeWidth="{fmt(s["sw"])}"',
                      'android:strokeLineJoin="round"', 'android:strokeLineCap="round"']
        if s.get("fill") and not s.get("grad"):
            attrs.insert(0, f'android:fillColor="{s["fill"]}"')
        attrs.append(f'android:pathData="{s["d"]}"')
        if not s.get("grad"):
            lines.append("    <path\n        " + "\n        ".join(attrs) + " />")
            continue
        g = s["grad"]
        items = "\n".join(f'                <item android:offset="{o}" android:color="{c}" />' for o, c in g[-1])
        if g[0] == "linear":
            head = (f'<gradient android:type="linear" android:startX="{fmt(g[1])}" android:startY="{fmt(g[2])}"\n'
                    f'                android:endX="{fmt(g[3])}" android:endY="{fmt(g[4])}">')
        else:
            head = (f'<gradient android:type="radial" android:centerX="{fmt(g[1])}" android:centerY="{fmt(g[2])}"\n'
                    f'                android:gradientRadius="{fmt(g[3])}">')
        lines.append("    <path\n        " + "\n        ".join(attrs) + ">\n"
                     '        <aapt:attr name="android:fillColor">\n'
                     f"            {head}\n{items}\n"
                     "            </gradient>\n"
                     "        </aapt:attr>\n"
                     "    </path>")
    lines.append("    </group>")
    lines.append("</vector>")
    return "\n".join(lines) + "\n"


def svg_color(c):
    """Android #AARRGGBB -> (#RRGGBB, opacity)."""
    if c and len(c) == 9:
        return "#" + c[3:], int(c[1:3], 16) / 255
    return c, 1.0


def to_svg_elems(shapes):
    px, py = ZOOM_PIVOT
    return (f'<g transform="translate({px},{py}) scale({ZOOM}) translate({-px},{-py})">'
            + _svg_elems(shapes) + "</g>")


def _svg_elems(shapes):
    out = []
    for i, s in enumerate(shapes):
        fill, op = svg_color(s["fill"]) if s.get("fill") else ("none", 1.0)
        if s.get("grad"):
            g = s["grad"]
            st = ""
            for o, c in g[-1]:
                col, a = svg_color(c)
                st += f'<stop offset="{o}" stop-color="{col}" stop-opacity="{a:.3f}"/>'
            if g[0] == "linear":
                out.append(f'<linearGradient id="g{i}" gradientUnits="userSpaceOnUse" x1="{g[1]}" y1="{g[2]}" '
                           f'x2="{g[3]}" y2="{g[4]}">{st}</linearGradient>')
            else:
                out.append(f'<radialGradient id="g{i}" gradientUnits="userSpaceOnUse" cx="{g[1]}" cy="{g[2]}" '
                           f'r="{g[3]}">{st}</radialGradient>')
            fill, op = f"url(#g{i})", 1.0
        a = [f'd="{s["d"]}"', f'fill="{fill}"', f'fill-opacity="{op:.3f}"']
        if s.get("evenodd"):
            a.append('fill-rule="evenodd"')
        if s.get("stroke"):
            sc, so = svg_color(s["stroke"])
            a += [f'stroke="{sc}"', f'stroke-opacity="{so:.3f}"', f'stroke-width="{s["sw"]}"',
                  'stroke-linejoin="round"', 'stroke-linecap="round"']
        out.append(f"<path {' '.join(a)}/>")
    return "\n".join(out)


def svg(body, view="0 0 108 108", px=432, extra_defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}" width="{px}" height="{px}">'
            f"<defs>{extra_defs}</defs>{body}</svg>\n")


ADAPTIVE = """<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@drawable/ic_launcher_background" />
    <foreground android:drawable="@drawable/ic_launcher_foreground" />
    <monochrome android:drawable="@drawable/ic_launcher_monochrome" />
</adaptive-icon>
"""


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def main():
    bg, fg, mono = background(), foreground(), monochrome()
    if "--preview" in sys.argv:
        out = sys.argv[sys.argv.index("--preview") + 1]
        os.makedirs(out, exist_ok=True)
        full = to_svg_elems(bg) + to_svg_elems(fg)
        write(os.path.join(out, "full.svg"), svg(full))
        clip = '<clipPath id="c"><circle cx="54" cy="54" r="36"/></clipPath>'
        safe = '<circle cx="54" cy="54" r="33" fill="none" stroke="#f0f" stroke-width="0.4" stroke-dasharray="1.5 1.5"/>'
        write(os.path.join(out, "circle.svg"),
              svg(f'<g clip-path="url(#c)">{full}</g>', view="18 18 72 72", extra_defs=clip))
        write(os.path.join(out, "circle_safe.svg"),
              svg(f'<g clip-path="url(#c)">{full}</g>{safe}', view="18 18 72 72", extra_defs=clip))
        sq = '<clipPath id="s"><rect x="18" y="18" width="72" height="72" rx="20"/></clipPath>'
        write(os.path.join(out, "squircle.svg"),
              svg(f'<g clip-path="url(#s)">{full}</g>', view="18 18 72 72", extra_defs=sq))
        mono_el = ('<rect width="108" height="108" fill="#1D3B2A"/>'
                   + to_svg_elems(mono).replace('fill="#FFFFFF"', 'fill="#BCEBC8"'))
        write(os.path.join(out, "mono.svg"),
              svg(f'<g clip-path="url(#c)">{mono_el}</g>', view="18 18 72 72", extra_defs=clip))
        return
    d = os.path.join(RES, "drawable")
    write(os.path.join(d, "ic_launcher_background.xml"),
          to_vector(bg, "Launcher icon background: sky, trees and water."))
    write(os.path.join(d, "ic_launcher_foreground.xml"),
          to_vector(fg, "Launcher icon foreground: rainbow trout leaping from a splash."))
    write(os.path.join(d, "ic_launcher_monochrome.xml"),
          to_vector(mono, "Themed (Material You) launcher icon silhouette."))
    a = os.path.join(RES, "mipmap-anydpi-v26")
    write(os.path.join(a, "ic_launcher.xml"), ADAPTIVE)
    write(os.path.join(a, "ic_launcher_round.xml"), ADAPTIVE)


if __name__ == "__main__":
    main()
