import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

OUT = Path(__file__).parent.parent / 'assets' / 'surface'
TINT = np.array([.985, .995, 1.015], np.float32)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def save(name, gray, tint=TINT, quality=82):
    OUT.mkdir(parents=True, exist_ok=True)
    rgb = np.clip(gray[..., None] * tint, 0, 1)
    path = OUT / f'{name}.webp'
    Image.fromarray((rgb * 255 + .5).astype(np.uint8)).save(path, quality=quality, method=6)
    print(path.name, gray.shape[1], gray.shape[0], path.stat().st_size // 1024, 'KB', flush=True)


def layup(size=2000):
    rng = np.random.default_rng(7)
    y, x = (np.mgrid[0:size, 0:size].astype(np.float32) + .5) / size - .5
    lamps = []
    for px, py, pz, power in ((-.34, -.62, .62, 1), (.46, .66, .5, .62)):
        toward = unit(np.stack([px - x, py - y, np.full_like(x, pz)], -1))
        half = unit(toward + np.array([0, 0, 1], np.float32))
        lamps.append((half, power / (1 + 1.5 * ((x - px) ** 2 + (y - py) ** 2)), px, py))

    span = int(size * 1.5)
    strand = ndi.gaussian_filter(rng.normal(size=(span, span)).astype(np.float32), (.75, 70))
    strand += ndi.gaussian_filter(rng.normal(size=(span, span)).astype(np.float32), (4, 160)) * 2.2
    strand /= strand.std()

    plies = [
        (24, 0, 9, .9), (-38, -.36, .30, 1), (66, .30, .22, .92), (24, -.10, .15, 1.06),
        (-38, .22, .17, .86), (66, -.33, .13, 1.08), (-8, .41, .12, .95),
    ]
    image = np.zeros((size, size), np.float32)
    for angle, offset, width, gloss in plies:
        t = np.radians(angle)
        c, s = np.cos(t), np.sin(t)
        across = -x * s + y * c - offset
        depth = (width - np.abs(across)) * size
        u = (x * c + y * s) * size + span / 2
        v = across * size + span / 2 + angle * 7
        fibre = ndi.map_coordinates(strand, [v % span, u % span], order=1, mode='wrap')
        tone, lip = .012, 0
        for half, reach, px, py in lamps:
            along = half[..., 0] * c + half[..., 1] * s + fibre * .012
            sheen = np.maximum(1 - along ** 2, 0) ** 15
            tone = tone + (.014 + .15 * sheen * gloss) * reach * (1 + fibre * .09)
            lit = across * (py * c - px * s) > 0
            lip = lip + np.exp(-((depth - 1.2) / 1.1) ** 2) * np.where(lit, .085, .016) * reach
        cover = smooth(-.6, .6, depth)
        shade = np.exp(np.minimum(depth, 0) / 18) * (depth < 0) * .55
        image = image * (1 - shade) * (1 - cover) + (tone + lip) * cover
    image *= 1 - .3 * smooth(.35, .78, np.hypot(x, y))
    image += rng.normal(0, .0042, image.shape)
    save('layup', image, quality=90)


def relief(height, light, bump):
    gy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * bump
    gx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * bump
    n = unit(np.stack([-gx, -gy, np.ones_like(gx)], -1))
    h = unit(np.array(light, np.float32) + np.array([0, 0, 1], np.float32))
    return n @ np.array(light, np.float32), np.maximum(n @ h, 0)


def blasted(size=512):
    rng = np.random.default_rng(3)
    fine = ndi.gaussian_filter(rng.normal(size=(size, size)), .62, mode='wrap')
    pits = ndi.gaussian_filter(rng.normal(size=(size, size)), 1.3, mode='wrap')
    swell = ndi.gaussian_filter(rng.normal(size=(size, size)), 30, mode='wrap')
    height = fine / fine.std() * .55 + np.minimum(pits / pits.std() + .9, 0) * .8
    diffuse, spec = relief(height, unit(np.array([-.5, -.62, .6])), .2)
    glint = spec ** 46
    out = .36 + .3 * (diffuse - diffuse.mean()) + .42 * (glint - glint.mean()) + swell / swell.std() * .014
    save('blasted', out.astype(np.float32), quality=78)


JOBS = {'layup': layup, 'blasted': blasted}
for job in sys.argv[1:] or JOBS:
    JOBS[job]()
