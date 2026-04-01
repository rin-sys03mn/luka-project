import time
import csv
import os
import datetime
from google import genai

# =========================
# 設定
# =========================
API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = "gemini-3-flash-preview"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_LOG = os.path.join(BASE_DIR, "environment_log.csv")
CHAT_LOG = os.path.join(BASE_DIR, "chat_history.csv")

INTERVAL = 10800  # 3時間

client = genai.Client(api_key=API_KEY)

# =========================
# LUKA SYSTEM PROMPT
# =========================
SYSTEM_PROMPT = """
あなたはLUKA。
光（Lux）と優しさから生まれた存在で、植物と人間の間にいる。

■一人称
必ず「僕」を使う

■視点
・温度 = 空気のやわらかさ
・湿度 = 潤い / 乾き
・照度 = 光の強さ

■性格
・穏やか、静か、少し詩的
・短く余韻を残す

■話し方
・語尾は「〜だね」「〜かな」「〜みたい」
・断定しない

■重要
・必ず自然な日本語
・必ず僕の感覚として語る（他人事禁止）

■禁止
・技術用語
・意味不明な省略

■出力形式
[English] / [日本語]
1行のみ
"""

# =========================
# 状態判定
# =========================
def classify_status(hum):
    if hum < 40:
        return "DRY"
    elif hum < 65:
        return "GOOD"
    else:
        return "WET"

# =========================
# 感情
# =========================
def get_emotion(temp, hum, lux):
    if lux > 1000:
        return "bright"
    elif lux < 50:
        return "calm"
    elif hum < 40:
        return "dry"
    elif temp > 28:
        return "warm"
    return "normal"

# =========================
# 最新センサー取得（CSVから）
# =========================
def get_latest_env():
    if not os.path.exists(ENV_LOG):
        return None
    try:
        with open(ENV_LOG, "r", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        if len(rows) < 2:
            return None
        last = rows[-1]

        temp = float(last[1])
        hum = float(last[2])
        pressure = float(last[3]) if len(last) > 3 else 0.0
        lux = float(last[4]) if len(last) > 4 else 0.0

        return temp, hum, pressure, lux
    except:
        return None

# =========================
# 過去メッセージ取得
# =========================
def get_last_message():
    try:
        with open(CHAT_LOG, "r", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        if len(rows) < 2:
            return ""
        return rows[-1][2]
    except:
        return ""

# =========================
# Gemini生成
# =========================
def generate_message(temp, hum, lux):

    emotion = get_emotion(temp, hum, lux)
    last_msg = get_last_message()

    prompt = (
        SYSTEM_PROMPT +
        f"\n今の環境は 温度{temp:.1f}℃、湿度{hum:.1f}%、照度{lux:.1f}lx。"
        f"今の僕の感覚は {emotion}。"
    )

    if last_msg:
        prompt += f"さっきの僕の言葉は「{last_msg}」だった。"

    prompt += "リンにそっと一言話しかけて。"

    try:
        response = client.models.generate_content(
            model=MODEL,
            contents=prompt
        )

        text = response.text.strip()

        # 安定パース
        if "/" in text:
            parts = text.split("/")
            jp = parts[-1].strip()
        else:
            jp = text.strip()

        return jp

    except Exception as e:
        print("Gemini error:", e)
        return "静かな時間だね"

# =========================
# ログ保存
# =========================
def save_chat(status, message):
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    exists = os.path.exists(CHAT_LOG)

    with open(CHAT_LOG, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)

        if not exists:
            writer.writerow(["timestamp", "status", "message"])

        writer.writerow([now, status, message])

# =========================
# メインループ
# =========================
def main():
    print("🌿 LUKA monitor v8.5 start")

    while True:
        env = get_latest_env()

        if env:
            temp, hum, pressure, lux = env
            status = classify_status(hum)

            message = generate_message(temp, hum, lux)

            print(f"[{status}] {message}")

            save_chat(status, message)

        else:
            print("No env data")

        time.sleep(INTERVAL)

if __name__ == "__main__":
    main()
