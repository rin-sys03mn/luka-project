from PIL import Image, ImageDraw, ImageFont
from datetime import datetime

WIDTH = 128
HEIGHT = 64

_font_default = ImageFont.load_default()


def _text_bbox(text):
    dummy = Image.new("1", (1, 1), 0)
    d = ImageDraw.Draw(dummy)
    bbox = d.textbbox((0, 0), text, font=_font_default)
    return bbox


def _render_scaled_text_bitmap(text, scale=1):
    bbox = _text_bbox(text)
    w = max(1, bbox[2] - bbox[0])
    h = max(1, bbox[3] - bbox[1])

    txt = Image.new("1", (w, h), 0)
    td = ImageDraw.Draw(txt)
    td.text((-bbox[0], -bbox[1]), text, font=_font_default, fill=1)

    if scale != 1:
        txt = txt.resize((w * scale, h * scale), Image.Resampling.NEAREST)
    return txt


def _paste_bitmap(base_image, bitmap, x, y, fill=255):
    base_image.paste(fill, (int(x), int(y)), bitmap)


def _draw_scaled_text(base_image, text, y, scale=1, fill=255):
    bmp = _render_scaled_text_bitmap(text, scale)
    x = max(0, (WIDTH - bmp.width) // 2)
    _paste_bitmap(base_image, bmp, x, y, fill)


def _short_feeling(text):
    if not text:
        return "All good."
    s = str(text).strip()
    if len(s) <= 18:
        return s
    for sep in [".", "!", "?", "/", ":", ";", ","]:
        if sep in s:
            part = s.split(sep)[0].strip()
            if 0 < len(part) <= 18:
                return part + ("." if sep in ".!?" else "")
    return s[:18].rstrip()


def _trend_arrow(value, history, deadband):
    if history and len(history) >= 2:
        prev = history[-2]
    elif history and len(history) == 1:
        prev = history[-1]
    else:
        return "->"

    diff = value - prev
    if diff > deadband:
        return "^"
    if diff < -deadband:
        return "v"
    return "->"


def _draw_thermometer(draw, x, y, size=10, fill=255):
    # simple 10x10 thermometer
    stem_x = x + size // 2
    draw.line((stem_x, y + 1, stem_x, y + size - 4), fill=fill, width=1)
    draw.rectangle((stem_x - 1, y + 1, stem_x + 1, y + size - 4), outline=fill, fill=0)
    draw.rectangle((stem_x, y + size - 6, stem_x, y + size - 4), fill=fill)
    draw.ellipse((x + 2, y + size - 5, x + size - 2, y + size + 1), outline=fill, fill=0)
    draw.ellipse((x + 4, y + size - 3, x + size - 4, y - 1 + size), fill=fill)


def _draw_droplet(draw, x, y, size=10, fill=255):
    # teardrop polygon + rounded bottom
    top = (x + size // 2, y)
    left = (x + 2, y + size // 2)
    right = (x + size - 2, y + size // 2)
    bottom = (x + size // 2, y + size)
    draw.polygon([top, right, bottom, left], outline=fill, fill=0)
    draw.ellipse((x + 2, y + size // 2 - 1, x + size - 2, y + size + 1), outline=fill, fill=0)
    draw.line((x + size // 2, y + 1, x + size // 2, y + size // 2 + 1), fill=fill)


def _draw_sun(draw, x, y, size=10, fill=255):
    cx = x + size // 2
    cy = y + size // 2
    r = 3
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=fill, fill=0)
    # rays
    draw.line((cx, y, cx, y + 2), fill=fill)
    draw.line((cx, y + size - 2, cx, y + size), fill=fill)
    draw.line((x, cy, x + 2, cy), fill=fill)
    draw.line((x + size - 2, cy, x + size, cy), fill=fill)
    draw.line((x + 1, y + 1, x + 3, y + 3), fill=fill)
    draw.line((x + size - 3, y + size - 3, x + size - 1, y + size - 1), fill=fill)
    draw.line((x + size - 3, y + 3, x + size - 1, y + 1), fill=fill)
    draw.line((x + 1, y + size - 1, x + 3, y + size - 3), fill=fill)


def _draw_title_with_icon(image, title, icon_type, y=4, scale=1):
    draw = ImageDraw.Draw(image)
    txt = _render_scaled_text_bitmap(title, scale)
    icon_size = 10
    gap = 5
    total_w = txt.width + gap + icon_size
    start_x = max(0, (WIDTH - total_w) // 2)
    text_y = y
    icon_y = y + max(0, (txt.height - icon_size) // 2)

    _paste_bitmap(image, txt, start_x, text_y)
    icon_x = start_x + txt.width + gap

    if icon_type == "temp":
        _draw_thermometer(draw, icon_x, icon_y, size=icon_size)
    elif icon_type == "hum":
        _draw_droplet(draw, icon_x, icon_y, size=icon_size)
    elif icon_type == "lux":
        _draw_sun(draw, icon_x, icon_y, size=icon_size)


def _page_luka(feeling_en):
    image = Image.new("1", (WIDTH, HEIGHT), 0)
    _draw_scaled_text(image, "LUKA", 6, scale=2)
    _draw_scaled_text(image, datetime.now().strftime("%H:%M"), 24, scale=3)
    _draw_scaled_text(image, _short_feeling(feeling_en), 52, scale=1)
    return image


def _page_metric(title, icon_type, value_text, arrow):
    image = Image.new("1", (WIDTH, HEIGHT), 0)
    _draw_title_with_icon(image, title, icon_type, y=4, scale=1)
    _draw_scaled_text(image, value_text, 18, scale=4)
    _draw_scaled_text(image, arrow, 52, scale=2)
    return image


def render_page(
    display,
    page_idx,
    status,
    face,
    temp,
    hum,
    lux,
    feeling_en,
    history_temp,
    history_hum,
    history_lux,
    spark_hum,
):
    if page_idx == 0:
        image = _page_luka(feeling_en)
    elif page_idx == 1:
        image = _page_metric("TEMP", "temp", f"{temp:.1f}", _trend_arrow(temp, history_temp, 0.2))
    elif page_idx == 2:
        image = _page_metric("HUM", "hum", f"{int(round(hum))}", _trend_arrow(hum, history_hum, 1.0))
    else:
        lux_value = int(round(lux))
        lux_text = f"{lux_value}" if lux_value < 10000 else f"{lux_value // 1000}k"
        image = _page_metric("LUX", "lux", lux_text, _trend_arrow(lux, history_lux, 50.0))

    display.image(image)
    display.show()
