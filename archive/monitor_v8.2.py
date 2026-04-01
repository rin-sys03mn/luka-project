import time
import board
import busio
import csv
import os
import logging
import math
from datetime import datetime
from PIL import Image, ImageDraw
import adafruit_ssd1306
import adafruit_bh1750
from adafruit_bme280 import basic as adafruit_bme280
from google import genai

# -------------------------
# 設定
# -------------------------
TEST_MODE = True
MODEL_NAME = "gemini-3-flash-preview"
AI_INTERVAL = 10800
LOG_INTERVAL = 300
PAGE_INTERVAL = 5
HISTORY_INTERVAL = 60
HISTORY_SIZE = 20
SPARK_INTERVAL = 10
SPARK_SIZE = 30

LOG_FILE = "environment_log.csv"
CHAT_LOG = "chat_history.csv"
DEBUG_LOG = "chat_debug.log"

logging.basicConfig(
    filename=DEBUG_LOG,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s:%(message)s"
)

# -------------------------
# CSV初期化
# -------------------------
def init_csv_files():
    log_cols = [
        "timestamp",
        "temperature",
        "humidity",
        "pressure",
        "lux",
        "dew_point",
        "day_phase",
        "hum_trend",
        "lux_trend",
    ]
    chat_cols = ["timestamp", "status", "message"]

    for f_path, cols in [(LOG_FILE, log_cols), (CHAT_LOG, chat_cols)]:
        if not os.path.exists(f_path):
            with open(f_path, mode="w", encoding="utf-8", newline="") as f:
                csv.writer(f).writerow(cols)

init_csv_files()

# -------------------------
# API
# -------------------------
api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
client = genai.Client(api_key=api_key) if api_key and not TEST_MODE else None

# -------------------------
# 状態
# -------------------------
history_temp = []
history_hum = []
history_lux = []
spark_hum = []

current_feeling_en = "LUKA Ready"
current_feeling_jp = "モニタリング開始"

last_ai_update = 0
last_history_time = 0
last_spark_time = 0
last_status = None
last_log_time = 0

prev_hum_for_trend = None
prev_lux_for_trend = None

# -------------------------
# I2C
# -------------------------
i2c = busio.I2C(board.SCL, board.SDA)
bme280 = adafruit_bme280.Adafruit_BME280_I2C(i2c, address=0x76)
bh1750 = adafruit_bh1750.BH1750(i2c)
display = adafruit_ssd1306.SSD1306_I2C(128, 64, i2c, addr=0x3C)

# -------------------------
# 環境判定
# -------------------------
def classify_env(hum):
    if hum < 40:
        return "DRY"
    elif hum < 65:
        return "GOOD"
    else:
        return "WET"

# -------------------------
# LUKA顔
# -------------------------
def luka_face(status, lux):
    if status == "DRY":
        return "x_x"
    if status == "WET":
        return "-_-"
    if status == "GOOD":
        if lux < 50:
            return "u_u"
        elif lux > 500:
            return "^_^"
        else:
            return "o_o"
    return "o_o"

# -------------------------
# 派生データ
# -------------------------
def calc_dew_point(temp_c, hum):
    if hum <= 0:
        return temp_c

    a = 17.27
    b = 237.7
    alpha = ((a * temp_c) / (b + temp_c)) + math.log(hum / 100.0)
    dew = (b * alpha) / (a - alpha)
    return round(dew, 2)

def get_day_phase(dt):
    hour = dt.hour
    if 5 <= hour < 11:
        return "morning"
    elif 11 <= hour < 16:
        return "noon"
    elif 16 <= hour < 19:
        return "evening"
    else:
        return "night"

def calc_trend(current_value, prev_value, threshold):
    if prev_value is None:
        return "stable"

    diff = current_value - prev_value
    if diff > threshold:
        return "up"
    elif diff < -threshold:
        return "down"
    return "stable"

# -------------------------
# 癒し系セリフ
# -------------------------
def choose_by_minute(options):
    if not options:
        return ""
    idx = datetime.now().minute % len(options)
    return options[idx]

