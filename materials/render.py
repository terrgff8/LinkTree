import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi

OUT = Path(__file__).resolve().parent.parent / "assets" / "mat"
PX = 3
SS = 2
RES = PX * SS

BRASS = np.array([0.86, 0.69, 0.40])
STEEL = np.array([0.50, 0.50, 0.49])
SHELL = np.array([0.865, 0.872, 0.862])
PRIMER = np.array([0.20, 0.20, 0.205])
GRIME = np.array([0.26, 0.245, 0.22])
GAP = np.array([0.010, 0.010, 0.011])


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


def white_room(d):
    ceiling = np.clip(d[..., 1] * 0.6 + 0.55, 0, 1)
    seams = 0.84 + 0.16 * np.clip(np.abs(np.sin(d[..., 0] * 5.5 + 0.6)) * 5, 0, 1)
    return 0.22 + 1.15 * ceiling ** 1.4 * seams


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


def shade(sx, sy, f0, rough, angle=0.0, albedo=None, ao=1.0, env=white_room, k=256):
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


def noise(shape, sigma_y, sigma_x, seed, res=RES):
    n = np.random.default_rng(seed).normal(size=shape)
    fy = np.fft.fftfreq(shape[0])[:, None] * sigma_y * res
    fx = np.fft.rfftfreq(shape[1])[None, :] * sigma_x * res
    n = np.fft.irfft2(np.fft.rfft2(n) * np.exp(-2 * np.pi**2 * (fx * fx + fy * fy)), s=shape)
    return (n / n.std()).astype(np.float32)


def cloud(shape, seed, power=1.6, largest=400, smallest=0.5, res=RES):
    n = np.random.default_rng(seed).normal(size=shape)
    fy = np.fft.fftfreq(shape[0])[:, None] * res
    fx = np.fft.rfftfreq(shape[1])[None, :] * res
    f = np.hypot(fx, fy)
    amp = np.maximum(f, 1 / largest) ** -power * np.exp(-((f * smallest) ** 2))
    amp[0, 0] = 0
    n = np.fft.irfft2(np.fft.rfft2(n) * amp, s=shape)
    return (n / n.std()).astype(np.float32)


def save(name, rgb, alpha=None, quality=86, lossless=False, ss=SS):
    h, w = rgb.shape[:2]
    a = np.ones((h, w)) if alpha is None else np.clip(alpha, 0, 1)
    pm = np.dstack([rgb * a[..., None], a])
    pm = pm.reshape(h // ss, ss, w // ss, ss, 4).mean((1, 3))
    al = pm[..., 3:]
    col = np.where(al > 1e-4, pm[..., :3] / np.maximum(al, 1e-4), 0)
    dither = np.random.default_rng(9).normal(0, 0.9, col.shape[:2])[..., None] / 255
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


def tone(lin):
    x = np.clip(lin, 0, None)
    x = np.where(x > 0.74, 0.74 + 0.26 * (1 - np.exp(-(x - 0.74) / 0.26)), x)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * x ** (1 / 2.4) - 0.055)


def scratches(shape, res, seed, clusters, weight, length=9.0, spread=9.0):
    rng = np.random.default_rng(seed)
    h, w = shape
    img = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(img)
    step = max(1, int(res))
    p = weight[::step, ::step].astype(float).ravel()
    p = p / p.sum()
    cols = weight[::step, ::step].shape[1]
    for pick in rng.choice(p.size, clusters, p=p):
        cy, cx = divmod(int(pick), cols)
        cx, cy = cx * step, cy * step
        lean = rng.uniform(0, np.pi)
        for _ in range(rng.integers(1, 9)):
            a = lean + rng.normal(0, 0.28)
            span = rng.lognormal(np.log(length), 0.75) * res / 2
            x0, y0 = cx + rng.normal(0, spread) * res, cy + rng.normal(0, spread) * res
            bend = rng.normal(0, 0.10) * span
            t = np.linspace(-1, 1, 9)
            px = x0 + np.cos(a) * span * t - np.sin(a) * bend * t * t
            py = y0 + np.sin(a) * span * t + np.cos(a) * bend * t * t
            ink = rng.uniform(0.15, 1) ** 1.8
            for k in range(8):
                fade = 1 - abs(k - 3.5 + rng.normal(0, 0.8)) / 5.5
                if fade > 0.12 and rng.random() > 0.08:
                    draw.line([px[k], py[k], px[k + 1], py[k + 1]], fill=int(255 * ink * fade), width=max(1, round(rng.uniform(0.12, 0.42) * res)))
    return ndi.gaussian_filter(np.asarray(img, np.float32) / 255, 0.10 * res)


