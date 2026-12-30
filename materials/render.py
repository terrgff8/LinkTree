import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

OUT = Path(__file__).resolve().parent.parent / "assets" / "mat"
PX = 3
SS = 2
RES = PX * SS

BRASS = np.array([0.90, 0.66, 0.30])
STEEL = np.array([0.56, 0.55, 0.53])
ANODISED = np.array([0.085, 0.085, 0.088])
CARBON = np.array([0.115, 0.118, 0.124])


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def softbox(d, centre, inner, outer):
    c = d @ unit(centre)
    return np.clip((c - np.cos(outer)) / (np.cos(inner) - np.cos(outer)), 0, 1) ** 1.5


def studio(d):
    sky = 0.16 + 0.30 * np.clip(d[..., 1] * 0.5 + 0.5, 0, 1) ** 2
    key = 3.6 * softbox(d, (-0.35, 0.80, 0.55), 0.25, 0.75)
    rim = 0.7 * softbox(d, (0.85, 0.05, 0.45), 0.15, 0.55)
    return sky + key + rim


def studio_side(d):
    sky = 0.16 + 0.12 * np.clip(d[..., 1] * 0.5 + 0.5, 0, 1)
    key = 3.2 * softbox(d, (-0.85, 0.22, 0.50), 0.25, 0.75)
    rim = 1.3 * softbox(d, (0.88, -0.05, 0.45), 0.20, 0.60)
    return sky + key + rim


