import json
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
PLANTS_FILE = BASE_DIR / "data" / "plants.json"

def normalize_text(value):
    if value is None:
        return ""
    text = str(value)
    text = text.replace("\r", "").replace("\n", "")
    text = re.sub(r"\s+", "", text)
    return text.strip()

def load_plants():
    with open(PLANTS_FILE, "r", encoding="utf-8") as f:
        plants = json.load(f)

    normalized = []
    for plant in plants:
        normalized.append({
            "id": normalize_text(plant.get("id", "")),
            "name": normalize_text(plant.get("name", "")),
            "nickname": normalize_text(plant.get("nickname", "")),
            "humidity": plant.get("humidity", {"min": 0, "max": 100}),
            "lux": plant.get("lux", {"min": 0, "max": 99999}),
            "priority": normalize_text(plant.get("priority", "medium")) or "medium",
            "image": normalize_text(plant.get("image", "")),
            "photo": normalize_text(plant.get("photo", "")),
            "character": normalize_text(plant.get("character", "")),
        })

    return normalized

def evaluate_plant(env, plant):
    hum = env.get("humidity")
    lux = env.get("lux")

    hum_min = plant["humidity"]["min"]
    hum_max = plant["humidity"]["max"]
    lux_min = plant["lux"]["min"]
    lux_max = plant["lux"]["max"]

    if hum is not None:
        if hum < hum_min:
            return "注意", "湿度が少し低め"
        if hum > hum_max:
            return "注意", "湿度がやや高め"

    if lux is not None:
        if lux < lux_min:
            return "注意", "光量が少なめ"
        if lux > lux_max:
            return "注意", "光がやや強め"

    return "良好", "環境はおおむね適正"

def build_plant_status(env):
    plants = load_plants()
    results = []

    for plant in plants:
        status, message = evaluate_plant(env, plant)
        results.append({
            "id": plant["id"],
            "name": plant["name"],
            "nickname": plant["nickname"],
            "status": status,
            "message": message,
            "priority": plant["priority"],
            "image": plant["image"],
            "photo": plant.get("photo"),
            "character": plant.get("character"),
        })

    priority_order = {"high": 0, "medium": 1, "low": 2}
    results.sort(key=lambda x: priority_order.get(x["priority"], 1))

    return results
