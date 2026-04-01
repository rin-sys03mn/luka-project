import board
import adafruit_bh1750

# I2Cバスの初期化
i2c = board.I2C()

# センサーの初期化 (デフォルトのアドレス 0x23 が使用されます)
sensor = adafruit_bh1750.BH1750(i2c)

print("--- 照度センサー テスト開始 ---")
try:
    while True:
        # 照度を取得して表示
        lux = sensor.lux
        print(f"現在の明るさ: {lux:.2f} Lux")
        
        # 1秒待機
        import time
        time.sleep(1)
except KeyboardInterrupt:
    print("\n終了します")
