from flask import Flask, render_template_string, request, jsonify, redirect
import csv
import os
from datetime import datetime, timedelta
from collections import defaultdict, Counter
from app.plant_utils import build_plant_status

app = Flask(__name__, static_folder="../static", static_url_path="/static")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

STATIC_DIR = os.path.join(BASE_DIR, "static")

def static_file_exists(*parts):
    path = os.path.join(STATIC_DIR, *parts)
    return os.path.exists(path)
DATA_DIR = os.path.join(BASE_DIR, "data")

LOG_FILE = os.path.join(DATA_DIR, "environment_log.csv")
CHAT_LOG = os.path.join(DATA_DIR, "chat_history.csv")
CARE_LOG_FILE = os.path.join(DATA_DIR, "care_log.csv")


def classify_status(hum):
    if hum < 40:
        return "DRY"
    if hum < 65:
        return "GOOD"
    return "WET"


def luka_image(status, lux):
    if status == "DRY":
        return "luka_dry.png"
    if status == "WET":
        return "luka_wet.png"
    if lux < 50:
        return "luka_sleep.png"
    if lux > 500:
        return "luka_happy.png"
    return "luka_good.png"


def safe_get(row, idx, default=""):
    return row[idx] if len(row) > idx else default


def parse_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return default


def parse_timestamp(text):
    try:
        return datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def classify_weather(pressure):
    if pressure >= 1018:
        return "晴れ傾向"
    if pressure >= 1008:
        return "安定"
    return "下り坂傾向"


def translate_day_phase(value):
    phase = (value or "").strip().lower()
    mapping = {
        "night": "夜",
        "midnight": "深夜",
        "morning": "朝",
        "day": "昼",
        "daytime": "昼",
        "evening": "夕方",
        "dawn": "明け方",
        "sunrise": "朝",
        "sunset": "夕方",
    }
    return mapping.get(phase, value or "-")


def translate_trend(value):
    trend = (value or "").strip().lower()
    mapping = {
        "stable": "安定",
        "up": "上昇",
        "down": "下降",
        "rising": "上昇",
        "falling": "下降",
    }
    return mapping.get(trend, value or "-")


def is_night_phase(day_phase):
    phase = (day_phase or "").strip().lower()
    night_words = ["night", "evening", "midnight", "dawn", "夜", "深夜", "夕方"]
    if any(w in phase for w in night_words):
        return True
    if "day" in phase or "昼" in phase or "morning" in phase or "朝" in phase:
        return False
    return False


def get_latest_data():
    if not os.path.exists(LOG_FILE):
        return None
    try:
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        if len(rows) < 2:
            return None
        last = rows[-1]
        temp = parse_float(safe_get(last, 1, "0"))
        hum = parse_float(safe_get(last, 2, "0"))
        pressure = parse_float(safe_get(last, 3, "0"))
        lux = parse_float(safe_get(last, 4, "0"))
        dew_point = parse_float(safe_get(last, 5, "0"))
        day_phase_raw = safe_get(last, 6, "-")
        hum_trend_raw = safe_get(last, 7, "stable")
        lux_trend_raw = safe_get(last, 8, "stable")
        status = classify_status(hum)
        return {
            "time": safe_get(last, 0, "--:--")[11:16],
            "temp": f"{temp:.1f}",
            "hum": f"{hum:.1f}",
            "pressure": f"{pressure:.1f}",
            "lux": f"{lux:.0f}",
            "dew_point": f"{dew_point:.1f}",
            "day_phase": translate_day_phase(day_phase_raw),
            "day_phase_raw": day_phase_raw,
            "hum_trend": translate_trend(hum_trend_raw),
            "lux_trend": translate_trend(lux_trend_raw),
            "status": status,
            "weather": classify_weather(pressure),
            "image_name": luka_image(status, lux),
            "temp_raw": temp,
            "hum_raw": hum,
            "lux_raw": lux,
            "pressure_raw": pressure,
        }
    except Exception:
        return None


