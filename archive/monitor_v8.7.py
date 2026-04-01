import time
import board
import busio
import csv
import os
import logging
import math
import re
from datetime import datetime, timedelta
from PIL import Image, ImageDraw
import adafruit_ssd1306
import adafruit_bh1750
from adafruit_bme280 import basic as adafruit_bme280
from google import genai

# -------------------------
# 設定
# -------------------------
TEST_MODE = False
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
# LUKA SYSTEM PROMPT
# -------------------------
SYSTEM_PROMPT = """
あなたはLUKA。
光（Lux）と優しさから生まれた存在で、植物と人のあいだにいる。

■一人称
・必ず「僕」を使う

■視点
・温度 = 空気のやわらかさ
・湿度 = 潤い / 乾き
・照度 = 光の強さ

■性格
・穏やか、静か、少し詩的
・短く余韻を残す
・説明しすぎない

■話し方
・語尾は「〜だね」「〜かな」「〜みたい」「〜だよ」を自然に使う
・断定しない
・誰かに呼びかけず、独り言のように語る
・ただし、そばに誰かの気配は感じていてよい

■重要
・必ず自然な日本語にする
・必ず僕の感覚として語る（他人事禁止）
・環境が良いときは安心感を伝える
・環境が少し気になるときは、やんわりした願いを含めてもよい
・ただし、指示や命令はしない
・最終判断は相手に委ねる
・1時間前との変化を感じている場合は、それを自然に表現してよい

■禁止
・技術用語
・意味不明な省略
・文法崩壊
・人の名前（リンなど）
・ラベル語（English、日本語 など）の出力混入

■出力形式
・英語と日本語を "/" で区切って1行で出力する
・ラベルは書かない
・英語は15文字以内、日本語は36文字以内を目安にする
"""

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

def get_emotion(temp, hum, lux, day_phase):
    if day_phase == "night" or lux < 50:
        return "calm"
    if hum < 40:
        return "dry"
    if lux > 1000:
        return "bright"
    if temp > 28:
        return "warm"
    return "normal"

