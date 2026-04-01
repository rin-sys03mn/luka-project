import csv
import os
from datetime import datetime, timedelta

from app.config import LOG_FILE, CHAT_LOG

# -------------------------
# CSV初期化
# -------------------------
def init_csv_files():
    log_cols = [
        "timestamp",
        "temperature",
        "humidity",
        "pressure",
        "lux",
        "dew_point",
        "day_phase",
        "hum_trend",
        "lux_trend",
    ]
    chat_cols = ["timestamp", "status", "message"]

    for file_path, cols in [(LOG_FILE, log_cols), (CHAT_LOG, chat_cols)]:
        if not os.path.exists(file_path):
            with open(file_path, mode="w", encoding="utf-8", newline="") as f:
                csv.writer(f).writerow(cols)

# -------------------------
# 環境ログ保存
# -------------------------
def save_env_log(temp, hum, pressure, lux, dew_point, day_phase, hum_trend, lux_trend):
    with open(LOG_FILE, mode="a", encoding="utf-8", newline="") as f:
        csv.writer(f).writerow([
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            f"{temp:.2f}",
            f"{hum:.2f}",
            f"{pressure:.2f}",
            f"{lux:.2f}",
            f"{dew_point:.2f}",
            day_phase,
            hum_trend,
            lux_trend,
        ])

# -------------------------
# チャットログ保存
# -------------------------
def save_chat_log(status, message):
    with open(CHAT_LOG, mode="a", encoding="utf-8", newline="") as f:
        csv.writer(f).writerow([
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            status,
            message,
        ])

# -------------------------
# 前回メッセージ取得
# -------------------------
def get_last_message():
    try:
        with open(CHAT_LOG, "r", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        if len(rows) < 2:
            return ""
        return rows[-1][2]
    except Exception:
        return ""

# -------------------------
# n分前に最も近い環境ログ取得
# -------------------------
def get_log_near_minutes_ago(minutes_ago=60):
    if not os.path.exists(LOG_FILE):
        return None

    target_dt = datetime.now() - timedelta(minutes=minutes_ago)
    closest = None
    min_diff = float("inf")

    try:
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            rows = list(csv.reader(f))[1:]

        for row in rows:
            if len(row) < 5:
                continue

            try:
                row_dt = datetime.strptime(row[0], "%Y-%m-%d %H:%M:%S")
                diff = abs((row_dt - target_dt).total_seconds())

                if diff < min_diff:
                    min_diff = diff
                    closest = row
            except Exception:
                continue

        return closest

    except Exception:
        return None

# -------------------------
# 1時間前比較コンテキスト
# -------------------------
def classify_change(current, past, threshold):
    if past is None:
        return "unknown"

    diff = current - past
    if diff > threshold:
        return "up"
    elif diff < -threshold:
        return "down"
    return "same"

def build_memory_context(current_hum, current_lux):
    row = get_log_near_minutes_ago(minutes_ago=60)
    if row is None:
        return "1時間前との比較: 情報なし"

    try:
        past_hum = float(row[2])
        past_lux = float(row[4])

        hum_change = classify_change(current_hum, past_hum, threshold=2.0)
        lux_change = classify_change(current_lux, past_lux, threshold=80.0)

        hum_map = {
            "up": "湿度は少し上がっている",
            "down": "湿度は少し下がっている",
            "same": "湿度はほぼ変わらない",
            "unknown": "湿度はわからない",
        }

        lux_map = {
            "up": "明るさは少し増えている",
            "down": "明るさは少し落ち着いている",
            "same": "明るさはほぼ変わらない",
            "unknown": "明るさはわからない",
        }

        return f"1時間前との比較: {hum_map[hum_change]}、{lux_map[lux_change]}"

    except Exception:
        return "1時間前との比較: 情報なし"
