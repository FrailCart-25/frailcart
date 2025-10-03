# gui_dashboard.py
# 上部：メッセージ（20pt）、下部：グラフ（温湿度 / 心拍&SpO2 / 頭-胸-腰の距離）
# 既存スレッド（misaki_heat, misaki_vitl, kasugai_post）から共有状態を読んで描画します。

import math
import time
import threading
from collections import deque

import tkinter as tk
from tkinter import ttk

# Matplotlib は TkAgg を使う
import matplotlib
matplotlib.use("TkAgg")
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

import config
# センサーモジュール（共有バッファへ他スレッドが書き込み中）
import misaki_heat       # data(list[dict]) と dat_lok(Lock) を持つ
import misaki_vitl       # dat_stg(list[dict]), dat_idx(int), dat_lok(Lock) を持つ
import kasugai_post      # _STATE(dict), _LOCK(Lock)

# --------- 内部バッファ（描画用の履歴） ---------
HIST_MAX = 600  # およそ数分ぶん
t_hist = deque(maxlen=HIST_MAX)

temp_hist = deque(maxlen=HIST_MAX)
humi_hist = deque(maxlen=HIST_MAX)

bpm_hist  = deque(maxlen=HIST_MAX)
spo2_hist = deque(maxlen=HIST_MAX)

upr_hist = deque(maxlen=HIST_MAX)
mid_hist = deque(maxlen=HIST_MAX)
btm_hist = deque(maxlen=HIST_MAX)

# NaN 変換ユーティリティ
def _nan_if_none(x):
    try:
        return float(x) if x is not None else float("nan")
    except Exception:
        return float("nan")

# 既存関数を使って指数・メッセージを算出（misaki_heatに実装あり）
def _build_env_messages(latest_list):
    """misaki_heat.data（複数サンプル）からメッセージ4本を返す"""
    if not latest_list:
        return ("熱中症指数: --", "不快指数: --", "頭痛予想: --", "姿勢予測: --")
    # 最新値で WBGT と不快指数
    d = latest_list[-1]
    temp = d.get("temperature")
    humi = d.get("humidity")
    # 不快指数
    discomfort = misaki_heat.calculate_discomfort_index(temp, humi)
    discomfort_level, _ = misaki_heat.get_discomfort_level_and_color(discomfort)
    msg_discomfort = f"不快指数: {discomfort:.1f}（{discomfort_level}）"

    # WBGT
    wbgt = misaki_heat.calculate_wbgt(temp, humi)
    wbgt_level, _ = misaki_heat.get_wbgt_level_and_color(wbgt)
    msg_wbgt = f"熱中症指数(WBGT): {wbgt:.1f}（{wbgt_level}）"

    # 頭痛予想（直近3点の気圧差）
    pressures = [x.get("pressure") for x in latest_list[-3:]]
    if len([p for p in pressures if p is not None]) >= 3:
        headache_level, _ = misaki_heat.calculate_headache_index(pressures)
        msg_headache = f"頭痛予想: {headache_level}"
    else:
        msg_headache = "頭痛予想: 情報不足"

    # 姿勢予測（kasugai_post のロジックを再現）
    with kasugai_post._LOCK:
        upr = kasugai_post._STATE.get("lidar_upr")
        mid = kasugai_post._STATE.get("lidar_mid")
        btm = kasugai_post._STATE.get("lidar_btm")
    if None in (upr, mid, btm):
        msg_posture = "姿勢予測: センサー未取得"
    else:
        lean_fwd  = (mid - btm) < -40 or (upr - mid) < -50
        lean_back = (mid - btm) >  40 or (upr - mid) >  50
        if   lean_fwd:  msg_posture = "姿勢予測: 前かがみ（注意）"
        elif lean_back: msg_posture = "姿勢予測: 反り腰気味（注意）"
        else:           msg_posture = "姿勢予測: 良好"

    return (msg_wbgt, msg_discomfort, msg_headache, msg_posture)

def _read_latest_env():
    """misaki_heat から最新の温湿度・気圧データ（複数点）を安全に取得"""
    with misaki_heat.dat_lok:
        return list(misaki_heat.data)  # shallow copy

def _read_latest_vitals():
    """misaki_vitl から最新の SpO2/BPM を安全に取得"""
    with misaki_vitl.dat_lok:
        if misaki_vitl.dat_idx >= 0 and misaki_vitl.dat_idx < len(misaki_vitl.dat_stg):
            d = misaki_vitl.dat_stg[misaki_vitl.dat_idx]
            return d.get("so2"), d.get("bpm")
    return None, None

def _read_latest_posture():
    """kasugai_post から最新の距離3点を安全に取得"""
    with kasugai_post._LOCK:
        return (kasugai_post._STATE.get("lidar_upr"),
                kasugai_post._STATE.get("lidar_mid"),
                kasugai_post._STATE.get("lidar_btm"))

