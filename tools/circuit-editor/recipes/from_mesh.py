#!/usr/bin/env python3
"""A recipe (FORMAT.md, « Objets faits de données ») from a 3D model: the shape of a
GLB file, as Chantrea 3D Factory makes them from photos (photogrammetry, TripoSR,
TRELLIS) or as any program exports them, reduced to boxes in its own colours, and
what is round (a tank, a stupa's bell, a spire, a trunk) to cylinders and cones. The
model does the shape; this only rewrites it in the parts the game builds, so the
author starts in the workshop from a recipe of the right size and colours instead
of an empty one. Nothing is invented here: what the model lacks, the recipe lacks.

    python3 from_mesh.py model.glb --height 6.5 --name "Stupa blanc" > recette.json
    python3 from_mesh.py model.glb --picture cote-a-cote.png --report mesure.json
    python3 from_mesh.py model.glb --compare autre_recette.json --picture p.png
    python3 from_mesh.py --recipe recette.json --picture p.png    (a recipe alone)
    python3 from_mesh.py selftest

The recipe is printed (or written with --out) as one kind, the text the workshop's
« La recette en texte (JSON) » takes with « Appliquer ce texte ».

How: the model's surface is sampled (its texture or vertex colours under its base
colour). On a fine grid, the cells the samples mark and those no path from the
sides or the top reaches are solid (a shell open underneath is solid; the room under
a house on stilts, a lattice, stay empty; a hollow model with a doorway is filled,
see solid_of). The fine cells are gathered into larger ones (solid when half full,
or crossed by something thin: a pole, a flag). The colours are reduced to a few
(k-means in Lab over the surface), each visible cell taking the one most of its
seen points have, faces turned to the sky counting more. Round columns become
cylinders and cones; the rest is merged into boxes of one colour, each face brought
back to the model on the fine grid. The cells grow until the parts are no more than
--parts; a few fine grids are tried and the recipe closest to the model kept. The
measure (--report) is the surface F-score at 1 % and 3 % of the object's size, and a
picture (--picture) shows the model and the recipe from the front, the side and
three quarters, each lit the same.

The model's frame is glTF's: +Y up. Its front is taken as +Z, the recipe's front
(--turn turns it about Y first). Its centre on the ground becomes the recipe's
origin. --height sets its height in metres (a generative model has no scale);
without, --scale (default 1: the model is in metres).

Needs numpy and Pillow, nothing else; deterministic (the same file gives the same
recipe).
"""
import argparse
import base64
import json
import math
import os
import struct
import sys

import numpy as np

FORMAT_LIMITS = {"xz": 40.0, "y_lo": -5.0, "y_hi": 60.0, "size_lo": 0.02, "size_hi": 60.0, "parts": 200, "cost": 3000}
BOX_COST = 12
COST_MAX = 2950  # FORMAT's 3 000, with room for rounding
# The radius of the ball that finds the outside through openings no narrower than
# a tenth of the object (a doorway into a hollow model is narrower), as a part of
# its size.
BALL = 0.05

# --- colours -----------------------------------------------------------------


def srgb_to_lin(c):
    c = np.asarray(c, dtype=np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(c):
    c = np.clip(np.asarray(c, dtype=np.float64), 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def lin_to_lab(c):
    """Linear sRGB (D65) to CIE Lab, for distances between colours as one sees them."""
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = np.asarray(c, dtype=np.float64) @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def hex_of_lin(c):
    s = np.round(lin_to_srgb(c) * 255).astype(int)
    return "#%02x%02x%02x" % tuple(int(v) for v in s[:3])


def lin_of_hex(h):
    h = h.lstrip("#")
    return srgb_to_lin(np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]))


# --- glTF binary ---------------------------------------------------------------

_COMP = {5120: ("b", 1, 127.0), 5121: ("B", 1, 255.0), 5122: ("h", 2, 32767.0), 5123: ("H", 2, 65535.0),
         5125: ("I", 4, None), 5126: ("f", 4, None)}
_NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


class Mesh:
    """Triangles in one frame: positions (n, 3), faces (m, 3), and for each face
    corner its colour (m, 3, 3) linear, before any texture; uv (m, 3, 2) and the
    texture (h, w, 3) linear when it has one, per material group."""

    def __init__(self):
        self.groups = []  # (verts (m,3,3), colours (m,3,3), uv or None, texture or None)

    def add(self, tri, col, uv=None, tex=None):
        if len(tri):
            self.groups.append((np.asarray(tri, np.float64), np.asarray(col, np.float64), uv, tex))

    def bounds(self):
        v = np.concatenate([g[0].reshape(-1, 3) for g in self.groups])
        return v.min(0), v.max(0)

    def transformed(self, f):
        out = Mesh()
        for tri, col, uv, tex in self.groups:
            out.groups.append((f(tri.reshape(-1, 3)).reshape(tri.shape), col, uv, tex))
        return out


