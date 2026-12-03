import collections
import copy
import json
import re
import threading
import time
import uuid
from pathlib import Path
from models import ASSETS,HOME,chat,config,illustrate,qwen,save
from design import ranks
from engine import build,render
from research import local_source,research
from subjects import identify,canonical,creator_sources,store_image,commons,image_candidates,import_selected
from brief import parse,page_count
from direction import direction

def project_dir():
    folder=HOME/"projects"/(time.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:6])
    folder.mkdir(parents=True)
    return folder
def read(p):return json.loads(Path(p).read_text("utf-8"))
def brief_sources(project):
    return json.dumps([{**s,"text":s["text"][:1600],"id":i+1} for i,s in enumerate(project["sources"][:8])],ensure_ascii=False)[:10500]
def style_context(style):
    lib=read(ASSETS/"styles.json")
    return {n:v for n,v in lib.items() if n.lower() in style.lower()}

def luminance(s):
    channels=[int(s[i:i+2],16)/255 for i in (0,2,4)]
    channels=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in channels]
    return sum(a*b for a,b in zip(channels,(.2126,.7152,.0722)))
def new_project(topic,n,style,files,online,folder,log,choose_media=None):
    if not topic.strip():raise ValueError("请填写主题。")
    n=page_count(topic,n)
    if not 1<=n<=40:raise ValueError("页数范围为 1 至 40。")
    original=topic;topic=canonical(topic);intent=parse(topic,style,config(),log);subject=intent["visual"]
    style=intent["style"];mode=intent["mode"]
    log("演讲任务："+intent["goal"]+("；视觉素材："+subject if subject else ""))
    images=[];sources=[]
    for entry in files:
        if isinstance(entry,dict):
            image=store_image(Path(entry["image"]).read_bytes(),folder/"media")
            images.append(dict(entry,image=image));continue
        f=Path(entry)
        if f.suffix.lower() in (".png",".jpeg",".jpg",".webp"):
            images.append(dict(image=store_image(f.read_bytes(),folder/"media"),title=f.name,credit="用户提供",license="用户选用的授权素材",url=f.resolve().as_uri()))
        else:sources.append(local_source(f.resolve()))
    visual_search_only=intent["role"]=="motif" and re.search("竞选|自我介绍|个人演讲",intent["goal"]) and not re.search("数据|政策|统计|查证",topic)
    if online and not visual_search_only:
        query=intent["goal"] if intent["role"]=="motif" else topic
        try:sources+=research(query,config()["search"],log)
        except ValueError:
            log("联网搜索未取得外部正文；已按本地模型和既有资料继续，未编造引用。")
    elif not online and subject=="呆猫八条" and intent["role"]!="motif":sources+=creator_sources(False,log)
    if subject=="呆猫八条" and not any("呆猫八条" in str(s.get("title","")) for s in sources):
        sources+=creator_sources(online,log)
    if online and subject and not images and mode in ("original","auto"):
        try:images=commons(subject,folder/"media")
        except (OSError,ValueError) as exc:log("开放授权图库暂不可用："+str(exc)[:100])
    if mode=="original" and not images:
        candidates=image_candidates(subject or topic,config()["search"],log) if online else []
        if choose_media:images=choose_media(candidates,folder/"media")
        if not images and candidates:
            # Use up to three source images so the character can recur as a
            # visual family instead of one repeated sticker.
            for chosen in candidates[:3]:
                try:
                    selected=import_selected(dict(chosen),folder/"media")
                    selected["credit"]=chosen.get("credit") or "来源页面"
                    selected["license"]="来源页面提供；正式发布前请确认授权"
                    images.append(selected)
                except Exception as exc:
                    log("角色参考图下载失败："+str(exc)[:120])
            if images:log("已接入搜索到的角色参考图："+str(len(images))+" 张")
        if not images:
            log("未取得角色原图，继续用版式与 MOSS 插画完成，不中断项目。")
    if mode=="none":images=[]
    p=dict(topic=topic,original_topic=original,intent=intent,subject=subject,count=n,style=style,sources=sources,pages=[],media=images,theme=dict(background="F8F5EC",ink="193D3B",accent="935438",font="微软雅黑"))
    p["art_direction"]=direction(style,topic)
    save(folder/"project.json",p)
    return p