def painted(depth, seed, res, height=None, wear=1.0, calm=None, clusters=60, albedo=SHELL, radius=1.8, dome=(7.5, 26), form=None):
    shape = depth.shape
    calm = np.ones(shape, np.float32) if calm is None else calm
    near = np.exp(-np.clip(depth, 0, None) / 3.2)
    close = np.exp(-np.clip(depth, 0, None) / 1.0)
    grain = cloud(shape, seed, 1.1, 60, 0.25, res)
    broad = cloud(shape, seed + 1, 1.7, 220, 2.0, res)
    lip = radius * np.sqrt(np.clip(1 - (1 - np.clip(depth / radius, 0, 1)) ** 2, 0, 1))
    relief = lip + 0.012 * noise(shape, 0.5, 0.5, seed + 2, res) + 0.10 * cloud(shape, seed + 3, 2.2, 160, 8, res)
    relief = relief + ndi.gaussian_filter(dome[0] * (1 - np.exp(-np.clip(depth if form is None else form, 0, None) / dome[1])), 0.16 * dome[1] * res)
    if height is not None:
        relief = relief + height
    gy, gx = np.gradient(relief)
    sx, sy = np.clip(-gx * res, -2.2, 2.2), np.clip(gy * res, -2.2, 2.2)
    lin = shade(sx, sy, np.full(3, 0.04), (0.34, 0.34), albedo=np.ones(3))
    lin = lin / np.median(lin)
    hollow = np.clip(ndi.gaussian_filter(relief, 2.2 * res) - relief - 0.05, 0, None)
    paint = albedo * (1 + 0.022 * broad + 0.008 * grain)[..., None]
    dust = np.clip(0.55 * near + 0.30 * np.clip(broad - 0.9, 0, 1), 0, 1) * np.clip(0.5 + 0.35 * grain + 0.3 * broad, 0, 1)
    wash = np.clip(close * np.clip(0.55 + 0.45 * grain, 0, 1.2) + 1.1 * hollow, 0, 1)
    soil = np.clip(0.30 * dust + 0.50 * wash, 0, 0.85) * wear
    paint = paint * (1 - soil[..., None]) + GRIME * soil[..., None]
    edge = np.exp(-(((depth - 0.7) / 0.9) ** 2))
    chip = smooth(2.05, 2.6, grain + 1.25 * edge + 0.75 * broad) * smooth(0.05, 0.35, edge) * wear
    paint = paint * (1 - 0.85 * chip[..., None]) + PRIMER * 0.85 * chip[..., None]
    weight = (0.10 + near + 0.5 * np.clip(broad, 0, 1.5) ** 2) * (depth > 0) * calm + 1e-9
    marks = scratches(shape, res, seed + 5, clusters, weight)
    faint = scratches(shape, res, seed + 6, clusters // 2, weight, 16, 14) * 0.35
    line = np.clip((marks + faint) * (0.35 + 0.65 * calm), 0, 0.9)[..., None] * 0.78 * wear
    paint = paint * (1 - line) + np.array([0.24, 0.24, 0.245]) * line
    return lin * paint * (1 - 0.35 * np.clip(hollow, 0, 1))[..., None]


def aged_brass(relief, seed, res, polish=None):
    shape = relief.shape
    grain = cloud(shape, seed, 1.0, 18, 0.18, res)
    stain = cloud(shape, seed + 1, 1.5, 70, 0.6, res)
    pits = np.clip(noise(shape, 0.22, 0.22, seed + 2, res) - 2.3, 0, None)
    rough = relief + 0.0045 * grain + 0.0050 * noise(shape, 0.16, 0.16, seed + 3, res) - 0.05 * pits
    gy, gx = np.gradient(rough)
    sx, sy = np.clip(-gx * res, -2.5, 2.5), np.clip(gy * res, -2.5, 2.5)
    lin = shade(sx, sy, BRASS, (0.24, 0.24))
    hollow = np.clip(ndi.gaussian_filter(relief, 1.1 * res) - relief, 0, None)
    tarnish = np.clip(0.13 + 0.055 * stain + 0.035 * grain + 1.7 * hollow, 0, 0.88)
    if polish is not None:
        tarnish = tarnish * (1 - 0.8 * polish)
        lin = lin * (1 + 0.22 * polish)[..., None]
    lin = lin * (1 - tarnish[..., None]) + lin * np.array([0.34, 0.25, 0.15]) * tarnish[..., None]
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]].astype(np.float32) / res
    reach = (shape[1] + 1.7 * shape[0]) / res
    t = (xx + 1.7 * yy) / reach + 0.011 * stain
    room = 0.66 + 0.62 * np.exp(-(((t - 0.30) / 0.17) ** 2)) + 0.26 * np.exp(-(((t - 0.80) / 0.09) ** 2)) - 0.16 * np.exp(-(((t - 0.58) / 0.10) ** 2))
    return lin * room[..., None]


def capsule(x, y, cx, cy, half, radius, angle):
    dx, dy = x - cx, y - cy
    u = np.cos(angle) * dx + np.sin(angle) * dy
    v = -np.sin(angle) * dx + np.cos(angle) * dy
    return np.hypot(np.clip(np.abs(u) - half, 0, None), v) - radius


