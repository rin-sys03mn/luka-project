import time
import board
import busio
import adafruit_bme280

# I2C
i2c = busio.I2C(board.SCL, board.SDA)

# BME280
bme280 = adafruit_bme280.Adafruit_BME280_I2C(i2c, address=0x76)

while True:
    print(f"Temp: {bme280.temperature:.1f} C")
    print(f"Humidity: {bme280.humidity:.1f} %")
    print(f"Pressure: {bme280.pressure:.1f} hPa")
    print()

    time.sleep(2)
