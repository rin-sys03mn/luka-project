import time
import board
import busio
from PIL import Image, ImageDraw, ImageFont
import adafruit_ssd1306
import adafruit_bme280

# I2Cの初期化
i2c = busio.I2C(board.SCL, board.SDA)

# センサーとディスプレイの初期化
bme280 = adafruit_bme280.BME280_I2C(i2c, address=0x76)
display = adafruit_ssd1306.SSD1306_I2C(128, 64, i2c, addr=0x3c)

while True:
    # データの取得
    temp = bme280.temperature
    humidity = bme280.humidity
    
    # 画面描画の準備
    image = Image.new("1", (display.width, display.height))
    draw = ImageDraw.Draw(image)
    
    # 文字を書き込む（とりあえず標準サイズで）
    draw.text((0, 0),  "--- LUKA MONITOR ---", fill=255)
    draw.text((0, 20), f"Temp: {temp:.1f} C", fill=255)
    draw.text((0, 40), f"Hum:  {humidity:.1f} %", fill=255)
    
    # 表示反映
    display.image(image)
    display.show()
    
    time.sleep(2)
