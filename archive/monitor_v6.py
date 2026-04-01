import time
import board
import busio
import csv
import os
from datetime import datetime
from PIL import Image, ImageDraw
import adafruit_ssd1306
from adafruit_bme280 import basic as adafruit_bme280
from google import genai

# --- 設定 ---
LOG_FILE = "environment_log.csv"
LOG_INTERVAL = 300  # 5分ごとにCSV保存
PAGE_INTERVAL = 5   # 5秒ごとに表示切り替え
HISTORY_INTERVAL = 60 # 1分ごとにグラフ履歴追加 (レンさん案)
HISTORY_SIZE = 20

# Gemini設定
api_key = os.getenv("GEMINI_API_KEY")
# APIキーがない場合でもNoneで初期化して落ちないようにする (レンさん案)
client = genai.Client(api_key=api_key) if api_key else None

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
last_status = None # 状態変化検知用 (レンさん案)

# --- CSVヘッダー作成 (レンさん案) ---
if not os.path.exists(LOG_FILE):
    with open(LOG_FILE, mode='w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(["timestamp", "temperature", "humidity"])

# --- 関数定義 ---
def classify_env(hum):
    """植物向けのしきい値に少し調整 (レンさん案)"""
    if hum < 40: return "DRY"
    elif hum < 65: return "GOOD"
    else: return "WET"

def get_gemini_feelings(temp, hum):
    if client is None:
        return "NO API KEY", "APIキーが設定されていません"
    
    status = classify_env(hum)
    prompt = f"""
    You are a plant (Usneoides). 
    Env: Temp {temp:.1f}C, Hum {hum:.1f}%, Status {status}.
    Reply in format: [English] / [Japanese]
    English: under 15 chars.
    Japanese: under 20 chars.
    """
    try:
        response = client.models.generate_content(model='gemini-flash-latest', contents=prompt)
        text = response.text.strip()
        if "/" in text:
            res = text.split('/')
            return res[0].strip(), res[1].strip()
        return text[:15], text
    except Exception as e:
        return "API Error", f"Error: {e}"

def draw_icon(draw, mode):
    if mode == "temp":
        draw.rectangle((120, 0, 123, 8), outline=255, fill=0)
        draw.ellipse((118, 7, 125, 11), outline=255, fill=255)
    elif mode == "hum":
        draw.line((121, 0, 118, 6), fill=255); draw.line((121, 0, 124, 6), fill=255)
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

# --- メインループ ---
print("LUKA Monitor V6.1 (Enhanced) start")
last_log_time = 0
page_idx = 0

try:
    while True:
        temp = bme280.temperature
        hum = bme280.humidity
        now = datetime.now()
        current_status = classify_env(hum)

        # 履歴更新 (1分ごとに1点追加)
        if time.time() - last_history_time >= HISTORY_INTERVAL:
            history_temp.append(temp); history_hum.append(hum)
            if len(history_temp) > HISTORY_SIZE:
                history_temp.pop(0); history_hum.pop(0)
            last_history_time = time.time()

        # AI更新 (1時間ごと、または状態が変わった時)
        if (time.time() - last_ai_update > 3600) or (current_status != last_status):
            current_feeling_en, current_feeling_jp = get_gemini_feelings(temp, hum)
            print(f"[{now.strftime('%H:%M')}] {current_status} | Usne: {current_feeling_jp}")
            last_ai_update = time.time()
            last_status = current_status

        # ログ保存
        if time.time() - last_log_time >= LOG_INTERVAL:
            with open(LOG_FILE, mode='a', encoding='utf-8', newline='') as f:
                writer = csv.writer(f)
                writer.writerow([now.strftime("%Y-%m-%d %H:%M:%S"), f"{temp:.2f}", f"{hum:.2f}"])
            last_log_time = time.time()

        # 描画
        image = Image.new("1", (display.width, display.height))
        draw = ImageDraw.Draw(image)

        if page_idx == 0:
            draw.text((0, 0), f"LUKA V6.1: {current_status}", fill=255)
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

except KeyboardInterrupt:
    display.fill(0); display.show()
    print("Stopped.")
