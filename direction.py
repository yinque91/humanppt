"""Deck-wide visual direction and native editorial composition."""
import json
import re
from pathlib import Path
from PIL import Image
from pptx.util import Pt
from models import ASSETS

def direction(style,topic):
    text=style if style and style!="自动" else topic
    if re.search("水墨|古风|宋代|工笔|宣纸|诗词|山水",text):
        kind="folio";colors=("F2EFE4","253C33","904634");font="宋体";medium="Chinese ink wash on unbleached paper, restrained cinnabar, asymmetrical negative space"
    elif re.search("画册|版画|艺术|可爱|萌系|少女|猫|动漫|手绘|手账|插画|拼贴|呆毛|绘本|Q版",text):
        kind="print";colors=("FBF4E5","1C3281","AE372C");font="黑体";medium="hand-pulled editorial monotype, saturated ultramarine and vermilion ink, warm uncoated paper, imperfect print edges"
    elif re.search("商务|专业|战略|金融|投资|咨询|研究|科研|学术|统计|报告|工程",text):
        kind="report";colors=("FAFAF7","162F37","226B65");font="微软雅黑";medium="documentary editorial illustration, precise scale, muted petrol and graphite, no decorative characters"
    else:
        kind="editorial";colors=("F7F5EF","293739","833D30");font="微软雅黑";medium="editorial art directed to the brief: "+text
    if kind=="print":
        original=colors
        try:
            profiles=json.loads((ASSETS/"aesthetic_profiles.json").read_text("utf-8"))
            fam=max(profiles.get("families",[]),key=lambda x:float(x.get("saturation") or 0))
            pal=[c for c in fam.get("palette",[]) if re.fullmatch("[0-9A-Fa-f]{6}",str(c))]
            if len(pal)>=3:
                def lum(c):return (int(c[0:2],16)*.2126+int(c[2:4],16)*.7152+int(c[4:6],16)*.0722)
                pal=sorted(pal,key=lum)
                bg,ink=pal[-1],pal[0]
                accent=max(pal[1:-1],key=lambda c:max(int(c[0:2],16),int(c[2:4],16),int(c[4:6],16))-min(int(c[0:2],16),int(c[2:4],16),int(c[4:6],16)))
                ratio=(max(lum(bg),lum(ink))+.05)/(min(lum(bg),lum(ink))+.05)
                if ratio>=4.5:
                    colors=(bg,ink,accent)
        except (OSError,ValueError,TypeError):
            colors=original
    return dict(kind=kind,theme=dict(zip(("background","ink","accent","font"),(*colors,font))),medium=medium)

def fit_art(c,path,x,y,w,h,contain):
    if not contain:return c.pic(path,x,y,w,h)
    with Image.open(path) as im:
        scale=min(w/im.width,h/im.height);a,b=im.width*scale,im.height*scale
    c.s.shapes.add_picture(str(path),Pt(x+(w-a)/2),Pt(y+(h-b)/2),Pt(a),Pt(b))

