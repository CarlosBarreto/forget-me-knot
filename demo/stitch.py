"""Turns the flat drawings of scenes.html into embroidery: threads, padding and light.

python demo/stitch.py flat.png out.jpg            (needs numpy, scipy and pillow)
python demo/stitch.py flat.png cover-x.jpg cover  (1200 px, plus cover-x-s.jpg for the catalogue)
"""

import sys

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates

RNG = np.random.default_rng(7)
# flat colour: (thread colour, stitch angle, thread width, stitch length, padding). Angle None = bare cloth.
CLOTH = {"000001": "5f8fb8", "000002": "1c2a63", "000003": "b9a2e6", "000004": "ff9fc0", "000005": "3b2350",
         "000006": "a9e0cb", "000007": "ffcb4d", "000008": "f0593a", "000009": "f3e4c8", "000010": "1c6f61", "000011": "7d1c33"}
YARN = {
    "2060a0": ("1f5fae", 4, 7, 90, 3), "2060a1": ("1f5fae", 80, 7, 60, 6), "2060a2": ("1f4f9e", 86, 6, 60, 5),
    "3080c0": ("2f86c9", -5, 7, 90, 3), "a0d8f0": ("a9dcf2", 6, 7, 80, 4), "f0d0a0": ("f3d3a2", 3, 8, 110, 2),
    "e0b070": ("e0b06c", -4, 8, 110, 2), "c89050": ("c98f4e", 5, 8, 110, 2),
    "f04020": ("f2452a", 62, 7, 120, 12), "f04021": ("ea3b22", 118, 7, 90, 12), "f04022": ("e23a20", 28, 7, 90, 12),
    "901810": ("8c1a12", 0, 6, 40, 3), "a01850": ("a11c54", 86, 6, 40, 4),
    "ffc020": ("ffc21f", 58, 7, 110, 10), "ffc021": ("ffc21f", 88, 6, 60, 6), "ff80b0": ("ff7fb0", 122, 7, 110, 10),
    "d0f0f0": ("d3f0f2", 70, 7, 100, 4), "d0f0f1": ("d3f0f2", 110, 7, 100, 4),
    "101010": ("1b1e2e", 40, 6, 70, 8), "101011": ("23273c", 90, 6, 70, 5), "101012": ("1b1e2e", 12, 7, 90, 12),
    "101013": ("23273c", 130, 6, 70, 10),
    "f0f0f0": ("f7f5ef", 14, 7, 110, 9), "f0f0f1": ("f7f5ef", 74, 7, 70, 9), "fff8f0": ("fff6ea", 82, 8, 90, 14),
    "c0c0c0": ("b9c2cf", 86, 6, 40, 5), "c0c0c1": ("b9c2cf", 45, 6, 50, 8), "c0c0c2": ("b9c2cf", 90, 6, 40, 5),
    "fff0b0": ("ffefae", 35, 7, 80, 10), "fff0b1": ("ffefae", 90, 5, 30, 3), "f0d880": ("efd681", -40, 6, 40, 4),
    "fffff0": ("fffdf0", 45, 5, 40, 4), "e0f0ff": ("eaf5ff", 108, 5, 70, 4),
    "905020": ("8d5128", 3, 8, 130, 3), "c08050": ("c4854f", 0, 7, 120, 5), "c08051": ("c4854f", 90, 6, 40, 5),
    "f0c090": ("f3c396", 80, 6, 50, 8), "f0c091": ("eebb8b", 80, 6, 50, 8),
    "203060": ("22336b", 90, 7, 90, 3), "ff9060": ("ff9465", 90, 7, 90, 3),
    "4080f0": ("3f7cf0", 78, 7, 120, 6), "2060d0": ("2359c9", 86, 7, 120, 7),
    "208070": ("1f8571", 0, 8, 110, 2), "30a088": ("35a78f", 90, 8, 110, 2),
    "208071": ("1f8571", 64, 7, 120, 12), "30a089": ("35a78f", 116, 7, 110, 12), "905021": ("8d5128", 90, 7, 60, 7),
    "603020": ("643423", 90, 8, 80, 8), "ff7020": ("ff6d1d", 96, 7, 110, 12), "ffd040": ("ffd447", 84, 7, 90, 8),
}


def rgb(code):
    return np.array([int(code[i:i + 2], 16) for i in (0, 2, 4)], float) / 255


def noise(shape, size):
    n = gaussian_filter(RNG.standard_normal(shape), size)
    return n / n.std()


