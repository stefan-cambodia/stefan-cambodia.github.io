#!/usr/bin/env python3
"""The equestrian statue of the Kampot riverside as a recipe (FORMAT.md, « Objets
faits de données »): the monument the game models in code
(`kampot_equestrian_statue`, src/art/props/landmark_props.gd of 3D Buggy), redone
with boxes, cylinders, cones and spheres from the same measures, to compare the
two. Prints the recipe as JSON.

    python3 tools/circuit-editor/recipes/statue_equestre_kampot.py > statue.json

The frame is the code model's: the platform's long side along X, the horse's head
to -X, the ground at 0.
"""
import json
import math
import sys

PARTS = []


def col(r, g, b):
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(v * 255))) for v in (r, g, b))


def r2(v):
    return round(v + 0.0, 2) + 0.0


def part(t, at, size, color, **more):
    p = {"t": t, "at": [r2(at[0]), r2(at[1]), r2(at[2])], "size": [max(r2(s), 0.02) for s in size], "color": color}
    rot = more.pop("rot", None)
    if rot and any(abs(a) >= 0.05 for a in rot):
        p["rot"] = [round(a, 1) + 0.0 for a in rot]
    for k, v in more.items():
        if v is not None:
            p[k] = v
    # The keys in the order the editor writes them.
    PARTS.append({k: p[k] for k in ("t", "at", "size", "rot", "color", "m", "top", "sides") if k in p})


def slab(x, z, y0, y1, w, d, color, **more):
    """A box from y0 to y1, centred on x, z."""
    part("box", (x, y0, z), (w, y1 - y0, d), color, **more)


def frustum(y0, y1, w0, d0, w1, d1, color):
    """A rectangle narrowing (or flaring) to another: a 4-sided cylinder, one ratio for both sides."""
    part("cyl", (0, y0, 0), (w0, y1 - y0, d0), color, sides=4, top=round((w1 / w0 + d1 / d0) / 2, 2))


def aim(d):
    """The turn that lays a part's own +Y along d (R = Ry.Rx.Rz, ry = 0)."""
    n = math.sqrt(sum(v * v for v in d))
    x, y, z = (v / n for v in d)
    return [math.degrees(math.atan2(z, y)), 0.0, math.degrees(math.asin(max(-1.0, min(1.0, -x))))]


def tube(a, b, across, wide, color, top=1.0, sides=6, t="cyl", **more):
    """From a to b: `across` is its size in the plane of its lean, `wide` across it."""
    d = [b[i] - a[i] for i in range(3)]
    length = math.sqrt(sum(v * v for v in d))
    extra = {} if t == "box" else {"sides": sides if sides != 12 else None, "top": None if top == 1.0 else round(max(0.0, min(2.0, top)), 2)}
    part(t, a, (across, length, wide), color, rot=aim(d), **extra, **more)


# --- the code model's measures (landmark_props.gd) ---
PLAT_W, PLAT_D, PLAT_H = 11.0, 8.0, 0.7
STEP_TOP, MOULD_TOP, BODY_W, BODY_D, BODY_TOP, TOP = 1.15, 1.5, 6.5, 3.0, 2.85, 3.3
HORSE_S = 1.45
RING_X, RING_Z, POLE_X, POLE_Z, POLE_H = 6.7, 5.2, 3.8, -2.6, 6.2