def get_latest_chat():
    if not os.path.exists(CHAT_LOG):
        return "まだ観測を始めたばかり。"
    try:
        with open(CHAT_LOG, "r", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        if len(rows) < 2:
            return "環境を観測中..."
        return safe_get(rows[-1], 2, "ログなし")
    except Exception:
        return "ログ読み込みエラー"


def load_environment_rows():
    if not os.path.exists(LOG_FILE):
        return []
    try:
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            rows = list(csv.reader(f))[1:]
        result = []
        for r in rows:
            ts = parse_timestamp(safe_get(r, 0, ""))
            if ts is None:
                continue
            pressure = parse_float(safe_get(r, 3, "0"))
            result.append({
                "dt": ts,
                "temp": parse_float(safe_get(r, 1, "0")),
                "hum": parse_float(safe_get(r, 2, "0")),
                "pressure": pressure,
                "lux": parse_float(safe_get(r, 4, "0")),
                "dew": parse_float(safe_get(r, 5, "0")),
                "weather": classify_weather(pressure),
            })
        return result
    except Exception:
        return []


def average(values):
    return sum(values) / len(values) if values else 0.0


def dominant_weather(rows):
    if not rows:
        return "--"
    count = Counter(r["weather"] for r in rows)
    return count.most_common(1)[0][0]


def make_report(range_mode, temps, hums, luxs, weather):
    if not temps or not hums or not luxs:
        return "まだ十分なデータがないみたい。これから少しずつ、この部屋の流れを覚えていくよ。"
    avg_temp = average(temps)
    avg_hum = average(hums)
    avg_lux = average(luxs)
    if avg_hum < 40:
        hum_text = "乾きが少し強め"
    elif avg_hum < 50:
        hum_text = "やや乾燥寄り"
    elif avg_hum <= 65:
        hum_text = "湿度はおおむね安定"
    else:
        hum_text = "湿度は高め"
    if avg_lux < 50:
        lux_text = "光は控えめ"
    elif avg_lux < 300:
        lux_text = "光はやわらかめ"
    else:
        lux_text = "光はしっかり届いている"
    if avg_temp < 15:
        temp_text = "空気はひんやり"
    elif avg_temp < 24:
        temp_text = "空気は穏やか"
    else:
        temp_text = "空気はやや暖かめ"
    head = "今日の様子を見ると、"
    if range_mode == "week":
        head = "今週を振り返ると、"
    elif range_mode == "month":
        head = "今月の流れを見ると、"
    return f"{head}{temp_text}で、{hum_text}。{lux_text}。気圧から見ると天気は「{weather}」寄りだよ。"


def build_range_data(range_mode):
    rows = load_environment_rows()
    if not rows:
        return {
            "labels": [],
            "temps": [],
            "hums": [],
            "luxs": [],
            "summary": {
                "avg_temp": "--",
                "avg_hum": "--",
                "avg_lux": "--",
                "avg_pressure": "--",
                "weather": "--",
                "label": "データなし",
            },
            "report": "まだ十分なデータがないみたい。",
        }

    now = rows[-1]["dt"]
    if range_mode == "week":
        start_dt = now - timedelta(days=6)
        target = [r for r in rows if r["dt"] >= start_dt]
        grouped = defaultdict(list)
        for r in target:
            grouped[r["dt"].strftime("%m/%d")].append(r)
        labels = list(grouped.keys())
        temps = [round(average([x["temp"] for x in grouped[k]]), 1) for k in labels]
        hums = [round(average([x["hum"] for x in grouped[k]]), 1) for k in labels]
        luxs = [round(average([x["lux"] for x in grouped[k]]), 1) for k in labels]
        target_rows = target
        label_text = "今週の平均"
    elif range_mode == "month":
        start_dt = now - timedelta(days=29)
        target = [r for r in rows if r["dt"] >= start_dt]
        grouped = defaultdict(list)
        for r in target:
            grouped[r["dt"].strftime("%m/%d")].append(r)
        labels = list(grouped.keys())
        temps = [round(average([x["temp"] for x in grouped[k]]), 1) for k in labels]
        hums = [round(average([x["hum"] for x in grouped[k]]), 1) for k in labels]
        luxs = [round(average([x["lux"] for x in grouped[k]]), 1) for k in labels]
        target_rows = target
        label_text = "今月の平均"
    else:
        start_dt = datetime(now.year, now.month, now.day)
        target = [r for r in rows if r["dt"] >= start_dt]
        if not target:
            target = rows[-24:]
        labels = [r["dt"].strftime("%H:%M") for r in target][-24:]
        temps = [round(r["temp"], 1) for r in target][-24:]
        hums = [round(r["hum"], 1) for r in target][-24:]
        luxs = [round(r["lux"], 1) for r in target][-24:]
        target_rows = target
        label_text = "今日の平均"

    pressures = [r["pressure"] for r in target_rows]
    weather = dominant_weather(target_rows)
    summary = {
        "avg_temp": f"{average(temps):.1f}" if temps else "--",
        "avg_hum": f"{average(hums):.1f}" if hums else "--",
        "avg_lux": f"{average(luxs):.0f}" if luxs else "--",
        "avg_pressure": f"{average(pressures):.1f}" if pressures else "--",
        "weather": weather,
        "label": label_text,
    }
    return {
        "labels": labels,
        "temps": temps,
        "hums": hums,
        "luxs": luxs,
        "summary": summary,
        "report": make_report(range_mode, temps, hums, luxs, weather),
    }


def ensure_care_log():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(CARE_LOG_FILE):
        with open(CARE_LOG_FILE, "w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerow(["timestamp", "action"])


def add_care_log(action):
    ensure_care_log()
    with open(CARE_LOG_FILE, "a", encoding="utf-8", newline="") as f:
        csv.writer(f).writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), action])


def get_recent_care_logs(limit=12):
    ensure_care_log()
    try:
        with open(CARE_LOG_FILE, "r", encoding="utf-8") as f:
            rows = list(csv.reader(f))[1:]
        rows = rows[-limit:][::-1]
        action_map = {"watering": "水やり", "misting": "霧吹き"}
        result = []
        for r in rows:
            ts = safe_get(r, 0, "")
            action = action_map.get(safe_get(r, 1, ""), safe_get(r, 1, ""))
            result.append({"time": ts[5:16].replace("-", "/") if ts else "--", "action": action})
        return result
    except Exception:
        return []