def outline(project,url,log=print):
    n=project["count"]
    instruction=f"""为《{project['topic']}》设计恰好 {n} 页中文演示。风格 {project['style']}，设计规则 {style_context(project['style'])}。
    资料 {brief_sources(project)}。无证据的案例、成绩或数据不得虚构。尽量用可检验的行动说明观点。只返回
    {{"theme":{{"background":"F8F5EC","ink":"193D3B","accent":"935438","font":"微软雅黑"}},"outline":["每页的核心观点"]}}。色值六位，字体从 微软雅黑 宋体 黑体 选择。
    outline 数组必须正好有 {n} 项，不多也不少。"""
    instruction+="\n任务约束："+json.dumps(project.get("intent",{}),ensure_ascii=False)+"。role=motif 时只围绕 goal 写大纲，演讲者是用户本人；角色只入画，不写角色作品介绍、画风分析或角色扮演。"
    result=chat(url,instruction,tokens=2500)
    titles=result.get("outline",[])
    if not isinstance(titles,list):
        titles=[]
    titles=[str(t).strip() for t in titles if str(t).strip()]
    if len(titles)!=n:
        # A local 4B model occasionally returns a different count.  Do not
        # discard the whole project for that; retry once, then normalize.
        log(f"Qwen 返回 {len(titles)} 页，需要 {n} 页；正在重试一次")
        retry=chat(url,instruction+" 这次只输出 outline 数组，长度必须为 "+str(n)+"。",tokens=2500)
        more=retry.get("outline",[])
        if isinstance(more,list):
            more=[str(t).strip() for t in more if str(t).strip()]
            if len(more)==n:
                titles=more
    if len(titles)>n:
        titles=titles[:n]
    if len(titles)<n:
        fillers=["目标与背景","关键观察","方案与行动","风险与调整","下一步","总结"]
        for i in range(len(titles),n):
            titles.append(fillers[(i-len(titles))%len(fillers)]+f" {i+1}")
        log(f"已将大纲补齐到 {n} 页")
    if not all(titles):
        raise ValueError("Qwen 没有返回可用的大纲，请在设置中检查模型。")
    theme=result.get("theme",{})
    for k in ("background","ink","accent"):
        if re.fullmatch("[0-9A-Fa-f]{6}",str(theme.get(k))):project["theme"][k]=theme[k]
    project["theme"]["font"]=theme.get("font","微软雅黑")
    for key in ("ink","accent"):
        bg=luminance(project["theme"]["background"]);fg=luminance(project["theme"][key])
        if (max(bg,fg)+.05)/(min(bg,fg)+.05)<4.5:
            project["theme"][key]="182F32" if bg>.32 else "FFF9ED"
    project["outline"]=titles
    if project.get("art_direction"):project["theme"].update(project["art_direction"]["theme"])

