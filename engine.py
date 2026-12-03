import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
import sys
from PIL import ImageFont, Image
from pptx import Presentation
from pptx.util import Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE
from pptx.enum.chart import XL_CHART_TYPE, XL_DATA_LABEL_POSITION
from pptx.chart.data import CategoryChartData
from pptx.oxml.xmlchemy import OxmlElement
from pptx.oxml.ns import qn
from lxml import etree
import pypdfium2 as pdfium
from models import ASSETS, NO_WINDOW, save
from direction import spread
from lxml import etree

FONTS={"微软雅黑":("msyh.ttc","msyhbd.ttc","Microsoft YaHei"),"黑体":("simhei.ttf","simhei.ttf","SimHei"),"宋体":("simsun.ttc","simsun.ttc","SimSun")}
def rgb(s): return RGBColor.from_string(s.lstrip("#"))
def lines(text,font,width):
    output=[]
    for paragraph in str(text).splitlines() or [""]:
        line=""
        for token in re.findall(r"[a-zA-Z0-9.,%_/-]+|.",paragraph):
            if line and font.getlength(line+token)>width:
                output.append(line.rstrip()); line=""
            if font.getlength(token)>width:
                for ch in token:
                    if line and font.getlength(line+ch)>width: output.append(line); line=""
                    line+=ch
            else: line+=token
        output.append(line.strip())
    return output

class Canvas:
    def __init__(self,slide,theme):
        self.s=slide; self.theme=theme
        self.bg=theme["background"]; self.ink=theme["ink"]; self.accent=theme["accent"]
        slide.background.fill.solid(); slide.background.fill.fore_color.rgb=rgb(self.bg)
        self.faces=FONTS.get(theme.get("font"),FONTS["微软雅黑"])
    def text(self,x,y,w,h,string,size=20,bold=False,color=None):
        if not string: return
        path=Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"/self.faces[bool(bold)]
        while size>=10:
            f=ImageFont.truetype(str(path),round(size*2))
            wrapped=lines(string,f,w*2-4)
            if len(wrapped)*size*1.3<=h: break
            size-=.5
        else: raise ValueError("文字超出可读范围，请缩短："+str(string)[:40])
        box=self.s.shapes.add_textbox(*map(Pt,(x,y,w,h)))
        tf=box.text_frame; tf.word_wrap=False; tf.auto_size=MSO_AUTO_SIZE.NONE
        tf.margin_top=tf.margin_left=tf.margin_right=tf.margin_bottom=0
        for i,line in enumerate(wrapped):
            p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
            p.space_before=p.space_after=Pt(0); p.line_spacing=Pt(size*1.3)
            run=p.add_run(); run.text=line
            run.font.name=self.faces[2]; run.font.size=Pt(size); run.font.bold=bold
            run.font.color.rgb=rgb(color or self.ink)
            ea=OxmlElement("a:ea"); ea.set("typeface",self.faces[2]); run._r.get_or_add_rPr().append(ea)
    def rect(self,x,y,w,h,fill):
        r=self.s.shapes.add_shape(MSO_SHAPE.RECTANGLE,*map(Pt,(x,y,w,h)))
        r.fill.solid();r.fill.fore_color.rgb=rgb(fill);r.line.fill.background()
    def pic(self,path,x,y,w,h):
        with Image.open(path) as im: ratio=im.width/im.height
        p=self.s.shapes.add_picture(str(path),Pt(x),Pt(y),Pt(w),Pt(h))
        if ratio>w/h: p.crop_left=p.crop_right=(1-w/h/ratio)/2
        else: p.crop_top=p.crop_bottom=(1-ratio/(w/h))/2
    def table(self,rows,x,y,w,h):
        n=len(rows); cols=len(rows[0]); t=self.s.shapes.add_table(n,cols,*map(Pt,(x,y,w,h))).table
        for i,row in enumerate(rows):
            for j,value in enumerate(row):
                c=t.cell(i,j); c.text=str(value); c.fill.solid();c.fill.fore_color.rgb=rgb(self.ink if not i else self.bg)
                c.margin_left=c.margin_right=Pt(9); c.vertical_anchor=MSO_ANCHOR.MIDDLE
                for p in c.text_frame.paragraphs:
                    for r in p.runs:
                        r.font.name=self.faces[2];r.font.size=Pt(15);r.font.bold=not i;r.font.color.rgb=rgb(self.bg if not i else self.ink)
    def chart(self,data,x,y,w,h):
        d=CategoryChartData(); d.categories=data["categories"];d.add_series(data["unit"],data["values"])
        kind={"line":XL_CHART_TYPE.LINE_MARKERS,"bar":XL_CHART_TYPE.BAR_CLUSTERED}.get(data.get("type"),XL_CHART_TYPE.COLUMN_CLUSTERED)
        ch=self.s.shapes.add_chart(kind,*map(Pt,(x,y,w,h)),d).chart
        ch.has_title=False;ch.has_legend=False;ch.value_axis.has_major_gridlines=True
        ch.value_axis.minimum_scale=min(0,min(data["values"])*1.25)
        p=ch.plots[0];p.has_data_labels=True
        p.data_labels.position=XL_DATA_LABEL_POSITION.ABOVE if kind==XL_CHART_TYPE.LINE_MARKERS else XL_DATA_LABEL_POSITION.OUTSIDE_END
        p.data_labels.font.size=Pt(14)
        ch.value_axis.maximum_scale=max(0,max(data["values"])*1.3) or 1
        ch.series[0].format.fill.solid();ch.series[0].format.fill.fore_color.rgb=rgb(self.accent)
        ch.font.name=self.faces[2];ch.font.size=Pt(13)