def spread(c,p,art,kind,index):
    """Place the title and text using the same family grid throughout the deck."""
    title=p["title"];lead=p.get("lead","");section=p.get("section","")
    rows=p.get("sections",[]);layout=p.get("layout","rows")
    visual=kind!="report";folio=kind=="folio"
    if p.get("objects") or p.get("chart") or p.get("table"):return False
    if layout in ("cover","closing") or (index==0 and not rows):
        if art:
            # Full-bleed opening: image owns the page, typography sits in a
            # deliberate solid band instead of being squeezed into a sidebar.
            c.pic(art,0,0,960,540)
            c.rect(0,330,650,180,c.ink)
            c.text(48,344,560,26,section,14,True,c.bg)
            c.text(46,378,590,78,title,42,not folio,c.bg)
            c.text(48,464,570,32,lead,17,False,c.bg)
        else:
            c.rect(0,0,430,540,c.ink)
            c.text(46,72,330,30,section,14,True,c.bg)
            c.text(44,120,340,250,title,46,not folio,c.bg)
            c.text(46,392,330,110,lead,18,False,c.bg)
        return
    # Free-position pages and data exhibits retain their native editable objects.
    if art:
        left=layout=="art_left"
        ax=0 if left else 548;tx=456 if left else 44
        fit_art(c,art,ax,0,412,540,bool(p.get("image_credit")))
        c.text(tx,40,440,26,section,14,True,c.accent)
        c.text(tx,84,448,112,title,35,not folio)
        c.text(tx,204,446,72,lead,18)
        h=218/max(len(rows),1)
        for j,(head,body) in enumerate(rows):
            c.text(tx,284+j*h,115,h-3,head,16,True,c.accent)
            c.text(tx+120,284+j*h,326,h-3,body,16)
        return
    if visual:
        if rows and index%4==0 and len(rows)<=2:
            # Manifesto page: one statement, a lot of air, no card grid.
            c.rect(48,52,6,430,c.accent)
            c.text(86,58,780,30,section,15,True,c.accent)
            c.text(84,108,800,232,title,56,not folio)
            c.text(86,360,720,112,lead,23)
            c.text(884,486,54,24,f"{index+1:02}",13,True,c.accent)
            return
        if rows and index%4==1 and len(rows)<=3:
            # Dark editorial panel: one strong visual block, text on the right.
            c.rect(0,0,300,540,c.ink)
            c.text(38,58,220,30,section,14,True,c.bg)
            c.text(36,108,230,220,title,34,not folio,c.bg)
            c.text(38,350,224,130,lead,17,False,c.bg)
            for j,(head,body) in enumerate(rows):
                y=64+j*148
                c.text(340,y,580,28,head,22,True,c.accent)
                c.text(340,y+36,580,92,body,18)
            return
        # A catalogue uses an outer margin for folios and an asymmetric reading spread.
        c.text(45,40,660,30,section,15,True,c.accent);c.text(857,40,75,34,f"{index+1:02}",18,True,c.accent)
        c.rect(44,91,870,2,c.ink)
        if layout in ("columns","path") and 1<len(rows)<=4:
            c.text(44,116,858,89,title,38,not folio);c.text(46,216,838,65,lead,19)
            w=870/len(rows)
            for j,(head,body) in enumerate(rows):
                x=44+j*w
                if j:c.rect(x-10,302,1,175,c.accent)
                c.text(x,310,w-26,62,head,22,True,c.accent)
                c.text(x,379,w-26,112,body,18)
            return
        if layout=="quote" and not rows:
            c.text(76,148,814,192,title,52,not folio)
            c.text(82,382,750,112,lead,23)
            return
        c.text(44,124,375,200,title,42,not folio)
        c.text(46,344,365,126,lead,20)
        if rows:
            h=345/len(rows)
            for j,(head,body) in enumerate(rows):
                y=126+j*h;c.text(483,y,420,32,head,20,True,c.accent)
                c.text(483,y+36,418,h-39,body,18)
        return
    c.text(56,33,802,26,section,14,True,c.accent);c.text(876,33,60,26,f"{index+1:02}",13)
    c.text(54,77,858,85,title,34,True);c.text(56,168,845,65,lead,19)
    if rows:
        if layout in ("columns","path") and len(rows)<=3:
            w=844/len(rows)
            for j,(head,body) in enumerate(rows):
                x=56+j*w;c.rect(x,270,w-24,3,c.accent);c.text(x,288,w-24,65,head,23,True);c.text(x,362,w-25,129,body,19)
        else:
            h=238/len(rows)
            for j,(head,body) in enumerate(rows):
                y=252+j*h;c.rect(56,y,844,1,c.accent);c.text(56,y+8,245,h-10,head,20,True);c.text(314,y+8,583,h-10,body,19)