def stamp(x, y, cx, cy, reach):
    r = int(np.searchsorted(y[:, 0], cy - reach)), int(np.searchsorted(y[:, 0], cy + reach))
    c = int(np.searchsorted(x[0], cx - reach)), int(np.searchsorted(x[0], cx + reach))
    return slice(*r), slice(*c)


def bolt(x, y, cx, cy, radius, turn, seed, res):
    k = 4
    h, w = x.shape
    fine = res * k
    v, u = np.mgrid[0:h * k, 0:w * k]
    dx = x[0, 0] - 0.5 / res + (u + 0.5) / fine - cx
    dy = y[0, 0] - 0.5 / res + (v + 0.5) / fine - cy
    r = np.hypot(dx, dy)
    a = np.arctan2(dy, dx)
    sector = np.pi / 3
    hexa = r * np.cos(((a + turn) % sector) - sector / 2)
    head, bore = 0.72 * radius, 0.36 * radius
    rng = np.random.default_rng(seed)
    rings = np.interp(r, np.linspace(0, radius * 1.3, 90), rng.normal(0, 1, 90))
    collar = 0.55 * np.sin(np.pi * np.clip((r - head) / (radius - head), 0, 1)) ** 0.7 * (radius - head)
    cap = 0.42 * radius * (0.12 * smooth(0, 0.14 * radius, head - r) + 0.10 * smooth(0, 0.10 * radius, hexa - bore) * (r < head))
    relief = np.where(r > head, collar, cap + 0.004 * radius * rings)
    relief = relief - 0.55 * radius * (1 - smooth(bore - 0.10 * radius, bore, hexa))
    gy, gx = np.gradient(relief)
    lin = shade(np.clip(-gx * fine, -3, 3), np.clip(gy * fine, -3, 3), STEEL, (0.15, 0.15), env=studio)
    turned = 1 + 0.55 * np.cos(2 * (a + 2.15)) * smooth(bore, bore + 0.05 * radius, hexa)
    grime = np.exp(-(((r - head) / (0.045 * radius)) ** 2))
    floor = 1 - smooth(bore - 0.13 * radius, bore - 0.08 * radius, hexa)
    lin = lin * (turned * (1 + 0.05 * rings) * (1 - 0.93 * grime) * (1 - 0.90 * floor))[..., None] * 1.25
    cover = 1 - smooth(-0.5 / fine, 0.5 / fine, r - radius)
    cover = cover.reshape(h, k, w, k).mean((1, 3))
    lin = lin.reshape(h, k, w, k, 3).mean((1, 3))
    return lin, cover, np.hypot(x - cx, y - cy) - radius


def disc(x, y, cx, cy, radius, seed, res):
    dx, dy = x - cx, y - cy
    r = np.hypot(dx, dy)
    edge = radius - r
    relief = 0.9 * np.sqrt(np.clip(1 - (1 - np.clip(edge / 1.1, 0, 1)) ** 2, 0, 1)) - 0.010 * radius * (r / radius) ** 2
    relief -= 0.28 * np.exp(-(((edge - 0.13 * radius) / 0.28) ** 2))
    polish = np.exp(-(((edge - 0.7) / 0.6) ** 2))
    return aged_brass(relief, seed, res, polish), 1 - smooth(-0.12, 0.12, r - radius), r - radius


def over(base, layer, cover):
    return base * (1 - cover[..., None]) + layer * cover[..., None]


class Hull:
    UP, DOWN, RES = 600, 1240, 2

    def __init__(self, left, right):
        self.left = left
        self.h, self.w = (self.UP + self.DOWN) * self.RES, (right - left) * self.RES
        y, x = np.mgrid[0:self.h, 0:self.w].astype(np.float32)
        self.x, self.y = (x + 0.5) / self.RES + left, (y + 0.5) / self.RES - self.UP

    def mask(self, paint):
        img = Image.new("L", (self.w * 2, self.h * 2), 0)
        paint(ImageDraw.Draw(img), lambda px, py: ((px - self.left) * self.RES * 2, (py + self.UP) * self.RES * 2), self.RES * 2)
        return np.asarray(img.resize((self.w, self.h), Image.BOX), np.float32) / 255