# ---------------- GUI 本体 ----------------
class FrailcartGUI:
    def __init__(self, root):
        self.root = root
        # 既存: 画面タイトル（日本語→英語）
        root.title("Frailcart Dashboard")

        root.geometry("1200x800")

        # 上部メッセージ
        top = ttk.Frame(root, padding=8)
        top.pack(side=tk.TOP, fill=tk.X)

        self.lbl_wbgt = ttk.Label(top, text="熱中症指数: --", font=("Meiryo", 20))
        self.lbl_disc = ttk.Label(top, text="不快指数: --",     font=("Meiryo", 20))
        self.lbl_head = ttk.Label(top, text="頭痛予想: --",     font=("Meiryo", 20))
        self.lbl_post = ttk.Label(top, text="姿勢予測: --",     font=("Meiryo", 20))

        self.lbl_wbgt.pack(anchor="w")
        self.lbl_disc.pack(anchor="w")
        self.lbl_head.pack(anchor="w")
        self.lbl_post.pack(anchor="w")

        # 下部グラフ
        fig = Figure(figsize=(12, 6), dpi=100)
        # タイトルと上下の目盛りが重ならないよう余白を広げる
        fig.subplots_adjust(
            hspace=0.55,  # ← 縦方向の間隔。重なり具合で 0.45〜0.7 の範囲で微調整可
            top=0.95,     # 上端余白
            bottom=0.08   # 下端余白
        )       
        
        
        
        self.ax1 = fig.add_subplot(311)
        self.ax2 = fig.add_subplot(312)
        self.ax3 = fig.add_subplot(313)

        self.ax1.set_title("Temperature & Humidity")
        self.ax1.set_ylabel("Temp (C) / Humidity (%)")
        self.l_temp, = self.ax1.plot([], [], label="Temp (C)")
        self.l_humi, = self.ax1.plot([], [], label="Humidity (%)")
        self.ax1.legend(loc="upper left")

        self.ax2.set_title("Heart Rate & SpO2")
        self.ax2.set_ylabel("BPM / SpO2 (%)")
        self.l_bpm,  = self.ax2.plot([], [], label="BPM")
        self.l_spo2, = self.ax2.plot([], [], label="SpO2")
        self.ax2.legend(loc="upper left")
  
        self.ax3.set_title("Distance (Head / Chest / Waist)")
        self.ax3.set_ylabel("Distance (mm)")
        self.ax3.set_xlabel("Samples")
        self.l_upr, = self.ax3.plot([], [], label="Head")
        self.l_mid, = self.ax3.plot([], [], label="Chest")
        self.l_btm, = self.ax3.plot([], [], label="Waist")
        self.ax3.legend(loc="upper left")

        canvas = FigureCanvasTkAgg(fig, master=root)
        canvas.draw()
        canvas.get_tk_widget().pack(side=tk.TOP, fill=tk.BOTH, expand=1)
        self.canvas = canvas

        # 更新タイマ（最小 dcyc を基準）
        dcycs = []
        for key in ("heat", "vitl", "post"):
            try:
                if config.CONFIG[key]["call"] == "call":
                    dcycs.append(float(config.CONFIG[key]["dcyc"]))
            except Exception:
                pass
        self.update_ms = max(50, int(1000 * (min(dcycs) if dcycs else 0.2)))

        # 初回更新
        self._schedule_update()

    def _schedule_update(self):
        self._update_once()
        self.root.after(self.update_ms, self._schedule_update)

    def _update_once(self):
        # 0) 時間軸
        t_hist.append(time.time())

        # 1) 環境系
        env_list = _read_latest_env()
        msg_wbgt, msg_disc, msg_head, msg_post = _build_env_messages(env_list)
        self.lbl_wbgt.config(text=msg_wbgt)
        self.lbl_disc.config(text=msg_disc)
        self.lbl_head.config(text=msg_head)
        self.lbl_post.config(text=msg_post)

        if env_list:
            d = env_list[-1]
            temp_hist.append(_nan_if_none(d.get("temperature")))
            humi_hist.append(_nan_if_none(d.get("humidity")))
        else:
            temp_hist.append(float("nan"))
            humi_hist.append(float("nan"))

        # 2) バイタル
        so2, bpm = _read_latest_vitals()
        spo2_hist.append(_nan_if_none(so2))
        bpm_hist.append(_nan_if_none(bpm))

        # 3) 姿勢
        upr, mid, btm = _read_latest_posture()
        upr_hist.append(_nan_if_none(upr))
        mid_hist.append(_nan_if_none(mid))
        btm_hist.append(_nan_if_none(btm))

        # 4) プロット更新
        x = list(range(len(t_hist)))

        # 温湿度
        self.l_temp.set_data(x, list(temp_hist))
        self.l_humi.set_data(x, list(humi_hist))
        self.ax1.relim(); self.ax1.autoscale_view()

        # バイタル
        self.l_bpm.set_data(x, list(bpm_hist))
        self.l_spo2.set_data(x, list(spo2_hist))
        self.ax2.relim(); self.ax2.autoscale_view()

        # 姿勢3距離
        self.l_upr.set_data(x, list(upr_hist))
        self.l_mid.set_data(x, list(mid_hist))
        self.l_btm.set_data(x, list(btm_hist))
        self.ax3.relim(); self.ax3.autoscale_view()

        self.canvas.draw_idle()


def start_gui():
    root = tk.Tk()
    app = FrailcartGUI(root)
    root.mainloop()