DASHBOARD_TEMPLATE = """
<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>LUKA</title>
<meta http-equiv="refresh" content="30">
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<style>
:root{--green:#4CAF50;--warn:#b8891f;--goodbg:#eef7ef;--warnbg:#fff4e5;}
body{font-family:sans-serif;background:#f3f7f3;margin:0;padding:20px;}
a{text-decoration:none;color:inherit;}
.header{text-align:center;margin-bottom:20px;}
.status{font-weight:bold;font-size:2rem;}
.updated{font-size:0.8rem;color:#888;}
.card{background:white;border-radius:18px;padding:20px;margin-bottom:15px;box-shadow:0 4px 12px rgba(0,0,0,0.05);}
.main-action{margin:14px 0 4px;}
.main-action-btn{display:flex;justify-content:space-between;align-items:center;padding:16px 18px;border-radius:18px;background:#e8f5e9;color:#2e7d32;font-weight:bold;text-decoration:none;box-shadow:0 2px 8px rgba(0,0,0,0.05);}
.main-action-btn .arrow{color:#7aa67d;font-size:1.2rem;}
.stats,.substats{display:grid;grid-template-columns:1fr 1fr 1fr;text-align:center;}
.substats{margin-top:15px;}
.label{font-size:0.7rem;color:#888;}
.value{font-size:1.2rem;font-weight:bold;color:var(--green);}
.subvalue{font-size:0.9rem;font-weight:bold;}
.chat{background:#f9fff9;border-left:4px solid var(--green);}
.chat-wrap{display:flex;align-items:flex-start;gap:8px;}
.chat-avatar img{width:140px;display:block;margin:-6px -6px -6px -10px;filter:drop-shadow(0 6px 12px rgba(0,0,0,0.1));}
.chat-body{flex:1;padding:12px;background:white;border-radius:14px;box-shadow:0 4px 10px rgba(0,0,0,0.06);line-height:1.6;position:relative;}
.chat-body::before{content:"";position:absolute;left:-8px;top:20px;border-top:8px solid transparent;border-bottom:8px solid transparent;border-right:10px solid white;}
.section-title{font-size:0.95rem;margin-bottom:12px;color:#555;font-weight:bold;}
.plant-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;}
.plant-item{position:relative;border-radius:14px;padding:12px;min-height:170px;}
.plant-item.good{background:var(--goodbg);}
.plant-item.warn{background:var(--warnbg);}
.plant-thumb-wrap{position:relative;width:100%;height:92px;border-radius:10px;overflow:hidden;margin-bottom:8px;background:#f1f1f1;}
.plant-photo{width:100%;height:100%;object-fit:cover;display:block;}
.plant-character{
  position:absolute;
  right:18px;
  top:118px;
  width:52px;
  height:52px;
  object-fit:contain;
  z-index:10;
  filter: drop-shadow(0 4px 8px rgba(0,0,0,0.22));
}
.plant-name{font-weight:bold;font-size:0.9rem;}
.plant-subname{font-size:0.7rem;color:#888;margin-top:2px;line-height:1.3;}
.plant-status{font-size:0.8rem;font-weight:bold;margin-top:4px;}
.plant-status.good{color:var(--green);}
.plant-status.warn{color:var(--warn);}
.plant-message{font-size:0.75rem;color:#666;margin-top:4px;}
.tabs{display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;}
.tab{display:block;text-align:center;padding:10px 0;border-radius:12px;background:#f1f3f1;color:#666;text-decoration:none;font-weight:bold;cursor:pointer;border:none;font-size:1rem;}
.tab.active{background:#4CAF50;color:white;}
.summary-grid{display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px;text-align:center;}
.summary-item{background:#f8faf8;border-radius:12px;padding:10px 6px;}
.summary-value{font-size:1rem;font-weight:bold;color:#333;}
.summary-label{font-size:0.72rem;color:#777;margin-top:2px;}
.report-card{background:#f9fff9;border-left:4px solid #4CAF50;}
.report-text{line-height:1.8;color:#444;}
.chart-title{font-size:0.95rem;margin-bottom:10px;color:#555;}
canvas{width:100% !important;max-height:220px;}

.hour-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 12px;
}
.hour-card {
  background: #f7faf7;
  border-radius: 16px;
  padding: 12px;
}
.hour-card.muted {
  opacity: 0.5;
}
.hour-title {
  font-weight: bold;
  color: #2f6f35;
  margin-bottom: 6px;
}
.hour-row {
  font-size: 0.9rem;
}
.hour-sub {
  font-size: 0.8rem;
  color: #777;
  margin-bottom: 4px;
}
.hour-row.muted {
  color: #999;
}

</style>
</head>
<body>
<div class="header">
  <h2>🌿 LUKA</h2>
  <div class="status">{{ latest.status }}</div>
  <div class="updated">updated {{ latest.time }}</div>
<div class="main-action"><a href="/care" class="main-action-btn"><span>お 世 話 記録 を 見 る </span><span class="arrow">›</span></a></div>
<div class="main-action"><a href="/analysis" class="main-action-btn"><span>分析ページを見る</span><span class="arrow">›</span></a></div>
</div>
<div class="card">
  <div class="stats">
    <div><div class="label">温度</div><div class="value">{{ latest.temp }}°C</div></div>
    <div><div class="label">湿度</div><div class="value">{{ latest.hum }}%</div></div>
    <div><div class="label">照度</div><div class="value">{{ latest.lux }} lx</div></div>
  </div>
  <div class="substats">
    <div><div class="label">天気</div><div class="subvalue">{{ latest.weather }}</div></div>
    <div><div class="label">気圧</div><div class="subvalue">{{ latest.pressure }} hPa</div></div>
    <div><div class="label">露点</div><div class="subvalue">{{ latest.dew_point }}°C</div></div>
  </div>
  <div class="substats">
    <div><div class="label">時間帯</div><div class="subvalue">{{ latest.day_phase }}</div></div>
    <div><div class="label">湿度傾向</div><div class="subvalue">{{ latest.hum_trend }}</div></div>
    <div><div class="label">照度傾向</div><div class="subvalue">{{ latest.lux_trend }}</div></div>
  </div>
</div>
<div class="card chat">
  <div class="chat-wrap">
    <div class="chat-avatar"><img src="/static/{{ latest.image_name }}" alt="LUKA"></div>
    <div class="chat-body">{{ chat_text }}</div>
  </div>
</div>
<div class="main-action"><a href="/care" class="main-action-btn"><span>お世話記録を見る</span><span class="arrow">›</span></a></div>
<div class="card">
  <div class="section-title">植物コンディション</div>
  <div class="plant-grid">
    {% for p in plants %}
    <div class="plant-item {% if p.status == '良好' %}good{% else %}warn{% endif %}">
      <div class="plant-thumb-wrap">
        <img class="plant-photo" src="/static/plants/{{ p.photo if p.photo_exists else p.image }}" alt="{{ p.nickname }}">
      </div>
      {% if p.photo_exists and p.character_exists %}
      <img class="plant-character" src="/static/plants/{{ p.character }}" alt="{{ p.nickname }} character">
      {% endif %}
      <div class="plant-name">{{ p.nickname }}</div>
      <div class="plant-subname">{{ p.name }}</div>
      <div class="plant-status {% if p.status == '良好' %}good{% else %}warn{% endif %}">{% if p.status == '良好' %}✅ 良好{% else %}⚠ 注意{% endif %}</div>
      <div class="plant-message">{{ p.message }}</div>
    </div>
    {% endfor %}
  </div>
</div>
<div class="card">
  <div class="tabs">
    <button class="tab active" data-range="day" onclick="changeRange('day')">日</button>
    <button class="tab" data-range="week" onclick="changeRange('week')">週</button>
    <button class="tab" data-range="month" onclick="changeRange('month')">月</button>
  </div>
</div>
<div class="card">
  <div class="section-title" id="summary-title">{{ summary.label }}</div>
  <div class="summary-grid">
    <div class="summary-item"><div class="summary-value" id="avg-temp">{{ summary.avg_temp }}°C</div><div class="summary-label">平均温度</div></div>
    <div class="summary-item"><div class="summary-value" id="avg-hum">{{ summary.avg_hum }}%</div><div class="summary-label">平均湿度</div></div>
    <div class="summary-item"><div class="summary-value" id="avg-lux">{{ summary.avg_lux }} lx</div><div class="summary-label">平均照度</div></div>
    <div class="summary-item"><div class="summary-value" id="avg-pressure">{{ summary.avg_pressure }} hPa</div><div class="summary-label">平均気圧</div></div>
    <div class="summary-item"><div class="summary-value" id="summary-weather">{{ summary.weather }}</div><div class="summary-label">空模様</div></div>
    <div class="summary-item"><div class="summary-value" id="range-label">DAY</div><div class="summary-label">表示範囲</div></div>
  </div>
</div>
<div class="card report-card">
  <div class="section-title">LUKAレポート</div>
  <div class="report-text" id="report-text">{{ report }}</div>
</div>
<div class="card"><div class="chart-title">Air Trend (Temp / Hum)</div><canvas id="airChart"></canvas></div>
<div class="card"><div class="chart-title">Light Trend (Lux)</div><canvas id="luxChart"></canvas></div>
<script>
const initialLabels = {{ labels|tojson }};
const initialTemps = {{ temps|tojson }};
const initialHums = {{ hums|tojson }};
const initialLuxs = {{ luxs|tojson }};
const airChart = new Chart(document.getElementById("airChart"), {type:"line",data:{labels:initialLabels,datasets:[{label:"Temp",data:initialTemps,borderColor:"#e67e22",tension:0.3},{label:"Hum",data:initialHums,borderColor:"#3498db",tension:0.3}]},options:{responsive:true,maintainAspectRatio:false}});
const luxChart = new Chart(document.getElementById("luxChart"), {type:"line",data:{labels:initialLabels,datasets:[{label:"Lux",data:initialLuxs,borderColor:"#f1c40f",tension:0.3}]},options:{responsive:true,maintainAspectRatio:false}});
function setActiveTab(mode){document.querySelectorAll('.tab').forEach(btn=>{btn.classList.remove('active');if(btn.dataset.range===mode){btn.classList.add('active');}});}
function updateSummary(summary, mode){document.getElementById('summary-title').textContent = summary.label;document.getElementById('avg-temp').textContent = summary.avg_temp + '°C';document.getElementById('avg-hum').textContent = summary.avg_hum + '%';document.getElementById('avg-lux').textContent = summary.avg_lux + ' lx';document.getElementById('avg-pressure').textContent = summary.avg_pressure + ' hPa';document.getElementById('summary-weather').textContent = summary.weather;document.getElementById('range-label').textContent = mode.toUpperCase();}
function updateReport(report){document.getElementById('report-text').textContent = report;}
function updateCharts(data){airChart.data.labels=data.labels;airChart.data.datasets[0].data=data.temps;airChart.data.datasets[1].data=data.hums;airChart.update();luxChart.data.labels=data.labels;luxChart.data.datasets[0].data=data.luxs;luxChart.update();}
async function changeRange(mode){const res=await fetch(`/api/range?range=${mode}`);const data=await res.json();updateSummary(data.summary,data.range_mode);updateReport(data.report);updateCharts(data);setActiveTab(data.range_mode);}
</script>
</body>
</html>
"""

