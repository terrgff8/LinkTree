import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

HERE = Path(__file__).parent
SRC = HERE / 'src'
OUT = HERE.parent / 'assets' / 'scenes'
RNG = np.random.default_rng(16)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def luma_of(rgb):
    return rgb @ np.array([.2126, .7152, .0722], np.float32)


def load(name, width, whiskers=(), trim=2):
    photo = Image.open(SRC / f'{name}.png').convert('RGB')
    mask = Image.open(SRC / f'{name}-mask.png').convert('L').resize((1536, round(1536 * photo.height / photo.width)), Image.LANCZOS)
    full = np.asarray(photo.resize(mask.size, Image.LANCZOS), np.float32) / 255
    alpha = np.asarray(mask, np.float32) / 255
    disk = np.hypot(*np.mgrid[-7:8, -7:8]) <= 7
    core = ndi.binary_opening(alpha > .5, disk)
    core = ndi.gaussian_filter(ndi.binary_erosion(core, iterations=trim).astype(np.float32), 1.6)
    luma = luma_of(full)
    ridge = smooth(.022, .1, luma - ndi.gaussian_filter(luma, 5))
    h, w = alpha.shape
    zone = np.zeros((h, w), np.float32)
    for x0, y0, x1, y1 in whiskers:
        zone[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)] = 1
    zone = ndi.gaussian_filter(zone, 14)
    alpha = np.maximum(core, ridge * zone * .85)
    size = (width, round(photo.height * width / photo.width))
    rgb = np.asarray(photo.resize(size, Image.LANCZOS), np.float32) / 255
    alpha = np.asarray(Image.fromarray((alpha * 255).astype(np.uint8)).resize(size, Image.LANCZOS), np.float32) / 255
    return rgb, alpha


def relight(alpha, light, reach):
    soft = ndi.gaussian_filter(alpha, reach)
    gy, gx = np.gradient(soft)
    return -(gx * light[0] + gy * light[1]) * reach * 2.5


def paste(canvas, layer, x, y):
    h, w = layer.shape[:2]
    H, W = canvas.shape[:2]
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x + w, W), min(y + h, H)
    canvas[y0:y1, x0:x1] = layer[y0 - y:y1 - y, x0 - x:x1 - x]


def spread(layer, x, y, W, H):
    canvas = np.zeros((H, W) + layer.shape[2:], np.float32)
    paste(canvas, layer, x, y)
    return canvas


def balance(rgb, gains, gamma, contrast):
    out = np.clip(rgb * np.array(gains, np.float32), 0, 1.4) ** gamma
    luma = (out @ np.array([.2126, .7152, .0722], np.float32))[..., None]
    curved = np.clip(luma, 0, 1)
    curved = curved + contrast * curved * (1 - curved) * (2 * curved - 1) * 2
    return np.clip(out * curved / np.maximum(luma, 1e-4), 0, 1)


def hashed(ix, iy, iz, seed):
    h = (ix * 374761393 + iy * 668265263 + iz * 2147483647 + seed * 1274126177) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFF) / 65535


def noise(p, seed):
    base = np.floor(p)
    f = p - base
    f = f * f * f * (f * (f * 6 - 15) + 10)
    i = base.astype(np.int64) + 4096
    total = 0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (f[..., 0] if dx else 1 - f[..., 0]) * (f[..., 1] if dy else 1 - f[..., 1]) * (f[..., 2] if dz else 1 - f[..., 2])
                total = total + w * hashed(i[..., 0] + dx, i[..., 1] + dy, i[..., 2] + dz, seed)
    return total * 2 - 1


def fbm(p, octaves, seed, gain=.5):
    amp, total, norm = 1, 0, 0
    for o in range(octaves):
        total = total + amp * noise(p * 2.03 ** o + o * 7.1, seed + o)
        norm += amp
        amp *= gain
    return total / norm