def design_page(project,i,url,instruction=""):
    material=brief_sources(project)
    suggested=project.get("suggestions",[])
    prior=[p.get("layout") for p in project["pages"][:i][-3:]]
    prompt=f"""主题 {project['topic']}；风格 {project['style']}；页序 {project['outline']}。
    设计第 {i+1} 页：{project['outline'][i]}。学习得到的布局建议 {suggested[i] if i<len(suggested) else '自由决定'}；前页版式 {prior}。
    用户修改要求 {instruction}。资料为 {material}。不要编造经历或数量。引用仅填真实来源的序号。过时资料明确年份。
    返回一个 JSON 对象，格式 {{"section":"小节","title":"简短具体的中文标题","lead":"一句对标题的补充","layout":"rows","sections":[["标签","一句说明"],["标签","一句说明"]],"notes":"额外讲解要点","sources":[],"image_prompt":""}}。
    layout 可选 cover/rows/columns/focus/path/closing/art_left/art_right/full/quote。封面用 cover。sections 2 至 4 组。
    不要每页都做同样的卡片或三栏；根据这一页的作用选择封面、整幅画面、左右图文、引用句、时间线或留白。
    必要时给英文原创插画指令 image_prompt，仅用于有助理解的图，整套最多三张；不要复制受版权保护的原作角色。
    有可核验的比较数据时可附 chart: {{"categories":["类目"],"values":[数值],"unit":"单位"}}；精确比较可用 table 二维数组。
    chart.type 可选 line/bar/column。也可用 objects 自由构图，画布960×540；对象为 {{"kind":"text","box":[x,y,w,h],"text":"文字","size":20}} 或 kind=rect、fill=六位色；kind=image/chart/table 可自由定位本页对应素材、图表、表格。正文仅排在 y=220 至 510。没有必要时省略。"""
    prompt+="\n全稿美术指导："+str(project.get("art_direction",{}))+"。正文直接讲作品、场景或证据，删去赋能、引领、解锁等口号。简短页允许零至一组正文。禁止连续多页用“我有……”排比；每页给出具体动作、场景或可验证的事例。"
    if project.get("intent",{}).get("role")=="motif":
        prompt+="\n正文只服务于："+project["intent"]["goal"]+"。用演讲者本人的第一人称对听众讲话。角色只是版面素材，禁止把角色当作候选人或把演讲写成角色介绍。"
    elif project.get("subject"):
        prompt+="\n核定主题："+project["subject"]+"。仅能从所给作品标题和发布说明举例，不得推测外貌、性格、热度、受众、传播或授权机制。标题用具体作品或现象。区别演讲主题与装饰。资料少就写少，不强凑三点。"
    p=chat(url,prompt)
    for k in ("image","image_credit","work_url"):p.pop(k,None)
    if not isinstance(p.get("title"),str) or not isinstance(p.get("sections"),list):raise ValueError("模型页面结构不完整")
    if str(p.get("section") or "").strip() in ("", "小节"):
        p["section"]=["开场","个人优势","行动方案","班级愿景","结尾"][i%5]
    p["sections"]=[[str(a),str(b)] for a,b in p["sections"][:4]]
    generic=("标签","小节","要点","内容","说明","标题")
    for j,row in enumerate(p["sections"]):
        if str(row[0]).strip() in generic:
            row[0]=["我的做法","可验证的证据","带来的改变","下一步"][j%4]
    if prior and p.get("layout")=="rows" and prior[-1]=="rows" and not p.get("objects"):
        if 1<len(p["sections"])<=3:p["layout"]="columns"
        elif len(p["sections"])==1:p["layout"]="focus"
    p["sources"]=[j for j in p.get("sources",[]) if isinstance(j,int) and 1<=j<=len(project["sources"])]
    chart=p.get("chart")
    if chart:
        evidence=" ".join(project["sources"][j-1]["text"] for j in p["sources"])
        vals=chart.get("values",[])
        if not vals or len(vals)!=len(chart.get("categories",[])) or not all(isinstance(v,(int,float)) and str(v) in evidence for v in vals):raise ValueError("图表数据缺少可核验来源，请补充原文。")
    if p.get("table") and (not all(isinstance(row,list) and len(row)==len(p["table"][0]) for row in p["table"]) or len(p["table"])>7):raise ValueError("表格不规则或超过七行")
    return p

def compose(project,folder,cfg,log):
    if "outline" not in project:
        with qwen(cfg,log) as url:outline(project,url,log)
        save(folder/"project.json",project)
    if "suggestions" not in project and (ASSETS/"layout_lora.npz").exists() and Path(cfg["model"]).name.startswith("Qwen3VL-4B"):
        with qwen(cfg,log,["--embeddings","--pooling","last"]) as url:
            project["suggestions"]=ranks(url,project["outline"])
        save(folder/"project.json",project)
    if len(project["pages"])<len(project["outline"]):
        with qwen(cfg,log) as url:
            for i in range(len(project["pages"]),len(project["outline"])):
                log(f"Qwen 排版 {i+1} / {len(project['outline'])}")
                try:page=design_page(project,i,url)
                except (ValueError,TypeError,KeyError) as exc:
                    page=design_page(project,i,url,"修正上一版结构错误："+str(exc)+"。只使用文本和合法的来源序号。")
                project["pages"].append(page);save(folder/"project.json",project)
    produce_art(project,folder,cfg,log)