def read_glb(path):
    data = open(path, "rb").read()
    if data[:4] != b"glTF":
        raise SystemExit("%s: not a binary glTF (.glb)" % path)
    pos, chunks = 12, {}
    while pos < len(data):
        n, kind = struct.unpack("<I4s", data[pos:pos + 8])
        chunks[kind] = data[pos + 8:pos + 8 + n]
        pos += 8 + n
    gltf = json.loads(chunks[b"JSON"])
    binary = chunks.get(b"BIN\x00", b"")
    base = os.path.dirname(os.path.abspath(path))

    def buffer_bytes(i):
        b = gltf["buffers"][i]
        if "uri" not in b:
            return binary
        if b["uri"].startswith("data:"):
            return base64.b64decode(b["uri"].split(",", 1)[1])
        return open(os.path.join(base, b["uri"]), "rb").read()

    def view_bytes(i):
        v = gltf["bufferViews"][i]
        b = buffer_bytes(v.get("buffer", 0))
        o = v.get("byteOffset", 0)
        return b[o:o + v["byteLength"]], v.get("byteStride")

    def accessor(i):
        a = gltf["accessors"][i]
        fmt, size, norm = _COMP[a["componentType"]]
        nc = _NCOMP[a["type"]]
        count = a["count"]
        if "bufferView" not in a:
            return np.zeros((count, nc)), a
        raw, stride = view_bytes(a["bufferView"])
        off = a.get("byteOffset", 0)
        stride = stride or size * nc
        dt = np.dtype("<" + fmt)
        out = np.empty((count, nc), dtype=np.float64)
        arr = np.frombuffer(raw, dtype=np.uint8)
        for c in range(nc):
            start = off + c * size
            col = np.ndarray((count,), dtype=dt, buffer=arr, offset=start, strides=(stride,))
            out[:, c] = col
        return out, a

    def image(i):
        from PIL import Image
        import io
        img = gltf["images"][i]
        if "bufferView" in img:
            raw, _ = view_bytes(img["bufferView"])
        elif img.get("uri", "").startswith("data:"):
            raw = base64.b64decode(img["uri"].split(",", 1)[1])
        else:
            raw = open(os.path.join(base, img["uri"]), "rb").read()
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        return srgb_to_lin(np.asarray(im, dtype=np.float64) / 255.0)

    textures = {}
    mesh = Mesh()

    def node_matrix(nd):
        if "matrix" in nd:
            return np.array(nd["matrix"], dtype=np.float64).reshape(4, 4).T
        t = np.array(nd.get("translation", [0, 0, 0]), dtype=np.float64)
        x, y, z, w = nd.get("rotation", [0, 0, 0, 1])
        r = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                      [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        s = np.array(nd.get("scale", [1, 1, 1]), dtype=np.float64)
        m = np.eye(4)
        m[:3, :3] = r * s
        m[:3, 3] = t
        return m

    def prim(p, world):
        if p.get("mode", 4) != 4:
            return
        at = p["attributes"]
        v, _ = accessor(at["POSITION"])
        v = v[:, :3] @ world[:3, :3].T + world[:3, 3]
        n = len(v)
        idx = accessor(p["indices"])[0][:, 0].astype(np.int64) if "indices" in p else np.arange(n)
        f = idx[: len(idx) // 3 * 3].reshape(-1, 3)
        col = np.ones((n, 3))
        if "COLOR_0" in at:
            c, a = accessor(at["COLOR_0"])
            norm = _COMP[a["componentType"]][2]
            if norm:
                c = c / norm
            col = c[:, :3]
        factor = np.ones(3)
        tex = None
        uv = None
        if "material" in p:
            pbr = gltf["materials"][p["material"]].get("pbrMetallicRoughness", {})
            factor = np.array(pbr.get("baseColorFactor", [1, 1, 1, 1])[:3], dtype=np.float64)
            bt = pbr.get("baseColorTexture")
            if bt is not None and ("TEXCOORD_%d" % bt.get("texCoord", 0)) in at:
                src = gltf["textures"][bt["index"]].get("source")
                if src is not None:
                    if src not in textures:
                        textures[src] = image(src)
                    tex = textures[src]
                    uvs, a = accessor(at["TEXCOORD_%d" % bt.get("texCoord", 0)])
                    norm = _COMP[a["componentType"]][2]
                    if norm:
                        uvs = uvs / norm
                    uv = uvs[f]
        mesh.add(v[f], (col * factor)[f], uv, tex)

    def walk(i, parent):
        nd = gltf["nodes"][i]
        world = parent @ node_matrix(nd)
        if "mesh" in nd:
            for p in gltf["meshes"][nd["mesh"]]["primitives"]:
                prim(p, world)
        for c in nd.get("children", []):
            walk(c, world)

    scene = gltf.get("scenes", [{"nodes": list(range(len(gltf.get("nodes", []))))}])[gltf.get("scene", 0)]
    for i in scene["nodes"]:
        walk(i, np.eye(4))
    if not mesh.groups:
        raise SystemExit("%s: no triangles" % path)
    return mesh


# --- a recipe as triangles (FORMAT.md's shapes, to the letter) -----------------


def _rot(r):
    rx, ry, rz = (math.radians(a) for a in r)
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Ry @ Rx @ Rz


def _quads(rings):
    """Triangles between successive rings of points (each (k, 3)), closed around."""
    tris = []
    for a, b in zip(rings, rings[1:]):
        k = len(a)
        for i in range(k):
            j = (i + 1) % k
            tris += [(a[i], b[i], b[j]), (a[i], b[j], a[j])]
    return tris


def part_triangles(p):
    t = p.get("t")
    l, h, d = (float(s) for s in p["size"])
    tris = []
    if t == "box" or t == "roof":
        x, z = l / 2, d / 2
        if t == "box":
            c = [(-x, 0, -z), (x, 0, -z), (x, 0, z), (-x, 0, z), (-x, h, -z), (x, h, -z), (x, h, z), (-x, h, z)]
            for q in ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
                tris += [(c[q[0]], c[q[1]], c[q[2]]), (c[q[0]], c[q[2]], c[q[3]])]
        else:
            a, b, cc, dd, e, f = (-x, 0, -z), (x, 0, -z), (x, 0, z), (-x, 0, z), (-x, h, 0), (x, h, 0)
            tris += [(a, b, cc), (a, cc, dd), (dd, cc, f), (dd, f, e), (a, e, f), (a, f, b), (a, dd, e), (b, f, cc)]
    elif t == "cyl":
        n = int(p.get("sides", 12))
        top = float(p.get("top", 1))
        k = 1 / math.cos(math.pi / n)
        ring = [((2 * i + 1) * math.pi / n) for i in range(n)]
        base = [(math.cos(a) * k * l / 2, 0.0, math.sin(a) * k * d / 2) for a in ring]
        up = [(x * top, h, z * top) for x, _, z in base]
        tris += _quads([base, up])
        tris += [((0, 0, 0), base[(i + 1) % n], base[i]) for i in range(n)]
        tris += [((0, h, 0), up[i], up[(i + 1) % n]) for i in range(n)]
    elif t == "sphere":
        n = int(p.get("sides", 12))
        m = max(4, round(2 * n / 3))
        rings = []
        for j in range(m + 1):
            phi = math.pi * j / m
            y = h / 2 - math.cos(phi) * h / 2
            r = math.sin(phi)
            rings.append([(math.cos(2 * math.pi * i / n) * r * l / 2, y, math.sin(2 * math.pi * i / n) * r * d / 2) for i in range(n)])
        tris += _quads(rings)
    else:
        return None
    tri = np.array(tris, dtype=np.float64)
    tri = tri @ _rot(p.get("rot", [0, 0, 0])).T + np.array(p["at"], dtype=np.float64)
    return tri


def recipe_mesh(recipe):
    mesh = Mesh()
    for p in recipe["parts"]:
        tri = part_triangles(p)
        if tri is not None:
            col = np.broadcast_to(lin_of_hex(p["color"]), tri.shape).copy()
            mesh.add(tri, col)
    return mesh


# --- sampling and the grid -----------------------------------------------------


def sample(mesh, n, seed=0):
    """n points on the surface, spread by area: positions, colours (linear), normals."""
    rng = np.random.default_rng(seed)
    areas = []
    for tri, _, _, _ in mesh.groups:
        areas.append(0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1))
    total = sum(a.sum() for a in areas)
    P, C, N = [], [], []
    for (tri, col, uv, tex), a in zip(mesh.groups, areas):
        k = int(round(n * a.sum() / total)) if total > 0 else 0
        if k == 0 or a.sum() <= 0:
            continue
        face = rng.choice(len(tri), size=k, p=a / a.sum())
        r1, r2 = rng.random(k), rng.random(k)
        s = np.sqrt(r1)
        w = np.stack([1 - s, s * (1 - r2), s * r2], axis=1)
        P.append(np.einsum("ki,kij->kj", w, tri[face]))
        c = np.einsum("ki,kij->kj", w, col[face])
        if tex is not None:
            t = np.einsum("ki,kij->kj", w, uv[face])
            hh, ww = tex.shape[:2]
            px = (np.floor((t[:, 0] % 1.0) * ww).astype(int)) % ww
            py = (np.floor((t[:, 1] % 1.0) * hh).astype(int)) % hh
            c = c * tex[py, px]
        C.append(c)
        nn = np.cross(tri[face, 1] - tri[face, 0], tri[face, 2] - tri[face, 0])
        N.append(nn / np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-12))
    return np.concatenate(P), np.concatenate(C), np.concatenate(N)