CARE_TEMPLATE = """
<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>LUKA Care</title>
<meta http-equiv="refresh" content="30">
<style>
body{font-family:sans-serif;background:#f3f7f3;margin:0;padding:20px;}
a{text-decoration:none;color:inherit;}
.card{background:white;border-radius:18px;padding:20px;margin-bottom:15px;box-shadow:0 4px 12px rgba(0,0,0,0.05);}
.header{text-align:center;margin-bottom:20px;}
.back-link{display:inline-flex;align-items:center;gap:6px;color:#666;font-size:0.9rem;margin-bottom:12px;}
.title{font-weight:bold;font-size:1.8rem;}
.subtitle{font-size:0.82rem;color:#888;margin-top:6px;}
.care-buttons{display:grid;grid-template-columns:1fr 1fr;gap:12px;}
.care-btn{width:100%;border:none;border-radius:16px;padding:16px 0;font-size:1rem;font-weight:bold;background:#eef7ef;color:#2f6f35;box-shadow:0 4px 10px rgba(0,0,0,0.05);}
.care-btn.secondary{background:#eef4fb;color:#35608c;}
.care-btn.danger{background:#fff1f1;color:#c34a4a;margin-top:12px;}
.care-status{margin-top:12px;font-size:0.85rem;color:#666;min-height:1.2em;}
.section-title{font-size:0.95rem;margin-bottom:12px;color:#555;font-weight:bold;}
.care-log-list{display:flex;flex-direction:column;gap:8px;}
.care-log-item{display:flex;justify-content:space-between;align-items:center;background:#f8faf8;border-radius:12px;padding:10px 12px;}
.care-log-time{font-size:0.72rem;color:#888;}
.care-log-action{font-weight:bold;color:#333;}

.hour-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 12px;
}
.hour-card {
  background: #f7faf7;
  border-radius: 16px;
  padding: 12px;
}
.hour-card.muted {
  opacity: 0.5;
}
.hour-title {
  font-weight: bold;
  color: #2f6f35;
  margin-bottom: 6px;
}
.hour-row {
  font-size: 0.9rem;
}
.hour-sub {
  font-size: 0.8rem;
  color: #777;
  margin-bottom: 4px;
}
.hour-row.muted {
  color: #999;
}

</style>
</head>
<body>
<div class="header">
  <a class="back-link" href="/">‹ ダッシュボードへ戻る</a>
  <div class="title">お世話記録</div>
  <div class="subtitle">記録と履歴だけをまとめたページ</div>
</div>
<div class="card">
  <div class="section-title">記録する</div>
  <div class="care-buttons">
    <button class="care-btn" onclick="sendCare('watering')">💧 水やり</button>
    <button class="care-btn secondary" onclick="sendCare('misting')">🌫 霧吹き</button>
  </div>
  <div class="care-status" id="care-status">記録するとここに結果が出るよ。</div>
  <form method="POST" action="/care/delete"><button class="care-btn danger" type="submit">🗑 最後の記録を削除</button></form>
</div>
<div class="card">
  <div class="section-title">最近のお世話</div>
  <div class="care-log-list" id="care-log-list">
    {% if care_logs|length == 0 %}
    <div class="care-log-item"><span class="care-log-time">--/-- --:--</span><span class="care-log-action">まだ記録はないよ</span></div>
    {% else %}
    {% for log in care_logs %}
    <div class="care-log-item"><span class="care-log-time">{{ log.time }}</span><span class="care-log-action">{{ log.action }}</span></div>
    {% endfor %}
    {% endif %}
  </div>
</div>
<script>
function renderCareLogs(logs){const el=document.getElementById('care-log-list');if(!logs||logs.length===0){el.innerHTML='<div class="care-log-item"><span class="care-log-time">--/-- --:--</span><span class="care-log-action">まだ記録はないよ</span></div>';return;}el.innerHTML=logs.map(log=>`<div class="care-log-item"><span class="care-log-time">${log.time}</span><span class="care-log-action">${log.action}</span></div>`).join('');}
async function sendCare(action){const res=await fetch('/api/care',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action})});const data=await res.json();if(data.ok){document.getElementById('care-status').textContent='記録したよ。';renderCareLogs(data.logs);}else{document.getElementById('care-status').textContent='記録に失敗したみたい。';}}
</script>
</body>
</html>
"""


