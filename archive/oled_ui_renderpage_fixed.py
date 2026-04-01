from PIL import Image, ImageDraw, ImageFont

WIDTH = 128
HEIGHT = 64

_font_default = ImageFont.load_default()


def _draw_scaled_text(base_image, text, y, scale=1, fill=255):
    """Draw PIL default bitmap font scaled with nearest-neighbor."""
    if not text:
        return
    dummy = Image.new("1", (1, 1), 0)
    d = ImageDraw.Draw(dummy)
    bbox = d.textbbox((0, 0), text, font=_font_default)
    w = max(1, bbox[2] - bbox[0])
    h = max(1, bbox[3] - bbox[1])

    txt = Image.new("1", (w, h), 0)
    td = ImageDraw.Draw(txt)
    td.text((-bbox[0], -bbox[1]), text, font=_font_default, fill=1)

    if scale != 1:
        txt = txt.resize((w * scale, h * scale), Image.Resampling.NEAREST)
        w, h = txt.size

    x = max(0, (WIDTH - w) // 2)
    base_image.paste(fill, (x, y), txt)


def _center_y_for_height(h, offset=0):
    return max(0, (HEIGHT - h) // 2 + offset)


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


def _short_feeling(text):
    if not text:
        return "All good."
    s = str(text).strip()
    if len(s) <= 18:
        return s
    # keep first sentence / phrase short for OLED
    for sep in [".", "!", "?", "/", ":", ";", ","]:
        if sep in s:
            part = s.split(sep)[0].strip()
            if 0 < len(part) <= 18:
                return part + ("." if sep in ".!?" else "")
    return s[:18].rstrip()


def _page_luka(feeling_en):
    image = Image.new("1", (WIDTH, HEIGHT), 0)
    _draw_scaled_text(image, "LUKA", 6, scale=2)
    from datetime import datetime
    _draw_scaled_text(image, datetime.now().strftime("%H:%M"), 24, scale=3)
    _draw_scaled_text(image, _short_feeling(feeling_en), 52, scale=1)
    return image


def _page_metric(title, value_text, arrow):
    image = Image.new("1", (WIDTH, HEIGHT), 0)
    _draw_scaled_text(image, title, 4, scale=1)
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
    """Render one of 4 OLED pages expected by monitor_main.py."""
    if page_idx == 0:
        image = _page_luka(feeling_en)
    elif page_idx == 1:
        image = _page_metric("TEMP", f"{temp:.1f}", _trend_arrow(temp, history_temp, 0.2))
    elif page_idx == 2:
        image = _page_metric("HUM", f"{int(round(hum))}", _trend_arrow(hum, history_hum, 1.0))
    else:
        image = _page_metric("LUX", f"{int(round(lux))}", _trend_arrow(lux, history_lux, 50.0))

    display.image(image)
    display.show()