MIDDLE = {
    "span": (-720, 720),
    "seed": 100,
    "lines": [
        [(-720, -600), (-720, 1240)],
        [(720, -600), (720, 1240)],
        [(-720, -34), (-262, -34), (-248, -20), (248, -20), (262, -34), (720, -34)],
        [(-262, -600), (-262, -34)],
        [(262, -600), (262, -34)],
        [(-248, -20), (-262, 0), (-262, 1240)],
        [(248, -20), (262, 0), (262, 1240)],
        [(-262, -452), (-420, -452), (-476, -396), (-476, -34)],
        [(476, -34), (476, -240), (540, -304), (720, -304)],
        [(262, 330), (430, 330), (500, 400), (720, 400)],
        [(-720, 250), (-520, 250), (-440, 330), (-262, 330)],
        [(-440, 330), (-440, 760), (-500, 820), (-720, 820)],
        [(262, 800), (560, 800), (620, 860), (620, 1240)],
        [(-262, 1010), (-400, 1010), (-460, 1070), (-460, 1240)],
    ],
    "slots": [
        (-138, -432, 15, 3.6, 0.9), (147, -300, 13, 3.4, -0.9), (-348, -120, 26, 6, 1.1), (610, -160, 30, 6.5, -0.7),
        (-600, -330, 32, 6.5, 0.0), (380, 200, 28, 6, 0.9), (-560, 560, 34, 6.5, 0.8), (440, 620, 30, 6, 1.57),
        (-350, 900, 26, 6, -0.6), (380, 980, 28, 6, 0.5), (-206, 930, 13, 3.4, 0.9), (640, 130, 22, 5, 1.57),
    ],
    "bolts": [
        (-172, -300, 3.6), (171, -452, 3.6), (-232, -46, 4.2), (232, -46, 4.2), (-290, -480, 5), (-450, -60, 5), (-505, -430, 5),
        (690, -335, 5), (505, -60, 5), (292, -560, 5), (450, -400, 5), (292, 300, 5), (690, 432, 5), (292, 772, 5), (-292, 300, 5),
        (-690, 222, 5), (-468, 372, 5), (-690, 850, 5), (650, 838, 5), (-292, 980, 5), (174, 742, 3.6), (-176, 706, 3.6), (650, 1180, 5),
    ],
    "codes": [
        (-176, -392, 0.62, "PERSONAL UNIT", "EVA-CLASS  REV 1.0"),
        (330, 60, 1.15, "SYSTEM ACTIVE", "REV 1.0"),
        (-660, 640, 1.15, "SYS.ID", "PERSONAL UNIT"),
    ],
}
LEFT = {
    "span": (-1920, -720),
    "seed": 4100,
    "lines": [
        [(-720, -600), (-720, 1240)],
        [(-1010, -600), (-1010, -210), (-930, -130), (-720, -130)],
        [(-1010, -330), (-1250, -330), (-1390, -470), (-1390, -600)],
        [(-930, -130), (-930, 140), (-1000, 210), (-1000, 560), (-720, 560)],
        [(-1000, 380), (-1290, 380), (-1350, 320), (-1350, -430)],
        [(-1350, 60), (-1640, 60), (-1700, 0), (-1920, 0)],
        [(-1640, 60), (-1640, 300), (-1520, 420), (-1520, 560), (-1290, 560), (-1290, 380)],
        [(-1000, 560), (-1000, 700), (-1120, 820), (-1120, 1240)],
        [(-1520, 560), (-1520, 900), (-1120, 900)],
        [(-1520, 900), (-1620, 1000), (-1920, 1000)],
        [(-1700, 0), (-1700, -300), (-1780, -380), (-1920, -380)],
        [(-720, 930), (-830, 930), (-830, 1060), (-960, 1060), (-960, 1240)],
    ],
    "slots": [
        (-860, -420, 38, 6, 1.57), (-838, -420, 20, 6, 1.57), (-1200, -430, 24, 5, -0.5), (-1150, 60, 36, 6.5, -1.1),
        (-820, 230, 17, 7, 0.0), (-1500, -90, 29, 5.5, 0.35), (-1470, 300, 21, 5, 0.0), (-1482, 316, 12, 5, 0.0),
        (-860, 740, 33, 6, -0.3), (-1330, 730, 40, 6.5, 0.7), (-1780, 480, 25, 6, 1.2), (-1250, 1090, 18, 5, 1.57), (-1840, -200, 14, 5, -0.8),
    ],
    "bolts": [
        (-750, -160, 5), (-980, -560, 5), (-1040, -282, 5), (-1385, -330, 5), (-962, 104, 5), (-750, 530, 5), (-1320, 290, 5),
        (-1030, 350, 5), (-1670, 90, 5), (-1590, 90, 5), (-1320, 530, 5), (-1030, 600, 5), (-750, 960, 5), (-1150, 870, 5),
        (-1490, 930, 5), (-1890, -350, 5), (-1890, 970, 5), (-990, 1090, 5), (-1430, -560, 5),
    ],
    "codes": [(-1270, -130, 1.05, "EVA-CLASS", "INTERFACE")],
}
RIGHT = {
    "span": (720, 1920),
    "seed": 8200,
    "lines": [
        [(720, -600), (720, 1240)],
        [(720, -190), (860, -190), (940, -270), (1240, -270), (1240, -600)],
        [(1240, -420), (1500, -420), (1580, -340), (1580, -80), (1920, -80)],
        [(1580, -80), (1580, 90), (1120, 90), (1120, -270)],
        [(1120, 90), (1120, 250), (1020, 350), (720, 350)],
        [(1120, 250), (1420, 250), (1420, 640), (1340, 720), (1020, 720), (1020, 350)],
        [(1420, 420), (1660, 420), (1660, 300), (1920, 300)],
        [(1660, 420), (1660, 640), (1760, 740), (1920, 740)],
        [(1340, 720), (1340, 1010), (1700, 1010), (1700, 680)],
        [(720, 820), (800, 820), (800, 960), (940, 960), (940, 1240)],
        [(940, 1080), (1340, 1080), (1340, 1010)],
        [(1500, 1010), (1500, 1240)],
    ],
    "slots": [
        (980, -430, 42, 6.5, 0.25), (850, 60, 23, 5.5, -1.25), (1000, 0, 16, 6, 0.0), (1330, -170, 35, 6, 1.0),
        (1740, -330, 27, 7, -0.45), (1760, 140, 31, 5, 0.15), (1220, 500, 19, 6.5, 0.85), (1240, 484, 11, 5, 0.85),
        (860, 610, 37, 6, 1.35), (1540, 700, 22, 5.5, -1.0), (1800, 610, 15, 6, 1.57), (1130, 900, 30, 5, -0.15), (1720, 1120, 26, 6, 0.6),
    ],
    "bolts": [
        (750, -220, 5), (1210, -300, 5), (1270, -560, 5), (1550, -310, 5), (1610, -110, 5), (1150, 60, 5), (1550, 60, 5),
        (750, 320, 5), (1090, 220, 5), (1390, 280, 5), (1050, 690, 5), (1690, 450, 5), (1890, 330, 5), (1630, 830, 5),
        (1370, 980, 5), (750, 870, 5), (910, 1200, 5), (1310, 1050, 5), (1890, 890, 5), (1530, 1200, 5), (1890, -560, 5),
    ],
    "codes": [(1200, 330, 1.1, "BUILT 2026", "NO TRACKING")],
}


