import time
import board
import adafruit_bme280.advanced as adafruit_bme280
from luma.core.interface.serial import i2c
from luma.oled.device import ssd1306
from luma.core.render import canvas
import google.generativeai as genai
import os
import csv
from datetime import datetime
from collections import deque

# --- 設定 ---
genai.configure(api_key=os.environ.get("GEMINI_API_KEY"))
model = genai.GenerativeModel('gemini-1.5-flash')

i2c_bus = board.I2C()
bme280 = adafruit_bme280.Adafruit_BME280_I2C(i2c_bus, address=0x76)
serial = i2c(port=1, address=0x3C)
device = ssd1306(serial)

LOG_FILE = "environment_log.csv"
CHAT_LOG = "chat_history.csv"

# リアルタイムグラフ用データ（画面幅に合わせて32件保持）
history_h = deque([0]*32, maxlen=32)

def get_gemini_feelings(temp, hum):
    prompt = f"温度{temp:.1f}度、湿度{hum:.1f}%です。植物たちの短い会話劇（3行以内）を作成してください。会話文だけにしてください。"
    try:
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception as e:
        return f"みんな静かにしてるみたい。(Error: {e})"

def save_chat_log(status, message):
    file_exists = os.path.exists(CHAT_LOG)
    with open(CHAT_LOG, mode='a', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["timestamp", "status", "message"])
        writer.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), status, message])

def main():
    print("LUKA Monitor V6.2 (Real-time OLED Graph) start")
    last_ai_update = 0
    last_status = ""
    
    while True:
        try:
            temp = bme280.temperature
            hum = bme280.humidity
            now = datetime.now()
            
            # データを追加（即座に反映）
            history_h.append(hum)
            
            current_status = "DRY" if hum < 40 else "GOOD" if hum < 65 else "WET"
            
            # AI更新
            if (time.time() - last_ai_update > 3600) or (current_status != last_status):
                message = get_gemini_feelings(temp, hum)
                save_chat_log(current_status, message)
                last_ai_update = time.time()
                last_status = current_status

            with canvas(device) as draw:
                # 1. 文字情報（上部）
                draw.text((0, 0),  f"TEMP: {temp:.1f}C", fill="white")
                draw.text((0, 10), f"HUM : {hum:.1f}%", fill="white")
                draw.text((80, 5), f"[{current_status}]", fill="white")
                
                # 2. リアルタイム・ドットグラフ（下部）
                # 画面下32px分を使用。湿度30%〜80%を可視化
                base_y = 63
                g_height = 32
                for i, h in enumerate(history_h):
                    x = i * 4 # 画面幅128pxを32分割
                    # 30-80%の範囲をスケーリング
                    y_offset = int((h - 30) * (g_height / 50))
                    y_offset = max(0, min(g_height, y_offset))
                    
                    # 棒グラフではなく、動きが見やすい「点」と「線」で描画
                    draw.point((x, base_y - y_offset), fill="white")
                    if i > 0:
                        prev_y = int((history_h[i-1] - 30) * (g_height / 50))
                        prev_y = max(0, min(g_height, prev_y))
                        draw.line((x-4, base_y - prev_y, x, base_y - y_offset), fill="white")

            # CSVログ保存
            with open(LOG_FILE, mode='a', newline='') as f:
                writer = csv.writer(f)
                if f.tell() == 0:
                    writer.writerow(["timestamp", "temp", "hum"])
                writer.writerow([now.strftime("%Y-%m-%d %H:%M:%S"), f"{temp:.2f}", f"{hum:.2f}"])

        except Exception as e:
            print(f"Loop Error: {e}")

        time.sleep(5) # 5秒ごとに即時更新

if __name__ == "__main__":
    main()