def get_soft_message(status, lux, day_phase):
    """
    TEST_MODE用の固定セリフ。
    癒し系で、命令口調を避ける。
    """

    # 夜 or 暗い時は眠そうなトーンを優先
    if day_phase == "night" or lux < 50:
        en_options = [
            "Sleepy time",
            "Quiet night",
            "Rest mode",
        ]
        jp_options = [
            "ちょっと眠いかも…",
            "静かな時間だね",
            "おやすみモードかも",
        ]
        return choose_by_minute(en_options), choose_by_minute(jp_options)

    if status == "DRY":
        en_options = [
            "A bit dry",
            "Need moisture",
            "Thirsty air",
        ]
        jp_options = [
            "ちょっと乾いてきたかも…",
            "もう少し潤うとうれしいな",
            "少しだけお水が恋しいかも",
        ]
        return choose_by_minute(en_options), choose_by_minute(jp_options)

    if status == "WET":
        en_options = [
            "A bit damp",
            "Too humid",
            "Moist air",
        ]
        jp_options = [
            "ちょっとしっとりしすぎかも",
            "少し蒸れてる気がするよ",
            "風があると心地いいかも",
        ]
        return choose_by_minute(en_options), choose_by_minute(jp_options)

    # GOOD
    if lux > 500:
        en_options = [
            "Feeling good",
            "Bright and calm",
            "Nice light",
        ]
        jp_options = [
            "いい感じだよ🌿",
            "明るくて気持ちいいかも",
            "このままで大丈夫そう",
        ]
        return choose_by_minute(en_options), choose_by_minute(jp_options)

    en_options = [
        "So gentle",
        "Feeling calm",
        "Looks nice",
    ]
    jp_options = [
        "空気がやさしいね",
        "落ち着く感じかも",
        "いい調子だよ",
    ]
    return choose_by_minute(en_options), choose_by_minute(jp_options)

# -------------------------
# Gemini
# -------------------------
def get_gemini_feelings(temp, hum, lux, day_phase):
    global current_feeling_en, current_feeling_jp

    status = classify_env(hum)

    if TEST_MODE:
        return get_soft_message(status, lux, day_phase)

    if client is None:
        return "NO CLIENT", "APIキー未設定"

    prompt = (
        f"あなたは植物モニター『LUKA』です。"
        f"現在の環境は 温度 {temp:.1f}度、湿度 {hum:.1f}%、照度 {lux:.1f}lx、"
        f"時間帯 {day_phase}、状態 {status} です。"
        "植物としての短いひとことを作ってください。"
        "トーンは癒し系で、やさしく、やわらかく、命令口調にしないこと。"
        "断定しすぎず、『かも』『そう』のような余白を残すこと。"
        "必ず [英語] / [日本語] の形式で1行のみ出力してください。"
        "英語は15文字以内、日本語は40文字以内を目安にしてください。"
    )

    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt
        )
        text = (response.text or "").strip()

        if "/" in text:
            en, jp = text.split("/", 1)
            en = en.strip()[:15]
            jp = jp.strip()[:100]
        else:
            en = "LUKA life"
            jp = text[:100]

        current_feeling_en = en
        current_feeling_jp = jp
        return en, jp

    except Exception as e:
        logging.error(f"[{MODEL_NAME}] Gemini Error: {repr(e)}")
        return current_feeling_en, current_feeling_jp

# -------------------------
# グラフ
# -------------------------
def draw_graph_page(draw, data, title, unit, icon):
    draw.text((0, 0), f"{icon} {title}", fill=255)
    draw.text((100, 0), unit, fill=255)
    draw.line((0, 12, 128, 12), fill=255)

    if len(data) < 2:
        draw.text((18, 30), "Gathering...", fill=255)
        return

    g_x = 8
    g_y = 24
    g_w = 72
    g_h = 28

    max_v = max(data)
    min_v = min(data)
    rng = max_v - min_v if max_v != min_v else 1

    draw.text((86, 30), f"H:{max_v:4.0f}", fill=255)
    draw.text((86, 44), f"L:{min_v:4.0f}", fill=255)

    for i in range(len(data) - 1):
        x1 = g_x + (i * (g_w / (len(data) - 1)))
        y1 = g_y + g_h - ((data[i] - min_v) / rng * g_h)
        x2 = g_x + ((i + 1) * (g_w / (len(data) - 1)))
        y2 = g_y + g_h - ((data[i + 1] - min_v) / rng * g_h)
        draw.line((x1, y1, x2, y2), fill=255)