def produce_art(project,folder,cfg,log):
    policy=project.get("intent",{});mode=policy.get("mode","auto")
    media=project.get("media",[])
    for i,page in enumerate(project["pages"]):
        if media and not page.get("table") and not page.get("chart") and (i==0 or page.get("image_prompt") or page.get("layout") in ("art_left","art_right","full","closing")):
            asset=media[i%len(media)];page.update(image=asset["image"],image_credit=asset)
        if mode in ("original","none"):page["image_prompt"]=""
        if mode=="none":
            page.pop("image",None);page.pop("image_credit",None);continue
        if project.get("subject")=="呆猫八条" and policy.get("role")!="motif" and mode!="draw":
            page["image_prompt"]=""
            if not media and not page.get("image"):
                page["work_url"]="https://www.sina.cn/media/7950264034"
                if i==0 and project.get("art_direction",{}).get("kind")=="print" and (ASSETS/"monotype.png").is_file():
                    page["image"]="@monotype.png"
                    page["notes"]=str(page.get("notes",""))+"\n封面版画是 MOSS 绘制的抽象纸本背景。原作见创作者作品链接。"
            if i==0 and "呆猫八条" not in page.get("title","")+page.get("section",""):
                page["section"]="呆猫八条 · "+page.get("section","")
    # A single character reference should recur as a motif, not cover every
    # page.  Keep the cover and at most two editorial spreads.
    keep={0,min(2,len(project["pages"])-1),min(5,len(project["pages"])-1)}
    for i,page in enumerate(project["pages"]):
        if page.get("image_credit") and i not in keep:
            page.pop("image",None);page.pop("image_credit",None)
    save(folder/"project.json",project)
    if re.search(r"不用插画|不要插画|纯文字|不需要图片|不要图片|no illustrations|text.only",project["topic"],re.I):
        return
    count=sum(bool(p.get("image")) for p in project["pages"])
    for page in project["pages"]:
        if page.get("image_prompt") and not page.get("image") and count<3:
            try:
                brief=project.get("art_direction",{}).get("medium","")
                page["image"]=illustrate(cfg,brief+"; "+page["image_prompt"]+", no typography",log);count+=1
            except Exception as exc:
                # A slow CPU MOSS failure must not throw away an otherwise
                # complete, editable deck.  Keep the page text-only and leave
                # the reason in the activity log.
                log("插画生成失败，继续无图排版："+str(exc))
                page["image"]=""
            save(folder/"project.json",project)

def output(project,folder,cfg,log):
    preview=folder/"preview"
    log("正在导出可编辑 PPTX，并用 LibreOffice 实际渲染")
    temp=folder/"draft.pptx"
    try:build(project,temp)
    except (TypeError,ValueError,KeyError) as exc:
        # Invalid model coordinates can be discarded without losing the semantic content.
        repairable=[p for p in project["pages"] if p.get("objects") and p.get("sections")]
        if not repairable:raise
        for p in repairable:p.pop("objects",None);p["layout"]="rows"
        log("自由布局校验失败，已根据原始内容重排："+str(exc))
        build(project,temp)
    total=render(temp,preview,cfg)
    if total!=len(project["pages"]):raise ValueError("导出与渲染页数不一致")
    temp.replace(folder/"presentation.pptx")
    save(folder/"project.json",project)
    try:
        from html_deck import generate as generate_html
        generate_html(project,folder)
        log("HTML 演示已生成："+str(folder/"html"/"index.html"))
    except Exception as exc:
        log("HTML 演示生成失败："+str(exc)[:160])

def review(project,folder,cfg,log,indices=None):
    indices=list(range(len(project["pages"]))) if indices is None else list(indices)
    if not Path(cfg["projection"]).is_file():raise ValueError("缺少视觉投影文件，无法执行 Qwen 视觉审查。")
    results=[];changed=[]
    with qwen(cfg,log,["--mmproj",cfg["projection"],"--no-mmproj-offload"]) as url:
        for i in indices:
            log(f"视觉检查 {i+1} / {len(project['pages'])}")
            p=project["pages"][i]
            r=chat(url,"检查真实渲染页的可读性、截断、遮挡、图片形变、字体、拥挤、图表与配色。仅在清楚看到严重可读性问题时需要重排。排除故意留白和装饰。输出 JSON {严重问题:布尔值,观察:简短具体描述,建议布局:rows或columns或focus或path}。",folder/"preview"/f"{i+1:03}.png",280)
            results.append({"page":i+1,**r})
            if r.get("严重问题") is True and p.get("sections") and not any(p.get(k) for k in ("table","chart","image")) and p.get("layout") not in ("cover","closing"):
                layout=r.get("建议布局")
                if layout in ("rows","columns","focus","path") and layout!=p.get("layout"):
                    p["layout"]=layout;p.pop("objects",None);changed.append(i)
    if changed:
        output(project,folder,cfg,log)
        with qwen(cfg,log,["--mmproj",cfg["projection"],"--no-mmproj-offload"]) as url:
            for i in changed:
                r=chat(url,'复核排版修正后的页面是否仍存在可见遮挡或截断。返回 {"严重问题":false,"观察":"简述"}。',folder/"preview"/f"{i+1:03}.png",220)
                results.append({"page":i+1,"revision":2,**r})
    save(folder/"review.json",results)
    latest={r["page"]:r for r in results}
    pending=[str(i) for i,r in latest.items() if r.get("严重问题") is True]
    log("渲染审查完成"+("，仍需人工确认页码 "+", ".join(pending) if pending else ""))
    return results

