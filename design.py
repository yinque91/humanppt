"""Layout ranking with a low-rank correction of four Qwen output vocabulary rows."""
from pathlib import Path
import numpy as np
import requests
from models import ASSETS,LOCAL

LABELS=["rows","columns","focus","path"]
def question(text):
    return "Select the best slide composition. A: aligned text rows; B: side by side ideas; C: one dominant visual or statement; D: sequence of stages. Answer with a single letter. Slide: "+text[:680]+"\nAnswer:"
def hidden(url,text):
    r=LOCAL.post(url+"/embeddings",json={"content":question(text),"embd_normalize":-1},timeout=100,allow_redirects=False)
    r.raise_for_status()
    data=r.json()
    if isinstance(data,dict): data=data["data"]
    return np.asarray(data[0]["embedding"],dtype=np.float32).reshape(-1,2560)[-1]
def ranks(url,titles):
    with np.load(ASSETS/"layout_lora.npz") as weights:
        W,A,B=(weights[k] for k in ("W","A","B"))
        return [LABELS[int(np.argmax((W+B@A)@hidden(url,t)))] for t in titles]

