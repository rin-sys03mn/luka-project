import time
import board
import busio
from PIL import Image, ImageDraw
import adafruit_ssd1306
from adafruit_bme280 import basic as adafruit_bme280

i2c = busio.I2C(board.SCL, board.SDA)

bme280 = adafruit_bme280.Adafruit_BME280_I2C(i2c, address=0x76)
display = adafruit_ssd1306.SSD1306_I2C(128, 64, i2c, addr=0x3C)

print("Usneoides Monitor start")

while True:
    temp = bme280.temperature
    hum = bme280.humidity
    pres = bme280.pressure

    image = Image.new("1", (display.width, display.height))
    draw = ImageDraw.Draw(image)

    draw.text((0, 0),  f"Temp: {temp:.1f} C", fill=255)
    draw.text((0, 16), f"Hum : {hum:.1f} %", fill=255)
    draw.text((0, 32), f"Pres: {pres:.1f}", fill=255)

    display.fill(0)
    display.image(image)
    display.show()

    print(f"Temp={temp:.1f}C Hum={hum:.1f}% Pres={pres:.1f}hPa")
    time.sleep(5)