def add_transition(slide, kind="fade"):
    """Add a real PowerPoint slide transition (not a rendered animation)."""
    el=slide._element
    for old in el.findall(qn('p:transition')):
        el.remove(old)
    ns="http://schemas.microsoft.com/office/powerpoint/2010/main"
    mc="http://schemas.openxmlformats.org/markup-compatibility/2006"
    trans=etree.Element(qn('p:transition'),nsmap={"p14":ns,"mc":mc})
    trans.set('spd','med');trans.set('{'+ns+'}dur','800')
    trans.set('{'+mc+'}Ignorable','p14');trans.set('advClick','1')
    if kind=="morph":
        morph=etree.SubElement(trans,'{'+ns+'}morph')
        morph.set('option','byObject')
    else:
        trans.append(OxmlElement('p:'+kind))
    existing=el.find(qn("p:timing"))
    if existing is None:existing=el.find(qn("p:extLst"))
    el.insert(el.index(existing),trans) if existing is not None else el.append(trans)

def build(project,target):
    deck=Presentation();deck.slide_width=Pt(960);deck.slide_height=Pt(540)
    pages=project["pages"];sources=project.get("sources",[])
    for i,page in enumerate(pages):
        if str(page.get("section") or "").strip() in ("", "小节"):
            page["section"]=["开场","个人优势","行动方案","班级愿景","结尾"][i%5]
        for j,row in enumerate(page.get("sections",[])):
            if str(row[0]).strip() in ("标签","小节","要点","内容","说明","标题"):
                row[0]=["我的做法","可验证的证据","带来的改变","下一步"][j%4]
        slide=deck.slides.add_slide(deck.slide_layouts[6])
        add_transition(slide, ["morph","fade","morph"][i%3])
        theme=dict(project["theme"]); theme.update(page.get("theme",{}))
        c=Canvas(slide,theme);layout=page.get("layout","rows")
        art=page.get("image","")
        if page.get("table") or page.get("chart"):layout="evidence"
        if art.startswith("@"): art=ASSETS/art[1:]
        sections=page.get("sections",[]); note=page.get("notes","")
        refs=[sources[j-1] for j in page.get("sources",[]) if isinstance(j,int) and 1<=j<=len(sources)]
        slide.notes_slide.notes_text_frame.text=note+"\n"+"\n".join(f'{s["title"]}　{s.get("date") or "日期未注明"}　{s["url"]}　访问 {s.get("access","")}' for s in refs)
        asset=page.get("image_credit")
        if asset:
            slide.notes_slide.notes_text_frame.text+="\n图像："+ " · ".join(str(asset.get(k,"")) for k in ("title","credit","license","license_url","url"))
        if page.get("work_url"):
            slide.notes_slide.notes_text_frame.text+="\n创作者作品页："+page["work_url"]
            if i in (0,len(pages)-1):
                c.text(52,504,330,26,"查看创作者作品 ↗",13,True,c.accent)
                slide.shapes[-1].text_frame.paragraphs[0].runs[0].hyperlink.address=page["work_url"]
        if project.get("art_direction") and spread(c,page,art,project["art_direction"]["kind"],i) is not False:
            continue
        if layout=="cover" or layout=="closing":
            if art: c.pic(art,450,0,510,540)
            c.rect(40,74,52,5,c.accent)
            c.text(40,96,392,62,page.get("section",""),16,True,c.accent)
            c.text(40,170,405 if art else 840,200,page["title"],44,True)
            c.text(42,392,375 if art else 790,108,page.get("lead",""),19)
            continue
        if layout in ("art_left","art_right","full") and art:
            if layout=="full":
                c.pic(art,0,0,960,540)
                c.rect(42,356,650,142,c.ink)
                c.text(64,376,600,28,page.get("section",""),14,True,c.bg)
                c.text(62,406,620,52,page["title"],30,True,c.bg)
                c.text(64,466,600,24,page.get("lead",""),15,False,c.bg)
            elif layout=="art_left":
                c.pic(art,0,0,470,540)
                c.text(520,72,390,26,page.get("section",""),14,True,c.accent)
                c.text(520,112,390,140,page["title"],34,True)
                c.text(520,258,390,72,page.get("lead",""),17)
                for j,(head,body) in enumerate(sections[:2]):
                    c.text(520,352+j*68,390,22,head,16,True,c.accent)
                    c.text(520,376+j*68,390,46,body,14)
            else:
                c.pic(art,490,0,470,540)
                c.text(42,72,390,26,page.get("section",""),14,True,c.accent)
                c.text(42,112,390,140,page["title"],34,True)
                c.text(42,258,390,72,page.get("lead",""),17)
                for j,(head,body) in enumerate(sections[:2]):
                    c.text(42,352+j*68,390,22,head,16,True,c.accent)
                    c.text(42,376+j*68,390,46,body,14)
            add_transition(slide,"morph")
            continue
        if layout=="quote":
            c.text(58,100,820,30,page.get("section",""),14,True,c.accent)
            c.text(56,170,840,180,page["title"],54,True)
            c.rect(58,374,64,5,c.accent)
            c.text(58,400,780,74,page.get("lead",""),23)
            continue
        c.text(42,28,830,25,page.get("section",""),13,True,c.accent)
        c.text(890,26,60,26,f"{i+1:02d}",13,True,c.accent)
        c.text(40,62,882,76,page["title"],32,True)
        c.text(42,145,875,65,page.get("lead",""),19)
        y=226; h=273
        if page.get("objects"):
            for obj in page["objects"]:
                x,oy,w,oh=obj["box"]
                if not (0<=x<x+w<=960 and 0<=oy<oy+oh<=540): raise ValueError("对象越界")
                if obj["kind"]=="text": c.text(x,oy,w,oh,obj["text"],obj.get("size",20),obj.get("bold",False))
                elif obj["kind"]=="rect": c.rect(x,oy,w,oh,obj.get("fill",c.accent))
                elif obj["kind"]=="image" and art:c.pic(art,x,oy,w,oh)
                elif obj["kind"]=="chart" and page.get("chart"):c.chart(page["chart"],x,oy,w,oh)
                elif obj["kind"]=="table" and page.get("table"):c.table(page["table"],x,oy,w,oh)
            continue
        if page.get("table"):
            c.table(page["table"],42,y,870,h); continue
        if page.get("chart"):
            c.chart(page["chart"],40,y,550,h)
            for k,(head,body) in enumerate(sections[:2]):
                c.text(630,y+16+k*124,283,40,head,19,True,c.accent)
                c.text(630,y+56+k*124,283,75,body,16)
            continue
        if art:
            c.pic(art,615,204,300,300)
        width=535 if art else 870
        n=max(1,len(sections))
        if layout in ("columns","path") and not art:
            col=(width-26*(n-1))/n
            for j,(head,body) in enumerate(sections):
                x=42+j*(col+26); c.rect(x,y,col,2,c.accent)
                c.text(x,y+20,col,52,f"{j+1:02d}" if layout=="path" else head,26,True,c.accent)
                if layout=="path": c.text(x,y+80,col,65,head,21,True)
                top=y+(150 if layout=="path" else 95)
                c.text(x,top,col,y+h-top,body,19)
        elif layout=="focus" and len(sections)>1 and not art:
            head,body=sections[0];c.rect(42,y,360,h,c.ink)
            c.text(62,y+24,320,90,head,32,True,c.bg);c.text(62,y+120,320,140,body,19,False,c.bg)
            row=h/(n-1)
            for j,(head,body) in enumerate(sections[1:]):
                c.text(448,y+j*row,460,44,head,21,True,c.accent)
                c.text(448,y+48+j*row,455,row-50,body,17)
        else:
            row=h/n
            for j,(head,body) in enumerate(sections):
                top=y+j*row;c.rect(42,top,width,1,c.accent)
                c.text(42,top+10,width*.32,row-12,head,20,True)
                c.text(55+width*.32,top+10,width*.66-12,row-12,body,18)
    deck.save(target)

