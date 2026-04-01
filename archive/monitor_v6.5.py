import time
import board
import busio
import csv
import os
import logging
from datetime import datetime
from PIL import Image, ImageDraw
import adafruit_ssd1306
from adafruit_bme280 import basic as adafruit_bme280
from google import genai

# --- 設定 ---
LOG_FILE = "environment_log.csv"
CHAT_LOG = "chat_history.csv"
DEBUG_LOG = "chat_debug.log"
PAGE_INTERVAL = 5
HISTORY_INTERVAL = 60
HISTORY_SIZE = 20

# ロギング設定
logging.basicConfig(filename=DEBUG_LOG, level=logging.INFO, 
                    format='%(asctime)s %(levelname)s:%(message)s')

# --- Gemini初期化 (指示通り2つの環境変数をチェック) ---
api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
client = genai.Client(api_key=api_key) if api_key else None

# --- 起動時チェック機能 ---
def startup_check():
    logging.info("--- LUKA Monitor Startup Check ---")
    if not api_key:
        logging.error("API Key not found in environment variables.")
    else:
        logging.info("API Key found. Attempting to list models...")
        try:
            # 利用可能なモデルをリストアップしてログに保存
            models = client.models.list()
            for m in models:
                logging.info(f"Available model: {m.name}")
        except Exception as e:
            logging.error(f"Failed to list models: {repr(e)}")

# --- 初期設定 ---
i2c = busio.I2C(board.SCL, board.SDA)
bme280 = adafruit_bme280.Adafruit_BME280_I2C(i2c, address=0x76)
display = adafruit_ssd1306.SSD1306_I2C(128, 64, i2c, addr=0x3C)

history_temp, history_hum = [], []
current_feeling_en, current_feeling_jp = "Init...", "準備中..."
last_ai_update, last_history_time, last_status, last_log_time = 0, 0, None, 0

def classify_env(hum):
    if hum < 40: return "DRY"
    elif hum < 65: return "GOOD"
    else: return "WET"

def get_gemini_feelings(temp, hum):
    if client is None:
        logging.warning("Gemini Client is None. Check API Key.")
        return "NO CLIENT", "クライアント未生成"
    
    status = classify_env(hum)
    prompt = f"温度{temp:.1f}度、湿度{hum:.1f}%、状態{status}。植物の短い会話劇。形式: [英語] / [日本語]"
    
    try:
        # 指示通り gemini-2.0-flash (最新) または 1.5 を試行
        response = client.models.generate_content(model='gemini-2.0-flash', contents=prompt)
        text = response.text.strip()
        if "/" in text:
            res = text.split('/')
            return res[0].strip()[:15], res[1].strip()[:20]
        return "Plant life", text[:20]
    except Exception as e:
        # 指示通り、詳細を debug.log に保存
        error_type = type(e).__name__
        error_detail = repr(e)
        logging.error(f"Gemini Error [{error_type}]: {error_detail}")
        return "AI Error", f"{error_type}"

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

# --- メインループ ---
startup_check()
page_idx = 0

try:
    while True:
        temp, hum = bme280.temperature, bme280.humidity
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
            last_ai_update, last_status = time.time(), current_status

        image = Image.new("1", (display.width, display.height))
        draw = ImageDraw.Draw(image)
        if page_idx == 0:
            draw.text((0, 0), f"LUKA V6.5: {current_status}", fill=255)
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
    logging.critical(f"Main Loop Fatal Error: {repr(e)}")
