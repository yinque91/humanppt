"""Compile a user's instructions into a content brief and a separate media brief."""
import re
from models import chat, qwen
from subjects import canonical, identify

def page_count(text,default):
    match=re.search(r"(?<![\d第])([0-9]+|[一二两三四五六七八九十]+)\s*页(?!码)",text)
    if not match:return default
    v=match[1]
    if v.isdigit():return int(v)
    digits={c:i for i,c in enumerate("零一二三四五六七八九")};digits["两"]=2
    if "十" in v:
        a,b=v.split("十",1);return digits.get(a,1)*10+digits.get(b,0)
    return digits.get(v,default)

def parse(text,style,cfg,log):
    raw=canonical(text)
    with qwen(cfg,log) as url:
        result=chat(url,"拆解演示委托，严格区分演讲目的和仅用于美术的角色。返回 JSON：goal 是演讲任务，audience 是听众，visual 是明确要求的视觉主体或空串，role 为 motif（视觉元素）/ subject（正文主题）/ none，mode 为 original（真实原图）/ draw（允许绘制）/ none（不要图片）/ auto，style 是用户要求的设计风格或空串。不要擅自替用户增加要求。原文："+raw,tokens=450)
    subject="呆猫八条" if "呆猫八条" in raw else str(result.get("visual") or "").strip() or identify(raw)
    mode=result.get("mode","auto");role=result.get("role","none")
    if re.search(r"纯文字|不要(?:任何)?图片|不(?:需要|用)配图",raw):mode="none"
    elif re.search(r"原图|原作图|不要.{0,6}(?:自己画|重绘|绘制)|不需要.{0,6}(?:绘制|生图)|直接.{0,12}形象",raw):mode="original"
    if subject=="呆猫八条" and mode=="auto":mode="original"
    goal=str(result.get("goal") or raw)
    election=re.search(r"竞选\s*(?:班干部|班长|副班长|[\u4e00-\u9fff]{2,5}委员)",raw)
    if election and subject and not re.search(r"角色介绍|介绍.{0,3}角色",raw):
        role="motif";goal=election.group()+"演讲"
    return dict(goal=goal,audience=str(result.get("audience") or ""),visual=subject,role=role,mode=mode,
                style=str(result.get("style") or style) if style=="自动" else style)