class Grid:
    """Cells of side c over the box lo..hi, an empty cell or more of margin on the
    sides and above, none below the ground. Indexed [y, z, x]. The cells are shifted
    by an odd fraction of their side, so that a face of a model made of boxes (the
    game's, a recipe) rarely falls on the limit between two cells, where rounding
    would scatter its points on both."""

    def __init__(self, lo, hi, c, margin=1):
        self.c = c
        self.ground = float(lo[1])
        m = margin + 0.537
        self.o = np.array([lo[0] - m * c, lo[1] - 0.137 * c, lo[2] - m * c])
        top = np.array([hi[0] + margin * c, hi[1] + margin * c, hi[2] + margin * c])
        self.n = np.maximum(np.ceil((top - self.o) / c).astype(int), 1)  # x, y, z

    def coarse(self, s):
        """The grid of cells s times as large, on the same corner."""
        g = Grid.__new__(Grid)
        g.c, g.ground, g.o = self.c * s, self.ground, self.o
        g.n = -(-self.n // s)
        return g

    def shape(self):
        return (self.n[1], self.n[2], self.n[0])

    def cells(self, P):
        i = np.floor((P - self.o) / self.c).astype(int)
        i = np.clip(i, 0, self.n - 1)
        return i[:, 1], i[:, 2], i[:, 0]


def solid_of(grid, P, ball=0):
    """The cells the surface P marks, then filled: what no path through empty cells
    from the sides or the top reaches, and that is closed in the five directions
    (along x and z both ways, and above: the room under a house on stilts, which
    the things stood around it close at the grid's scale, stays empty; the inside
    of a box without a bottom is still filled). With `ball` (in cells), also what
    a ball of that radius cannot reach, in pockets with a small mouth: the inside
    of a model with a doorway (a stupa's niche) is filled, not left a shell. Only covered room counts (a line upwards meets the surface): the
    ring between a plinth and the chains around it, open to the sky, stays empty."""
    surf = np.zeros(grid.shape(), dtype=bool)
    surf[grid.cells(P)] = True
    empty = ~surf
    seed = np.zeros_like(surf)
    seed[:, 0, :] = seed[:, -1, :] = True
    seed[:, :, 0] = seed[:, :, -1] = True
    seed[-1, :, :] = True
    out = _flood(empty, seed & empty)
    closed = _bounded(surf)
    shut = ~out & (closed == 5)
    if ball > 0:
        room = empty.copy()  # where the ball's centre fits
        for _ in range(ball):
            room = _erode(room)
        far = _flood(room, seed & room)
        for _ in range(ball):
            far = _dilate(far)
        covered = np.flip(np.logical_or.accumulate(np.flip(surf, 0), axis=0), 0)
        shut |= _pockets(~far & empty & ~shut & covered, far)
    return surf, shut | surf


def _pockets(pocket, far):
    """Of the room the ball does not reach, the pockets whose mouth (their cells
    next to where the ball goes) is small beside their volume: a hall behind a
    doorway, not the open space under a house on stilts. Each pocket is filled
    when its mouth is under its volume to the power 2/3 (the area of a cube of
    that volume)."""
    if not pocket.any():
        return pocket
    zs = np.nonzero(pocket)
    lo = [int(a.min()) for a in zs]
    hi = [int(a.max()) + 1 for a in zs]
    crop = tuple(slice(a, b) for a, b in zip(lo, hi))
    m = pocket[crop]
    BIG = np.iinfo(np.int64).max
    lab = np.where(m, np.arange(m.size).reshape(m.shape), BIG)
    while True:
        n = lab.copy()
        for ax in range(3):
            a = [slice(None)] * 3
            b = [slice(None)] * 3
            a[ax], b[ax] = slice(1, None), slice(None, -1)
            n[tuple(a)] = np.minimum(n[tuple(a)], lab[tuple(b)])
            n[tuple(b)] = np.minimum(n[tuple(b)], lab[tuple(a)])
        n = np.where(m, n, BIG)
        if np.array_equal(n, lab):
            break
        lab = n
    mouth = m & _dilate(far)[crop]
    ids, inv = np.unique(lab[m], return_inverse=True)
    vol = np.bincount(inv)
    mo = np.bincount(inv, weights=mouth[m])
    keep = mo < vol ** (2 / 3)
    out = np.zeros_like(pocket)
    sub = np.zeros(m.shape, dtype=bool)
    sub[m] = keep[inv]
    out[crop] = sub
    return out


def _erode(m):
    e = m.copy()
    e[1:] &= m[:-1]
    e[:-1] &= m[1:]
    e[:, 1:] &= m[:, :-1]
    e[:, :-1] &= m[:, 1:]
    e[:, :, 1:] &= m[:, :, :-1]
    e[:, :, :-1] &= m[:, :, 1:]
    return e


def _dilate(m):
    d = m.copy()
    d[1:] |= m[:-1]
    d[:-1] |= m[1:]
    d[:, 1:] |= m[:, :-1]
    d[:, :-1] |= m[:, 1:]
    d[:, :, 1:] |= m[:, :, :-1]
    d[:, :, :-1] |= m[:, :, 1:]
    return d


def _flood(empty, out):
    """The empty cells a path through empty cells reaches from `out`: each sweep
    along an axis fills every run of empty cells that holds a reached one, the
    three axes in turn until nothing changes (a few sweeps, however long the
    path)."""
    still = 0
    ax = 0
    while still < 3:
        e = np.moveaxis(empty, ax, -1)
        r = np.moveaxis(out, ax, -1)
        A = e.shape[-1]
        e2 = e.reshape(-1, A)
        seg = np.cumsum(~e2, axis=1) + (np.arange(e2.shape[0]) * (A + 1))[:, None]
        hit = np.zeros(e2.shape[0] * (A + 1), dtype=bool)
        hit[seg[r.reshape(-1, A)]] = True
        new = np.moveaxis((hit[seg] & e2).reshape(e.shape), -1, ax)
        still = still + 1 if np.array_equal(new, out) else 0
        out = new
        ax = (ax + 1) % 3
    return out


def _bounded(surf):
    """For each cell, in how many of the five directions (+x, -x, +z, -z, +y) a
    straight line from it meets the surface."""
    b = np.zeros(surf.shape, dtype=np.int8)
    for ax in (1, 2):
        b += np.flip(np.logical_or.accumulate(np.flip(surf, ax), axis=ax), ax)
        b += np.logical_or.accumulate(surf, axis=ax)
    b += np.flip(np.logical_or.accumulate(np.flip(surf, 0), axis=0), 0)
    return b


# --- colours of the cells --------------------------------------------------------


# Two colours closer than this in Lab are one paint (shades of the same wood, a
# stone in light and shade): the palette keeps its places for the others.
SAME_PAINT = 16.0


def palette(colours, weights, k):
    """k colours (or fewer) for the surface: k-means in Lab over a histogram of
    the colours (boxes of 4 units, each weighed by how much surface it covers),
    seeded by the heaviest then each time the box farthest from the colours chosen
    times its weight: a wide roof wins its colour before a speck of a bright one.
    Deterministic."""
    lab0 = lin_to_lab(colours)
    key = np.floor(lab0 / 4.0).astype(np.int64)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    w = np.bincount(inv, weights=weights)
    lab = np.stack([np.bincount(inv, weights=weights * lab0[:, j]) for j in range(3)], axis=1) / w[:, None]
    lin_h = np.stack([np.bincount(inv, weights=weights * colours[:, j]) for j in range(3)], axis=1) / w[:, None]
    colours, weights = lin_h, w
    k = max(1, min(k, len(lab)))
    centres = [lab[np.argmax(weights)]]
    for _ in range(1, k):
        d = np.min([np.sum((lab - c) ** 2, axis=1) for c in centres], axis=0) * weights
        d[np.min([np.sum((lab - c) ** 2, axis=1) for c in centres], axis=0) < SAME_PAINT ** 2] = 0
        if d.max() <= 1e-9:
            break
        centres.append(lab[np.argmax(d)])
    centres = np.array(centres)
    for _ in range(30):
        lab_d = np.stack([np.sum((lab - c) ** 2, axis=1) for c in centres], axis=1)
        a = np.argmin(lab_d, axis=1)
        new = np.array([np.average(lab[a == j], axis=0, weights=weights[a == j]) if np.any(a == j) else centres[j] for j in range(len(centres))])
        if np.allclose(new, centres):
            break
        centres = new
    lab_d = np.stack([np.sum((lab - c) ** 2, axis=1) for c in centres], axis=1)
    a = np.argmin(lab_d, axis=1)
    keep = [j for j in range(len(centres)) if np.any(a == j)]
    lin = np.array([np.average(colours[a == j], axis=0, weights=weights[a == j]) for j in keep])
    order = sorted(range(len(keep)), key=lambda i: -weights[a == keep[i]].sum())  # the most surface first
    lin = lin[order]
    remap = {keep[i]: n for n, i in enumerate(order)}
    return lin, np.array([remap[j] for j in a])[inv]


def smooth_labels(labels, surf, k, passes):
    """Each surface cell takes the colour most surface cells around it (and itself) have."""
    for _ in range(passes):
        votes = np.zeros((k,) + labels.shape, dtype=np.int16)
        for j in range(k):
            m = (labels == j) & surf
            pad = np.pad(m, 1)
            acc = np.zeros(labels.shape, dtype=np.int16)
            for dy in (0, 1, 2):
                for dz in (0, 1, 2):
                    for dx in (0, 1, 2):
                        acc += pad[dy:dy + labels.shape[0], dz:dz + labels.shape[1], dx:dx + labels.shape[2]]
            votes[j] = acc + m  # its own colour counts twice: a tie keeps it
        best = np.argmax(votes, axis=0)
        labels = np.where(surf, best, labels)
    return labels


# --- cells into boxes ------------------------------------------------------------

EMPTY, INSIDE = -2, -1


def boxes_of(lab, allowed):
    """Greedy boxes over the cells: from the lowest unassigned cell, grow along x,
    then z, then y (and z, x, y: the bigger wins), over cells that may take the
    box's colour. `allowed` gives each cell the colours it may take, as bits: a
    visible cell its own and, on the line between two paints, the other one most of
    its points have; a hidden inside cell any (-1); an empty cell none (0).
    Returns (y0, z0, x0, y1, z1, x1, colours it may take) with ends exclusive."""
    taken = allowed == 0
    out = []
    Y, Z, X = lab.shape

    def fits(sl, mask):
        if taken[sl].any():
            return 0
        return mask & int(np.bitwise_and.reduce(allowed[sl], axis=None))

    def grow(y, z, x, order):
        mask = int(allowed[y, z, x])
        e = {"x": x + 1, "z": z + 1, "y": y + 1}
        for axis in order:
            while True:
                if axis == "x" and e["x"] < X:
                    sl = (slice(y, e["y"]), slice(z, e["z"]), slice(e["x"], e["x"] + 1))
                elif axis == "z" and e["z"] < Z:
                    sl = (slice(y, e["y"]), slice(e["z"], e["z"] + 1), slice(x, e["x"]))
                elif axis == "y" and e["y"] < Y:
                    sl = (slice(e["y"], e["y"] + 1), slice(z, e["z"]), slice(x, e["x"]))
                else:
                    break
                m = fits(sl, mask)
                if not m:
                    break
                mask = m
                e[axis] += 1
        return (e["y"] - y) * (e["z"] - z) * (e["x"] - x), (y, z, x, e["y"], e["z"], e["x"], mask)

    for y, z, x in np.argwhere(~taken):
        if taken[y, z, x]:
            continue
        best = max((grow(y, z, x, o) for o in (("x", "z", "y"), ("z", "x", "y"))), key=lambda r: r[0])[1]
        y0, z0, x0, y1, z1, x1, _ = best
        taken[y0:y1, z0:z1, x0:x1] = True
        out.append(best)
    return out


def colour_of(box, mask, lab, K, main):
    """The colour a box is painted: of those all its cells may take, the one most
    of its visible cells have."""
    y0, z0, x0, y1, z1, x1 = box
    if mask == -1 or mask & ((1 << K) - 1) == (1 << K) - 1:
        cand = list(range(K))
    else:
        cand = [k for k in range(K) if mask >> k & 1]
    sub = lab[y0:y1, z0:z1, x0:x1]
    counts = [(int(np.sum(sub == k)), -k) for k in cand]
    best = max(counts)
    return -best[1] if best[0] > 0 else (main if main in cand else cand[0])


# --- the whole conversion ------------------------------------------------------------


def normalise(mesh, height=None, scale=1.0, turn=0.0):
    a = math.radians(turn)
    R = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])
    m = mesh.transformed(lambda v: v @ R.T)
    lo, hi = m.bounds()
    s = height / (hi[1] - lo[1]) if height else scale
    centre = np.array([(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2])
    return m.transformed(lambda v: (v - centre) * s)


def convert(mesh, parts=190, colours=8, samples=400000, name="Objet", fine_cells=120, smooth=2, cylinders=True):
    P, C, NRM = sample(mesh, samples)
    # The palette from the samples themselves (a cell's mean would mix two colours
    # where they meet), each sample then labelled by its nearest colour. At each
    # size of cell the full palette is tried, then six colours; from cells of a
    # fifth of the fine grid's and larger, four and three too. Measured on the
    # game's objects: six colours keep what marks a monument (a dark horse on a
    # grey plinth, a flag) at little cost in boxes, three cost it for little
    # gain; a mottled texture, as a photographed one, needs fewer colours to keep
    # its shape.
    step = max(1, len(C) // 40000)
    lab_s = lin_to_lab(C)
    by_k = {}

    def level(k):
        if k not in by_k:
            pal, _ = palette(C[::step], np.ones(len(C[::step])), k)
            lab_pal = lin_to_lab(pal)
            by_k[k] = (pal, np.argmin(np.stack([np.sum((lab_s - c) ** 2, axis=1) for c in lab_pal], axis=1), axis=1))
        return by_k[k]
    lo, hi = P.min(0), P.max(0)
    extent = float(np.max(hi - lo))
    # What is solid is settled once, on a fine grid: there the gaps of a lattice,
    # the room between stilts, stay open. A box cell is then solid when the fine
    # cells fill 30 % of it or more, or when something crosses it from face to
    # opposite face (a pole, a leg, a thin roof or flag), so thin parts stay.
    ball = max(2, round(fine_cells * BALL))
    fine = Grid(lo, hi, extent / fine_cells, margin=ball + 2)
    fsolid = solid_of(fine, P, ball)[1]
    front = fsolid[fine.cells(P + NRM * fine.c * 1.01)]
    back = fsolid[fine.cells(P - NRM * fine.c * 1.01)]
    seen = ~(front & back)  # a face between two pieces of the model, hidden, has solid on both sides
    # The game is seen from above, as the workshop's view: a face turned to the
    # sky counts up to three times one turned sideways or down (a roof's tiles
    # before the dark underside of its eaves). Its outer side is the empty one.
    up = np.where(front, -NRM[:, 1], NRM[:, 1])
    wvote = 1.0 + 2.0 * np.clip(up, 0.0, 1.0)
    tried = []
    s = 2
    done = False
    while not done:
        grid = fine.coarse(s)
        solid = _coarsen(fsolid, s)
        shape = solid.shape
        ncell = int(np.prod(shape))
        flat = np.ravel_multi_index(grid.cells(P), shape)
        visible = solid & ~_enclosed(solid)
        cells = int(max(shape))
        ks = [colours, 6] if s < 5 else [colours, 6, 4, 3]
        for k in sorted({min(k, colours) for k in ks}, reverse=True):
            pal, sl = level(k)
            K = len(pal)
            votes = np.bincount(flat[seen] * K + sl[seen], weights=wvote[seen], minlength=ncell * K).reshape(ncell, K)
            hidden = np.bincount(flat * K + sl, weights=wvote, minlength=ncell * K).reshape(ncell, K)
            none = votes.sum(1) == 0
            votes[none] = hidden[none]  # no point seen: all of them
            has = (votes.sum(1) > 0).reshape(shape)
            lab = np.full(ncell, EMPTY, dtype=np.int64)
            lab[solid.ravel()] = INSIDE
            v = visible.ravel() & has.ravel()
            lab[v] = np.argmax(votes[v], axis=1)
            lab = lab.reshape(shape)
            lab = np.where(visible & has, smooth_labels(lab, visible & has, K, smooth), lab)
            # A cell on the line between two paints may also take the other one
            # most of its points have (30 % of them or more).
            share = votes / np.maximum(votes.sum(1, keepdims=True), 1)
            bits = (share >= 0.3).astype(np.int64) << np.arange(K)
            allowed = np.where(lab.ravel() >= 0, bits.sum(1) | (1 << np.maximum(lab.ravel(), 0)), 0)
            allowed[lab.ravel() == INSIDE] = -1
            allowed = allowed.reshape(shape)
            rounds = _round_parts(solid, lab, fsolid, s, fine, K) if cylinders else []
            for r in rounds:
                allowed[r["cells"]] = 0
            boxes = boxes_of(lab, allowed)
            count = len(boxes) + len(rounds)
            cost = BOX_COST * len(boxes) + sum(part_cost(r["part"]) for r in rounds)
            tried.append((cells, K, len(boxes), len(rounds)))
            if (count <= parts and cost <= COST_MAX) or cells <= 6:
                done = True
                break
        if not done:
            s += 1
    weight = np.bincount(sl, minlength=K)
    main = int(np.argmax(weight))  # for a box of hidden cells only
    c = grid.c
    out = []
    for y0, z0, x0, y1, z1, x1, mask in boxes:
        colour = colour_of((y0, z0, x0, y1, z1, x1), mask, lab, len(pal), main)
        # In fine cells, each face the box shows brought back to where the model is.
        b = _refine(fsolid, solid, s, (y0, z0, x0, y1, z1, x1))
        fc = fine.c
        x = fine.o[0] + (b[2] + b[5]) / 2 * fc
        z = fine.o[2] + (b[1] + b[4]) / 2 * fc
        y = fine.o[1] + b[0] * fc
        size = np.array([b[5] - b[2], b[3] - b[0], b[4] - b[1]], dtype=np.float64) * fc
        if y0 == 0:  # standing on the ground, not below it
            size[1] -= grid.ground - y
            y = grid.ground
        out.append({"t": "box", "at": [r2(x), r2(y), r2(z)],
                    "size": [max(r2(size[0]), 0.02), max(r2(size[1]), 0.02), max(r2(size[2]), 0.02)],
                    "color": hex_of_lin(pal[colour])})
    for r in rounds:
        p = dict(r["part"])
        p["color"] = hex_of_lin(pal[r["colour"]])
        out.append({k: p[k] for k in ("t", "at", "size", "color", "top", "sides") if k in p})
    recipe = {"name": name[:60], "hit": "solid", "parts": out}
    return recipe, {"cells_across": cells, "cylinders": len(rounds), "cell_m": round(c, 3), "tries": tried, "colours": [hex_of_lin(p) for p in pal]}


def best_of(mesh, tries=5, parts=190, colours=8, name="Objet"):
    """convert() on a few fine grids of slightly different sizes, the recipe
    closest to the model kept (its F-score at 1 %, then at 3 %). Where the cells
    fall against the model's faces decides much: on the game's objects, the same
    model scored from 0.48 to 0.75 at 1 % from one grid to the next."""
    sizes = [120 + 4 * (i // 2 + 1) * (1 if i % 2 == 0 else -1) for i in range(tries - 1)]
    best = None
    for fc in [120] + sizes:
        recipe, info = convert(mesh, parts, colours, name=name, fine_cells=fc)
        if tries == 1:
            return recipe, info
        sc = scores(mesh, recipe_mesh(recipe))
        key = (sc["1%"]["f"], sc["3%"]["f"])
        info["fine_cells"] = fc
        if best is None or key > best[0]:
            best = (key, recipe, info)
    best[2]["grids_tried"] = tries
    return best[1], best[2]


def _round_parts(solid, lab, fsolid, s, fine, K):
    """Round columns as cylinders and cones (FORMAT's `cyl`, `top` the ratio of the
    top's width to the base's): a tank, a stupa's bell, a spire, a trunk, a pot.
    In each layer of cells, the pieces of solid that are round (their cells fill
    62 to 90 % of their square bounds, at least 4 cells across: a square fills
    all of it) are followed upwards while their centre stays put; a column is cut
    where its colour changes or its width stops changing evenly, and each stretch
    becomes one part, its width measured on the fine grid, kept only when the
    part drawn back in cells covers three quarters of what it replaces. Returns
    [{"part", "colour", "cells"}], the cells (a mask) for the boxes to leave."""
    Y, Z, X = solid.shape
    BIG = np.iinfo(np.int64).max
    lab2 = np.where(solid, np.arange(solid.size).reshape(solid.shape), BIG)
    while True:  # the pieces of each layer: the least index spread over 4 neighbours
        m = lab2.copy()
        m[:, 1:] = np.minimum(m[:, 1:], lab2[:, :-1])
        m[:, :-1] = np.minimum(m[:, :-1], lab2[:, 1:])
        m[:, :, 1:] = np.minimum(m[:, :, 1:], lab2[:, :, :-1])
        m[:, :, :-1] = np.minimum(m[:, :, :-1], lab2[:, :, 1:])
        m = np.where(solid, m, BIG)
        if np.array_equal(m, lab2):
            break
        lab2 = m
    ys, zs, xs = np.nonzero(solid)
    ids, inv = np.unique(lab2[ys, zs, xs], return_inverse=True)
    n = len(ids)
    area = np.bincount(inv, minlength=n)
    cx = np.bincount(inv, weights=xs, minlength=n) / area
    cz = np.bincount(inv, weights=zs, minlength=n) / area
    layer = np.zeros(n, dtype=int)
    layer[inv] = ys
    x0 = np.full(n, X); x1 = np.full(n, -1); z0 = np.full(n, Z); z1 = np.full(n, -1)
    np.minimum.at(x0, inv, xs); np.maximum.at(x1, inv, xs)
    np.minimum.at(z0, inv, zs); np.maximum.at(z1, inv, zs)
    w, d = x1 - x0 + 1, z1 - z0 + 1
    fill = area / (w * d)
    round_ = (w >= 4) & (d >= 4) & (np.abs(w - d) <= np.maximum(1, 0.2 * np.maximum(w, d))) & (fill >= 0.62) & (fill <= 0.9)
    # Follow them upwards.
    columns = []
    open_ = {}  # comp of the layer below -> column
    for y in range(Y):
        now = {}
        for c in np.nonzero(round_ & (layer == y))[0]:
            col = None
            for b, cl in open_.items():
                if math.hypot(cx[b] - cx[c], cz[b] - cz[c]) <= 1.0 and 0.6 <= w[c] / w[b] <= 1.6 and cl[-1] == b:
                    col = cl
                    break
            if col is None:
                col = []
                columns.append(col)
            col.append(c)
            now[c] = col
        open_ = now
    # The fine grid, whole cells of s.
    f = np.pad(fsolid, ((0, -fsolid.shape[0] % s), (0, -fsolid.shape[1] % s), (0, -fsolid.shape[2] % s)))
    fc = fine.c
    c_ = fine.c * s
    out = []
    for col in columns:
        if len(col) < 2:
            continue
        info = []
        for c in col:
            mask = np.zeros((Z, X), dtype=bool)
            sel = inv == c
            mask[zs[sel], xs[sel]] = True
            fm = np.kron(mask, np.ones((s, s), dtype=bool))
            y = layer[c]
            fl = f[y * s:(y + 1) * s][:, fm]
            a = fl.sum() / s  # fine cells per fine layer
            labs = lab[y][mask]
            labs = labs[labs >= 0]
            colour = int(np.bincount(labs, minlength=K).argmax()) if len(labs) else -1
            fz, fx = np.nonzero(fm)
            wts = f[y * s:(y + 1) * s][:, fm].sum(0)
            if wts.sum() == 0:
                info = None
                break
            ccx = fine.o[0] + (np.average(fx, weights=wts) + 0.5) * fc
            ccz = fine.o[2] + (np.average(fz, weights=wts) + 0.5) * fc
            info.append({"y": y, "d": 2 * math.sqrt(a / math.pi) * fc, "x": ccx, "z": ccz, "colour": colour, "mask": mask})
        if not info:
            continue
        i = 0
        while i < len(info) - 1:
            j = i + 1
            best = None
            while j < len(info):
                seg = info[i:j + 1]
                if seg[-1]["colour"] != seg[0]["colour"] or seg[-1]["y"] != seg[-2]["y"] + 1:
                    break
                yy = np.array([q["y"] + 0.5 for q in seg])
                dd = np.array([q["d"] for q in seg])
                k, b0 = np.polyfit(yy, dd, 1)
                if np.max(np.abs(k * yy + b0 - dd)) > 0.6 * c_:
                    break
                mx = np.mean([q["x"] for q in seg]); mz = np.mean([q["z"] for q in seg])
                if max(math.hypot(q["x"] - mx, q["z"] - mz) for q in seg) > 0.6 * c_:
                    break
                best = (j, k, b0, mx, mz)
                j += 1
            if best is None:
                i += 1
                continue
            j, k, b0, mx, mz = best
            seg = info[i:j + 1]
            ya, yb = seg[0]["y"], seg[-1]["y"] + 1
            d0, d1 = k * ya + b0, k * yb + b0
            if d0 < 0.05 or d1 < 0 or d1 / d0 > 2.0 or seg[0]["colour"] < 0:
                i += 1
                continue
            # Drawn back in cells, does it cover what it replaces?
            gx = fine.o[0] + (np.arange(X) + 0.5) * c_
            gz = fine.o[2] + (np.arange(Z) + 0.5) * c_
            inter = union = 0
            for q in seg:
                r = (k * (q["y"] + 0.5) + b0) / 2
                disc = (gx[None, :] - mx) ** 2 + (gz[:, None] - mz) ** 2 <= r * r
                inter += int((disc & q["mask"]).sum())
                union += int((disc | q["mask"]).sum())
            if union == 0 or inter / union < 0.75:
                i += 1
                continue
            y = fine.o[1] + ya * c_
            h = (yb - ya) * c_
            if y < fine.ground:
                h -= fine.ground - y
                y = fine.ground
            cells = np.zeros(solid.shape, dtype=bool)
            for q in seg:
                cells[q["y"]][q["mask"]] = True
            part = {"t": "cyl", "at": [r2(mx), r2(y), r2(mz)], "size": [r2(d0), r2(h), r2(d0)],
                    "top": round(min(max(d1 / d0, 0.0), 2.0), 2), "sides": 16 if d0 >= 1.5 else 12}
            out.append({"part": part, "colour": seg[0]["colour"], "cells": cells})
            i = j + 1
    return out


def _coarsen(fsolid, s):
    """The fine cells gathered s by s along each axis. A cell is solid when they
    fill half of it or more; or when something thin crosses it from a face to the
    opposite one (a pole, a leg, a thin roof or flag), unless that thin thing
    leans, across the way it runs, against a solid neighbour: then it is only the
    skin of a thick body, and keeping it would swell the body by a cell."""
    Y, Z, X = fsolid.shape
    f = np.pad(fsolid, ((0, -Y % s), (0, -Z % s), (0, -X % s)))
    Yc, Zc, Xc = f.shape[0] // s, f.shape[1] // s, f.shape[2] // s
    sub = f.reshape(Yc, s, Zc, s, Xc, s)
    full = sub.mean(axis=(1, 3, 5)) >= 0.5
    # For each axis (0 y, 1 z, 2 x of the cells): solid on its low face, its high face.
    faces = [(sub[:, 0].any(axis=(2, 4)), sub[:, s - 1].any(axis=(2, 4))),
             (sub[:, :, :, 0].any(axis=(1, 4)), sub[:, :, :, s - 1].any(axis=(1, 4))),
             (sub[..., 0].any(axis=(1, 3)), sub[..., s - 1].any(axis=(1, 3)))]
    spans = [lo & hi for lo, hi in faces]
    thin = (spans[0] | spans[1] | spans[2]) & ~full
    lean = np.zeros_like(full)
    for ax, (lo, hi) in enumerate(faces):
        before = np.zeros_like(full)
        after = np.zeros_like(full)
        sl_a = [slice(None)] * 3
        sl_b = [slice(None)] * 3
        sl_a[ax], sl_b[ax] = slice(1, None), slice(None, -1)
        before[tuple(sl_a)] = full[tuple(sl_b)]  # the neighbour on the low side
        after[tuple(sl_b)] = full[tuple(sl_a)]
        lean |= ~spans[ax] & ((lo & before) | (hi & after))
    return full | (thin & ~lean)


def _refine(fsolid, solid, s, box):
    """A box of cells as fine cells [y0, z0, x0, y1, z1, x1], each face with no
    solid cell beyond it brought in, a fine layer at a time, while the layer is
    less than half solid (never below one fine cell)."""
    b = [v * s for v in box]
    Y, Z, X = fsolid.shape

    def layer(ax, i):
        r = [slice(b[0], b[3]), slice(b[1], b[4]), slice(b[2], b[5])]
        r[ax] = slice(i, i + 1)
        if i < 0 or i >= (Y, Z, X)[ax]:
            return 0.0
        return float(fsolid[tuple(r)].mean()) if fsolid[tuple(r)].size else 0.0

    cy0, cz0, cx0, cy1, cz1, cx1 = box
    for ax in range(3):
        lo_c, hi_c = box[ax], box[ax + 3]
        r = [slice(cy0, cy1), slice(cz0, cz1), slice(cx0, cx1)]
        r[ax] = slice(lo_c - 1, lo_c)
        open_lo = lo_c == 0 and ax != 0 or lo_c > 0 and not solid[tuple(r)].any()
        r[ax] = slice(hi_c, hi_c + 1)
        open_hi = hi_c >= solid.shape[ax] or not solid[tuple(r)].any()
        for _ in range(s):
            if open_lo and b[ax + 3] - b[ax] > 1 and layer(ax, b[ax]) < 0.5:
                b[ax] += 1
            else:
                break
        for _ in range(s):
            if open_hi and b[ax + 3] - b[ax] > 1 and layer(ax, b[ax + 3] - 1) < 0.5:
                b[ax + 3] -= 1
            else:
                break
    return b


def _enclosed(solid):
    """Solid cells whose six neighbours are solid (the ground below counts as solid)."""
    e = solid.copy()
    e[1:] &= solid[:-1]
    e[:-1] &= solid[1:]
    e[-1] = False
    e[:, 1:] &= solid[:, :-1]
    e[:, :-1] &= solid[:, 1:]
    e[:, 0] = e[:, -1] = False
    e[:, :, 1:] &= solid[:, :, :-1]
    e[:, :, :-1] &= solid[:, :, 1:]
    e[:, :, 0] = e[:, :, -1] = False
    return e


def r2(v):
    return round(float(v) + 0.0, 2) + 0.0


def check(recipe):
    """What FORMAT.md would refuse or cut, as messages (empty: all is well)."""
    bad = []
    L = FORMAT_LIMITS
    if len(recipe["parts"]) > L["parts"]:
        bad.append("%d parts, more than %d" % (len(recipe["parts"]), L["parts"]))
    cost = sum(part_cost(p) for p in recipe["parts"])
    if cost > L["cost"]:
        bad.append("cost %d, more than %d" % (cost, L["cost"]))
    for p in recipe["parts"]:
        x, y, z = p["at"]
        if abs(x) > L["xz"] or abs(z) > L["xz"] or not L["y_lo"] <= y <= L["y_hi"] or any(not L["size_lo"] <= s <= L["size_hi"] for s in p["size"]):
            bad.append("a part out of bounds (the object is too big: give a smaller --height)")
            break
    return bad


def part_cost(p):
    t = p.get("t")
    n = int(p.get("sides", 12))
    if t == "box":
        return 12
    if t == "roof":
        return 8
    if t == "cyl":
        return 4 * n
    if t == "sphere":
        return 2 * n * max(4, round(2 * n / 3))
    return 0


def _seen(grid, P, N):
    """The points of a surface with an empty cell just in front or just behind."""
    solid = solid_of(grid, P)[1]
    front = solid[grid.cells(P + N * grid.c * 1.01)]
    back = solid[grid.cells(P - N * grid.c * 1.01)]
    return ~(front & back)


def scores(a, b):
    """The F-score at 1 % and at 3 % of the object's size: the first tells a close
    recipe from a rough one, the second whether the whole is there."""
    return {"1%": fscore(a, b, 0.01), "3%": fscore(a, b, 0.03)}


def fscore(a, b, tol=0.03, samples=300000):
    """How close two surfaces are, as reconstruction is judged (the F-score at a
    distance): the share of points of each within tol (a part of the larger
    object's size) of the other's surface, and their harmonic mean. No inside nor
    outside is needed, so an open shell is judged like a closed one."""
    Pa, _, Na = sample(a, samples)
    Pb, _, Nb = sample(b, samples)
    lo = np.minimum(Pa.min(0), Pb.min(0))
    hi = np.maximum(Pa.max(0), Pb.max(0))
    d = float(np.max(hi - lo)) * tol
    c = d / 1.5  # a point within 1.5 cells of a marked cell, about tol away
    # Only the surface one sees counts: a face between two parts, inside the
    # object, is neither a fault of a recipe nor something it must cover.
    g = Grid(lo, hi, c)
    Pa = Pa[_seen(g, Pa, Na)]
    Pb = Pb[_seen(g, Pb, Nb)]

    def near(P, Q):
        # Cells of side c marked by Q, grown by one cell each way: a point of P
        # in one is within about tol of Q.
        o = lo - 2 * c
        n = np.ceil((hi - o) / c).astype(int) + 3
        m = np.zeros(n, dtype=bool)
        iq = np.floor((Q - o) / c).astype(int)
        m[iq[:, 0], iq[:, 1], iq[:, 2]] = True
        g = m.copy()
        for ax in range(3):
            g |= np.roll(m, 1, ax) | np.roll(m, -1, ax)
            m = g.copy()
        ip = np.floor((P - o) / c).astype(int)
        return float(m[ip[:, 0], ip[:, 1], ip[:, 2]].mean())

    precision = near(Pb, Pa)  # of the recipe, how much lies on the model
    recall = near(Pa, Pb)  # of the model, how much the recipe covers
    f = 2 * precision * recall / max(precision + recall, 1e-9)
    return {"f": round(f, 3), "precision": round(precision, 3), "recall": round(recall, 3), "tol_m": round(d, 3)}


# --- pictures --------------------------------------------------------------------


def render(mesh, size, lo, hi, views, samples=600000):
    """The mesh drawn by points from each view (azimuth, elevation in degrees),
    orthographic, lit from above front left; one image per view, all to one scale."""
    P, C, N = sample(mesh, samples, seed=1)
    light = np.array([-0.45, 0.8, 0.55])
    light /= np.linalg.norm(light)
    centre = (lo + hi) / 2
    radius = float(np.linalg.norm(hi - lo)) / 2 * 1.08
    imgs = []
    for az, el in views:
        a, e = math.radians(az), math.radians(el)
        fwd = np.array([-math.sin(a) * math.cos(e), -math.sin(e), -math.cos(a) * math.cos(e)])  # from the eye into the scene
        right = np.array([math.cos(a), 0, -math.sin(a)])
        up = np.cross(right, fwd)
        q = P - centre
        u = q @ right
        v = q @ up
        depth = q @ fwd
        n = np.where((N @ fwd)[:, None] > 0, -N, N)  # the side facing the eye
        shade = 0.42 + 0.58 * np.clip(n @ light, 0, 1)
        col = np.clip(lin_to_srgb(C * shade[:, None]), 0, 1)
        px = ((u / radius + 1) / 2 * (size - 1)).astype(int)
        py = ((1 - (v / radius + 1) / 2) * (size - 1)).astype(int)
        img = np.full((size, size, 3), 0.93)
        order = np.argsort(-depth)
        for dx in (0, 1):
            for dy in (0, 1):
                x = np.clip(px[order] + dx, 0, size - 1)
                y = np.clip(py[order] + dy, 0, size - 1)
                img[y, x] = col[order]  # the farthest first: the last written is the nearest
        imgs.append((img * 255).astype(np.uint8))
    return imgs


def picture(rows, path, size=260):
    """Rows of (title, mesh), each drawn from the front, the side and three quarters."""
    from PIL import Image, ImageDraw
    views = [(0, 8), (90, 8), (35, 25)]
    los, his = zip(*(m.bounds() for _, m in rows))
    lo, hi = np.min(los, axis=0), np.max(his, axis=0)
    head = 22
    sheet = Image.new("RGB", (size * len(views), (size + head) * len(rows)), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    try:
        from PIL import ImageFont
        font = ImageFont.truetype("DejaVuSans.ttf", 13)
    except OSError:
        font = None
    for r, (title, mesh) in enumerate(rows):
        y = r * (size + head)
        draw.text((6, y + 4), title, fill=(30, 30, 30), font=font)
        for i, img in enumerate(render(mesh, size, lo, hi, views)):
            sheet.paste(Image.fromarray(img), (i * size, y + head))
    sheet.save(path)


# --- command line ------------------------------------------------------------------


def load_recipe(path):
    d = json.load(open(path, encoding="utf-8"))
    if "parts" not in d:  # a file of recipes: {"kinds": {...}} or {"recipes": {"kinds": ...}}
        kinds = d.get("kinds") or d.get("recipes", {}).get("kinds") or {}
        d = next(iter(kinds.values()))
    return d


def selftest():
    # A box of 4 x 2 x 2 m made of two colours: the recipe holds it in two boxes.
    r = {"name": "t", "parts": [
        {"t": "box", "at": [-1, 0, 0], "size": [2, 2, 2], "color": "#c03020"},
        {"t": "box", "at": [1, 0, 0], "size": [2, 2, 2], "color": "#2040c0"}]}
    m = recipe_mesh(r)
    out, info = convert(m, parts=40, colours=4, samples=120000, fine_cells=48)
    assert len(out["parts"]) <= 6, out["parts"]
    assert check(out) == [], check(out)
    cols = {p["color"] for p in out["parts"]}
    assert len(cols) == 2, cols
    assert fscore(m, recipe_mesh(out), samples=120000)["f"] > 0.8
    # A shell open underneath (a box without its bottom) is solid: one box suffices.
    tri = part_triangles({"t": "box", "at": [0, 0, 0], "size": [2, 1, 2]})
    shell = Mesh()
    shell.add(tri[2:], np.full(tri[2:].shape, 0.5))
    out, _ = convert(shell, parts=10, colours=2, samples=80000, fine_cells=32)
    lo = np.min([np.array(p["at"]) - [p["size"][0] / 2, 0, p["size"][2] / 2] for p in out["parts"]], axis=0)
    hi = np.max([np.array(p["at"]) + [p["size"][0] / 2, p["size"][1], p["size"][2] / 2] for p in out["parts"]], axis=0)
    assert np.allclose(hi - lo, [2, 1, 2], atol=0.1), (lo, hi)
    vol = sum(p["size"][0] * p["size"][1] * p["size"][2] for p in out["parts"])
    assert abs(vol - 4.0) < 0.6, (vol, out["parts"])  # a fine cell (6.7 cm here) of rounding on a side
    # A round tank on a cone: cylinders come back as cylinders, near their size.
    r = {"name": "t", "parts": [
        {"t": "cyl", "at": [0, 0, 0], "size": [3, 3, 3], "sides": 24, "color": "#c0c0c0"},
        {"t": "cyl", "at": [0, 3, 0], "size": [3, 2, 3], "top": 0, "sides": 24, "color": "#c03020"}]}
    out, info = convert(recipe_mesh(r), samples=150000, fine_cells=60)
    cyls = [p for p in out["parts"] if p["t"] == "cyl"]
    assert cyls, out["parts"]
    big = max(cyls, key=lambda p: p["size"][0] * p["size"][1])
    assert abs(big["size"][0] - 3) < 0.4 and big["size"][1] > 1.5, big
    assert len(out["parts"]) < 40, len(out["parts"])
    # The FORMAT's cylinder with 4 sides is exactly the rectangle l x p.
    t = part_triangles({"t": "cyl", "at": [0, 0, 0], "size": [3, 1, 2], "sides": 4})
    assert np.allclose(t.reshape(-1, 3).min(0), [-1.5, 0, -1]) and np.allclose(t.reshape(-1, 3).max(0), [1.5, 1, 1])
    # A positive ry turns +X towards -Z.
    assert np.allclose(_rot([0, 90, 0]) @ [1, 0, 0], [0, 0, -1])
    # The same input gives the same recipe.
    a = convert(m, parts=40, colours=4, samples=50000, fine_cells=40)[0]
    b = convert(m, parts=40, colours=4, samples=50000, fine_cells=40)[0]
    assert a == b
    print("selftest: ok")


def main(argv):
    if argv[:1] == ["selftest"]:
        selftest()
        return 0
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", nargs="?", help="the model, a .glb file")
    ap.add_argument("--recipe", help="draw or measure this recipe instead of making one")
    ap.add_argument("--height", type=float, help="its height in metres (a model without a scale)")
    ap.add_argument("--scale", type=float, default=1.0, help="metres per unit of the model (default 1)")
    ap.add_argument("--turn", type=float, default=0.0, help="degrees about the vertical, to bring its front to +Z")
    ap.add_argument("--name", default="", help="the recipe's name in the editor")
    ap.add_argument("--id", default="", help="write {kinds: {id: recipe}} instead of the recipe alone")
    ap.add_argument("--parts", type=int, default=190, help="at most this many boxes (FORMAT: 200)")
    ap.add_argument("--colours", type=int, default=8, help="at most this many colours")
    ap.add_argument("--tries", type=int, default=5, help="grids tried, the closest recipe kept (1: one, faster)")
    ap.add_argument("--out", help="write the recipe there instead of printing it")
    ap.add_argument("--report", help="write the measure there (JSON)")
    ap.add_argument("--picture", help="write the model and the recipe side by side there (PNG)")
    ap.add_argument("--compare", action="append", default=[], help="another recipe to measure and draw against the model")
    a = ap.parse_args(argv)
    if not a.model and not a.recipe:
        ap.error("a model (.glb) or --recipe")
    if a.model:
        mesh = normalise(read_glb(a.model), a.height, a.scale, a.turn)
        name = a.name or os.path.splitext(os.path.basename(a.model))[0].replace("_", " ")
        recipe, info = best_of(mesh, a.tries, a.parts, a.colours, name=name)
        rmesh = recipe_mesh(recipe)
    else:
        recipe = load_recipe(a.recipe)
        rmesh = mesh = recipe_mesh(recipe)
        info = {}
    report = {"parts": len(recipe["parts"]), "cost": sum(part_cost(p) for p in recipe["parts"]), "refused": check(recipe), **info}
    lo, hi = rmesh.bounds()
    report["size_m"] = [r2(v) for v in hi - lo]
    others = []
    for path in a.compare:
        o = load_recipe(path)
        others.append((path, o))
    if a.model:
        report["score"] = scores(mesh, rmesh)
        for path, o in others:
            report.setdefault("compare", []).append({"recipe": os.path.basename(path), "parts": len(o["parts"]),
                                                    "cost": sum(part_cost(p) for p in o["parts"]), "score": scores(mesh, recipe_mesh(o))})
    if a.picture:
        rows = []
        if a.model:
            rows.append(("modèle : " + os.path.basename(a.model), mesh))
        rows.append(("recette : %d pièces%s" % (len(recipe["parts"]), ", F %.2f à 1 %%, %.2f à 3 %%" % (report["score"]["1%"]["f"], report["score"]["3%"]["f"]) if "score" in report else ""), rmesh))
        for (path, o), c in zip(others, report.get("compare", [{}] * len(others))):
            rows.append(("%s : %d pièces%s" % (os.path.basename(path), len(o["parts"]), ", F %.2f à 1 %%, %.2f à 3 %%" % (c["score"]["1%"]["f"], c["score"]["3%"]["f"]) if "score" in c else ""), recipe_mesh(o)))
        picture(rows, a.picture)
    text = json.dumps({"kinds": {a.id: recipe}} if a.id else recipe, ensure_ascii=False, indent=1)
    if a.model:
        if a.out:
            open(a.out, "w", encoding="utf-8").write(text + "\n")
        else:
            print(text)
    if a.report:
        open(a.report, "w", encoding="utf-8").write(json.dumps(report, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "tries"}, ensure_ascii=False), file=sys.stderr)
    return 1 if report["refused"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