# -------------------------
# スパークライン
# -------------------------
def draw_sparkline(draw, data, x, y, width, height):
    if len(data) < 2:
        draw.text((x + 12, y + 6), "...", fill=255)
        return

    max_v = max(data)
    min_v = min(data)
    rng = max_v - min_v if max_v != min_v else 1

    draw.rectangle((x, y, x + width, y + height), outline=255, fill=0)

    for i in range(len(data) - 1):
        x1 = x + 1 + (i * ((width - 2) / (len(data) - 1)))
        y1 = y + height - 1 - ((data[i] - min_v) / rng * (height - 2))
        x2 = x + 1 + ((i + 1) * ((width - 2) / (len(data) - 1)))
        y2 = y + height - 1 - ((data[i + 1] - min_v) / rng * (height - 2))
        draw.line((x1, y1, x2, y2), fill=255)

# -------------------------
# メインループ
# -------------------------
page_idx = 0

try:
    while True:
        temp = bme280.temperature
        hum = bme280.humidity
        pressure = bme280.pressure
        lux = bh1750.lux

        now = datetime.now()
        now_ts = time.time()
        current_status = classify_env(hum)
        day_phase = get_day_phase(now)

        dew_point = calc_dew_point(temp, hum)
        hum_trend = calc_trend(hum, prev_hum_for_trend, threshold=1.0)
        lux_trend = calc_trend(lux, prev_lux_for_trend, threshold=50.0)

        # 通常履歴
        if now_ts - last_history_time >= HISTORY_INTERVAL:
            history_temp.append(temp)
            history_hum.append(hum)
            history_lux.append(lux)

            if len(history_temp) > HISTORY_SIZE:
                history_temp.pop(0)
                history_hum.pop(0)
                history_lux.pop(0)

            last_history_time = now_ts

        # スパーク履歴
        if now_ts - last_spark_time >= SPARK_INTERVAL:
            spark_hum.append(hum)
            if len(spark_hum) > SPARK_SIZE:
                spark_hum.pop(0)
            last_spark_time = now_ts

        # CSV保存
        if now_ts - last_log_time >= LOG_INTERVAL:
            with open(LOG_FILE, mode="a", encoding="utf-8", newline="") as f:
                csv.writer(f).writerow([
                    now.strftime("%Y-%m-%d %H:%M:%S"),
                    f"{temp:.2f}",
                    f"{hum:.2f}",
                    f"{pressure:.2f}",
                    f"{lux:.2f}",
                    f"{dew_point:.2f}",
                    day_phase,
                    hum_trend,
                    lux_trend,
                ])

            last_log_time = now_ts
            prev_hum_for_trend = hum
            prev_lux_for_trend = lux

        # AI / セリフ更新
        if last_status is None or (now_ts - last_ai_update > AI_INTERVAL):
            current_feeling_en, current_feeling_jp = get_gemini_feelings(
                temp, hum, lux, day_phase
            )

            with open(CHAT_LOG, mode="a", encoding="utf-8", newline="") as f:
                csv.writer(f).writerow([
                    now.strftime("%Y-%m-%d %H:%M:%S"),
                    current_status,
                    current_feeling_jp
                ])

            last_ai_update = now_ts
            last_status = current_status

        # -----------------
        # 描画
        # -----------------
        image = Image.new("1", (display.width, display.height))
        draw = ImageDraw.Draw(image)

        if page_idx == 0:
            face = luka_face(current_status, lux)
            draw.text((0, 0), f"[M] LUKA {face}", fill=255)
            draw.text((92, 0), current_status, fill=255)
            draw.line((0, 12, 128, 12), fill=255)

            draw.text((0, 16), f"[T] {temp:5.1f} C", fill=255)
            draw.text((0, 27), f"[H] {hum:5.1f} %", fill=255)
            draw.text((0, 38), f"[L] {lux:5.0f} lx", fill=255)
            draw.text((0, 52), f"MSG:{current_feeling_en[:11]}", fill=255)

            draw.text((92, 16), "H%", fill=255)
            draw_sparkline(draw, spark_hum, 78, 24, 48, 24)

        elif page_idx == 1:
            draw_graph_page(draw, history_temp, "Temp", "C", "[T]")
        elif page_idx == 2:
            draw_graph_page(draw, history_hum, "Hum", "%", "[H]")
        else:
            draw_graph_page(draw, history_lux, "Lux", "LX", "[L]")

        display.image(image)
        display.show()

        page_idx = (page_idx + 1) % 4
        time.sleep(PAGE_INTERVAL)

except Exception as e:
    logging.critical(f"[{MODEL_NAME}] Fatal: {repr(e)}")
    display.fill(0)
    display.show()