def hull_section(part, name):
    f = Hull(*part["span"])
    seed = part["seed"]
    res, x, y = f.RES, f.x, f.y
    line = f.mask(lambda d, at, k: [d.line([at(*p) for p in pts], fill=255, width=int(1.5 * k), joint="curve") for pts in part["lines"]])
    depth = ndi.distance_transform_edt(line < 0.5).astype(np.float32) / res
    form = depth.copy()
    relief = np.zeros(x.shape, np.float32)
    rng = np.random.default_rng(seed + 77)
    for cx, cy, half, rad, ang in part["slots"]:
        box = stamp(x, y, cx, cy, half + rad + 24)
        d = capsule(x[box], y[box], cx, cy, half, rad, ang)
        relief[box] -= 1.5 * (1 - smooth(-1.6, 0.3, d))
        depth[box] = np.minimum(depth[box], np.abs(d) + 0.7)
    bolts = [(cx, cy, rad * 1.3) for cx, cy, rad in part["bolts"]]
    for cx, cy, rad in bolts:
        box = stamp(x, y, cx, cy, rad + 24)
        r = np.hypot(x[box] - cx, y[box] - cy)
        depth[box] = np.minimum(depth[box], np.abs(r - rad - 0.8) + 0.6)
    calm = 1 - 0.92 * (np.abs(x) < 160) * (y > -330) * (y < -20) * 1.0
    calm = np.clip(ndi.gaussian_filter(calm.astype(np.float32), 8 * res), 0.05, 1)
    lin = painted(depth, seed, res, relief, 1.0, calm, int(620 * f.w / 2880), form=form).astype(np.float32)
    rooms, count = ndi.label(line < 0.5)
    tone_of = np.random.default_rng(seed + 12).uniform(0.945, 1.0, count + 1).astype(np.float32)
    lin = lin * ndi.gaussian_filter(tone_of[rooms], 0.4 * res)[..., None]
    outline = np.zeros(x.shape, np.float32)
    for cx, cy, half, rad, ang in part["slots"]:
        box = stamp(x, y, cx, cy, half + rad + 8)
        d = capsule(x[box], y[box], cx, cy, half, rad, ang)
        outline[box] = np.maximum(outline[box], np.exp(-((d / 0.42) ** 2)))
    lin = lin * (1 - 0.72 * outline * np.clip(0.75 + 0.25 * cloud(x.shape, seed + 93, 1.0, 14, 0.3, res), 0.3, 1))[..., None]
    shade_gap = np.clip(ndi.gaussian_filter(line, 1.6 * res) * 0.55, 0, 0.6)
    lin = lin * (1 - shade_gap)[..., None]
    lin = over(lin, GAP * 2.5, np.clip(line * 1.15, 0, 1))
    for k, (cx, cy, rad) in enumerate(bolts):
        box = stamp(x, y, cx, cy, rad + 4)
        metal, cover, d = bolt(x[box], y[box], cx, cy, rad, rng.uniform(0, 1), seed + 300 + k, res)
        well = 1 - smooth(0.2, 1.4, d)
        lin[box] = over(over(lin[box], GAP * 3, well * 0.9), metal, cover)
    font = ImageFont.truetype("bahnschrift.ttf", 11 * res * 2)

    def print_codes(d, at, k):
        for n, (cx, cy, size, first, second) in enumerate(part["codes"]):
            bars = np.random.default_rng(seed + 5 + n)
            f2 = font.font_variant(size=int(6.4 * size * k))
            d.text(at(cx, cy - 17 * size), first, fill=235, font=f2)
            d.text(at(cx, cy - 9.5 * size), second, fill=235, font=f2)
            px = cx
            while px < cx + 46 * size:
                w = bars.choice([0.6, 0.6, 1.1, 1.8]) * size
                d.rectangle([*at(px, cy), *at(px + w, cy + 15 * size)], fill=235)
                px += w + bars.choice([0.6, 0.9, 1.5]) * size

    codes = f.mask(print_codes)
    worn = smooth(-2.6, -1.9, cloud(x.shape, seed + 91, 1.0, 14, 0.3, res))
    lin = over(lin, np.array([0.022, 0.022, 0.023]), codes * worn * 0.94)
    far = smooth(f.DOWN - 60, f.DOWN, y)
    lin = over(lin, SHELL, np.clip(far, 0, 1))
    rgb = tone(lin)
    save(name, rgb, quality=88, ss=1)
    return rgb


