from config import CONFIG
import time




def init_kondou_walking():
    print("init_kondou_walking")
    
def tick_kondou_walking():
    print("tick_kondou_walking")    
    time.sleep(CONFIG["walk"]["tick"])

def disp_kondou_walking():
    print("disp_kondou_walking")
    time.sleep(CONFIG["walk"]["dcyc"])
