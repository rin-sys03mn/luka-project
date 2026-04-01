import time
import board
import busio
from PIL import Image, ImageDraw, ImageFont
import adafruit_ssd1306
import adafruit_bme280

# --- 初期設定 ---
i2c = busio.I2C(board.SCL, board.SDA)
# 修正後のクラス名を使用
bme280 = adafruit_bme280.BME280_I2C(i2c, address=0x76)
display = adafruit_ssd1306.SSD1306_I2C(128, 64, i2c, addr=0x3c)

# フォントの設定（サイズ30で温度、サイズ12で湿度とラベルを表示）
try:
    font_large = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 26)
    font_small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 12)
except IOError:
    # フォントが見つからない場合はデフォルトを使用
    font_large = ImageFont.load_default()
    font_small = ImageFont.load_default()

def draw_monitor():
    while True:
        # データ取得
        t = bme280.temperature
        h = bme280.humidity
        p = bme280.pressure

        # 画面クリア（黒い背景）
        image = Image.new("1", (display.width, display.height))
        draw = ImageDraw.Draw(image)

        # --- レイアウト描画 ---
        # 1. ヘッダー
        draw.text((0, 0), "USNEOIDES MONITOR", font=font_small, fill=255)
        draw.line((0, 14, 128, 14), fill=255) # 区切り線

        # 2. 温度（ドカンと大きく表示）
        draw.text((0, 18), f"{t:.1f}", font=font_large, fill=255)
        draw.text((65, 30), "degC", font=font_small, fill=255)

        # 3. 湿度（横にラベル付き）
        draw.text((0, 48), f"HUMI: {h:.1f}%", font=font_small, fill=255)

        # 4. 快適度バー（湿度が40%-70%ならOK的な視覚化）
        # 枠線
        draw.rectangle((85, 50, 125, 60), outline=255, fill=0)
        # 湿度の割合をバーにする（簡易版）
        bar_width = int((h / 100) * 38)
        draw.rectangle((86, 51, 86 + bar_width, 59), outline=255, fill=255)

        # 表示更新
        display.image(image)
        display.show()

        # 5秒おきに更新
        time.sleep(5)

print("LUKA MONITOR Starting...")
try:
    draw_monitor()
except KeyboardInterrupt:
    display.fill(0)
    display.show()
    print("Monitor stopped.")
