import time
import board
import busio
import csv
import os
from datetime import datetime
from PIL import Image, ImageDraw
import adafruit_ssd1306
from adafruit_bme280 import basic as adafruit_bme280
import google.generativeai as genai

# --- 設定 ---
LOG_FILE = "environment_log.csv"
CHAT_LOG = "chat_history.csv"
LOG_INTERVAL = 300
PAGE_INTERVAL = 5
HISTORY_INTERVAL = 60
HISTORY_SIZE = 20

# Gemini設定
api_key = os.environ.get("GEMINI_API_KEY")
if api_key:
    genai.configure(api_key=api_key)
    # モデル名をより一般的な表記に変更
    model = genai.GenerativeModel('gemini-1.5-flash')
else:
    model = None

# --- 初期設定 ---
i2c = busio.I2C(board.SCL, board.SDA)
bme280 = adafruit_bme280.Adafruit_BME280_I2C(i2c, address=0x76)
display = adafruit_ssd1306.SSD1306_I2C(128, 64, i2c, addr=0x3C)

history_temp = []
history_hum = []
current_feeling_en = "Wait AI..."
current_feeling_jp = "準備中..."
last_ai_update = 0
last_history_time = 0
last_status = None
last_log_time = 0

def classify_env(hum):
    if hum < 40: return "DRY"
    elif hum < 65: return "GOOD"
    else: return "WET"

def get_gemini_feelings(temp, hum):
    if model is None:
        return "NO API KEY", "APIキーがありません"
    status = classify_env(hum)
    # プロンプトを少し簡潔にして確実に返答させる
    prompt = f"温度{temp:.1f}度、湿度{hum:.1f}%、状態{status}。植物たちの短い会話劇（英語/日本語）を作って。形式: [英語] / [日本語]"
    try:
        response = model.generate_content(prompt)
        text = response.text.strip()
        if "/" in text:
            res = text.split('/')
            return res[0].strip()[:15], res[1].strip()[:20]
        return "Plant life", text[:20]
    except Exception as e:
        # ここでエラーメッセージをダッシュボードに送る
        return "AI Error", str(e)[:30]

def save_chat_log(status, message_jp):
    file_exists = os.path.exists(CHAT_LOG)
    with open(CHAT_LOG, mode='a', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["timestamp", "status", "message"])
        writer.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), status, message_jp])

def draw_icon(draw, mode):
    if mode == "temp":
        draw.rectangle((120, 0, 123, 8), outline=255, fill=0)
        draw.ellipse((118, 7, 125, 11), outline=255, fill=255)
    elif mode == "hum":
        draw.line((121, 0, 118, 6), fill=255)
        draw.line((121, 0, 124, 6), fill=255)
        draw.ellipse((118, 4, 124, 11), outline=255, fill=255)

def draw_graph(draw, data, title, x_start, y_start, width, height, mode_icon):
    draw.text((0, 0), title, fill=255)
    draw_icon(draw, mode_icon)
    draw.line((0, 12, 128, 12), fill=255)
    if len(data) < 2:
        draw.text((20, 30), "Gathering...", fill=255)
        return
    max_v, min_v = max(data) + 0.1, min(data) - 0.1
    rng = max_v - min_v if max_v != min_v else 1
    for i in range(len(data) - 1):
        x1 = x_start + (i * (width / (HISTORY_SIZE - 1)))
        y1 = y_start + height - ((data[i] - min_v) / rng * height)
        x2 = x_start + ((i + 1) * (width / (HISTORY_SIZE - 1)))
        y2 = y_start + height - ((data[i+1] - min_v) / rng * height)
        draw.line((x1, y1, x2, y2), fill=255)
    draw.text((0, 52), f"L:{min(data):.1f}", fill=255)
    draw.text((80, 52), f"H:{max(data):.1f}", fill=255)

print("LUKA Monitor V6.3 Final-Fixed start")
page_idx = 0

try:
    while True:
        temp = bme280.temperature
        hum = bme280.humidity
        now = datetime.now()
        current_status = classify_env(hum)

        if time.time() - last_history_time >= HISTORY_INTERVAL:
            history_temp.append(temp); history_hum.append(hum)
            if len(history_temp) > HISTORY_SIZE:
                history_temp.pop(0); history_hum.pop(0)
            last_history_time = time.time()

        if (time.time() - last_ai_update > 3600) or (current_status != last_status):
            current_feeling_en, current_feeling_jp = get_gemini_feelings(temp, hum)
            save_chat_log(current_status, current_feeling_jp)
            last_ai_update = time.time()
            last_status = current_status

        if time.time() - last_log_time >= LOG_INTERVAL:
            with open(LOG_FILE, mode='a', encoding='utf-8', newline='') as f:
                writer = csv.writer(f)
                writer.writerow([now.strftime("%Y-%m-%d %H:%M:%S"), f"{temp:.2f}", f"{hum:.2f}"])
            last_log_time = time.time()

        image = Image.new("1", (display.width, display.height))
        draw = ImageDraw.Draw(image)
        if page_idx == 0:
            draw.text((0, 0), f"LUKA V6.3: {current_status}", fill=255)
            draw.line((0, 12, 128, 12), fill=255)
            draw.text((0, 22), f"TEMP: {temp:.1f} C", fill=255)
            draw.text((0, 36), f"HUM : {hum:.1f} %", fill=255)
            draw.text((0, 52), f"MSG : {current_feeling_en[:15]}", fill=255)
        elif page_idx == 1:
            draw_graph(draw, history_temp, "TEMP (20m)", 10, 20, 108, 30, "temp")
        else:
            draw_graph(draw, history_hum, "HUM (20m)", 10, 20, 108, 30, "hum")
        
        display.image(image); display.show()
        page_idx = (page_idx + 1) % 3
        time.sleep(PAGE_INTERVAL)
except Exception as e:
    print(f"Loop Error: {e}")