def craters(p, count):
    relief = np.zeros(p.shape[0], np.float32)
    centers = RNG.normal(size=(count, 3))
    centers /= np.linalg.norm(centers, axis=1)[:, None]
    radii = .006 + .026 * RNG.random(count) ** 5
    for c, r in zip(centers, radii):
        near = p @ c.astype(np.float32)
        hit = near > 1 - r * r * 1.6
        if not hit.any():
            continue
        d = np.sqrt(np.maximum(2 - 2 * near[hit], 0)) / r
        bowl = np.where(d < 1, (d * d - 1) * .9, 0)
        rim = np.exp(-((d - 1) / .2) ** 2) * .28
        relief[hit] += (bowl * .5 + rim) * r
    return relief


def planet(radius, light, turn):
    margin = 1.22
    size = int(radius * margin * 2)
    axis = (np.arange(size, dtype=np.float32) + .5) / radius - margin
    x, y = np.meshgrid(axis, axis)
    r = np.hypot(x, y)
    inside = r < 1
    light = np.array(light, np.float32)
    light /= np.linalg.norm(light)

    n = np.stack([x[inside], y[inside], np.sqrt(np.maximum(1 - r[inside] ** 2, 0))], -1)
    a, b = np.radians(turn)
    ra = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]], np.float32)
    rb = np.array([[np.cos(b), -np.sin(b), 0], [np.sin(b), np.cos(b), 0], [0, 0, 1]], np.float32)
    p = n @ (ra @ rb)

    warp = np.stack([fbm(p * 1.6, 4, 11), fbm(p * 1.6, 4, 23), fbm(p * 1.6, 4, 37)], -1)
    relief = fbm(p * 2.6 + warp * .55, 10, 51, .56)
    basins = smooth(-.06, .24, fbm(p * 1.25 + warp * .75, 7, 71))
    dust = smooth(-.3, .35, fbm(p * 4.2 + warp * 1.1, 7, 93))
    pits = craters(p, 150)

    height = np.zeros(r.shape, np.float32)
    height[inside] = relief * .04 + pits
    gy, gx = np.gradient(height, 1 / radius)
    grad = np.stack([gx[inside], gy[inside], np.zeros(len(n), np.float32)], -1)
    grad -= (grad * n).sum(-1, keepdims=True) * n
    bumped = n - grad * .7
    bumped /= np.linalg.norm(bumped, axis=-1, keepdims=True)

    rust = np.array([.6, .33, .2], np.float32)
    basalt = np.array([.2, .135, .125], np.float32)
    sand = np.array([.82, .56, .4], np.float32)
    ground = basalt + (rust - basalt) * basins[:, None]
    ground = ground + (sand - ground) * (dust * basins * .55)[:, None]
    ground *= (1 + relief * .28)[:, None]

    facing = n @ light
    lit = np.clip(bumped @ light, 0, 1) * smooth(-.04, .2, facing)
    limb = 1 - n[:, 2]
    haze = limb ** 3.2 * smooth(-.1, .5, facing)
    color = ground * (lit ** .92)[:, None] * 1.28
    color += haze[:, None] * np.array([.92, .52, .36], np.float32) * .62

    rgb = np.zeros((size, size, 3), np.float32)
    rgb[inside] = color
    toward = (x * light[0] + y * light[1]) / np.maximum(r, 1e-4)
    edge = smooth(-.15, .8, toward)
    glow = np.where(inside, 0, np.exp(-(r - 1) / .018) * .5 + np.exp(-(r - 1) / .075) * .13) * edge
    rgb += glow[..., None] * np.array([1, .52, .34], np.float32)
    return np.clip(rgb, 0, 1) ** .9


