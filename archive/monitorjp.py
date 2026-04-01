import time
import board
import busio
from PIL import Image, ImageDraw, ImageFont # ImageFontを追加
import adafruit_ssd1306
from adafruit_bme280 import basic as adafruit_bme280

# --- 初期設定 ---
i2c = busio.I2C(board.SCL, board.SDA)
bme280 = adafruit_bme280.Adafruit_BME280_I2C(i2c, address=0x76)
display = adafruit_ssd1306.SSD1306_I2C(128, 64, i2c, addr=0x3C)

# --- フォントの設定 ---
# ラズパイに日本語フォントが入っている場所を指定します
try:
    # 汎用的な日本語フォントのパス（OSのバージョンによって異なる場合があります）
    font_path = "/usr/share/fonts/truetype/fonts-japanese-gothic.ttf" 
    font_s = ImageFont.truetype(font_path, 12) # 小サイズ
    font_m = ImageFont.truetype(font_path, 16) # 中サイズ
    font_l = ImageFont.truetype(font_path, 24) # 大サイズ
except:
    # フォントが見つからない場合はデフォルト（英語）に戻る
    print("Japanese font not found. Using default.")
    font_s = font_m = font_l = ImageFont.load_default()

def get_status(hum):
    if hum >= 70:
        return "最高！ (^^)", "ウスネ様、ご満悦です"
    elif hum >= 50:
        return "普通 (o_o)", "そろそろ霧吹きかな？"
    else:
        return "乾燥！！ (>_<)", "今すぐお水をください！"

while True:
    temp = bme280.temperature
    hum = bme280.humidity
    status_icon, msg = get_status(hum)
    
    image = Image.new("1", (display.width, display.height))
    draw = ImageDraw.Draw(image)
    
    # 日本語で描画
    draw.text((0, 0), status_icon, font=font_m, fill=255)
    draw.line((0, 18, 128, 18), fill=255)
    
    draw.text((0, 22), f"{temp:.1f}℃", font=font_l, fill=255)
    draw.text((75, 22), f"{hum:.0f}%", font=font_l, fill=255)
    
    draw.text((0, 48), msg, font=font_s, fill=255)
    
    display.fill(0)
    display.image(image)
    display.show()
    time.sleep(5)