def hull():
    rgb = hull_section(MIDDLE, "hull")
    c, half = rgb.shape[1] // 2, 240 * Hull.RES
    save("hull-narrow", rgb[:, c - half:c + half], quality=91, ss=1)


def hull_left():
    hull_section(LEFT, "hull-left")


def hull_right():
    hull_section(RIGHT, "hull-right")


def carbon(x, y, inside, seed):
    cell = 3.3
    rng = np.random.default_rng(seed)
    ox, oy = rng.uniform(0, 4 * cell, 2)
    drift = 0.25 * cloud(x.shape, seed + 1, 2.0, 200, 20)
    px, py = (x + ox + drift) / cell, (y + oy + 0.6 * drift) / cell
    i, j = np.floor(px).astype(int), np.floor(py).astype(int)
    fx, fy = px - i, py - j
    phase = (i - j) % 4
    weft = phase >= 2
    across = np.where(weft, fy, fx) - 0.5
    along = np.where(weft, (phase - 2) + fx, (1 - phase) + fy) / 2
    crown = 0.55 * np.sign(across) * np.abs(2 * across) ** 5
    dip = -0.22 * np.cos(np.pi * along) ** 3
    threads = np.where(weft, noise(x.shape, 0.10, 3, seed + 2), noise(x.shape, 3, 0.10, seed + 3))
    sx = np.where(weft, dip, crown + 0.10 * threads)
    sy = -np.where(weft, crown + 0.10 * threads, dip)
    tows = np.random.default_rng(seed + 4).normal(1, 0.06, (2, 400))
    lin = shade(sx, sy, np.full(3, 0.10), (0.16, 0.38), np.where(weft, 0.0, np.pi / 2), env=studio)
    lin = lin * np.where(weft, 1.22 * tows[0][j], 0.62 * tows[1][i])[..., None]
    edge = smooth(0.40, 0.5, np.abs(across))
    ends = 1 - smooth(0, 0.07, along) * smooth(0, 0.07, 1 - along)
    lin = lin * (1 - 0.50 * edge)[..., None] * (1 - 0.55 * ends)[..., None]
    peak = rng.uniform(300, 350)
    t = x + 0.9 * y
    room = 0.46 + 0.62 * np.exp(-(((t - peak) / 62) ** 2)) + 0.30 * np.exp(-(((t - peak + 330) / 40) ** 2))
    lin = lin * room[..., None] * np.array([0.90, 0.95, 1.10]) * 0.72
    lip = 1.5 * np.sqrt(np.clip(1 - (1 - np.clip(inside / 1.5, 0, 1)) ** 2, 0, 1))
    gy, gx = np.gradient(lip + 0.004 * noise(x.shape, 1.2, 1.2, seed + 5))
    coat = shade(np.clip(-gx * RES, -2.5, 2.5), np.clip(gy * RES, -2.5, 2.5), np.full(3, 0.05), (0.10, 0.10), env=studio)
    lin = lin + 0.55 * coat + 0.006 * room[..., None]
    grain = cloud(x.shape, seed + 6, 1.0, 14, 0.2)
    worn = np.exp(-(((inside - 0.8) / 0.55) ** 2)) * smooth(0.2, 1.4, grain)
    weight = 0.10 + np.exp(-inside / 5) + 0.35 * (x > 300)
    marks = scratches(x.shape, RES, seed + 7, 26, weight.astype(np.float32), 11, 10)
    specks = np.clip(noise(x.shape, 0.16, 0.16, seed + 8) - 3.7, 0, 1)
    return lin + (0.07 * np.exp(-(((inside - 0.8) / 0.4) ** 2)) + 0.17 * worn + 0.20 * marks + 0.16 * specks)[..., None] * np.array([0.92, 0.96, 1.05])


