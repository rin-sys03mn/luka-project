import time
import board
import busio
from adafruit_bme280 import basic as adafruit_bme280

i2c = busio.I2C(board.SCL, board.SDA)
bme280 = adafruit_bme280.Adafruit_BME280_I2C(i2c, address=0x76)

print("BME280 sensor test start")

while True:
    print(f"Temp: {bme280.temperature:.1f} C")
    print(f"Hum : {bme280.humidity:.1f} %")
    print(f"Pres: {bme280.pressure:.1f} hPa")
    print("-----")
    time.sleep(2)
