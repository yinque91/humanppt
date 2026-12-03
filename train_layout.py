"""Extract geometry from attributed PPTX, train a Qwen output-head LoRA on derived labels."""
import argparse
import hashlib
import json
import re
from pathlib import Path
import numpy as np
import requests
import gguf
from pptx import Presentation
from models import config,qwen,ASSETS,save
from design import hidden,LABELS

def parse(path,source):
    prs=Presentation(path); previous=None;records=[]
    for n,s in enumerate(prs.slides):
        items=[]; words=[]; coverage=np.zeros((72,128),bool)
        for order,sh in enumerate(s.shapes):
            x,y,w,h=[round(v/d,4) for v,d in zip((sh.left,sh.top,sh.width,sh.height),(prs.slide_width,prs.slide_height)*2)]
            typ=str(sh.shape_type).split(" ")[0]
            text=sh.text.strip() if sh.has_text_frame else ""
            if text: words.append(text)
            item=dict(z=order,kind=typ,box=[x,y,w,h],chars=len(text))
            if sh.has_text_frame:
                fonts=set(); sizes=set(); colors=set()
                for p in sh.text_frame.paragraphs:
                    for r in p.runs:
                        if r.font.name:fonts.add(r.font.name)
                        if r.font.size:sizes.add(r.font.size.pt)
                        if str(r.font.color.type).startswith("RGB"):colors.add(str(r.font.color.rgb))
                item.update(fonts=sorted(fonts),sizes=sorted(sizes),colors=sorted(colors))
            if sh.has_chart:item["chart"]=str(sh.chart.chart_type)
            if w*h<.94:coverage[max(0,int(y*72)):max(0,int((y+h)*72)),max(0,int(x*128)):max(0,int((x+w)*128))]=1
            items.append(item)
        blocks=[it for it in items if it["box"][1]>.15 and it["box"][2]*it["box"][3]>.015]
        images=[i for i in blocks if i["kind"]=="PICTURE"]
        cols=any(a["box"][0]+a["box"][2]<=b["box"][0]+.04 and abs(a["box"][1]-b["box"][1])<.16 for a in blocks for b in blocks if a!=b)
        text=" ".join(words)
        if re.search(r"\bstep[s ]|\bstage[s ]|timeline|schedule",text,re.I): label="path"
        elif any(i["box"][2]*i["box"][3]>.16 for i in images) or len(text)<95:label="focus"
        elif cols:label="columns"
        else:label="rows"
        records.append(dict(source=source,deck=path.name,page=n+1,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),title=words[0][:180] if words else "",input=text[:680],chars=len(text),unoccupied_fraction=round(1-coverage.mean(),3),objects=items,layout=label,previous_layout=previous)); previous=label
    return records

def train(corpus,tree):
    repo="https://github.com/StilettoFiend/OpenScienceTraining/blob/"
    manifest=json.loads(Path(tree).read_text("utf-8-sig"))
    records=[]
    for item in manifest["tree"]:
        if item["path"].endswith(".pptx"):
            records.extend(parse(Path(corpus)/Path(item["path"]).name,repo+manifest["sha"]+"/"+item["path"]))
    save(ASSETS/"design_dataset.json",records)
    cfg=config()
    with qwen(cfg,print,["--embeddings","--pooling","last"]) as url:
        ids=[]
        for c in "ABCD":
            tok=requests.post(url+"/tokenize",json={"content":c,"add_special":False},timeout=10).json()["tokens"]
            assert len(tok)==1;ids.append(tok[0])
        X=np.stack([hidden(url,r["input"]) for r in records])
    reader=gguf.GGUFReader(cfg["model"])
    tensor=next(t for t in reader.tensors if t.name=="token_embd.weight")
    W=np.stack([gguf.dequantize(tensor.data[j:j+1],tensor.tensor_type).ravel() for j in ids])
    Y=np.array([LABELS.index(r["layout"]) for r in records])
    test=np.array([r["deck"].startswith("Supp") for r in records]); tr=~test
    rng=np.random.default_rng(72);rank=4
    A=rng.normal(0,.0008,(rank,X.shape[1])).astype("f");B=np.zeros((4,rank),"f")
    V=X[tr]; target=np.eye(4)[Y[tr]]; before=X@W.T
    def metrics(pred,mask):
        p=pred[mask]; q=p-p.max(1,keepdims=True); loss=np.log(np.exp(q).sum(1))-q[np.arange(len(q)),Y[mask]]
        return {"accuracy":float((p.argmax(1)==Y[mask]).mean()),"loss":float(loss.mean())}
    ma=np.zeros_like(A);mb=np.zeros_like(B);va=ma.copy();vb=mb.copy()
    best=None;best_loss=1e10
    for step in range(1,81):
        h=V@A.T; logits=V@W.T+h@B.T
        prob=np.exp(logits-logits.max(1,keepdims=True));prob/=prob.sum(1,keepdims=True)
        d=(prob-target)/len(V)
        ga=(d@B).T@V;gb=d.T@h
        for param,grad,m,v in ((A,ga,ma,va),(B,gb,mb,vb)):
            m*=.9;m+=.1*grad;v*=.999;v+=.001*grad*grad
            param-=.001*(m/(1-.9**step))/(np.sqrt(v/(1-.999**step))+1e-8)
    after=X@(W+B@A).T
    np.savez_compressed(ASSETS/"layout_lora.npz",W=W,A=A,B=B,ids=ids)
    save(ASSETS/"training.json",dict(base=Path(cfg["model"]).name,method="rank-4 LoRA on four tied Qwen output-head rows; fixed GGUF decoder, unnormalized last hidden state",seed=72,steps=80,learning_rate=.001,train=int(tr.sum()),holdout=int(test.sum()),classes=LABELS,class_counts=np.bincount(Y,minlength=4).tolist(),before_train=metrics(before,tr),after_train=metrics(after,tr),before_holdout=metrics(before,test),after_holdout=metrics(after,test),holdout_split="Supplementaries decks",license="CC BY 4.0; Open Science Training Initiative; derived geometry and heuristic labels."))
if __name__=="__main__":
    import sys
    train(sys.argv[1],sys.argv[2])