def main(source, target, cover=False):
    flat = np.array(Image.open(source).convert("RGB").resize((3200, 2400), Image.NEAREST))
    code = (flat[..., 0].astype(int) << 16) | (flat[..., 1].astype(int) << 8) | flat[..., 2]
    h, w = code.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    wob = noise((h // 8, w // 8), 14)
    wob = np.kron(wob, np.ones((8, 8)))[:h, :w].astype(np.float32)
    wob = gaussian_filter(wob, 6)
    grain = RNG.standard_normal((h, w))
    base = next(c for c in np.unique(code) if f"{c:06x}" in CLOTH)
    # Bare cloth: a plain weave.
    p = 11.0
    over = (np.floor(xx / p) + np.floor(yy / p)) % 2
    sx, sy = np.sin(np.pi * ((xx / p) % 1)), np.sin(np.pi * ((yy / p) % 1))
    height = np.where(over > 0, sx * (0.55 + 0.45 * sy), sy * (0.55 + 0.45 * sx)) * 2.2
    colour = np.empty((h, w, 3))
    colour[:] = rgb(CLOTH[f"{base:06x}"])
    colour *= (1 + 0.025 * wob + 0.03 * gaussian_filter(grain, 1.2) * 3)[..., None]
    covered = np.zeros((h, w), bool)
    for value in np.unique(code):
        name = f"{value:06x}"
        if name in CLOTH:
            continue
        thread, angle, width, length, pad = YARN[name]
        width, length = width * 1.7, length * 1.7
        a = np.deg2rad(angle)
        u = xx * np.cos(a) - yy * np.sin(a)
        v = xx * np.sin(a) + yy * np.cos(a) + wob * 5
        row = np.floor(v / width).astype(int)
        ids = row - row.min()
        table = RNG.random((ids.max() + 1, 3))
        # Each thread ends a little early or late, so no edge is perfectly cut.
        slip = (table[ids, 0] - 0.5) * 11
        inside = map_coordinates((code == value).astype(np.float32),
                                 [yy - np.sin(a) * slip, xx + np.cos(a) * slip], order=0, mode="nearest") > 0.5
        across = (v / width) % 1
        along = ((u + table[ids, 1] * length) / length) % 1
        round_ = np.sqrt(np.clip(1 - (2 * across - 1) ** 2, 0, 1))
        ends = np.clip(np.minimum(along, 1 - along) * length / 7, 0, 1) ** 0.5
        twist = np.sin((u * 0.75 + v * 1.1)) * 0.22
        depth = np.minimum(distance_transform_edt(inside), 34) / 34
        lift = pad * 2.1 * np.sin(depth * np.pi / 2)
        local = lift + round_ * width * 0.40 * (0.55 + 0.45 * ends) + twist + 3
        height = np.where(inside, local, height)
        covered |= inside
        shade = rgb(thread) * (1 + (table[ids, 2] - 0.5)[..., None] * 0.13)
        shade = shade * (0.80 + 0.20 * ends * round_)[..., None]
        colour = np.where(inside[..., None], shade, colour)
    height = gaussian_filter(height, 0.9)
    gy, gx = np.gradient(height)
    n = np.dstack([-gx, -gy, np.full_like(gx, 1.15)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    light = np.array([-0.52, -0.62, 0.59])
    light /= np.linalg.norm(light)
    diffuse = np.clip(n @ light, 0, 1)
    half = light + np.array([0, 0, 1])
    half /= np.linalg.norm(half)
    gloss = np.clip(n @ half, 0, 1) ** 26 * np.where(covered, 0.20, 0.04)
    # Stitched areas throw a soft shadow on what lies below them.
    raised = np.where(covered, height, 0)
    soft = gaussian_filter(raised, 7)
    soft = np.pad(soft, ((13, 0), (11, 0)), mode="edge")[:h, :w]
    drop = np.clip(soft - height, 0, 14) / 14
    out = colour * (0.44 + 0.90 * diffuse)[..., None] * (1 - 0.55 * drop)[..., None] + gloss[..., None]
    fall = 1.07 - 0.17 * ((xx / w) * 0.6 + (yy / h) * 0.7)
    out = np.clip(out * fall[..., None], 0, 1)
    image = Image.fromarray((out * 255).astype(np.uint8))
    sizes = [(1200, 78, target), (400, 74, target.replace(".jpg", "-s.jpg"))] if cover else [(1600, 86, target)]
    for size, quality, name in sizes:
        image.resize((size, size * 3 // 4), Image.LANCZOS).save(name, quality=quality, optimize=True, progressive=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:] == ["cover"])
