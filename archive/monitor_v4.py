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
LOG_INTERVAL = 300
PAGE_INTERVAL = 5
HISTORY_SIZE = 20 

# --- 初期設定 ---
i2c = busio.I2C(board.SCL, board.SDA)
bme280 = adafruit_bme280.Adafruit_BME280_I2C(i2c, address=0x76)
display = adafruit_ssd1306.SSD1306_I2C(128, 64, i2c, addr=0x3C)

history_temp = [] 

def draw_graph(draw, data, x_start, y_start, width, height):
    if len(data) < 2: return
    max_val = max(data) + 0.5
    min_val = min(data) - 0.5
    rng = max_val - min_val if max_val != min_val else 1
    
    for i in range(len(data) - 1):
        x1 = x_start + (i * (width / (HISTORY_SIZE - 1)))
        y1 = y_start + height - ((data[i] - min_val) / rng * height)
        x2 = x_start + ((i + 1) * (width / (HISTORY_SIZE - 1)))
        y2 = y_start + height - ((data[i+1] - min_val) / rng * height)
        draw.line((x1, y1, x2, y2), fill=255)

print("LUKA Monitor V4 start")
last_log_time = 0
page_count = 0

try:
    while True:
        temp = bme280.temperature
        hum = bme280.humidity
        now = datetime.now()

        history_temp.append(temp)
        if len(history_temp) > HISTORY_SIZE:
            history_temp.pop(0)

        if time.time() - last_log_time >= LOG_INTERVAL:
            with open(LOG_FILE, mode='a', encoding='utf-8', newline='') as f:
                writer = csv.writer(f)
                writer.writerow([now.strftime("%Y-%m-%d %H:%M:%S"), f"{temp:.2f}", f"{hum:.2f}"])
            last_log_time = time.time()

        image = Image.new("1", (display.width, display.height))
        draw = ImageDraw.Draw(image)

        if page_count % 2 == 0:
            # Page 1: Current Status
            draw.text((0, 0), "LUKA MONITOR: STATUS", fill=255)
            draw.line((0, 12, 128, 12), fill=255)
            draw.text((0, 20), f"TEMP: {temp:.1f} C", fill=255)
            draw.text((0, 36), f"HUM : {hum:.1f} %", fill=255)
            msg = "HAPPY" if hum > 50 else "DRY!!"
            draw.text((0, 52), f"ST: {msg}", fill=255)
        else:
            # Page 2: Temperature Graph
            draw.text((0, 0), "TEMP HISTORY", fill=255)
            draw.line((0, 12, 128, 12), fill=255)
            draw_graph(draw, history_temp, 10, 20, 108, 30)
            draw.text((0, 52), f"L:{min(history_temp):.1f}", fill=255)
            draw.text((80, 52), f"H:{max(history_temp):.1f}", fill=255)

        display.fill(0)
        display.image(image)
        display.show()
        
        page_count += 1
        time.sleep(PAGE_INTERVAL)

except KeyboardInterrupt:
    display.fill(0)
    display.show()
