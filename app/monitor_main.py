import os
import time
import logging
from datetime import datetime
from app.config import (
    LOG_INTERVAL,
    AI_INTERVAL,
    PAGE_INTERVAL,
    HISTORY_INTERVAL,
    HISTORY_SIZE,
    SPARK_INTERVAL,
    SPARK_SIZE,
    DEBUG_LOG,
)
from app.sensors import read_environment, get_display
from app.state_logic import (
    classify_env,
    calc_dew_point,
    get_day_phase,
    calc_trend,
    luka_face,
)
from app.log_utils import (
    init_csv_files,
    save_env_log,
    save_chat_log,
)
from app.ai_logic import get_gemini_feelings
from app.oled_ui import render_page, _draw_scaled_text, WIDTH, HEIGHT
from PIL import Image

logging.basicConfig(
    filename=DEBUG_LOG,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s:%(message)s"
)

init_csv_files()
display = get_display()
last_ai_time = 0
last_log_time = 0
last_history_time = 0
last_spark_time = 0
prev_hum = None
prev_lux = None
history_temp = []
history_hum = []
history_lux = []
spark_hum = []
current_feeling_en = "LUKA Ready"
current_feeling_jp = "モニタリング開始"
page_idx = 0

while True:
    try:
        now = time.time()
        now_dt = datetime.now()

        temp, hum, pressure, lux = read_environment()

        dew = calc_dew_point(temp, hum)
        day_phase = get_day_phase(now_dt)
        status = classify_env(hum)
        face = luka_face(status, lux)
        hum_trend = calc_trend(hum, prev_hum, threshold=1.0)
        lux_trend = calc_trend(lux, prev_lux, threshold=50.0)

        if now - last_history_time >= HISTORY_INTERVAL:
            history_temp.append(temp)
            history_hum.append(hum)
            history_lux.append(lux)
            if len(history_temp) > HISTORY_SIZE:
                history_temp.pop(0)
                history_hum.pop(0)
                history_lux.pop(0)
            last_history_time = now

        if now - last_spark_time >= SPARK_INTERVAL:
            spark_hum.append(hum)
            if len(spark_hum) > SPARK_SIZE:
                spark_hum.pop(0)
            last_spark_time = now

        if now - last_log_time >= LOG_INTERVAL:
            save_env_log(
                temp, hum, pressure, lux, dew,
                day_phase, hum_trend, lux_trend
            )
            prev_hum = hum
            prev_lux = lux
            last_log_time = now

        if last_ai_time == 0 or (now - last_ai_time > AI_INTERVAL):
            current_feeling_en, current_feeling_jp = get_gemini_feelings(
                temp, hum, pressure, lux, dew, day_phase, hum_trend, lux_trend
            )
            save_chat_log(status, current_feeling_jp)
            logging.info(f"AI message: {current_feeling_jp}")
            last_ai_time = now

        # BGM割り込みチェック
        _flag = "/tmp/bgm_now_playing.txt"
        if os.path.exists(_flag) and (time.time() - os.path.getmtime(_flag)) < 10:
            with open(_flag, encoding="utf-8") as _f:
                _lines = _f.read().strip().split("\n")
            _track = _lines[0] if _lines else ""
            _artist = _lines[1] if len(_lines) > 1 else ""
            _img = Image.new("1", (WIDTH, HEIGHT), 0)
            _draw_scaled_text(_img, "Now Playing", 4, scale=1)
            _draw_scaled_text(_img, _track[:14], 20, scale=1)
            _draw_scaled_text(_img, _artist[:16], 36, scale=1)
            display.image(_img)
            display.show()
            time.sleep(PAGE_INTERVAL)
            continue

        render_page(
            display=display,
            page_idx=page_idx,
            status=status,
            face=face,
            temp=temp,
            hum=hum,
            lux=lux,
            feeling_en=current_feeling_en,
            history_temp=history_temp,
            history_hum=history_hum,
            history_lux=history_lux,
            spark_hum=spark_hum,
        )
        page_idx = (page_idx + 1) % 4
        time.sleep(PAGE_INTERVAL)

    except Exception as e:
        logging.error(f"Fatal: {repr(e)}")
        try:
            display.fill(0)
            display.show()
        except Exception:
            pass
        time.sleep(10)
