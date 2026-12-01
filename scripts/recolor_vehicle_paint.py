"""Generate body-paint-only color variants for vehicle preview photos."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "openflash" / "static" / "img" / "vehicles"

PAINTS = {
    "black": np.array([22, 22, 24], dtype=np.float32),
    "red": np.array([170, 18, 24], dtype=np.float32),
    "blue": np.array([24, 70, 155], dtype=np.float32),
    "white": np.array([240, 240, 244], dtype=np.float32),
    "silver": np.array([186, 190, 196], dtype=np.float32),
    "grey": np.array([112, 116, 122], dtype=np.float32),
}


def luminance(rgb: np.ndarray) -> np.ndarray:
    return 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]


def rgb_to_hsv(rgb: np.ndarray) -> np.ndarray:
    r, g, b = rgb[..., 0] / 255.0, rgb[..., 1] / 255.0, rgb[..., 2] / 255.0
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    df = mx - mn
    h = np.zeros_like(mx)
    mask = df != 0
    rmask = mask & (mx == r)
    gmask = mask & (mx == g)
    bmask = mask & (mx == b)
    h[rmask] = np.mod((g[rmask] - b[rmask]) / df[rmask], 6.0)
    h[gmask] = (b[gmask] - r[gmask]) / df[gmask] + 2.0
    h[bmask] = (r[bmask] - g[bmask]) / df[bmask] + 4.0
    h = h / 6.0
    s = np.zeros_like(mx)
    s[mx != 0] = df[mx != 0] / mx[mx != 0]
    return np.stack([h, s, mx], axis=-1)


def bg_color(rgb: np.ndarray) -> np.ndarray:
    h, w, _ = rgb.shape
    samples = np.stack(
        [
            rgb[2, 2],
            rgb[2, w // 2],
            rgb[2, w - 3],
            rgb[h // 2, 2],
            rgb[h // 2, w - 3],
            rgb[h - 3, 2],
            rgb[h - 3, w // 2],
            rgb[h - 3, w - 3],
        ],
        axis=0,
    )
    return np.median(samples, axis=0)


def vehicle_mask(rgb: np.ndarray, bg: np.ndarray) -> np.ndarray:
    dist = np.abs(rgb - bg).sum(axis=-1)
    chroma = rgb.max(axis=-1) - rgb.min(axis=-1)
    y = luminance(rgb)
    # Backdrop: near-neutral + close to corner grey
    bg_like = (dist < 42) & (chroma < 20)
    bg_like |= (chroma < 14) & (y > 120) & (y < 210) & (dist < 60)
    return ~bg_like


def estimate_body_color(rgb: np.ndarray, veh: np.ndarray) -> np.ndarray:
    """Median color of likely painted body panels."""
    hsv = rgb_to_hsv(rgb)
    y = luminance(rgb)
    chroma = rgb.max(axis=-1) - rgb.min(axis=-1)
    h, w, _ = rgb.shape
    yy, xx = np.mgrid[0:h, 0:w]
    # Prefer central vehicle band (doors/hood), avoid roof glass / wheels
    center = (
        (xx > w * 0.18)
        & (xx < w * 0.82)
        & (yy > h * 0.32)
        & (yy < h * 0.72)
    )
    cand = veh & center & (y > 28) & (y < 190) & (chroma > 8)
    # Drop obvious lights
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    cand &= ~((r > 150) & (g < 70) & (b < 70))
    cand &= ~((r > 170) & (g > 90) & (b < 90))
    if cand.sum() < 200:
        cand = veh & (y > 30) & (y < 180) & (chroma > 6)
    samples = rgb[cand]
    if len(samples) == 0:
        return np.array([60, 70, 90], dtype=np.float32)
    return np.median(samples, axis=0).astype(np.float32)


def paint_mask(rgb: np.ndarray, veh: np.ndarray, body: np.ndarray) -> np.ndarray:
    """Pixels that match body paint — not glass, tires, chrome, or lamps."""
    hsv = rgb_to_hsv(rgb)
    y = luminance(rgb)
    chroma = rgb.max(axis=-1) - rgb.min(axis=-1)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]

    # Color distance to estimated body paint (RGB)
    dist = np.linalg.norm(rgb - body, axis=-1)
    body_y = float(luminance(body))
    body_hsv = rgb_to_hsv(body.reshape(1, 1, 3))[0, 0]
    hue_dist = np.minimum(np.abs(hsv[..., 0] - body_hsv[0]), 1.0 - np.abs(hsv[..., 0] - body_hsv[0]))

    # Adaptive threshold: dark metallic paint is low-chroma; allow looser chroma match
    if body_hsv[1] < 0.18:
        match = veh & (dist < 55) & (np.abs(y - body_y) < 70)
    else:
        match = veh & ((dist < 70) | ((hue_dist < 0.08) & (hsv[..., 1] > 0.12) & (np.abs(y - body_y) < 85)))

    # Hard excludes
    match &= y > 24
    match &= y < 205
    # Tires / black plastic
    match &= ~((y < 40) & (chroma < 25))
    # Chrome / bright specular
    match &= ~((y > 195) & (chroma < 40))
    # Brake lamps
    match &= ~((r > 140) & (g < 75) & (b < 75) & (chroma > 40))
    # Amber markers
    match &= ~((r > 165) & (g > 85) & (b < 95) & (chroma > 45))
    # Glass: dark + cooler than body, low body-distance fail already; also exclude very dark low-chroma
    match &= ~((y < 45) & (chroma < 35) & (b >= r) & (b >= g))
    return match


def apply_paint(rgb: np.ndarray, mask: np.ndarray, target: np.ndarray) -> np.ndarray:
    out = rgb.copy()
    if not mask.any():
        return out
    y = luminance(rgb)
    ty = float(luminance(target)) or 1.0
    scale = (y[mask] / ty)[..., None]
    painted = np.clip(target[None, :] * scale, 0, 255)
    # Keep a touch of original shading noise
    src = rgb[mask]
    out[mask] = 0.9 * painted + 0.1 * src
    return out


def recolor(src: Image.Image, target: np.ndarray) -> Image.Image:
    rgb = np.asarray(src.convert("RGB"), dtype=np.float32)
    bg = bg_color(rgb)
    veh = vehicle_mask(rgb, bg)
    body = estimate_body_color(rgb, veh)
    mask = paint_mask(rgb, veh, body)
    out = apply_paint(rgb, mask, target)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def main() -> None:
    views = ("front", "side", "rear")
    count = 0
    for vehicle_dir in sorted(ROOT.iterdir()):
        if not vehicle_dir.is_dir():
            continue
        for view in views:
            src_path = vehicle_dir / f"{view}.jpg"
            if not src_path.exists():
                continue
            src = Image.open(src_path)
            for name, rgb in PAINTS.items():
                dest = vehicle_dir / f"{view}_{name}.jpg"
                print(f"write {dest.relative_to(ROOT)}")
                recolor(src, rgb).save(dest, quality=91, optimize=True)
                count += 1
    print(f"done: {count} paint images")


if __name__ == "__main__":
    main()