def fit_irradiance(env):
    rng = np.random.default_rng(1)
    d = rng.normal(size=(20000, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    d = d[d[:, 2] > 0]
    light = env(d)
    n = rng.normal(size=(300, 3)) * [0.5, 0.5, 0.1] + [0, 0, 1]
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    e = np.array([(light * np.clip(d @ k, 0, None)).mean() * 2 for k in n])
    a = np.c_[np.ones(len(n)), n]
    return np.linalg.lstsq(a, e, rcond=None)[0]


def slopes(height):
    gy, gx = np.gradient(height)
    return -gx * RES, gy * RES


def reflectance_table(f0, rough, angle, env, k, span=4.0, n=257):
    t = np.linspace(-1, 1, n)
    axis = np.sign(t) * span * np.abs(t) ** 2
    sx, sy = np.meshgrid(axis, axis)
    i = np.arange(k) + 0.5
    phi = 2 * np.pi * ((i * 0.6180339887) % 1)
    q = np.sqrt((i / k) / (1 - (i / k) * 0.985))
    ca, sa = np.cos(angle), np.sin(angle)
    spec = np.zeros((n, n, 3))
    for a, b in zip(rough[0] * q * np.cos(phi), rough[1] * q * np.sin(phi)):
        mx, my = sx + a * ca - b * sa, sy + a * sa + b * ca
        hz = 1 / np.sqrt(1 + mx * mx + my * my)
        d = np.stack([2 * hz * hz * mx, 2 * hz * hz * my, 2 * hz * hz - 1], -1)
        fres = f0 + (1 - f0) * ((1 - hz) ** 5)[..., None]
        spec += (env(d) * (d[..., 2] > 0))[..., None] * fres
    return spec / k


def shade(sx, sy, f0, rough, angle=0.0, albedo=None, ao=1.0, env=studio, k=256):
    span, n = 4.0, 257

    def index(v):
        c = np.clip(v / span, -1, 1)
        return (np.sign(c) * np.sqrt(np.abs(c)) + 1) * (n - 1) / 2

    at = np.stack([index(sy), index(sx)])
    out = np.zeros(sx.shape + (3,))
    angles = np.broadcast_to(angle, sx.shape)
    for value in np.unique(angles):
        table = reflectance_table(f0, rough, value, env, k, span, n)
        pick = angles == value
        for c in range(3):
            out[pick, c] = ndi.map_coordinates(table[..., c], at[:, pick], order=1, mode="nearest")
    if albedo is not None:
        c = fit_irradiance(env)
        nz = 1 / np.sqrt(1 + sx * sx + sy * sy)
        e = c[0] + c[1] * sx * nz + c[2] * sy * nz + c[3] * nz
        out += np.asarray(albedo) * np.clip(e, 0, None)[..., None]
    ao = np.asarray(ao)
    return out * (ao[..., None] if ao.ndim == 2 else ao)


def encode(lin, exposure):
    x = np.clip(lin * exposure, 0, None)
    knee = 0.72
    x = np.where(x > knee, knee + (1 - knee) * (1 - np.exp(-(x - knee) / (1 - knee))), x)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * x ** (1 / 2.4) - 0.055)


def noise(shape, sigma_y, sigma_x, seed):
    n = np.random.default_rng(seed).normal(size=shape)
    fy = np.fft.fftfreq(shape[0])[:, None] * sigma_y * RES
    fx = np.fft.rfftfreq(shape[1])[None, :] * sigma_x * RES
    n = np.fft.irfft2(np.fft.rfft2(n) * np.exp(-2 * np.pi**2 * (fx * fx + fy * fy)), s=shape)
    return n / n.std()


def save(name, rgb, alpha=None, quality=86, lossless=False):
    h, w = rgb.shape[:2]
    a = np.ones((h, w)) if alpha is None else np.clip(alpha, 0, 1)
    pm = np.dstack([rgb * a[..., None], a])
    pm = pm.reshape(h // SS, SS, w // SS, SS, 4).mean((1, 3))
    al = pm[..., 3:]
    col = np.where(al > 1e-4, pm[..., :3] / np.maximum(al, 1e-4), 0)
    dither = np.random.default_rng(9).uniform(-0.5, 0.5, col.shape[:2])[..., None] / 255
    data = np.dstack([np.clip(col + dither, 0, 1), al])
    if alpha is None:
        data = data[..., :3]
    img = Image.fromarray((data * 255 + 0.5).astype(np.uint8))
    path = OUT / f"{name}.webp"
    img.save(path, quality=quality, method=6, lossless=lossless, exact=False)
    print(f"{name:14} {img.size} {path.stat().st_size / 1024:6.1f} KB")


def grid(wcss, hcss):
    y, x = np.mgrid[0:int(hcss * RES), 0:int(wcss * RES)]
    return (x + 0.5) / RES, (y + 0.5) / RES


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def screw(x, y, cx, cy, radius, turn):
    dx, dy = x - cx, y - cy
    r = np.hypot(dx, dy)
    a = np.arctan2(dy, dx) + turn
    sector = np.pi / 3
    hexa = r * np.cos((a % sector) - sector / 2)
    socket = radius * 0.44
    height = -0.35 * (r / radius) ** 2
    height -= 0.9 * smooth(radius * 0.80, radius, r)
    height -= 1.5 * (1 - smooth(socket - 0.45, socket + 0.15, hexa))
    ao = 0.12 + 0.88 * smooth(socket - 0.5, socket + 0.1, hexa)
    return height, r - radius, ao


def weave():
    cell, n = 6, 16
    x, y = grid(cell * n, cell * n)
    i, j = (x // cell).astype(int), (y // cell).astype(int)
    fx, fy = x / cell - i, y / cell - j
    phase = (i - j) % 4
    warp = phase < 2
    across = np.where(warp, fx, fy) - 0.5
    along = np.where(warp, (1 - phase) + fy, (phase - 2) + fx) / 2
    slope_across = 0.95 * np.sign(across) * np.abs(2 * across) ** 5
    slope_along = -0.46 * np.cos(np.pi * along) * np.abs(np.cos(np.pi * along)) ** 0.6
    rng = np.random.default_rng(4)
    lean_w, lean_f = rng.normal(0, 0.055, n), rng.normal(0, 0.055, n)
    gain_w, gain_f = rng.normal(1, 0.07, n), rng.normal(1, 0.07, n)
    shape = x.shape
    wander_v = noise(shape, 9, 1.6, 21) * 0.05
    wander_h = noise(shape, 1.6, 9, 22) * 0.05
    fibre_v = noise(shape, 9, 0.12, 23) * 0.17 + noise(shape, 5, 0.5, 24) * 0.05
    fibre_h = noise(shape, 0.12, 9, 25) * 0.17 + noise(shape, 0.5, 5, 26) * 0.05
    slope_across = slope_across + np.where(warp, lean_w[i] + fibre_v, lean_f[j] + fibre_h)
    slope_along = slope_along + np.where(warp, wander_v, wander_h)
    sx = np.where(warp, slope_across, slope_along)
    sy = -np.where(warp, slope_along, slope_across)
    edge = 1 - smooth(0.43, 0.5, np.abs(across))
    ends = smooth(0, 0.07, along) * smooth(0, 0.07, 1 - along)
    ao = (0.38 + 0.62 * edge) * (0.45 + 0.55 * ends)
    ao = ao * np.where(warp, gain_w[i], gain_f[j])
    angle = np.where(warp, np.pi / 2, 0.0)
    for name, env in (("carbon-a", studio), ("carbon-b", studio_side)):
        lin = shade(sx, sy, CARBON, (0.10, 0.34), angle, ao=ao, env=env)
        save(name, encode(lin, 0.25), quality=86)


def brushed():
    x, _ = grid(320, 96)
    fine = noise(x.shape, 0.11, 13, 31)
    mid = noise(x.shape, 0.26, 30, 32)
    broad = noise(x.shape, 3.5, 60, 33)
    deep = np.clip(noise(x.shape, 0.14, 9, 34) - 2.1, 0, None)
    sy = 0.115 * fine + 0.045 * mid + 0.02 * broad + 0.28 * deep
    sx = 0.012 * noise(x.shape, 0.3, 6, 35)
    ao = np.clip(1 - 0.35 * deep, 0.4, 1)
    lin = shade(sx, sy, BRASS, (0.07, 0.36), ao=ao)
    save("brass", encode(lin, 0.95), quality=88)
    lin = shade(sx * 0.8, sy * 0.8, ANODISED, (0.07, 0.36), ao=ao)
    save("anodised", encode(lin, 0.34), quality=88)


def plate():
    size, pitch = 480, 48
    x, y = grid(size, size)
    peel = noise(x.shape, 0.62, 0.62, 41)
    fine = noise(x.shape, 0.26, 0.26, 42)
    wave = noise(x.shape, 26, 26, 43)
    height = 0.017 * peel + 0.005 * fine + 0.10 * wave
    edge = np.minimum(np.minimum(x, size - x), np.minimum(y, size - y))
    lines = np.minimum(np.abs((x + pitch / 2) % pitch - pitch / 2), np.abs((y + pitch / 2) % pitch - pitch / 2))
    etched = 1 - smooth(0.18, 0.62, lines)
    etched = np.where(edge < 6, 0, etched)
    height -= 0.16 * etched
    height -= 1.5 * (1 - smooth(0.55, 2.2, edge)) ** 1.6
    ao = 1 - 0.14 * etched
    ao = ao * (0.10 + 0.90 * smooth(0.35, 1.0, edge))
    ao = ao * (0.90 + 0.10 * smooth(0.8, 7, edge))
    sx, sy = slopes(height)
    tint = 0.012 * noise(x.shape, 40, 40, 44) + 0.006 * noise(x.shape, 0.3, 0.3, 45)
    albedo = np.array([0.800, 0.796, 0.785]) * (1 + tint)[..., None]
    lin = shade(sx, sy, np.full(3, 0.045), (0.30, 0.30), albedo=albedo, ao=ao)
    level = np.median(lin)
    rgb = lin * (0.86 / level)
    for cx in (13, size - 13):
        for cy in (13, size - 13):
            r = np.hypot(x - cx, y - cy)
            dy = y - cy
            sink = 1 - smooth(5.0, 6.6, r)
            rim = np.exp(-((r - 6.2) / 0.6) ** 2) * (dy / 6.2)
            rgb = rgb * (1 - 0.72 * sink)[..., None] * (1 + 0.16 * rim)[..., None]
            h, d, sao = screw(x, y, cx, cy, 4.6, 0.7 * cx + 1.9 * cy)
            box = (slice(int((cy - 6) * RES), int((cy + 6) * RES)), slice(int((cx - 6) * RES), int((cx + 6) * RES)))
            tx, ty = slopes(h[box])
            m = shade(tx, ty + 0.05 * noise(tx.shape, 0.12, 2, 46), STEEL, (0.16, 0.24), ao=sao[box])
            cover = (1 - smooth(-0.15, 0.15, d[box]))[..., None]
            rgb[box] = rgb[box] * (1 - cover) + m * 0.95 * cover
    save("plate", encode(rgb, 1.0), quality=88)


def ring_material(depth, width, shape, seed, outer, inner, env=studio):
    height = 1.0 * smooth(0, outer, depth) * outer * 0.95
    height -= 1.0 * smooth(width - inner, width, depth) * inner * 0.95
    sx, sy = slopes(height)
    sy = sy + 0.09 * noise(shape, 0.16, 7, seed)
    sx = sx + 0.03 * noise(shape, 0.3, 3, seed + 1)
    return encode(shade(sx, sy, BRASS, (0.14, 0.26), env=env), 0.95)


def card_depth(x, y, w, h, cut):
    return np.minimum.reduce([x, w - x, y, h - y, (y + (w - x) - cut) / np.sqrt(2)])


def frame():
    w, h, cut, width = 96, 96, 14, 3.0
    x, y = grid(w, h)
    depth = card_depth(x, y, w, h, cut)
    rgb = ring_material(depth, width, x.shape, 51, 0.9, 0.9)
    metal = smooth(-0.1, 0.1, depth) * (1 - smooth(width - 0.1, width + 0.1, depth))
    inside = smooth(-0.1, 0.1, depth)
    cast = ndi.shift(metal, (2.2 * RES, 1.0 * RES), order=1, mode="nearest")
    cast = ndi.gaussian_filter(cast, 1.0 * RES)
    contact = ndi.gaussian_filter(metal, 0.7 * RES)
    shadow = np.clip(0.95 * cast + 0.45 * contact, 0, 0.88) * inside * (1 - metal)
    alpha = metal + shadow
    col = rgb * (metal / np.maximum(alpha, 1e-5))[..., None]
    save("frame", col, alpha, quality=92)


def shadow():
    w, h, pad, cut = 96, 96, 28, 14
    x, y = grid(w + 2 * pad, h + 2 * pad)
    body = smooth(-0.1, 0.1, card_depth(x - pad, y - pad, w, h, cut))

    def cast(dx, dy, blur):
        s = ndi.shift(body, (dy * RES, dx * RES), order=1)
        return ndi.gaussian_filter(s, blur * RES)

    a = 1 - (1 - 0.52 * cast(0.3, 1.2, 0.9)) * (1 - 0.34 * cast(1.2, 4.5, 3.2)) * (1 - 0.20 * cast(2.5, 10, 7.5))
    save("card-shadow", np.ones(x.shape + (3,)) * [0.13, 0.115, 0.10], a, quality=88)


def octagon():
    size, pad, ring, photo = 200, 34, 10, 132
    x, y = grid(size, size)
    c = size / 2
    ax, ay = np.abs(x - c), np.abs(y - c)
    half = photo / 2
    diag = (2 * half - 0.18 * photo) / np.sqrt(2)
    out = np.maximum(np.maximum(ax, ay) - half, (ax + ay) / np.sqrt(2) - diag)
    width = ring + 1.5
    depth = ring - out
    rgb = ring_material(depth, width, x.shape, 61, 2.2, 2.6)
    metal = smooth(-0.1, 0.1, depth) * (1 - smooth(width - 0.1, width + 0.1, depth))
    inside = 1 - smooth(-0.1, 0.1, out)
    for k in range(4):
        a = np.pi / 4 + k * np.pi / 2
        reach = diag + ring * 0.46
        cx, cy = c + reach * np.cos(a), c + reach * np.sin(a)
        h, d, sao = screw(x, y, cx, cy, 2.7, 0.6 + k * 1.3)
        well = 1 - smooth(0.1, 0.8, d)
        rgb = rgb * (1 - 0.7 * well)[..., None]
        sx, sy = slopes(h)
        m = encode(shade(sx, sy, STEEL, (0.18, 0.24), ao=sao), 0.9)
        cover = (1 - smooth(-0.12, 0.12, d))[..., None]
        rgb = rgb * (1 - cover) + m * cover
    body = smooth(-0.1, 0.1, depth)

    def cast(mask, dx, dy, blur):
        return ndi.gaussian_filter(ndi.shift(mask, (dy * RES, dx * RES), order=1), blur * RES)

    drop = 1 - (1 - 0.55 * cast(body, 0.4, 1.6, 1.1)) * (1 - 0.36 * cast(body, 1.6, 6, 4)) * (1 - 0.18 * cast(body, 2, 9, 5))
    lip = np.clip(0.9 * cast(metal, 1.2, 3.0, 1.8) + 0.35 * cast(metal, 0, 0, 1.0), 0, 0.82) * inside
    dark = np.where(inside > 0.5, lip, drop * (1 - body))
    alpha = metal + (1 - metal) * dark
    col = rgb * metal[..., None] + np.array([0.08, 0.07, 0.06]) * ((1 - metal) * dark)[..., None]
    save("octagon", col / np.maximum(alpha, 1e-5)[..., None], alpha, quality=92)


def brackets():
    arm, thick, pad = 28, 3.4, 8
    size = arm + 2 * pad
    tiles = []
    alphas = []
    x, y = grid(size, size)
    for k, (fx, fy) in enumerate(((0, 0), (1, 0), (0, 1), (1, 1))):
        u = (size - x if fx else x) - pad
        v = (size - y if fy else y) - pad
        box = lambda a, b, w, h: np.minimum.reduce([a, w - a, b, h - b])
        depth = np.maximum(box(u, v, arm, thick), box(u, v, thick, arm))
        height = 0.95 * smooth(0, 1.1, depth) * 1.1
        sx, sy = slopes(height)
        sy = sy + 0.09 * noise(x.shape, 0.16, 6, 71 + k)
        rgb = encode(shade(sx, sy, BRASS, (0.15, 0.26)), 0.95)
        metal = smooth(-0.1, 0.1, depth)
        near = ndi.gaussian_filter(ndi.shift(metal, (1.1 * RES, 0.4 * RES), order=1), 0.7 * RES)
        far = ndi.gaussian_filter(ndi.shift(metal, (2.8 * RES, 1.0 * RES), order=1), 1.9 * RES)
        dark = 1 - (1 - 0.55 * near) * (1 - 0.40 * far)
        a = metal + (1 - metal) * dark
        col = (rgb * metal[..., None] + np.array([0.13, 0.115, 0.10]) * ((1 - metal) * dark)[..., None]) / np.maximum(a, 1e-5)[..., None]
        tiles.append(col)
        alphas.append(a)
    save("brackets", np.hstack(tiles), np.hstack(alphas), quality=92)


def screws():
    size, tiles, alphas = 14, [], []
    x, y = grid(size, size)
    for k in range(4):
        h, d, ao = screw(x, y, 7, 7, 4.4, 0.35 + k * 0.83)
        sx, sy = slopes(h)
        sy = sy + 0.06 * noise(x.shape, 0.12, 2, 81 + k)
        rgb = encode(shade(sx, sy, STEEL, (0.16, 0.24), ao=ao), 0.72)
        metal = 1 - smooth(-0.12, 0.12, d)
        well = 0.85 * (1 - smooth(0.2, 1.5, d))
        lit = 0.30 * np.exp(-((d - 1.4) / 0.35) ** 2) * np.clip((y - 7) / 5, 0, 1)
        a = metal + (1 - metal) * np.maximum(well, lit)
        base = np.where((lit > well)[..., None], 0.75, 0.02)
        tiles.append((rgb * metal[..., None] + base * ((1 - metal) * np.maximum(well, lit))[..., None]) / np.maximum(a, 1e-5)[..., None])
        alphas.append(a)
    save("screws", np.hstack(tiles), np.hstack(alphas), quality=94)


def led():
    size = 16
    x, y = grid(size, size)
    r = np.hypot(x - 8, y - 8)
    lens, collar = 3.3, 5.0
    height = 0.9 * smooth(0, 0.7, collar - r) - 0.9 * smooth(-0.8, 0, lens - r)
    sx, sy = slopes(height)
    metal = encode(shade(sx, sy, STEEL, (0.18, 0.18)), 0.62)
    nz = np.sqrt(np.clip(1 - (r / (lens * 1.12)) ** 2, 0.02, 1))
    nx, ny = (x - 8) / (lens * 1.12), -(y - 8) / (lens * 1.12)
    glass = encode(shade(nx / nz, ny / nz, np.full(3, 0.05), (0.05, 0.05)), 2.6)
    core = np.exp(-(r / 1.7) ** 2)
    glow = (0.35 + 0.65 * nz)[..., None] * np.array([0.0, 0.80, 0.93]) + core[..., None] * np.array([0.72, 0.22, 0.10])
    in_lens = (1 - smooth(-0.12, 0.12, r - lens))[..., None]
    body = 1 - smooth(-0.12, 0.12, r - collar)
    ring = 0.75 * (1 - smooth(0, 1.3, r - collar))
    a = body + (1 - body) * ring
    for name, emit in (("led-on", glow), ("led-off", np.ones_like(glow) * [0.02, 0.13, 0.15])):
        lensed = np.clip(emit + glass * 0.8, 0, 1)
        spill = np.array([0.0, 0.30, 0.34]) * np.exp(-((r - lens) / 0.9) ** 2)[..., None] * (name == "led-on")
        col = (metal + spill) * (1 - in_lens) + lensed * in_lens
        col = col * (body / np.maximum(a, 1e-5))[..., None]
        save(name, np.clip(col, 0, 1), a, quality=95)


STEPS = {f.__name__: f for f in (weave, brushed, plate, frame, shadow, octagon, brackets, screws, led)}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    names = sys.argv[1:] or list(STEPS)
    if len(names) == 1:
        STEPS[names[0]]()
    else:
        with ThreadPoolExecutor(4) as pool:
            codes = pool.map(lambda n: subprocess.run([sys.executable, __file__, n]).returncode, names)
        sys.exit(max(codes))
