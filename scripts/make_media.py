"""Genera docs/img/hero.gif y docs/img/social-preview.png desde los mapas y métricas publicados.

Uso: ``python scripts/make_media.py``
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
from PIL import Image, ImageChops, ImageDraw, ImageFont

DOCS = Path(__file__).resolve().parents[1] / "docs"
# 5 ciudades elegidas de docs/results.json por variedad de países y resultados:
HERO_CITIES = (
    "santiago",        # Chile: valle interior, SUHI urbano medio (5,05 °C) y 80,6 km² de focos
    "sao_paulo",       # Brasil: mayor metrópoli y mayor superficie de focos (154,1 km²)
    "rio_de_janeiro",  # Brasil: costa tropical, SUHI urbano alto (7,94 °C) y máximo más alto (26,2 °C)
    "montevideo",      # Uruguay: costa del Río de la Plata, SUHI urbano bajo (0,93 °C)
    "rosario",         # Argentina: ciudad ribereña, menor SUHI urbano medio (0,65 °C)
)
FONTS = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
WIDTH, HEIGHT = 620, 620


def select_hero_cities(results: dict) -> list[str]:
    """Devuelve las ciudades del hero presentes en docs/results.json con PNG publicado."""
    selected = [
        slug for slug in HERO_CITIES if slug in results and (DOCS / "img" / f"{slug}.png").is_file()
    ]
    if not selected:
        raise ValueError("No hero cities found in docs/results.json")
    return selected


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / f"DejaVuSans{'-Bold' if bold else ''}.ttf"), size)


def frame(slug: str, stats: dict) -> Image.Image:
    canvas = Image.new("RGB", (WIDTH, HEIGHT), "white")
    img = Image.open(DOCS / "img" / f"{slug}.png").convert("RGB")
    img.thumbnail((WIDTH - 20, HEIGHT - 70), Image.LANCZOS)
    canvas.paste(img, ((WIDTH - img.width) // 2, 8))
    caption = (
        f"{stats['n_hotspots']} hotspot cells · {stats['hotspot_area_km2']} km² · "
        f"mean urban SUHI {stats['uhi_urban_mean_c']} °C"
    )
    ImageDraw.Draw(canvas).text(
        (WIDTH / 2, HEIGHT - 30), caption, font=font(17, bold=True), fill="#7f0000", anchor="mm"
    )
    return canvas


def hero(results: dict) -> None:
    keys = [frame(c, results[c]) for c in select_hero_cities(results)]
    frames, durations = [], []
    for i, current in enumerate(keys):
        nxt = keys[(i + 1) % len(keys)]
        frames.append(current)
        durations.append(2200)
        for step in (1,):
            frames.append(Image.blend(current, nxt, step / 2))
            durations.append(90)
    frames = [f.quantize(colors=64, method=Image.MEDIANCUT, dither=Image.Dither.NONE) for f in frames]
    frames[0].save(
        DOCS / "img" / "hero.gif",
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        optimize=True,
    )


def map_only(slug: str) -> Image.Image:
    """Recorta el título y la barra de color del PNG de matplotlib."""
    img = Image.open(DOCS / "img" / f"{slug}.png").convert("RGB")
    body = img.crop((0, int(img.height * 0.09), int(img.width * 0.81), img.height))
    box = ImageChops.difference(body, Image.new("RGB", body.size, "white")).getbbox()
    return body.crop(box)


def social() -> None:
    card = Image.new("RGB", (1280, 640), "#1b1b1f")
    side = map_only("santiago")
    side = side.resize((round(side.width * 640 / side.height), 640), Image.LANCZOS)
    card.paste(side, (1280 - side.width, 0))
    d = ImageDraw.Draw(card)
    d.rectangle((0, 0, 1280 - side.width, 640), fill="#1b1b1f")
    d.text((64, 150), "OpenUHI", font=font(88, bold=True), fill="white")
    for i, line in enumerate(("Find your city's urban", "heat micro-islands")):
        d.text((66, 280 + i * 52), line, font=font(40), fill="#fdae61")
    d.text((66, 430), "Landsat · Sentinel-2 · OpenStreetMap", font=font(26), fill="#d0d0d6")
    d.text((66, 475), "Open source · Python · no API keys", font=font(26), fill="#d0d0d6")
    card.save(DOCS / "img" / "social-preview.png", optimize=True)


def main() -> None:
    hero(json.loads((DOCS / "results.json").read_text(encoding="utf-8")))
    social()


if __name__ == "__main__":
    main()
