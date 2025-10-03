# kasugai_post.py
# dummy時は一切ハードに触れない実装（遅延インポート）

import time, threading, random, math
from threading import Lock
from config import CONFIG

# ---- 設定・共有状態 ----
_MODE_DUMMY = (CONFIG["post"]["dumy"] == "dummy")
_TICK = float(CONFIG["post"]["tick"])
_DCY  = float(CONFIG["post"]["dcyc"])

_LOCK = Lock()
_STATE = {"lidar_upr": None, "lidar_mid": None, "lidar_btm": None, "ts": 0.0}
_SENSORS = {}   # name -> VL53L0Xインスタンス or None
_CH_MAP  = {"lidar_upr": 0, "lidar_mid": 1, "lidar_btm": 2}

# ========== 初期化 ==========
def init_lidars():
    """dummyのときはハードアクセスを完全スキップ。realのときだけ遅延インポート＆初期化"""
    global _SENSORS

    if _MODE_DUMMY:
        print("[post] dummy mode: ハード初期化スキップ")
        _SENSORS = {name: None for name in _CH_MAP}
        return True

    # --- ここから先は real モードのみ ---
    try:
        import board
        import adafruit_tca9548a
        import adafruit_vl53l0x
    except Exception as e:
        raise RuntimeError(f"[post] 必要ライブラリ未導入: {e}")

    # アドレス指定があれば優先、なければ 0x70〜0x77 を走査
    prefer = CONFIG.get("post", {}).get("tca_addr", None)

    def _detect_tca_address(i2c, prefer_addr=None):
        if prefer_addr is not None:
            order = [prefer_addr] + [a for a in range(0x70, 0x78) if a != prefer_addr]
        else:
            order = list(range(0x70, 0x78))
        for a in order:
            try:
                _ = adafruit_tca9548a.TCA9548A(i2c, address=a)
                return a
            except Exception:
                continue
        return None

    i2c = board.I2C()
    addr = _detect_tca_address(i2c, prefer)
    if addr is None:
        raise RuntimeError("[post] TCA9548A(0x70-0x77) を検出できません。配線/電源/アドレスをご確認ください。")

    print(f"[post] TCA9548A detected at 0x{addr:02x}")
    tca = adafruit_tca9548a.TCA9548A(i2c, address=addr)

    _SENSORS = {}
    for name, ch in _CH_MAP.items():
        try:
            s = adafruit_vl53l0x.VL53L0X(tca[ch])  # チャンネルごとにVL53L0X作成
            _ = s.range  # 疎通チェック
            _SENSORS[name] = s
            print(f"[post] {name} on CH{ch} initialized")
        except Exception as e:
            _SENSORS[name] = None
            print(f"[post] {name} init failed on CH{ch}: {e!r}（このCHはダミー扱い）")
    return True

def init_kasugai_posture():
    print("init_kasugai_posture")
    return init_lidars()

# ========== 周期処理（センサー読み） ==========
def _dummy_value(name, t):
    base = {"lidar_upr": 450, "lidar_mid": 400, "lidar_btm": 350}[name]
    phase = 0 if name=="lidar_upr" else (0.8 if name=="lidar_mid" else 1.6)
    return int(base + 10*math.sin(0.7*t + phase) + random.uniform(-3, 3))

def tick_kasugai_posture():
    print("tick_kasugai_posture")
    period = max(0.02, _TICK)
    t0 = time.time()
    while True:
        now = time.time()
        vals = {}
        for name in _CH_MAP.keys():
            s = _SENSORS.get(name)
            if _MODE_DUMMY or s is None:
                vals[name] = _dummy_value(name, now - t0)
            else:
                try:
                    vals[name] = int(s.range)  # mm
                except Exception:
                    vals[name] = None
        with _LOCK:
            _STATE.update(vals)
            _STATE["ts"] = now
        time.sleep(period)

# ========== 表示処理 ==========
def _posture_message(upr, mid, btm):
    if None in (upr, mid, btm):
        return "姿勢予測: センサー未取得"
    lean_fwd  = (mid - btm) < -40 or (upr - mid) < -50
    lean_back = (mid - btm) >  40 or (upr - mid) >  50
    if   lean_fwd:  return "姿勢予測: 前かがみ（注意）"
    if   lean_back: return "姿勢予測: 反り腰気味（注意）"
    return "姿勢予測: 良好"

def disp_kasugai_posture():
    print("disp_kasugai_posture")
    period = max(0.05, _DCY)
    while True:
        with _LOCK:
            upr = _STATE["lidar_upr"]; mid = _STATE["lidar_mid"]; btm = _STATE["lidar_btm"]; ts = _STATE["ts"]
        ts_str = time.strftime("%H:%M:%S", time.localtime(ts)) if ts else "--:--:--"
        def f(v): return f"{v:4d}" if isinstance(v, int) else " NA "
        msg = _posture_message(upr, mid, btm)
        print(f"[POST] upr={f(upr)} mid={f(mid)} btm={f(btm)} @{ts_str} | {msg}")
        time.sleep(period)
