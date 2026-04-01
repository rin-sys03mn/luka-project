import time
import board
import busio
from PIL import Image, ImageDraw, ImageFont
import adafruit_ssd1306
from adafruit_bme280 import basic as adafruit_bme280

# --- 初期設定 ---
i2c = busio.I2C(board.SCL, board.SDA)
bme280 = adafruit_bme280.Adafruit_BME280_I2C(i2c, address=0x76)
display = adafruit_ssd1306.SSD1306_I2C(128, 64, i2c, addr=0x3C)

def get_status(hum):
    """湿度に応じたステータスを返す"""
    if hum >= 70:
        return "HAPPY! (^^)", "Perfect Humidity"
    elif hum >= 50:
        return "NORMAL (o_o)", "Stay hydrated"
    else:
        return "DRY!! (>_<)", "Needs Mist Now!"

print("LUKA Monitor V2 (Status UI) start")

while True:
    temp = bme280.temperature
    hum = bme280.humidity
    
    # 状態判定
    status_icon, msg = get_status(hum)
    
    # 描画準備
    image = Image.new("1", (display.width, display.height))
    draw = ImageDraw.Draw(image)
    
    # --- レイアウト ---
    # 1段目：状態アイコン
    draw.text((0, 0), status_icon, fill=255)
    draw.line((0, 14, 128, 14), fill=255)
    
    # 2段目：大きな温湿度
    draw.text((0, 18), f"{temp:.1f}C", fill=255)
    draw.text((64, 18), f"{hum:.1f}%", fill=255)
    
    # 3段目：アドバイスメッセージ
    draw.text((0, 40), msg, fill=255)
    
    # 4段目：プログレスバー（湿度可視化）
    draw.rectangle((0, 56, 128, 62), outline=255, fill=0)
    bar_width = int((hum / 100) * 128)
    draw.rectangle((0, 56, bar_width, 62), outline=255, fill=255)

    display.fill(0)
    display.image(image)
    display.show()
    
    print(f"Status: {status_icon} | Temp={temp:.1f}C Hum={hum:.1f}%")
    time.sleep(5)