@app.route("/")
def index():
    latest = get_latest_data() or {
        "temp": "--", "hum": "--", "pressure": "--", "lux": "--", "dew_point": "--",
        "day_phase": "-", "hum_trend": "安定", "lux_trend": "安定", "status": "---",
        "weather": "--", "image_name": "luka_good.png", "time": "--:--",
        "temp_raw": 0.0, "hum_raw": 0.0, "lux_raw": 0.0, "pressure_raw": 0.0,
    }
    chat_text = get_latest_chat()
    env = {"humidity": latest["hum_raw"], "lux": latest["lux_raw"]}
    plants = build_plant_status(env)
    for p in plants:
        p["photo_exists"] = bool(p.get("photo")) and static_file_exists("plants", p["photo"])
        p["character_exists"] = bool(p.get("character")) and static_file_exists("plants", p["character"])
    if is_night_phase(latest.get("day_phase_raw", "")):
        for p in plants:
            if getattr(p, 'get', None):
                if "光量" in p.get("message", ""):
                    p["status"] = "良好"
                    p["message"] = "夜は光量を判定しないよ"
    range_data = build_range_data("day")
    return render_template_string(
        DASHBOARD_TEMPLATE,
        latest=latest,
        chat_text=chat_text,
        plants=plants,
        labels=range_data["labels"],
        temps=range_data["temps"],
        hums=range_data["hums"],
        luxs=range_data["luxs"],
        summary=range_data["summary"],
        report=range_data["report"],
    )


