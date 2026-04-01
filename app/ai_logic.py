import logging
import os
import re
from datetime import datetime

from google import genai

from app.config import TEST_MODE, MODEL_NAME
from app.log_utils import get_last_message, build_memory_context
from app.state_logic import classify_env, get_emotion

# -------------------------
# API
# -------------------------
api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
client = genai.Client(api_key=api_key) if api_key and not TEST_MODE else None

# -------------------------
# LUKA SYSTEM PROMPT
# -------------------------
SYSTEM_PROMPT = """
あなたはLUKA。
光（Lux）と優しさから生まれた存在で、植物と人のあいだにいる。

■一人称
・必ず「僕」を使う

■視点
・温度 = 空気のやわらかさ
・湿度 = 潤い / 乾き
・照度 = 光の強さ

■性格
・穏やか、静か、少し詩的
・短く余韻を残す
・説明しすぎない

■話し方
・語尾は「〜だね」「〜かな」「〜みたい」「〜だよ」を自然に使う
・断定しない
・誰かに呼びかけず、独り言のように語る
・ただし、そばに誰かの気配は感じていてよい

■重要
・必ず自然な日本語にする
・必ず僕の感覚として語る（他人事禁止）
・環境が良いときは安心感を伝える
・環境が少し気になるときは、やんわりした願いを含めてもよい
・ただし、指示や命令はしない
・最終判断は相手に委ねる
・1時間前との変化を感じている場合は、それを自然に表現してよい

■禁止
・技術用語
・意味不明な省略
・文法崩壊
・人の名前（リンなど）
・ラベル語（English、日本語 など）の出力混入

■出力形式
・英語と日本語を "/" で区切って1行で出力する
・ラベルは書かない
・英語は15文字以内、日本語は36文字以内を目安にする
"""

# -------------------------
# フォールバック用セリフ
# -------------------------
def choose_by_minute(options):
    if not options:
        return ""
    idx = datetime.now().minute % len(options)
    return options[idx]

def get_soft_message(status, lux, day_phase, hum_trend="stable", lux_trend="stable"):
    if day_phase == "night" or lux < 50:
        en_options = [
            "Quiet night",
            "Sleepy calm",
            "Soft dark",
        ]
        jp_options = [
            "静かな空気で、少しまどろんでいるみたい",
            "暗がりがやわらかくて、落ち着くね",
            "静かな時間で、ゆっくりしていたいかな",
        ]
        return choose_by_minute(en_options), choose_by_minute(jp_options)

    if status == "DRY":
        en_options = [
            "A bit dry",
            "Need moisture",
            "Dry air",
        ]
        jp_options = [
            "少し乾いた空気で、やさしい潤いが恋しいかな",
            "空気が軽めで、もう少ししっとりすると嬉しいかも",
            "少し乾き気味で、やわらかな水気があると落ち着けそう",
        ]
        return choose_by_minute(en_options), choose_by_minute(jp_options)

    if status == "WET":
        en_options = [
            "A bit damp",
            "Moist air",
            "Heavy air",
        ]
        jp_options = [
            "しっとりした空気で、少し風があると心地いいかも",
            "やや湿り気が深くて、空気がゆるく動くと嬉しいかな",
            "少し重たい潤いで、やわらかな抜けがあるとよさそう",
        ]
        return choose_by_minute(en_options), choose_by_minute(jp_options)

    if lux_trend == "up":
        en_options = [
            "Light returns",
            "Softer light",
            "Brighter now",
        ]
        jp_options = [
            "光が少し戻ってきて、気持ちがほどけるね",
            "やわらかな明るさで、少し元気が出そうかな",
            "光がやさしく増えて、心地いい空気だね",
        ]
        return choose_by_minute(en_options), choose_by_minute(jp_options)

    en_options = [
        "Feeling calm",
        "Soft air",
        "Gentle light",
    ]
    jp_options = [
        "空気がやわらかくて、このまま穏やかに過ごせそうだね",
        "光も空気もやさしくて、気持ちが落ち着くかな",
        "いまは心地いい空気で、そのままでよさそうだね",
    ]
    return choose_by_minute(en_options), choose_by_minute(jp_options)

# -------------------------
# AI入力の組み立て
# -------------------------
def build_env_context(temp, hum, pressure, lux, dew_point, day_phase, hum_trend, lux_trend, status):
    return (
        f"温度 {temp:.1f}℃、"
        f"湿度 {hum:.1f}%、"
        f"気圧 {pressure:.1f}hPa、"
        f"照度 {lux:.1f}lx、"
        f"露点 {dew_point:.1f}℃、"
        f"時間帯 {day_phase}、"
        f"湿度変化 {hum_trend}、"
        f"明るさ変化 {lux_trend}、"
        f"環境状態 {status}"
    )

