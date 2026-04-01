import time
import board
import busio
import csv
import os
import logging
from datetime import datetime
from PIL import Image, ImageDraw
import adafruit_ssd1306
import adafruit_bh1750  # 1. BH1750ライブラリ
from adafruit_bme280 import basic as adafruit_bme280
from google import genai

# --- 1. 定数・設定 ---
TEST_MODE = True
MODEL_NAME = "gemini-3-flash-preview"
AI_INTERVAL = 10800
LOG_INTERVAL = 300
PAGE_INTERVAL = 5
HISTORY_INTERVAL = 60
HISTORY_SIZE = 20
LOG_FILE = "environment_log.csv"
CHAT_LOG = "chat_history.csv"
DEBUG_LOG = "chat_debug.log"

logging.basicConfig(filename=DEBUG_LOG, level=logging.INFO, format='%(asctime)s %(levelname)s:%(message)s')

def init_csv_files():
    # 3. ヘッダーに lux を追加
    log_cols = ["timestamp", "temperature", "humidity", "lux"]
    chat_cols = ["timestamp", "status", "message"]
    
    for f_path, cols in [(LOG_FILE, log_cols), (CHAT_LOG, chat_cols)]:
        if not os.path.exists(f_path):
            with open(f_path, mode='w', encoding='utf-8', newline='') as f:
                csv.writer(f).writerow(cols)

init_csv_files()

# 9. APIキー取得の柔軟化
api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
client = genai.Client(api_key=api_key) if api_key and not TEST_MODE else None

# 5. history_lux を追加
history_temp, history_hum, history_lux = [], [], []
current_feeling_en, current_feeling_jp = "LUKA Ready", "モニタリング開始"
last_ai_update, last_history_time, last_status, last_log_time = 0, 0, None, 0

# I2Cバス初期化
i2c = busio.I2C(board.SCL, board.SDA)
bme280 = adafruit_bme280.Adafruit_BME280_I2C(i2c, address=0x76)
bh1750 = adafruit_bh1750.BH1750(i2c)  # 1. BH1750初期化
display = adafruit_ssd1306.SSD1306_I2C(128, 64, i2c, addr=0x3C)

def classify_env(hum):
    if hum < 40: return "DRY"
    elif hum < 65: return "GOOD"
    else: return "WET"

# 8. 引数に lux を追加
def get_gemini_feelings(temp, hum, lux):
    global current_feeling_en, current_feeling_jp
    
    # 12. TEST_MODE 時の挙動
    if TEST_MODE:
        return "TEST MODE", "テストモード稼働中です。光を感じます。"
    
    if client is None: 
        return "NO CLIENT", "APIキー未設定"
    
    status = classify_env(hum)
    # 8. プロンプトに照度を含める
    prompt = (f"温度{temp:.1f}度、湿度{hum:.1f}%、照度{lux:.1f}lx、状態{status}。 "
              f"植物としての短い独り言。必ず [英語] / [日本語] の形式で1行のみ出力。")
    
    try:
        response = client.models.generate_content(model=MODEL_NAME, contents=prompt)
        text = (response.text or "").strip()
        # 10. split('/', 1) に変更
        if "/" in text:
            parts = text.split('/', 1)
            en, jp = parts[0].strip()[:15], parts[1].strip()[:100]
        else:
            en, jp = "LUKA's life", text[:100]
        
        current_feeling_en, current_feeling_jp = en, jp
        return en, jp
    except Exception as e:
        # 11. MODEL_NAME を含める
        logging.error(f"[{MODEL_NAME}] Gemini Error: {repr(e)}")
        return current_feeling_en, current_feeling_jp

def draw_graph_page(draw, data, title, unit, icon):
    draw.text((0, 0), title, fill=255)
    draw.line((0, 12, 128, 12), fill=255)
    if len(data) < 2:
        draw.text((20, 30), "Gathering data...", fill=255)
        return
    g_x, g_y, g_w, g_h = 10, 24, 85, 30
    max_v, min_v = max(data), min(data)
    rng = max_v - min_v if max_v != min_v else 1
    draw.text((100, 20), icon, fill=255)
    draw.text((98, 35), f"H:{max_v:.0f}", fill=255)
    draw.text((98, 48), f"L:{min_v:.0f}", fill=255)
    for i in range(len(data) - 1):
        x1 = g_x + (i * (g_w / (HISTORY_SIZE - 1)))
        y1 = g_y + g_h - ((data[i] - min_v) / rng * g_h)
        x2 = g_x + ((i + 1) * (g_w / (HISTORY_SIZE - 1)))
        y2 = g_y + g_h - ((data[i+1] - min_v) / rng * g_h)
        draw.line((x1, y1, x2, y2), fill=255)

# --- メインループ ---
page_idx = 0
try:
    while True:
        # 2. lux を取得
        temp, hum, lux = bme280.temperature, bme280.humidity, bh1750.lux
        current_status = classify_env(hum)

        if time.time() - last_history_time >= HISTORY_INTERVAL:
            history_temp.append(temp)
            history_hum.append(hum)
            history_lux.append(lux) # 5. 履歴追加
            if len(history_temp) > HISTORY_SIZE:
                history_temp.pop(0); history_hum.pop(0); history_lux.pop(0)
            last_history_time = time.time()

        if time.time() - last_log_time >= LOG_INTERVAL:
            # 4. CSV書き込み時に lux も保存
            with open(LOG_FILE, mode='a', encoding='utf-8', newline='') as f:
                csv.writer(f).writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), 
                                        f"{temp:.2f}", f"{hum:.2f}", f"{lux:.2f}"])
            last_log_time = time.time()

        if last_status is None or (time.time() - last_ai_update > AI_INTERVAL):
            current_feeling_en, current_feeling_jp = get_gemini_feelings(temp, hum, lux)
            with open(CHAT_LOG, mode='a', encoding='utf-8', newline='') as f:
                csv.writer(f).writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), current_status, current_feeling_jp])
            last_ai_update, last_status = time.time(), current_status

        image = Image.new("1", (display.width, display.height))
        draw = ImageDraw.Draw(image)

        if page_idx == 0:
            # 6. OLEDに lux 表示を追加
            draw.text((0, 0), f"LUKA V8.0: {current_status}", fill=255)
            draw.line((0, 12, 128, 12), fill=255)
            draw.text((0, 16), f"TEMP: {temp:.1f} C", fill=255)
            draw.text((0, 27), f"HUM : {hum:.1f} %", fill=255)
            draw.text((0, 38), f"LUX : {lux:.1f} lx", fill=255)
            draw.text((0, 52), f"MSG : {current_feeling_en}", fill=255)
        elif page_idx == 1:
            draw_graph_page(draw, history_temp, "Temperature", "C", "[T]")
        elif page_idx == 2:
            draw_graph_page(draw, history_hum, "Humidity", "%", "[H]")
        else:
            # 7. 照度グラフページ (Page 3)
            draw_graph_page(draw, history_lux, "Light (Lux)", "lx", "[L]")

        display.image(image); display.show()
        page_idx = (page_idx + 1) % 4 # 7. 4ページ構成
        time.sleep(PAGE_INTERVAL)

except Exception as e:
    logging.critical(f"[{MODEL_NAME}] Fatal: {repr(e)}")