def shell_plate(name, seed, w=440, h=60, cut=13, brass=False):
    x, y = grid(w, h)
    corner = 4.0
    qx, qy = np.abs(x - w / 2) - w / 2 + corner, np.abs(y - h / 2) - h / 2 + corner
    out = np.hypot(np.clip(qx, 0, None), np.clip(qy, 0, None)) + np.minimum(np.maximum(qx, qy), 0) - corner
    depth = np.minimum(-out, (y + (w - x) - cut) / np.sqrt(2)).astype(np.float32)
    inside = np.clip(depth, 0, None)
    cover = smooth(-0.12, 0.12, depth)
    bx, by = w - 21, h / 2
    if brass:
        lip = 1.3 * np.sqrt(np.clip(1 - (1 - np.clip(inside / 1.3, 0, 1)) ** 2, 0, 1))
        groove = 0.35 * np.exp(-(((inside - 5) / 0.35) ** 2))
        lin = aged_brass(lip - groove, seed, RES, np.exp(-(((inside - 0.9) / 0.8) ** 2)))
        weight = 0.25 + np.exp(-inside / 6)
        dark = scratches(x.shape, RES, seed + 5, 26, weight, 10, 10)[..., None]
        lin = lin * (1 - 0.45 * dark)
        light = scratches(x.shape, RES, seed + 8, 26, weight, 12, 12)[..., None]
        lin = lin * (1 + 0.45 * light)
    else:
        lin = carbon(x, y, inside, seed)
    box = stamp(x, y, bx, by, 8)
    metal, on, d = bolt(x[box], y[box], bx, by, 5.4, seed * 0.37, seed + 9, RES)
    lin[box] = over(over(lin[box], GAP * 2, 0.92 * (1 - smooth(0.0, 1.1, d))), metal, on)
    rgb = tone(lin)
    save(name, rgb, cover, quality=88)
    tail = int(64 * RES)
    fade = smooth(0, 16, x[:, :tail])
    save(name + "-end", rgb[:, -tail:], cover[:, -tail:] * fade, quality=88)


def plates():
    for k in range(8):
        shell_plate(f"carbon-{k}", 1000 + 31 * k)


def brass_plate():
    shell_plate("brass", 2000, brass=True)


def socket():
    w, h, pad, cut = 96, 96, 14, 13.8
    x, y = grid(w + 2 * pad, h + 2 * pad)
    px, py = x - pad, y - pad
    corner = 5.5
    qx, qy = np.abs(px - w / 2) - w / 2 + corner, np.abs(py - h / 2) - h / 2 + corner
    out = np.hypot(np.clip(qx, 0, None), np.clip(qy, 0, None)) + np.minimum(np.maximum(qx, qy), 0) - corner
    out = np.maximum(out, -(py + (w - px) - cut) / np.sqrt(2))
    hole = 1 - smooth(-0.15, 0.15, out)
    shadow = 0.62 * np.exp(-np.clip(out, 0, None) / 0.8) + 0.13 * np.exp(-np.clip(out, 0, None) / 4.0)
    shadow = shadow * smooth(0, 5, pad - np.clip(out, 0, None))
    glint = 0.30 * np.exp(-(((out - 0.9) / 0.45) ** 2)) * smooth(h - 12, h - 2, py)
    dark = hole + (1 - hole) * np.clip(shadow - glint, 0, 1)
    save("socket", np.ones(x.shape + (3,)) * [0.055, 0.053, 0.05], dark, quality=90)


def discs():
    size, tiles, covers = 36, [], []
    x, y = grid(size, size)
    for k in range(9):
        metal, cover, d = disc(x, y, 18, 18, 14.5, 700 + 13 * k, RES)
        well = np.clip(1 - smooth(0.9, 2.0, d), 0, 1) * 0.96
        around = well + (1 - well) * 0.30 * np.exp(-np.clip(d - 1.4, 0, None) / 1.0) * smooth(0, 1.5, 17.8 - np.hypot(x - 18, y - 18))
        a = cover + (1 - cover) * around
        rgb = tone(metal)
        tiles.append((rgb * cover[..., None] + 0.05 * ((1 - cover) * around)[..., None]) / np.maximum(a, 1e-5)[..., None])
        covers.append(a)
    save("discs", np.hstack(tiles), np.hstack(covers), quality=92)