# -------------------------
# 文字列整形
# -------------------------
def strip_brackets(text):
    return text.replace("[", "").replace("]", "").replace("【", "").replace("】", "")

def collapse_spaces(text):
    return " ".join(text.split())

def remove_language_prefix(text):
    text = text.strip()
    return re.sub(
        r'^[\[\(【]?\s*(日本語|英語|English)\s*[\]\)】]?\s*[:：\-]?\s*',
        '',
        text,
        flags=re.IGNORECASE
    ).strip()

def remove_name_prefix(text):
    return re.sub(r'^(リン|りん|あなた|君|きみ)[、,\s]+', '', text).strip()

def normalize_japanese_spacing(text):
    text = re.sub(r'(?<=[ぁ-んァ-ン一-龥ー、。！？])\s+(?=[ぁ-んァ-ン一-龥ー、。！？])', '', text)
    text = re.sub(r'\s*([、。！？])\s*', r'\1', text)
    return text

def normalize_english_text(text, max_len=15):
    text = strip_brackets(text)
    text = text.replace("\n", " ").replace("\r", " ")
    text = collapse_spaces(text).strip(" /")
    text = remove_language_prefix(text)
    if len(text) > max_len:
        text = text[:max_len].rstrip()
    return text or "LUKA life"

def normalize_japanese_text(text, max_len=36):
    text = strip_brackets(text)
    text = text.replace("\n", " ").replace("\r", " ")
    text = collapse_spaces(text)
    text = normalize_japanese_spacing(text)
    text = remove_language_prefix(text)
    text = remove_name_prefix(text)
    text = text.strip(" /")

    if len(text) > max_len:
        text = text[:max_len].rstrip() + "…"

    return text or "なんだか静かで落ち着くね"

def parse_gemini_response(raw_text, fallback_en, fallback_jp):
    if not raw_text:
        return fallback_en, fallback_jp

    raw = raw_text.strip()

    if "/" in raw:
        parts = raw.split("/", 1)
        en = normalize_english_text(parts[0], max_len=15)
        jp = normalize_japanese_text(parts[1], max_len=36)
        return en, jp

    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    if len(lines) >= 2:
        en = normalize_english_text(lines[0], max_len=15)
        jp = normalize_japanese_text(lines[-1], max_len=36)
        return en, jp

    if re.search(r'[ぁ-んァ-ン一-龥]', raw):
        jp = normalize_japanese_text(raw, max_len=36)
        return fallback_en, jp

    en = normalize_english_text(raw, max_len=15)
    return en, fallback_jp

# -------------------------
# Gemini
# -------------------------
def get_gemini_feelings(temp, hum, pressure, lux, dew_point, day_phase, hum_trend, lux_trend):
    status = classify_env(hum)
    emotion = get_emotion(temp, hum, lux, day_phase)
    last_msg = get_last_message()
    memory_context = build_memory_context(hum, lux)

    fallback_en, fallback_jp = get_soft_message(status, lux, day_phase, hum_trend, lux_trend)

    if TEST_MODE:
        return fallback_en, fallback_jp

    if client is None:
        logging.warning("Gemini client unavailable. Using fallback message.")
        return fallback_en, fallback_jp

    env_context = build_env_context(
        temp, hum, pressure, lux, dew_point, day_phase, hum_trend, lux_trend, status
    )

    prompt = (
        SYSTEM_PROMPT
        + f"\n今の観測情報: {env_context}"
        + f"\n今の僕の感覚: {emotion}"
        + f"\n{memory_context}"
    )

    if last_msg:
        prompt += f"\nさっきの僕のひとこと: {last_msg}"

    prompt += (
        "\n自分の感覚をひとこと話して。"
        "必要なら、やんわりした願いをうっすら含めてよい。"
        "ただし、状況を断定したり、相手に指示したりしないこと。"
        "名前は呼ばないこと。"
    )

    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt
        )

        raw_text = (response.text or "").strip()
        logging.info(f"Gemini raw [{MODEL_NAME}]: {raw_text}")

        en, jp = parse_gemini_response(raw_text, fallback_en, fallback_jp)
        return en, jp

    except Exception as e:
        error_detail = repr(e)
        logging.error(f"[{MODEL_NAME}] Gemini Error: {error_detail}")

        if "429" in error_detail or "RESOURCE_EXHAUSTED" in error_detail:
            logging.warning("Quota exceeded. Keeping previous message.")

        return fallback_en, fallback_jp