# The platform and the plinth.
slab(0, 0, 0, PLAT_H, PLAT_W, PLAT_D, col(0.36, 0.37, 0.39))
slab(0, 0, PLAT_H - 0.05, STEP_TOP, 7.8, 4.4, col(0.33, 0.34, 0.36))
STONE, LIT = col(0.46, 0.5, 0.57), col(0.54, 0.58, 0.64)
slab(0, 0, STEP_TOP - 0.02, STEP_TOP + 0.14, 7.2, 3.8, STONE)
frustum(STEP_TOP + 0.14, MOULD_TOP, 7.2, 3.8, BODY_W, BODY_D, LIT)
slab(0, 0, MOULD_TOP - 0.02, BODY_TOP, BODY_W, BODY_D, STONE)
slab(0, 0, BODY_TOP - 0.01, BODY_TOP + 0.08, BODY_W + 0.2, BODY_D + 0.2, LIT)
frustum(BODY_TOP + 0.08, TOP - 0.15, BODY_W + 0.2, BODY_D + 0.2, BODY_W + 0.6, BODY_D + 0.6, col(0.38, 0.41, 0.47))
slab(0, 0, TOP - 0.16, TOP, BODY_W + 0.6, BODY_D + 0.6, LIT)
# The relief panels front and back (a darker field), the white corner scrolls.
for e in (1, -1):
    slab(0, (BODY_D / 2 + 0.01) * e, MOULD_TOP + 0.12, MOULD_TOP + 1.22, 5.7, 0.04, col(0.39, 0.42, 0.48))
for sx in (-1, 1):
    for sz in (-1, 1):
        slab(sx * (BODY_W / 2 + 0.02), sz * (BODY_D / 2 + 0.02), BODY_TOP - 0.6, BODY_TOP, 0.2, 0.2, col(0.9, 0.9, 0.88))

# The two flagpoles: a plain dark blue flag, the five colours of the Buddhist flag.
for e, flag in ((-1, [(0.1, 0.15, 0.42)]), (1, [(0.1, 0.28, 0.72), (0.98, 0.78, 0.1), (0.84, 0.12, 0.1), (0.95, 0.95, 0.92), (0.98, 0.52, 0.1)])):
    x = POLE_X * e
    slab(x, POLE_Z, PLAT_H - 0.02, PLAT_H + 0.25, 0.36, 0.36, col(0.55, 0.57, 0.6))
    part("cyl", (x, PLAT_H, POLE_Z), (0.11, POLE_H, 0.11), col(0.88, 0.88, 0.9), sides=6, top=0.64, m="metal")
    part("sphere", (x, PLAT_H + POLE_H - 0.02, POLE_Z), (0.16, 0.16, 0.16), col(0.95, 0.75, 0.25), sides=6, m="metal")
    fw, fh, n = 1.6, 1.05, len(flag)
    for i, c in enumerate(flag):
        u = (i + 0.5) / n
        slab(x - 0.05 - u * fw, POLE_Z, PLAT_H + POLE_H - 0.12 - fh - u * 0.1, PLAT_H + POLE_H - 0.12 - u * 0.1, fw / n, 0.03, col(*c))

# The ring of white bollards with their pyramid caps, the black chains between them.
posts = [(-RING_X + 2 * RING_X * i / 7, RING_Z) for i in range(7)] + [(RING_X, RING_Z - 2 * RING_Z * i / 6) for i in range(6)] \
    + [(RING_X - 2 * RING_X * i / 7, -RING_Z) for i in range(7)] + [(-RING_X, -RING_Z + 2 * RING_Z * i / 6) for i in range(6)]
WHITE, BLACK = col(0.93, 0.93, 0.91), col(0.05, 0.05, 0.05)
for x, z in posts:
    slab(x, z, 0, 0.74, 0.3, 0.3, WHITE)
    part("cyl", (x, 0.74, z), (0.3, 0.16, 0.3), WHITE, sides=4, top=0)
for i, (x, z) in enumerate(posts):
    bx, bz = posts[(i + 1) % len(posts)]
    along_x = abs(bx - x) > abs(bz - z)
    length = math.hypot(bx - x, bz - z) - 0.3
    slab((x + bx) / 2, (z + bz) / 2, 0.42, 0.46, length if along_x else 0.04, 0.04 if along_x else length, BLACK, m="metal")

# The horse and its rider: their own frame (head to +X, real size) turned round,
# scaled up and stood on the plinth, as in the code.
BRONZE, HOOF, GOLD, CLOTH = col(0.24, 0.22, 0.18), col(0.17, 0.16, 0.13), col(0.82, 0.63, 0.27), col(0.26, 0.27, 0.2)


