#import matplotlib
#matplotlib.use('TkAgg')

import time
from threading import Thread, Event, Lock
#from datetime import datetime
#import matplotlib.pyplot as plt
#import matplotlib.animation as animation
#from matplotlib.ticker import MultipleLocator
#import board
#import busio
#from adafruit_bme280 import basic as adafruit_bme280
import config
from misaki_heat import init_misaki_heatstroke,tick_misaki_heatstroke,disp_misaki_heatstroke
from misaki_vitl import init_misaki_vitals,tick_misaki_vitals,disp_misaki_vitals
from kasugai_post import init_kasugai_posture,tick_kasugai_posture,disp_kasugai_posture
from hosoda_hydr import init_hosoda_hydration,tick_hosoda_hydration,disp_hosoda_hydration
from kondou_walk import init_kondou_walking,tick_kondou_walking,disp_kondou_walking

from gui_dashboard import start_gui

def _load_config():
    # 1) Pythonモジュールから探す
    for mod in ("config", "app.config", "frailcart.config"):
        try:
            m = __import__(mod, fromlist=["CONFIG"])
            return getattr(m, "CONFIG")
        except Exception:
            pass


CONFIG = _load_config()
# --- end add ---

if __name__ == '__main__':

    try:
        #初期化処理
        print("フレイル予防スマートカート　START")
        
        print("ユーザー情報入力")
        #input_user_info　　　　　#ユーザー情報の入力
        
        #歩行開始ボタン押下イベント待ち
        
        #各機能部初期化
        print("初期化開始")
        if CONFIG["heat"]["call"]=="call":
            init_misaki_heatstroke() #熱中症予防初期化
        if CONFIG["vitl"]["call"]=="call":
            init_misaki_vitals() #体調予測初期化
        if CONFIG["post"]["call"]=="call":
            init_kasugai_posture()#姿勢監視初期化
        if CONFIG["hydr"]["call"]=="call":
            init_hosoda_hydration()#水分補給初期化
        if CONFIG["walk"]["call"]=="call":
            init_kondou_walking()#歩行促進初期化
        
        print("周期処理開始")
        if CONFIG["heat"]["call"]=="call":
            Thread(target=tick_misaki_heatstroke, daemon=True).start()
            Thread(target=disp_misaki_heatstroke, daemon=True).start()
        if CONFIG["vitl"]["call"]=="call":
            Thread(target=tick_misaki_vitals, daemon=True).start()
            Thread(target=disp_misaki_vitals, daemon=True).start()
        if CONFIG["post"]["call"]=="call":
            Thread(target=tick_kasugai_posture, daemon=True).start()
            Thread(target=disp_kasugai_posture, daemon=True).start()
        if CONFIG["hydr"]["call"]=="call":          
            Thread(target=tick_hosoda_hydration, daemon=True).start()
            Thread(target=disp_hosoda_hydration, daemon=True).start()
        if CONFIG["walk"]["call"]=="call":           
            Thread(target=tick_kondou_walking, daemon=True).start()
            Thread(target=disp_kondou_walking, daemon=True).start()
        
        start_gui()
        
        #歩行停止ボタン押下イベント待ち
        #歩行停止ボタンが押されるとユーザー情報入力から繰り返し
 

    except KeyboardInterrupt:
        print("終了します。")