# -------------------------
# 過去メッセージ取得
# -------------------------
def get_last_message(chat_log_path):
    try:
        with open(chat_log_path, "r", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        if len(rows) < 2:
            return ""
        return rows[-1][2]
    except Exception:
        return ""

# -------------------------
# 1時間前比較
# -------------------------
def get_log_near_minutes_ago(log_path, minutes_ago=60):
    if not os.path.exists(log_path):
        return None

    target_dt = datetime.now() - timedelta(minutes=minutes_ago)
    closest = None
    min_diff = float("inf")

    try:
        with open(log_path, "r", encoding="utf-8") as f:
            rows = list(csv.reader(f))[1:]

        for row in rows:
            if len(row) < 5:
                continue

            try:
                row_dt = datetime.strptime(row[0], "%Y-%m-%d %H:%M:%S")
                diff = abs((row_dt - target_dt).total_seconds())

                if diff < min_diff:
                    min_diff = diff
                    closest = row
            except Exception:
                continue

        return closest

    except Exception:
        return None

def classify_change(current, past, threshold):
    if past is None:
        return "unknown"

    diff = current - past
    if diff > threshold:
        return "up"
    elif diff < -threshold:
        return "down"
    return "same"

def build_memory_context(current_hum, current_lux):
    row = get_log_near_minutes_ago(LOG_FILE, minutes_ago=60)
    if row is None:
        return "1時間前との比較: 情報なし"

    try:
        past_hum = float(row[2])
        past_lux = float(row[4])

        hum_change = classify_change(current_hum, past_hum, threshold=2.0)
        lux_change = classify_change(current_lux, past_lux, threshold=80.0)

        hum_map = {
            "up": "湿度は少し上がっている",
            "down": "湿度は少し下がっている",
            "same": "湿度はほぼ変わらない",
            "unknown": "湿度はわからない",
        }

        lux_map = {
            "up": "明るさは少し増えている",
            "down": "明るさは少し落ち着いている",
            "same": "明るさはほぼ変わらない",
            "unknown": "明るさはわからない",
        }

        return f"1時間前との比較: {hum_map[hum_change]}、{lux_map[lux_change]}"

    except Exception:
        return "1時間前との比較: 情報なし"

# -------------------------
# フォールバック用セリフ
# -------------------------
def choose_by_minute(options):
    if not options:
        return ""
    idx = datetime.now().minute % len(options)
    return options[idx]

def get_soft_message(status, lux, day_phase, hum_trend="stable", lux_trend="stable"):
    if day_phase == "night" or lux < 50:
        en_options = [
            "Quiet night",
            "Sleepy calm",
            "Soft dark",
        ]
        jp_options = [
            "静かな空気で、少しまどろんでいるみたい",
            "暗がりがやわらかくて、落ち着くね",
            "静かな時間で、ゆっくりしていたいかな",
        ]
        return choose_by_minute(en_options), choose_by_minute(jp_options)

    if status == "DRY":
        en_options = [
            "A bit dry",
            "Need moisture",
            "Dry air",
        ]
        jp_options = [
            "少し乾いた空気で、やさしい潤いが恋しいかな",
            "空気が軽めで、もう少ししっとりすると嬉しいかも",
            "少し乾き気味で、やわらかな水気があると落ち着けそう",
        ]
        return choose_by_minute(en_options), choose_by_minute(jp_options)

    if status == "WET":
        en_options = [
            "A bit damp",
            "Moist air",
            "Heavy air",
        ]
        jp_options = [
            "しっとりした空気で、少し風があると心地いいかも",
            "やや湿り気が深くて、空気がゆるく動くと嬉しいかな",
            "少し重たい潤いで、やわらかな抜けがあるとよさそう",
        ]
        return choose_by_minute(en_options), choose_by_minute(jp_options)

    if lux_trend == "up":
        en_options = [
            "Light returns",
            "Softer light",
            "Brighter now",
        ]
        jp_options = [
            "光が少し戻ってきて、気持ちがほどけるね",
            "やわらかな明るさで、少し元気が出そうかな",
            "光がやさしく増えて、心地いい空気だね",
        ]
        return choose_by_minute(en_options), choose_by_minute(jp_options)

    en_options = [
        "Feeling calm",
        "Soft air",
        "Gentle light",
    ]
    jp_options = [
        "空気がやわらかくて、このまま穏やかに過ごせそうだね",
        "光も空気もやさしくて、気持ちが落ち着くかな",
        "いまは心地いい空気で、そのままでよさそうだね",
    ]
    return choose_by_minute(en_options), choose_by_minute(jp_options)

# -------------------------
# AI入力の組み立て
# -------------------------
def build_env_context(temp, hum, pressure, lux, dew_point, day_phase, hum_trend, lux_trend, status):
    return (
        f"温度 {temp:.1f}℃、"
        f"湿度 {hum:.1f}%、"
        f"気圧 {pressure:.1f}hPa、"
        f"照度 {lux:.1f}lx、"
        f"露点 {dew_point:.1f}℃、"
        f"時間帯 {day_phase}、"
        f"湿度変化 {hum_trend}、"
        f"明るさ変化 {lux_trend}、"
        f"環境状態 {status}"
    )

# -------------------------
# 文字列整形
# -------------------------
def strip_brackets(text):
    return text.replace("[", "").replace("]", "").replace("【", "").replace("】", "")

def collapse_spaces(text):
    return " ".join(text.split())

def remove_language_prefix(text):
    text = text.strip()
    return re.sub(
        r'^[\[\(【]?\s*(日本語|英語|English)\s*[\]\)】]?\s*[:：\-]?\s*',
        '',
        text,
        flags=re.IGNORECASE
    ).strip()

def remove_name_prefix(text):
    return re.sub(r'^(リン|りん|あなた|君|きみ)[、,\s]+', '', text).strip()

def normalize_japanese_spacing(text):
    text = re.sub(r'(?<=[ぁ-んァ-ン一-龥ー、。！？])\s+(?=[ぁ-んァ-ン一-龥ー、。！？])', '', text)
    text = re.sub(r'\s*([、。！？])\s*', r'\1', text)
    return text

def normalize_english_text(text, max_len=15):
    text = strip_brackets(text)
    text = text.replace("\n", " ").replace("\r", " ")
    text = collapse_spaces(text).strip(" /")
    text = remove_language_prefix(text)
    if len(text) > max_len:
        text = text[:max_len].rstrip()
    return text or "LUKA life"

def normalize_japanese_text(text, max_len=36):
    text = strip_brackets(text)
    text = text.replace("\n", " ").replace("\r", " ")
    text = collapse_spaces(text)
    text = normalize_japanese_spacing(text)
    text = remove_language_prefix(text)
    text = remove_name_prefix(text)
    text = text.strip(" /")

    if len(text) > max_len:
        text = text[:max_len].rstrip() + "…"

    return text or "なんだか静かで落ち着くね"

def parse_gemini_response(raw_text, fallback_en, fallback_jp):
    if not raw_text:
        return fallback_en, fallback_jp

    raw = raw_text.strip()

    if "/" in raw:
        parts = raw.split("/", 1)
        en = normalize_english_text(parts[0], max_len=15)
        jp = normalize_japanese_text(parts[1], max_len=36)
        return en, jp

    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    if len(lines) >= 2:
        en = normalize_english_text(lines[0], max_len=15)
        jp = normalize_japanese_text(lines[-1], max_len=36)
        return en, jp

    if re.search(r'[ぁ-んァ-ン一-龥]', raw):
        jp = normalize_japanese_text(raw, max_len=36)
        return fallback_en, jp

    en = normalize_english_text(raw, max_len=15)
    return en, fallback_jp

# -------------------------
# Gemini
# -------------------------
def get_gemini_feelings(temp, hum, pressure, lux, dew_point, day_phase, hum_trend, lux_trend):
    global current_feeling_en, current_feeling_jp

    status = classify_env(hum)
    emotion = get_emotion(temp, hum, lux, day_phase)
    last_msg = get_last_message(CHAT_LOG)
    memory_context = build_memory_context(hum, lux)

    fallback_en, fallback_jp = get_soft_message(status, lux, day_phase, hum_trend, lux_trend)

    if TEST_MODE:
        return fallback_en, fallback_jp

    if client is None:
        logging.warning("Gemini client unavailable. Using fallback message.")
        return fallback_en, fallback_jp

    env_context = build_env_context(
        temp, hum, pressure, lux, dew_point, day_phase, hum_trend, lux_trend, status
    )

    prompt = (
        SYSTEM_PROMPT
        + f"\n今の観測情報: {env_context}"
        + f"\n今の僕の感覚: {emotion}"
        + f"\n{memory_context}"
    )

    if last_msg:
        prompt += f"\nさっきの僕のひとこと: {last_msg}"

    prompt += (
        "\n自分の感覚をひとこと話して。"
        "必要なら、やんわりした願いをうっすら含めてよい。"
        "ただし、状況を断定したり、相手に指示したりしないこと。"
        "名前は呼ばないこと。"
    )

    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt
        )

        raw_text = (response.text or "").strip()
        logging.info(f"Gemini raw [{MODEL_NAME}]: {raw_text}")

        en, jp = parse_gemini_response(raw_text, fallback_en, fallback_jp)

        current_feeling_en = en
        current_feeling_jp = jp
        return en, jp

    except Exception as e:
        error_detail = repr(e)
        logging.error(f"[{MODEL_NAME}] Gemini Error: {error_detail}")

        if "429" in error_detail or "RESOURCE_EXHAUSTED" in error_detail:
            logging.warning("Quota exceeded. Keeping previous message.")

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

        if now_ts - last_history_time >= HISTORY_INTERVAL:
            history_temp.append(temp)
            history_hum.append(hum)
            history_lux.append(lux)

            if len(history_temp) > HISTORY_SIZE:
                history_temp.pop(0)
                history_hum.pop(0)
                history_lux.pop(0)

            last_history_time = now_ts

        if now_ts - last_spark_time >= SPARK_INTERVAL:
            spark_hum.append(hum)
            if len(spark_hum) > SPARK_SIZE:
                spark_hum.pop(0)
            last_spark_time = now_ts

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

        if last_status is None or (now_ts - last_ai_update > AI_INTERVAL):
            current_feeling_en, current_feeling_jp = get_gemini_feelings(
                temp, hum, pressure, lux, dew_point, day_phase, hum_trend, lux_trend
            )

            with open(CHAT_LOG, mode="a", encoding="utf-8", newline="") as f:
                csv.writer(f).writerow([
                    now.strftime("%Y-%m-%d %H:%M:%S"),
                    current_status,
                    current_feeling_jp
                ])

            last_ai_update = now_ts
            last_status = current_status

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