def H(p):
    return (-HORSE_S * p[0] + 0.17 * HORSE_S, HORSE_S * p[1] + TOP, -HORSE_S * (p[2] if len(p) > 2 else 0.0))


def S(v):
    return v * HORSE_S


def limb(a, b, ra, rb, color=BRONZE, sides=6, wide=None):
    """A round limb from a to b (the horse's frame), radius ra to rb."""
    tube(H(a), H(b), S(2 * ra), S(2 * (wide if wide else ra)), color, top=rb / ra, sides=sides, m="metal")


def blob(c, rx, ry, rz, color=BRONZE, sides=8):
    """An ellipsoid centred on c (the horse's frame)."""
    x, y, z = H(c)
    part("sphere", (x, y - S(ry), z), (S(2 * rx), S(2 * ry), S(2 * rz)), color, sides=None if sides == 12 else sides, m="metal")


# The barrel: the rump, the chest, the belly between them.
blob((-0.48, 1.2, 0), 0.4, 0.34, 0.29, sides=10)
blob((0.42, 1.2, 0), 0.37, 0.37, 0.3, sides=10)
tube(H((-0.5, 1.17, 0)), H((0.45, 1.17, 0)), S(0.68), S(0.59), BRONZE, sides=10, m="metal")
# The neck up to the poll, the head down the face, the ears, the mane along the crest.
tube(H((0.5, 1.3, 0)), H((1.07, 2.03, 0)), S(0.6), S(0.36), BRONZE, top=0.4, sides=8, m="metal")
POLL, HEAD = (1.07, 1.99), (0.5, -0.866)
tube(H((POLL[0] - HEAD[0] * 0.05, POLL[1] - HEAD[1] * 0.05, 0)), H((POLL[0] + HEAD[0] * 0.6, POLL[1] + HEAD[1] * 0.6, 0)), S(0.25), S(0.2), BRONZE, top=0.52, sides=6, m="metal")
tube(H((POLL[0] + HEAD[0] * 0.38, POLL[1] + HEAD[1] * 0.38, 0)), H((POLL[0] + HEAD[0] * 0.42, POLL[1] + HEAD[1] * 0.42, 0)), S(0.2), S(0.17), GOLD, sides=6, m="metal")
for e in (-1, 1):
    limb((1.05, 2.02, 0.05 * e), (1.08, 2.17, 0.075 * e), 0.035, 0.004, sides=3)
tube(H((0.5, 1.56, 0)), H((1.03, 2.12, 0)), S(0.1), S(0.04), col(0.2, 0.18, 0.15), t="box", m="metal")
# The legs: the far foreleg planted, the near one raised, the hind legs striding.
LEGS = [
    ([(0.56, 1.05, 0.14), (0.55, 0.5, 0.14), (0.5, 0.14, 0.14), (0.55, 0.0, 0.14)], [0.13, 0.06, 0.05, 0.064]),
    ([(0.56, 1.05, -0.14), (0.85, 0.66, -0.15), (0.81, 0.33, -0.15), (0.69, 0.2, -0.15)], [0.13, 0.062, 0.05, 0.064]),
    ([(-0.5, 1.12, 0.16), (-0.36, 0.86, 0.17), (-0.56, 0.52, 0.16), (-0.47, 0.15, 0.16), (-0.42, 0.0, 0.16)], [0.17, 0.11, 0.065, 0.05, 0.064]),
    ([(-0.56, 1.12, -0.16), (-0.46, 0.86, -0.17), (-0.76, 0.5, -0.16), (-0.8, 0.15, -0.16), (-0.78, 0.0, -0.16)], [0.17, 0.11, 0.065, 0.05, 0.064]),
]
for pts, radii in LEGS:
    for i in range(len(pts) - 1):
        last = i == len(pts) - 2
        limb(pts[i], pts[i + 1], radii[i] + (0.006 if last else 0), radii[i + 1] + (0.006 if last else 0), HOOF if last else BRONZE)
