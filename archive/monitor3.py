import time
import board
import busio
import csv
import os
from datetime import datetime
from PIL import Image, ImageDraw
import adafruit_ssd1306
from adafruit_bme280 import basic as adafruit_bme280

# --- 設定 ---
LOG_FILE = "environment_log.csv"
LOG_INTERVAL = 300  # 記録間隔（秒）。テスト時は10秒とかにしてもOK
DISPLAY_INTERVAL = 5 # 画面更新間隔（秒）

# --- 初期設定 ---
i2c = busio.I2C(board.SCL, board.SDA)
bme280 = adafruit_bme280.Adafruit_BME280_I2C(i2c, address=0x76)
display = adafruit_ssd1306.SSD1306_I2C(128, 64, i2c, addr=0x3C)

# CSVのヘッダー作成（ファイルが存在しない場合のみ）
if not os.path.exists(LOG_FILE):
    with open(LOG_FILE, mode='w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(["Timestamp", "Temperature(C)", "Humidity(%)", "Pressure(hPa)"])

print(f"LUKA Monitor V3 (Logging) start. Saving to {LOG_FILE}")
last_log_time = 0

try:
    while True:
        # データ取得
        temp = bme280.temperature
        hum = bme280.humidity
        pres = bme280.pressure
        now = datetime.now()
        timestamp = now.strftime("%Y-%m-%d %H:%M:%S")

        # --- ロギング処理 ---
        if time.time() - last_log_time >= LOG_INTERVAL:
            with open(LOG_FILE, mode='a', encoding='utf-8', newline='') as f:
                writer = csv.writer(f)
                writer.writerow([timestamp, f"{temp:.2f}", f"{hum:.2f}", f"{pres:.2f}"])
            last_log_time = time.time()
            print(f"[{timestamp}] Data logged to CSV.")

        # --- ディスプレイ表示 ---
        image = Image.new("1", (display.width, display.height))
        draw = ImageDraw.Draw(image)
        draw.text((0, 0),  f"TIME: {now.strftime('%H:%M:%S')}", fill=255)
        draw.line((0, 14, 128, 14), fill=255)
        draw.text((0, 20), f"TEMP: {temp:.1f} C", fill=255)
        draw.text((0, 36), f"HUM : {hum:.1f} %", fill=255)
        draw.text((0, 52), f"LOGGING ACTIVE", fill=255)

        display.fill(0)
        display.image(image)
        display.show()
        
        time.sleep(DISPLAY_INTERVAL)

except KeyboardInterrupt:
    print("\nStopping monitor...")
    display.fill(0)
    display.show()