@app.route("/care")
def care_page():
    return render_template_string(CARE_TEMPLATE, care_logs=get_recent_care_logs())


@app.route("/api/care", methods=["POST"])
def api_care():
    data = request.get_json(silent=True) or {}
    action = data.get("action", "")
    if action not in ["watering", "misting"]:
        return jsonify({"ok": False, "message": "invalid action"}), 400
    add_care_log(action)
    return jsonify({"ok": True, "logs": get_recent_care_logs()})


@app.route("/api/range")
def api_range():
    range_mode = request.args.get("range", "day")
    if range_mode not in ["day", "week", "month"]:
        range_mode = "day"
    range_data = build_range_data(range_mode)
    return jsonify({
        "range_mode": range_mode,
        "labels": range_data["labels"],
        "temps": range_data["temps"],
        "hums": range_data["hums"],
        "luxs": range_data["luxs"],
        "summary": range_data["summary"],
        "report": range_data["report"],
    })


@app.route("/care/delete", methods=["POST"])
def delete_care_page():
    ensure_care_log()
    with open(CARE_LOG_FILE, "r", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    if len(rows) > 1:
        rows = rows[:-1]
        with open(CARE_LOG_FILE, "w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows(rows)
    return redirect("/care")



@app.route("/analysis")
def analysis_page():
    import csv
    import os
    from collections import defaultdict
    from datetime import datetime

    LOG_FILE = "/home/pi/usneoides_project/data/environment_log.csv"

    hourly = defaultdict(lambda: {"humidity": [], "lux": []})
    all_humidity = []
    all_lux = []
    observed_dates = set()

    def safe_float(v):
        try:
            if v is None:
                return None
            s = str(v).strip()
            if s == "":
                return None
            return float(s)
        except:
            return None

    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    ts = row.get("Timestamp")
                    if not ts:
                        continue

                    dt = datetime.fromisoformat(ts)
                    hour = dt.hour
                    observed_dates.add(dt.date().isoformat())

                    humidity = safe_float(row.get("Humidity(%)"))
                    lux = safe_float(row.get("Lux"))

                    if humidity is not None:
                        hourly[hour]["humidity"].append(humidity)
                        all_humidity.append(humidity)

                    if lux is not None and lux <= 5000:
                        hourly[hour]["lux"].append(lux)
                        all_lux.append(lux)

                except:
                    continue

    cards_html = ""
    for h in range(24):
        data = hourly[h]

        if data["humidity"]:
            avg_h = sum(data["humidity"]) / len(data["humidity"])
            min_h = min(data["humidity"])
            max_h = max(data["humidity"])

            if data["lux"]:
                avg_l = sum(data["lux"]) / len(data["lux"])
                min_l = min(data["lux"])
                max_l = max(data["lux"])

                cards_html += f"""
<div class="hour-card">
  <div class="hour-title">{h:02d}時</div>
  <div class="hour-row">湿度 平均: {avg_h:.1f}%</div>
  <div class="hour-sub">範囲: {min_h:.1f}〜{max_h:.1f}</div>
  <div class="hour-row">照度 平均: {avg_l:.1f} lx</div>
  <div class="hour-sub">範囲: {min_l:.1f}〜{max_l:.1f}</div>
</div>
"""
            else:
                cards_html += f"""
<div class="hour-card">
  <div class="hour-title">{h:02d}時</div>
  <div class="hour-row">湿度 平均: {avg_h:.1f}%</div>
  <div class="hour-sub">範囲: {min_h:.1f}〜{max_h:.1f}</div>
  <div class="hour-row muted">照度データなし</div>
</div>
"""
        else:
            cards_html += f"""
<div class="hour-card muted">
  <div class="hour-title">{h:02d}時</div>
  <div class="hour-row">データなし</div>
</div>
"""

    record_count = len(all_humidity)
    observed_day_count = len(observed_dates)
    avg_h_all = f"{(sum(all_humidity) / len(all_humidity)):.1f}%" if all_humidity else "-"
    avg_l_all = f"{(sum(all_lux) / len(all_lux)):.1f} lx" if all_lux else "-"

    return f"""
    <!DOCTYPE html>
    <html lang="ja">
    <head>
      <meta charset="UTF-8">
      <meta name="viewport" content="width=device-width, initial-scale=1.0">
      <title>分析ページ</title>
      <style>
        body {{
          font-family: sans-serif;
          background: #f3f7f3;
          margin: 0;
          padding: 20px;
          color: #333;
        }}
        .page {{
          max-width: 920px;
          margin: 0 auto;
        }}
        .header {{
          text-align: center;
          margin-bottom: 18px;
        }}
        .title {{
          font-size: 2rem;
          font-weight: bold;
          color: #2f6f35;
          margin-bottom: 6px;
        }}
        .subtitle {{
          color: #777;
          font-size: 0.95rem;
        }}
        .card {{
          background: white;
          border-radius: 22px;
          padding: 18px;
          margin-bottom: 16px;
          box-shadow: 0 4px 14px rgba(0,0,0,0.05);
        }}
        .section-title {{
          font-size: 1.1rem;
          font-weight: bold;
          color: #2f6f35;
          margin-bottom: 12px;
        }}
        .summary-grid {{
          display: grid;
          grid-template-columns: repeat(2, 1fr);
          gap: 12px;
        }}
        .summary-item {{
          background: #f7faf7;
          border-radius: 18px;
          padding: 16px;
          text-align: center;
        }}
        .summary-label {{
          font-size: 0.82rem;
          color: #777;
          margin-bottom: 6px;
        }}
        .summary-value {{
          font-size: 1.6rem;
          font-weight: bold;
          color: #2f6f35;
        }}
        .nav-grid {{
          display: grid;
          grid-template-columns: 1fr;
          gap: 12px;
        }}
        .nav-item {{
          display: block;
          text-decoration: none;
          background: #e8f5e9;
          color: #2f6f35;
          border-radius: 18px;
          padding: 16px 18px;
          font-weight: bold;
        }}
        .nav-item.muted {{
          background: #f4f6f4;
          color: #8a8a8a;
        }}
        .nav-label {{
          display: block;
          font-size: 1rem;
          margin-bottom: 4px;
        }}
        .nav-desc {{
          display: block;
          font-size: 0.82rem;
          font-weight: normal;
          color: #666;
        }}
        .hour-grid {{
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
          gap: 12px;
        }}
        .hour-card {{
          background: #f7faf7;
          border-radius: 16px;
          padding: 12px;
        }}
        .hour-card.muted {{
          opacity: 0.5;
        }}
        .hour-title {{
          font-weight: bold;
          color: #2f6f35;
          margin-bottom: 6px;
        }}
        .hour-row {{
          font-size: 0.9rem;
        }}
        .hour-sub {{
          font-size: 0.8rem;
          color: #777;
          margin-bottom: 4px;
        }}
        .hour-row.muted {{
          color: #999;
        }}
        .back {{
          display: inline-block;
          margin-top: 8px;
          color: #2f6f35;
          text-decoration: none;
          font-weight: bold;
        }}
      </style>
    </head>
    <body>
      <div class="page">
        <div class="header">
          <div class="title">分析ページ</div>
          <div class="subtitle">LUKAの観測データを、通常の傾向とズレの両方から見ていくページ</div>
        </div>

        <div class="card">
          <div class="section-title">サマリー</div>
          <div class="summary-grid">
            <div class="summary-item">
              <div class="summary-label">観測日数</div>
              <div class="summary-value">{observed_day_count}</div>
            </div>
            <div class="summary-item">
              <div class="summary-label">総ログ数</div>
              <div class="summary-value">{record_count}</div>
            </div>
            <div class="summary-item">
              <div class="summary-label">平均湿度</div>
              <div class="summary-value">{avg_h_all}</div>
            </div>
            <div class="summary-item">
              <div class="summary-label">平均照度</div>
              <div class="summary-value">{avg_l_all}</div>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="section-title">分析メニュー</div>
          <div class="nav-grid">
            <a class="nav-item" href="#hourly">
              <span class="nav-label">時間帯統計</span>
              <span class="nav-desc">1時間ごとの平均・最小・最大を確認</span>
            </a>
            <a class="nav-item" href="/anomaly">
              <span class="nav-label">異常検知</span>
              <span class="nav-desc">普段とズレが大きい日を一覧で確認</span>
            </a>
            <div class="nav-item muted">
              <span class="nav-label">グラフ</span>
              <span class="nav-desc">あとで追加予定</span>
            </div>
            <div class="nav-item muted">
              <span class="nav-label">コメント</span>
              <span class="nav-desc">あとで追加予定</span>
            </div>
            <div class="nav-item muted">
              <span class="nav-label">週間比較</span>
              <span class="nav-desc">あとで追加予定</span>
            </div>
          </div>
        </div>

        <div class="card" id="hourly">
          <div class="section-title">時間帯統計</div>
          <div class="hour-grid">
            {cards_html}
          </div>
        </div>

        <a class="back" href="/">← ダッシュボードへ戻る</a>
      </div>
    </body>
    </html>
    """

@app.route("/anomaly")
def anomaly_page():
    import csv
    import math
    from collections import defaultdict
    from flask import request

    log_file = "/home/pi/usneoides_project/data/environment_log.csv"
    data = defaultdict(lambda: {"hum": [], "lux": []})

    period = request.args.get("period", "7")
    valid_periods = {"all", "7", "14", "30"}
    if period not in valid_periods:
        period = "7"

    def safe_float(v):
        try:
            if v is None:
                return None
            s = str(v).strip()
            if s == "":
                return None
            return float(s)
        except:
            return None

    try:
        with open(log_file, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                ts = row.get("Timestamp", "")
                if not ts:
                    continue

                date = ts.split(" ")[0]
                hum = safe_float(row.get("Humidity(%)"))
                lux = safe_float(row.get("Lux"))

                if hum is None or lux is None:
                    continue

                if lux > 5000:
                    continue

                data[date]["hum"].append(hum)
                data[date]["lux"].append(lux)

    except Exception as e:
        return f"<h2>データ読み込み失敗: {e}</h2>"

    daily = []
    for d, v in data.items():
        if not v["hum"] or not v["lux"]:
            continue

        hum_avg = sum(v["hum"]) / len(v["hum"])
        lux_avg = sum(v["lux"]) / len(v["lux"])
        daily.append((d, hum_avg, lux_avg))

    if not daily:
        return "<h2>データ不足</h2><p><a href='/analysis'>分析ページへ戻る</a></p>"

    daily.sort(key=lambda x: x[0])

    if period != "all":
        days = int(period)
        daily = daily[-days:]

    hum_mean = sum(x[1] for x in daily) / len(daily)
    lux_mean = sum(x[2] for x in daily) / len(daily)

    hum_std = math.sqrt(sum((x[1] - hum_mean) ** 2 for x in daily) / len(daily)) or 1.0
    lux_std = math.sqrt(sum((x[2] - lux_mean) ** 2 for x in daily) / len(daily)) or 1.0

    result = []
    for d, h, l in daily:
        hum_z = abs(h - hum_mean) / hum_std
        lux_z = abs(l - lux_mean) / lux_std
        score = hum_z + lux_z

        comment_parts = []
        if h > hum_mean + hum_std:
            comment_parts.append("湿度高め")
        elif h < hum_mean - hum_std:
            comment_parts.append("湿度低め")

        if l > lux_mean + lux_std:
            comment_parts.append("明るめ")
        elif l < lux_mean - lux_std:
            comment_parts.append("暗め")

        comment = " / ".join(comment_parts) if comment_parts else "平均に近い"
        result.append((d, score, h, l, comment))

    result.sort(key=lambda x: x[1], reverse=True)

    rows_html = ""
    for i, item in enumerate(result[:10], start=1):
        d, s, h, l, comment = item

        row_class = ""
        if i == 1:
            row_class = "top1"
        elif i == 2:
            row_class = "top2"
        elif i == 3:
            row_class = "top3"

        rows_html += f"""
        <tr class="{row_class}">
          <td>{d}</td>
          <td>{s:.2f}</td>
          <td>{h:.1f}%</td>
          <td>{l:.1f} lx</td>
          <td>{comment}</td>
        </tr>
        """

    def period_btn(label, value):
        cls = "period-btn active" if period == value else "period-btn"
        return f'<a class="{cls}" href="/anomaly?period={value}">{label}</a>'

    period_label = {
        "all": "全期間",
        "7": "直近7日",
        "14": "直近14日",
        "30": "直近30日",
    }[period]

    period_buttons = (
        period_btn("全期間", "all") +
        period_btn("7日", "7") +
        period_btn("14日", "14") +
        period_btn("30日", "30")
    )

    return f"""
    <!DOCTYPE html>
    <html lang="ja">
    <head>
      <meta charset="UTF-8">
      <meta name="viewport" content="width=device-width, initial-scale=1.0">
      <title>異常検知ページ</title>
      <style>
        body {{
          font-family: sans-serif;
          background: #f3f7f3;
          margin: 0;
          padding: 20px;
          color: #333;
        }}
        .page {{
          max-width: 920px;
          margin: 0 auto;
        }}
        .header {{
          text-align: center;
          margin-bottom: 18px;
        }}
        .title {{
          font-size: 2rem;
          font-weight: bold;
          color: #2f6f35;
          margin-bottom: 6px;
        }}
        .subtitle {{
          color: #777;
          font-size: 0.95rem;
        }}
        .card {{
          background: white;
          border-radius: 22px;
          padding: 18px;
          margin-bottom: 16px;
          box-shadow: 0 4px 14px rgba(0,0,0,0.05);
        }}
        .section-title {{
          font-size: 1.1rem;
          font-weight: bold;
          color: #2f6f35;
          margin-bottom: 12px;
        }}
        .period-wrap {{
          display: flex;
          gap: 8px;
          flex-wrap: wrap;
          margin-bottom: 8px;
        }}
        .period-btn {{
          display: inline-block;
          text-decoration: none;
          padding: 8px 14px;
          border-radius: 999px;
          background: #f4f6f4;
          color: #666;
          font-weight: bold;
          font-size: 0.9rem;
        }}
        .period-btn.active {{
          background: #e8f5e9;
          color: #2f6f35;
        }}
        .period-note {{
          color: #777;
          font-size: 0.9rem;
          margin-bottom: 4px;
        }}
        .table-wrap {{
          overflow-x: auto;
        }}
        table {{
          width: 100%;
          border-collapse: collapse;
          background: white;
          font-size: 0.92rem;
        }}
        th, td {{
          border-bottom: 1px solid #e6e6e6;
          padding: 10px 8px;
          text-align: left;
          white-space: nowrap;
        }}
        th {{
          background: #f7faf7;
          color: #555;
        }}
        tr.top1 {{
          background: #ffe5e5;
        }}
        tr.top2 {{
          background: #fff1df;
        }}
        tr.top3 {{
          background: #fff8d9;
        }}
        .back {{
          display: inline-block;
          margin-top: 8px;
          color: #2f6f35;
          text-decoration: none;
          font-weight: bold;
          margin-right: 14px;
        }}
      </style>
    </head>
    <body>
      <div class="page">
        <div class="header">
          <div class="title">異常検知</div>
          <div class="subtitle">普段の傾向からズレが大きい日を見つけるページ</div>
        </div>

        <div class="card">
          <div class="section-title">基準期間</div>
          <div class="period-wrap">
            {period_buttons}
          </div>
          <div class="period-note">現在の基準: {period_label}</div>
        </div>

        <div class="card">
          <div class="section-title">ズレが大きい日 上位10件</div>
          <div class="table-wrap">
            <table>
              <tr>
                <th>日付</th>
                <th>スコア</th>
                <th>湿度</th>
                <th>照度</th>
                <th>コメント</th>
              </tr>
              {rows_html}
            </table>
          </div>
        </div>

        <a class="back" href="/analysis">← 分析ページへ戻る</a>
        <a class="back" href="/">← ダッシュボードへ戻る</a>
      </div>
    </body>
    </html>
    """


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)


