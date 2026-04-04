# 🌿 LUKA - Plant Environment Monitor

Raspberry Pi 上で動作する、植物環境モニタリング + AI連携システム。  
センサーで取得した環境データをもとに、状態判定・可視化・記録・AIコメント生成を行う。

当初はウスネオイデス（スパニッシュモス）を対象として設計したが、  
現在は複数植物への拡張を前提とした構成になっている。

---

## 🧱 構成

- Raspberry Pi 3
- BME280（温度・湿度・気圧）
- BH1750（照度）
- OLED（128x64）
- Flask（Webダッシュボード）
- Gemini API（AIコメント生成）
- systemd（常駐起動）

---

## 📁 ディレクトリ構成

```
usneoides_project/
├── app/               # アプリ本体
│   ├── monitor_main.py    # メインループ
│   ├── sensors.py         # センサー読み取り
│   ├── state_logic.py     # 状態・時間帯判定
│   ├── oled_ui.py         # OLED表示
│   ├── ai_logic.py        # AI連携（Gemini）
│   ├── log_utils.py       # CSVログ入出力
│   ├── plant_utils.py     # 植物状態管理
│   ├── config.py          # 設定（Git管理外）
│   └── config.example.py  # 設定サンプル
├── archive/           # 過去バージョン（monitor_v4〜v8）
├── archive_web/       # ダッシュボード旧版
├── data/              # 実データ（Git管理外）
│   ├── environment_log.csv
│   ├── care_log.csv
│   ├── chat_history.csv
│   ├── plants.json
│   └── chat_debug.log
├── scripts/           # テスト・試作用スクリプト（整理途中）
├── static/            # 画像（LUKA・植物）
└── web/
    └── dashboard.py   # Flaskダッシュボード（port 5000）
```

---

## 📊 データ構造（environment_log.csv）

他プロジェクトと共有するインターフェースファイル。

| カラム名 | 型 | 説明 |
|---|---|---|
| `timestamp` | string | ISO形式日時 |
| `temperature_c` | float | 気温（℃） |
| `humidity_pct` | float | 湿度（%） |
| `pressure_hpa` | float | 気圧（hPa） |
| `lux` | float | 照度（lx） |
| `dew_point_c` | float | 露点 |
| `time_of_day` | string | 時間帯 |
| `humidity_trend` | string | 湿度傾向 |
| `light_trend` | string | 照度傾向 |

### 時間帯定義

| 値 | 範囲 |
|---|---|
| `morning` | 5〜11時 |
| `noon` | 11〜16時 |
| `evening` | 16〜19時 |
| `night` | 19〜5時 |

---

## ⚙️ セットアップ

```bash
cd /home/pi/usneoides_project

python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp app/config.example.py app/config.py
```

### 🔑 環境変数設定（推奨）

APIキーはコードに直書きせず、環境変数で設定する。

```bash
export GEMINI_API_KEY=your_api_key
```

---

## 🚀 起動

### systemd（推奨）

```bash
sudo systemctl start luka_monitor
sudo systemctl start luka_dashboard
```

### 手動起動

```bash
source venv/bin/activate
python app/monitor_main.py
python web/dashboard.py
```

ダッシュボード: `http://<raspberry-pi-ip>:5000`

---

## 🔐 設定ファイルについて

- `app/config.py` は環境依存のため Git管理外
- `config.example.py` をコピーして使用

---

## 🔗 連携

- [Room BGM Monitor](https://github.com/rin-sys03mn/room-bgm-monitor)  
  環境データ（`environment_log.csv`）を共有し、BGM制御に利用

---

## 📝 メモ

- `scripts/` は試験コードを含むため整理途中
- `archive/` は過去バージョンの保存領域
- 現在は「機能拡張フェーズ」

---

## 🚧 今後の方向

- ChatGPT連携（タグ付け・意味解釈）
- UI/UX改善
- センサー非依存の機能追加
- プロジェクト構造の整理