def office_path(cfg):
    candidates=[cfg.get("office"),Path(sys.executable).parent/"office/program/soffice.exe",Path(sys.executable).parent/"office/LibreOffice/program/soffice.exe",Path("C:/Program Files/LibreOffice/program/soffice.exe"),shutil.which("soffice")]
    return next((Path(p) for p in candidates if p and Path(p).is_file()),None)

def render(pptx,folder,cfg):
    exe=office_path(cfg)
    if not exe: raise RuntimeError("请在本地模型设置中指定 LibreOffice 的 soffice.exe，以渲染导出文件。")
    folder.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        root=Path(tmp)
        args=[exe,"-env:UserInstallation="+(root/"profile").as_uri(),"--headless","--convert-to","pdf","--outdir",root,pptx]
        subprocess.run(args,check=True,timeout=240,creationflags=NO_WINDOW,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        source=Presentation(pptx);checks=[]
        with pdfium.PdfDocument(root/(pptx.stem+".pdf")) as doc:
            for i,page in enumerate(doc):
                text=page.get_textpage()
                canonical=lambda s:re.sub(r"\s+","",s).casefold()
                visible=canonical(text.get_text_bounded())
                misses=[]
                for shape in source.slides[i].shapes:
                    values=[p.text for p in shape.text_frame.paragraphs] if shape.has_text_frame else []
                    if shape.has_table:values=[cell.text for cell in shape.table.iter_cells()]
                    misses.extend(v for v in values if v.strip() and canonical(v) not in visible)
                width,height=page.get_size();outside=0
                for j in range(text.count_chars()):
                    left,bottom,right,top=text.get_charbox(j)
                    if right>width+1 or top>height+1 or left< -1 or bottom< -1:outside+=1
                checks.append({"page":i+1,"outside_characters":outside,"unmatched_text":misses})
                text.close()
                bitmap=page.render(scale=1.25);bitmap.to_pil().save(folder/f"{i+1:03}.png");bitmap.close();page.close()
            save(folder.parent/"render-check.json",checks)
            return len(doc)

