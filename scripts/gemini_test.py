from google import genai
import os

# APIキーをここに貼り付け
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")

client = genai.Client(api_key=GOOGLE_API_KEY)

def get_plant_feeling(temp, hum):
    prompt = f"""
    あなたは「ウスネオイデス（エアプランツ）」という植物です。
    現在の環境は、温度 {temp}度、湿度 {hum}% です。
    
    この状況でのあなたの気分を、以下の条件で教えてください：
    - 20文字以内の日本語
    - 植物らしい視点（光、水、風が欲しいなど）
    - ちょっと性格がある感じ（例：お水が足りなくてカサカサだよ、など）
    """
    
    try:
                # モデル名を 'gemini-1.5-flash' でも '2.0' でもなく、
        # 自動割り当ての 'gemini-flash-latest' にします
        response = client.models.generate_content(
            model='gemini-flash-latest',
            contents=prompt
        )
        return response.text.strip()
    except Exception as e:
        return f"エラーが発生しました: {e}"

# テスト実行
temp_now = 22.8
hum_now = 38.2
print(f"【センサー値】温: {temp_now} / 湿: {hum_now}")
print(f"【ウスネの気持ち】: {get_plant_feeling(temp_now, hum_now)}")