def rubber():
    w, h = 720, 44
    x, y = grid(w, h)
    grain = noise(x.shape, 0.28, 0.28, 801)
    broad = cloud(x.shape, 802, 1.6, 200, 2)
    lip = 1.4 * np.sqrt(np.clip(1 - (1 - np.clip((h - y) / 1.4, 0, 1)) ** 2, 0, 1))
    gy, gx = np.gradient(lip + 0.022 * grain + 0.05 * noise(x.shape, 3, 30, 805))
    lin = shade(-gx * RES, gy * RES, np.full(3, 0.040), (0.42, 0.42), albedo=np.full(3, 0.010))
    lin = lin * (1 + 0.10 * broad)[..., None]
    low = np.exp(-(h - y) / 5)
    haze = np.clip(0.004 * (1 + broad), 0, 0.02) * (0.5 + low)
    marks = scratches(x.shape, RES, 803, 46, 0.12 + low, 12, 7)
    chips = smooth(2.5, 3.2, cloud(x.shape, 804, 1.0, 20, 0.25) + 1.5 * np.exp(-(((h - y - 0.8) / 0.8) ** 2)))
    lin = lin * 0.62 + haze[..., None] + (0.12 * marks + 0.16 * chips)[..., None]
    save("rubber", tone(lin), quality=86)


def ink():
    size = 256
    shape = (size * RES, size * RES)
    flakes = smooth(-3.3, -2.8, cloud(shape, 901, 1.0, 12, 0.35))
    marks = scratches(shape, RES, 902, 60, np.ones(shape, np.float32), 9, 10)
    a = np.clip(flakes * (1 - 0.8 * smooth(0.45, 0.8, marks)), 0.12, 1)
    save("ink-wear", np.zeros(shape + (3,)), a, quality=80)


def screen():
    size, photo, rim = 200, 132, 4.5
    x, y = grid(size, size)
    c = size / 2
    ax, ay = np.abs(x - c), np.abs(y - c)
    diag = (photo - 0.18 * photo) / np.sqrt(2)
    out = np.maximum(np.maximum(ax, ay) - photo / 2, (ax + ay) / np.sqrt(2) - diag)
    depth = rim - out
    body = smooth(-0.1, 0.1, depth)
    lit = 1 - smooth(-0.1, 0.1, out)
    sx, sy = slopes(1.0 * smooth(0, 0.8, depth) * 0.8)
    glass = encode(shade(sx, sy, np.full(3, 0.045), (0.05, 0.05), albedo=np.full(3, 0.001), env=studio), 0.55)

    def cast(mask, dx, dy, blur):
        return ndi.gaussian_filter(ndi.shift(mask, (dy * RES, dx * RES), order=1), blur * RES)

    bleed = cast(lit, 0, 0, 1.4)[..., None] * np.array([0.070, 0.032, 0.018])
    face = np.clip(glass + bleed, 0, 1) * (1 - lit)[..., None]
    drop = 1 - (1 - 0.60 * cast(body, 0.3, 1.0, 0.8)) * (1 - 0.32 * cast(body, 1.2, 4, 3)) * (1 - 0.14 * cast(body, 2, 8, 6))
    spill = 0.22 * cast(body, 0, 0, 7.5)
    around = 1 - (1 - drop) * (1 - spill)
    tint = (np.array([0.13, 0.115, 0.10]) * (drop * (1 - spill))[..., None] + np.array([0.98, 0.50, 0.30]) * spill[..., None]) / np.maximum(around, 1e-5)[..., None]
    alpha = body + (1 - body) * around
    col = (face * body[..., None] + tint * ((1 - body) * around)[..., None]) / np.maximum(alpha, 1e-5)[..., None]
    save("screen", col, alpha, quality=92)


def led():
    size = 16
    x, y = grid(size, size)
    r = np.hypot(x - 8, y - 8)
    lens, collar = 3.3, 5.0
    height = 0.9 * smooth(0, 0.7, collar - r) - 0.9 * smooth(-0.8, 0, lens - r)
    sx, sy = slopes(height)
    metal = encode(shade(sx, sy, STEEL, (0.18, 0.18), env=studio), 0.62)
    nz = np.sqrt(np.clip(1 - (r / (lens * 1.12)) ** 2, 0.02, 1))
    nx, ny = (x - 8) / (lens * 1.12), -(y - 8) / (lens * 1.12)
    glass = encode(shade(nx / nz, ny / nz, np.full(3, 0.05), (0.05, 0.05), env=studio), 2.6)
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


STEPS = {f.__name__: f for f in (hull, hull_left, hull_right, plates, brass_plate, socket, discs, rubber, ink, screen, led)}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    names = sys.argv[1:] or list(STEPS)
    if len(names) == 1:
        STEPS[names[0]]()
    else:
        with ThreadPoolExecutor(4) as pool:
            codes = pool.map(lambda n: subprocess.run([sys.executable, __file__, n]).returncode, names)
        sys.exit(max(codes))
