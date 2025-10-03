from config import CONFIG

import time




def init_hosoda_hydration():
    print("init_hosoda_hydration")
    
def tick_hosoda_hydration():
    print("tick_hosoda_hydration")    
    time.sleep(CONFIG["hydr"]["tick"])

def disp_hosoda_hydration():
    print("disp_hosoda_hydration")
    time.sleep(CONFIG["hydr"]["dcyc"])
