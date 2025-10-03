# --- ここから置換/追記 ---
from config import CONFIG
import config as appcfg  # ← これを追加（heartrate_monitorが書く先と合わせる）
import importlib
import time
import random
import threading
from threading import Event, Lock
from datetime import datetime
from gpiozero import DigitalInputDevice, OutputDevice
from heartrate_monitor import HeartRateMonitor
import argparse

# misaki_vital_config と misaki_vitl_config の両対応（どちらでもOKにする）
try:
    vitlcfg = importlib.import_module("misaki_vital_config")
except ModuleNotFoundError:
    try:
        vitlcfg = importlib.import_module("misaki_vitl_config")
    except ModuleNotFoundError:
        vitlcfg = None  # なくても動く（実値はconfig側で持つ設計）

# GPIO（未使用なら残してOK）
DOUT_PIN = 5
SCK_PIN = 6
data_pin = DigitalInputDevice(DOUT_PIN)
clock_pin = OutputDevice(SCK_PIN)

# 共有バッファ
dat_stg = []
dat_idx = -1
dat_lok = Lock()

# CONFIG に従ってダミー切替
DUMMY_SENSOR_DATA = (CONFIG["vitl"]["dumy"] == "dummy")

def start_max30102():
    # 引数パースは簡略化（エラー回避のため unknown args を避ける）
    hrm = HeartRateMonitor(print_raw=False, print_result=True)
    print("MAX30102動作開始")
    hrm.start_sensor()
    while True:
        time.sleep(0.5)  # センサスレッドは内部で動作、ここは存続のための待機

def read_sensor_data(data_id: int):
    if DUMMY_SENSOR_DATA:
        # ほどよく揺らぐダミー
        so2 = round(97.0 + random.uniform(-1.5, 1.5), 1)
        bpm = int(75 + random.uniform(-10, 10))
        reserve = 0
    else:
        # heartrate_monitor.py が config.g_current_* に書くので、同じ場所から読む
        bpm = int(appcfg.g_current_bpm) if getattr(appcfg, "g_current_bpm", 0) else 0
        so2 = float(appcfg.g_current_so2) if getattr(appcfg, "g_current_so2", 0) else 0.0
        reserve = 0
        # print(f"酸素飽和度:{so2}% 心拍数:{bpm}bpm 予備:{reserve}")  # 必要なら

    return so2, bpm, reserve

def input_sensor():
    global dat_idx
    data_id = 0
    # 旧コードの無限クリア/入れ子ループはそのままでも動くが、まずはシンプルに回す
    while True:
        so2, bpm, reserve = read_sensor_data(data_id)
        current_time = datetime.now().strftime("%Y%m%d:%H:%M:%S")
        with dat_lok:
            dat_idx += 1
            dat_stg.append({
                "ID": data_id,
                "timestamp": current_time,
                "so2": so2,
                "bpm": bpm,
                "reserve": reserve
            })
            if len(dat_stg) > 600:  # メモリ保護
                dat_stg.pop(0)
                dat_idx -= 1
        data_id += 1
        time.sleep(CONFIG["vitl"]["tick"])

def display_status():
    while True:
        if dat_idx >= 0:
            with dat_lok:
                lat = dat_stg[dat_idx]
                # 必要なら print する
                # print(f"[VITAL] {lat['timestamp']} SpO2={lat['so2']}%  BPM={lat['bpm']}")
        time.sleep(CONFIG["vitl"]["dcyc"])

def init_misaki_vitals():
    print("init_misaki_vitals")
    # センサ取得は別スレッドで起動して即return（ブロッキング回避）
    threading.Thread(target=start_max30102, daemon=True).start()

def tick_misaki_vitals():
    print("tick_misaki_vitals")
    input_sensor()  # ここはループ関数

def disp_misaki_vitals():
    print("disp_misaki_vitals")
    display_status()
# --- ここまで置換/追記 ---
