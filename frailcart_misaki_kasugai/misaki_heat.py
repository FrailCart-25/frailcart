# misaki_heat.py
# 熱環境（温度/湿度/気圧）取得 + 指数計算 + 共有バッファ
# - CONFIG["heat"]["dumy"] == "dummy" のときはダミーデータを生成（実機に触れない）
# - 実機時のみ BME280 を遅延インポート＆初期化
# - GUI/他スレッドからは data/list と dat_lok/Lock を参照

from config import CONFIG
import time
import random
from threading import Lock
from datetime import datetime

# ===== 共有バッファ（GUIが参照）=====
dat_lok = Lock()
data = []  # 各要素: {"time": "HH:MM:SS", "temperature": float, "humidity": float, "pressure": float}

# ===== 内部状態 =====
bme280 = None                    # 実機センサ（real時のみセット）
MAX_DATA_POINTS = 300            # 履歴保持数（GUIに十分な長さ）
_TICK = float(CONFIG["heat"]["tick"])
_DCY  = float(CONFIG["heat"]["dcyc"])
_IS_DUMMY = (CONFIG["heat"]["dumy"] == "dummy")

# ------------------------------------------------------------------
# 指数計算（GUI からも利用）
# ------------------------------------------------------------------
def calculate_discomfort_index(temp, humi):
    """不快指数（近似式）。temp[°C], humi[%]"""
    return 0.81 * temp + 0.01 * humi * (0.99 * temp - 14.3) + 46.3

def get_discomfort_level_and_color(index):
    """不快指数のレベル表示（ラベル, 色）"""
    if index <= 70:
        return "Comfortable", "black"
    elif index <= 75:
        return "Moderate", "pink"
    elif index <= 80:
        return "Getting Hot", "orange"
    elif index <= 85:
        return "Hot", "red"
    else:
        return "Very Uncomfortable", "purple"

def calculate_headache_index(pressures):
    """直近の気圧変動から頭痛リスクを簡易推定（入力: hPa のリスト）"""
    vals = [p for p in pressures if p is not None]
    if len(vals) < 3:
        return "Insufficient", "gray"
    diff = max(vals) - min(vals)
    if diff >= 5:
        return "High", "red"
    elif diff >= 3:
        return "Medium", "orange"
    else:
        return "Low", "green"

def calculate_wbgt(temp, humi):
    """WBGT 簡易推定（屋内/日陰を想定した経験式）"""
    return 0.735 * temp + 0.0374 * humi + 0.00292 * temp * humi - 4.064

def get_wbgt_level_and_color(wbgt):
    """WBGTの危険度（ラベル, 色）"""
    if wbgt < 21:
        return "Caution", "lightblue"
    elif wbgt < 25:
        return "Warning", "green"
    elif wbgt < 28:
        return "Severe Warning", "yellow"
    else:
        return "Danger", "red"

# ------------------------------------------------------------------
# 初期化
# ------------------------------------------------------------------
def init_misaki_heatstroke():
    """実機モード時のみ BME280 を初期化（ダミー時は何もしない）"""
    global bme280
    print("init_misaki_heatstroke")

    if _IS_DUMMY:
        bme280 = None
        return True

    try:
        import board, busio
        from adafruit_bme280 import basic as adafruit_bme280
        i2c = busio.I2C(board.SCL, board.SDA)
        bme280 = adafruit_bme280.Adafruit_BME280_I2C(i2c, address=0x76)
        # 必要なら環境に合わせて設定（例: bme280.sea_level_pressure = 1013.25）
        return True
    except Exception as e:
        print(f"[heat] BME280 init failed: {e} → fallback to dummy")
        bme280 = None
        return False  # 失敗しても dummy で継続するので致命ではない

# ------------------------------------------------------------------
# 1サンプル読み取り
# ------------------------------------------------------------------
def read_sensor_data():
    """ダミー or 実機から 1 サンプル取得して dict で返す"""
    if _IS_DUMMY or bme280 is None:
        return {
            "time": datetime.now().strftime("%H:%M:%S"),
            "temperature": 25.0 + random.uniform(-2.0, 2.0),
            "humidity":    50.0 + random.uniform(-10.0, 10.0),
            "pressure":    1013.0 + random.uniform(-5.0, 5.0),
        }
    else:
        try:
            t = float(bme280.temperature)
            h = float(bme280.humidity)
            p = float(bme280.pressure)
        except Exception as e:
            # 読み出し失敗時もダミーを返してスレッドを止めない
            print(f"[heat] read error: {e} → dummy sample")
            t = 25.0 + random.uniform(-2.0, 2.0)
            h = 50.0 + random.uniform(-10.0, 10.0)
            p = 1013.0 + random.uniform(-5.0, 5.0)
        return {
            "time": datetime.now().strftime("%H:%M:%S"),
            "temperature": t,
            "humidity":    h,
            "pressure":    p,
        }

# ------------------------------------------------------------------
# 周期処理（スレッドから呼び出し）
# ------------------------------------------------------------------
def tick_misaki_heatstroke():
    """センサ読み→共有バッファへ追記（リングバッファ化）"""
    print("tick_misaki_heatstroke")
    period = max(0.02, _TICK)
    while True:
        try:
            sample = read_sensor_data()
            with dat_lok:
                data.append(sample)
                if len(data) > MAX_DATA_POINTS:
                    data.pop(0)
        except Exception as e:
            print(f"[heat] tick error: {e}")
        time.sleep(period)

# ------------------------------------------------------------------
# 表示処理（スレッドから呼び出し）※コンソール出力のみ
# ------------------------------------------------------------------
def disp_misaki_heatstroke():
    """最新の値から指数を計算し、コンソールに簡易表示"""
    print("disp_misaki_heatstroke")
    period = max(0.05, _DCY)
    while True:
        try:
            with dat_lok:
                if not data:
                    pass
                else:
                    d = data[-1]
                    temp = d["temperature"]
                    humi = d["humidity"]
                    pres = d["pressure"]
                    di   = calculate_discomfort_index(temp, humi)
                    wbgt = calculate_wbgt(temp, humi)
                    print(
                        f"[HEAT] {d['time']} "
                        f"T={temp:.2f}C H={humi:.1f}% P={pres:.1f}hPa "
                        f"DI={di:.1f} WBGT={wbgt:.1f}"
                    )
        except Exception as e:
            print(f"[heat] disp error: {e}")
        time.sleep(period)
