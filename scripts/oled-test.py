import time
import board
import busio
from PIL import Image, ImageDraw
import adafruit_ssd1306

i2c = busio.I2C(board.SCL, board.SDA)
display = adafruit_ssd1306.SSD1306_I2C(128, 64, i2c, addr=0x3C)

print("OLED test start")

while True:
    image = Image.new("1", (display.width, display.height))
    draw = ImageDraw.Draw(image)
    draw.text((0, 0), "OLED OK", fill=255)
    draw.text((0, 16), "Usneoides", fill=255)
    draw.text((0, 32), "Monitor", fill=255)

    display.fill(0)
    display.image(image)
    display.show()
    time.sleep(5)
