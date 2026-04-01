import board
import busio
from PIL import Image, ImageDraw, ImageFont
import adafruit_ssd1306

# I2Cの設定
i2c = busio.I2C(board.SCL, board.SDA)
# ディスプレイの設定 (128x64画素の場合。もしサイズが違えばここを変えます)
display = adafruit_ssd1306.SSD1306_I2C(128, 64, i2c, addr=0x3c)

# 画面を消去
display.fill(0)
display.show()

# 描画用のキャンバスを作成
image = Image.new("1", (display.width, display.height))
draw = ImageDraw.Draw(image)

# 文字を書く (Hello LUKA!)
draw.text((0, 0), "Hello LUKA!", fill=255)
draw.text((0, 20), "I am alive!", fill=255)

# ディスプレイに表示
display.image(image)
display.show()