# The tail: thick at its root, swinging out and down to a tip.
TAIL = [(-0.84, 1.42, 0), (-1.08, 1.12, 0.02), (-1.08, 0.66, 0.06), (-1.02, 0.56, 0.06)]
for i, (ra, rb) in enumerate(((0.07, 0.115), (0.115, 0.08), (0.08, 0.025))):
    limb(TAIL[i], TAIL[i + 1], ra, rb)
# The saddle cloth on each flank: its gilt border, the cloth on it.
for e in (-1, 1):
    x, y, _ = H((0.09, 0.98, 0))
    slab(x, -S(0.3) * e, y, y + S(0.5), S(0.7), 0.04, GOLD, m="metal")
    slab(x, -S(0.315) * e, y + S(0.05), y + S(0.47), S(0.62), 0.04, CLOTH)

# The rider: a belted tunic, gilt epaulettes, a bare head, boots in the stirrups, a sword.
def waist(x, y0, y1, deep, wide, top, color=BRONZE):
    cx, cy, _ = H((x, y0, 0))
    part("cyl", (cx, cy, 0), (S(deep), S(y1 - y0), S(wide)), color, sides=6, top=None if top == 1 else top, m="metal")


waist(0.165, 1.56, 1.75, 0.26, 0.4, 0.86)
waist(0.18, 1.75, 1.81, 0.22, 0.35, 1, GOLD)
waist(0.19, 1.81, 2.14, 0.2, 0.34, 1.28)
waist(0.213, 2.14, 2.22, 0.24, 0.44, 0.6)
waist(0.22, 2.2, 2.32, 0.14, 0.14, 0.85)
blob((0.24, 2.41, 0), 0.105, 0.125, 0.095)
for pts in ([(0.21, 2.12, 0.19), (0.38, 2.02, 0.18), (0.58, 1.98, 0.08)], [(0.21, 2.12, -0.19), (0.26, 1.88, -0.25), (0.43, 1.79, -0.12)]):
    limb(pts[0], pts[1], 0.062, 0.05, sides=5)
    limb(pts[1], pts[2], 0.05, 0.04, sides=5)
    d = [pts[2][i] - pts[1][i] for i in range(3)]
    n = math.sqrt(sum(v * v for v in d))
    blob([pts[2][i] + d[i] / n * 0.04 for i in range(3)], 0.045, 0.04, 0.04, sides=6)
for e in (-1, 1):
    hip, knee, ankle = (0.16, 1.6, 0.12 * e), (0.42, 1.33, 0.35 * e), (0.33, 0.93, 0.34 * e)
    limb(hip, knee, 0.11, 0.08)
    limb(knee, ankle, 0.075, 0.06)
    fx, fy, fz = H((ankle[0] + 0.07, ankle[1] - 0.075, ankle[2]))
    part("box", (fx, fy, fz), (S(0.22), S(0.07), S(0.09)), BRONZE, rot=[0, 0, -8.6], m="metal")
    ex, ey, ez = H((0.21, 2.165, 0.2 * e))
    part("cyl", (ex, ey, ez), (S(0.13), S(0.055), S(0.14)), GOLD, sides=6, top=0.6, m="metal")
limb((0.12, 1.72, -0.3), (-0.06, 1.02, -0.39), 0.026, 0.02, sides=4)
hx, hy, hz = H((0.13, 1.72, -0.3))
part("box", (hx, hy, hz), (S(0.05), S(0.12), S(0.05)), GOLD, m="metal")

RECIPE = {"name": "Statue équestre de Kampot (recette)", "parts": PARTS, "by": "Claude", "updated": "2026-12-04T00:00:00Z"}

if __name__ == "__main__":
    json.dump(RECIPE, sys.stdout, ensure_ascii=False, indent=1)
    sys.stdout.write("\n")
