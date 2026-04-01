import math

# -------------------------
# 環境判定
# -------------------------
def classify_env(hum):
    if hum < 40:
        return "DRY"
    elif hum < 65:
        return "GOOD"
    else:
        return "WET"

# -------------------------
# LUKA顔
# -------------------------
def luka_face(status, lux):
    if status == "DRY":
        return "x_x"
    if status == "WET":
        return "-_-"
    if status == "GOOD":
        if lux < 50:
            return "u_u"
        elif lux > 500:
            return "^_^"
        else:
            return "o_o"
    return "o_o"

# -------------------------
# 露点
# -------------------------
def calc_dew_point(temp_c, hum):
    if hum <= 0:
        return temp_c

    a = 17.27
    b = 237.7
    alpha = ((a * temp_c) / (b + temp_c)) + math.log(hum / 100.0)
    dew = (b * alpha) / (a - alpha)
    return round(dew, 2)

# -------------------------
# 時間帯
# -------------------------
def get_day_phase(dt):
    hour = dt.hour
    if 5 <= hour < 11:
        return "morning"
    elif 11 <= hour < 16:
        return "noon"
    elif 16 <= hour < 19:
        return "evening"
    else:
        return "night"

# -------------------------
# トレンド
# -------------------------
def calc_trend(current_value, prev_value, threshold):
    if prev_value is None:
        return "stable"

    diff = current_value - prev_value
    if diff > threshold:
        return "up"
    elif diff < -threshold:
        return "down"
    return "stable"

# -------------------------
# 感情
# -------------------------
def get_emotion(temp, hum, lux, day_phase):
    if day_phase == "night" or lux < 50:
        return "calm"
    if hum < 40:
        return "dry"
    if lux > 1000:
        return "bright"
    if temp > 28:
        return "warm"
    return "normal"