def planet_layer(W, H, cx, cy, radius, light, turn):
    scale = 2 if radius < 500 else 1
    art = planet(radius * scale, light, turn)
    if scale > 1:
        s = art.shape[0] // scale
        art = art[:s * scale, :s * scale].reshape(s, scale, s, scale, 3).mean((1, 3))
    return spread(art, cx - art.shape[1] // 2, cy - art.shape[0] // 2, W, H)


def grid(W, H):
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    return x / W, y / H


def save(name, rgb, quality=80):
    OUT.mkdir(parents=True, exist_ok=True)
    grain = RNG.normal(0, .0045, rgb.shape[:2])[..., None]
    rgb = np.clip(rgb + grain * smooth(0, .08, rgb.max(-1, keepdims=True)), 0, 1)
    path = OUT / f'{name}.webp'
    Image.fromarray((rgb * 255 + .5).astype(np.uint8)).save(path, quality=quality, method=6)
    print(path.name, rgb.shape[1], rgb.shape[0], path.stat().st_size // 1024, 'KB', flush=True)


def hero(name, W, H, cat_w, cat_x, cat_y, mars):
    rgb, alpha = load('danbing', cat_w, ((.63, .24, .84, .36), (.38, .1, .52, .19)))
    u, v = grid(*rgb.shape[1::-1])
    cat = balance(rgb, (1.2, 1.31, 1.5), 1.32, .5)
    shape = relight(alpha, (.8, -.6), cat_w / 13)
    form = np.clip(.74 + shape * .66, .1, 1.18)
    fall = (1 - .86 * smooth(.42, .86, v)) * (1 - .9 * smooth(.77, .86, u) * smooth(.46, .54, v))
    rim = np.clip(relight(alpha, (.95, -.3), cat_w / 150), 0, 1) ** 1.6 * smooth(.9, .3, v)
    cat = cat * (form * fall)[..., None] + (rim * luma_of(cat))[..., None] * np.array([1, .6, .42], np.float32) * .6
    floor = np.exp(-(((u - .62) / .24) ** 2 + ((v - .83) / .085) ** 2))
    bed = balance(rgb, (1.1, 1.24, 1.5), 1.6, .3) * (.1 * floor)[..., None]
    cat, alpha, bed = (spread(a, cat_x, cat_y, W, H) for a in (cat, alpha, bed))
    sky = ndi.gaussian_filter(planet_layer(W, H, *mars), (.9, .9, 0))
    alpha = alpha[..., None]
    save(name, (sky + bed) * (1 - alpha) + cat * alpha)


def adoption(name, W, H, cat_w, cat_x, cat_y):
    rgb, alpha = load('pinocchio', cat_w, trim=6)
    u, v = grid(*rgb.shape[1::-1])
    cat = balance(rgb, (1.2, 1.28, 1.42), 1.16, .42)
    other = smooth(.408, .372, u) * smooth(.58, .4, v)
    shape = relight(alpha * (1 - other), (.75, -.65), cat_w / 12)
    form = np.clip(.78 + shape * .55, .12, 1.15)
    key = smooth(.04, .52, u) * (1 - .88 * smooth(.5, .9, v)) * (1 - other)
    cat = cat * (form * key)[..., None]
    glow = np.exp(-(((u - .95) / .5) ** 2 + ((v - .3) / .42) ** 2))[..., None] * np.array([.035, .042, .055], np.float32)
    cat, alpha, glow = (spread(a, cat_x, cat_y, W, H) for a in (cat, alpha, glow))
    alpha = alpha[..., None]
    save(name, glow * (1 - alpha) + cat * alpha)


def shop(name, W, H, photo_w, x, y):
    rgb, alpha = load('mumu', photo_w)
    u, v = grid(*rgb.shape[1::-1])
    cat = balance(rgb, (1.12, 1.13, 1.16), 1.08, .45)
    room = balance(rgb, (1.02, 1.0, 1.02), 1.42, .55)
    pool = np.exp(-(((u - .5) / .46) ** 2 + ((v - .46) / .3) ** 2))
    cage = smooth(.335, .29, v) * smooth(.66, .56, u)
    room = room * (pool * .86 * (1 - .8 * cage))[..., None]
    edge = smooth(0, .12, u) * smooth(1, .9, u) if W > photo_w else 1
    mixed = room * (1 - alpha[..., None]) + cat * .98 * alpha[..., None]
    save(name, spread(mixed * np.asarray(edge)[..., None] if W > photo_w else mixed, x, y, W, H))


def wall(columns, gap=54):
    w, h = 1440, 900
    rows = max(len(c) for c in columns)
    art = Image.new('RGB', (len(columns) * (w + gap) - gap, rows * (h + gap) - gap))
    cut = Image.new('L', art.size)
    for i, column in enumerate(columns):
        for j, name in enumerate(column):
            at = (i * (w + gap), j * (h + gap))
            art.paste(Image.open(SRC / f'{name}.png').convert('RGB'), at)
            cut.paste(255, (*at, at[0] + w, at[1] + h))
    return art, cut


def project(im, quad, W, H, scale=2):
    w, h = im.size
    rows, rhs = [], []
    for (X, Y), (x, y) in zip(quad, ((0, 0), (w, 0), (w, h), (0, h))):
        X, Y = X * W * scale, Y * H * scale
        rows += [[X, Y, 1, 0, 0, 0, -x * X, -x * Y], [0, 0, 0, X, Y, 1, -y * X, -y * Y]]
        rhs += [x, y]
    k = np.linalg.solve(np.array(rows, float), np.array(rhs, float))
    small = im.resize((w // 2, h // 2), Image.LANCZOS)
    k[:6] /= 2
    warped = small.transform((W * scale, H * scale), Image.PERSPECTIVE, k, Image.BICUBIC)
    return np.asarray(warped.resize((W, H), Image.LANCZOS), np.float32) / 255


def sites(name, W, H, columns, quad, sun, reach):
    art, cut = (project(im, quad, W, H) for im in wall(columns))
    u, v = grid(W, H)
    d = np.hypot((u - sun[0]) * W / H, v - sun[1])
    light = .04 + .76 * np.exp(-(d / reach) ** 1.7)
    lit = art ** 1.3 * light[..., None]
    save(name, lit * cut[..., None])


def thumbs():
    crops = {'thumb-bot': (14, 200, 294, 480), 'thumb-wheel': (225, 75, 675, 525), 'thumb-quote': (20, 10, 300, 290)}
    for name, box in crops.items():
        im = Image.open(SRC / f'{name}.png').convert('RGB').crop(box).resize((192, 192), Image.LANCZOS)
        save(name, (np.asarray(im, np.float32) / 255) ** 1.5 * .84, 82)


SCENES = {
    'hero': lambda: (
        hero('hero-m', 1170, 2660, 1560, -430, 96, (850, 400, 250, (.86, -.3, .22), (28, 18))),
        hero('hero-d', 2560, 1600, 1640, 900, 40, (2120, 440, 370, (.86, -.3, .22), (28, 18))),
    ),
    'adoption': lambda: (
        adoption('adoption-m', 1170, 1560, 1170, 0, 0),
        adoption('adoption-d', 2400, 1400, 1290, 1110, -130),
    ),
    'shop': lambda: (
        shop('shop-m', 1170, 1560, 1500, -190, -300),
        shop('shop-d', 2400, 1400, 1700, -130, -440),
    ),
    'sites': lambda: (
        sites('sites-m', 1170, 1560, (('site-studio', 'site-brief'), ('site-shop', 'site-adopt')),
              ((-.62, .1), (1.3, -.1), (1.22, .84), (-.5, .72)), (.62, .22), .5),
        sites('sites-d', 2400, 1400, (('site-studio', 'site-brief'), ('site-shop', 'site-adopt')),
              ((.4, .1), (1.2, -.12), (1.16, 1.04), (.44, .88)), (.84, .3), .56),
    ),
    'thumbs': thumbs,
}

for scene in sys.argv[1:] or SCENES:
    SCENES[scene]()
