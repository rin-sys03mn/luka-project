import board
import busio
import adafruit_ssd1306
import adafruit_bh1750
from adafruit_bme280 import basic as adafruit_bme280

from app.config import (
    BME280_ADDRESS,
    OLED_ADDRESS,
    OLED_WIDTH,
    OLED_HEIGHT,
)

# -------------------------
# I2C初期化
# -------------------------
i2c = busio.I2C(board.SCL, board.SDA)

# -------------------------
# センサー / OLED 初期化
# -------------------------
bme280 = adafruit_bme280.Adafruit_BME280_I2C(i2c, address=BME280_ADDRESS)
bh1750 = adafruit_bh1750.BH1750(i2c)
display = adafruit_ssd1306.SSD1306_I2C(
    OLED_WIDTH,
    OLED_HEIGHT,
    i2c,
    addr=OLED_ADDRESS
)

# -------------------------
# 環境読み取り
# -------------------------
def read_environment():
    temp = bme280.temperature
    hum = bme280.humidity
    pressure = bme280.pressure
    lux = bh1750.lux
    return temp, hum, pressure, lux

# -------------------------
# OLED取得
# -------------------------
def get_display():
    return display
