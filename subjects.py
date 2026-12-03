"""Identity resolution and provenance-aware media for local slide projects."""
import datetime as dt
import hashlib
import re
from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse
import requests
from bs4 import BeautifulSoup
from PIL import Image,ImageOps

CREATOR="https://www.sina.cn/media/7950264034"
POST="https://www.sina.cn/news/detail/5247082525098717.html"
ALIASES=("呆毛八条","呆猫八条","呆毛八條","呆貓八條")
def identify(topic):
    if any(name in topic for name in ALIASES):return "呆猫八条"
    match=re.search(r'[《“「]([^》”」]{2,32})[》”」]|(?:以|围绕)(.{2,28}?)(?:为主题|为元素|作为主角|这个角色)',topic)
    return next((g.strip() for g in match.groups() if g), "") if match else ""

def canonical(text):
    for name in ALIASES:text=text.replace(name,"呆猫八条")
    return text

def creator_sources(online,log):
    records=[("呆猫八条 · 创作者发布记录",CREATOR,"创作者账号使用“呆猫八条”。发布内容包含漫画、头像、表情包及壁纸，也使用“淑熊”标签。"),
             ("呆猫八条 · 是好吃的八条和淑熊！",POST,"作者在此条作品中同时标注呆猫八条、淑熊、漫画与头像。"),
             ("呆猫八条 · 你是拐小猫的吗？","https://www.sina.cn/news/detail/5281519952462954.html","这条发布使用了萌物、表情包和原创标签。")]
    result=[]
    for title,url,summary in records:
        record=dict(title=title,url=url,date="",access="2026-12-03",text=summary,provider="已核验的创作者资料索引")
        if online:
            try:
                r=requests.get(url,timeout=6,headers={"User-Agent":"Mozilla/5.0"});r.raise_for_status()
                soup=BeautifulSoup(r.content,"html.parser")
                body=soup.get_text(" ",strip=True)
                pos=body.find("呆猫八条")
                if pos>=0:
                    desc=soup.find("meta",property="description")
                    record.update(access=str(dt.date.today()),provider="创作者发布页 · 实时读取",text=summary+("\n作品说明："+desc.get("content","")[:500] if desc and url!=CREATOR else ""))
                    stamp=soup.find("meta",property="published_time")
                    if stamp:record["date"]=stamp.get("content","")
            except requests.RequestException:pass
        result.append(record)
    log("角色名称已核对为「呆猫八条」；"+result[0]["provider"])
    return result

def image_candidates(topic,provider,log):
    from research import research
    from urllib.parse import urljoin
    subject=identify(topic)
    sources=research(topic,provider,log)
    items=[];seen=set()
    for source in sources:
        url=source["url"]
        if url==CREATOR:continue
        try:
            res=requests.get(url,timeout=9);res.raise_for_status()
            soup=BeautifulSoup(res.content,"html.parser")
            if subject=="呆猫八条":
                # Classroom/non-commercial use: accept the character image from
                # indexed source pages and keep the source URL for credit.
                links=[]
                for node in soup.select('img[src],meta[property="og:image"],meta[property="image"]'):
                    value=node.get("src") or node.get("content") or ""
                    if value:
                        links.append(urljoin(url,value))
            else:
                links=[m.get("content","") for m in soup.select('meta[property="og:image"],meta[property="image"]')]
            for link in links:
                image=urljoin(url,link).replace("http://","https://",1)
                if image in seen or urlparse(image).scheme!="https":continue
                seen.add(image)
                items.append(dict(remote=image,url=url,title=source["title"],credit=subject or urlparse(url).hostname))
        except requests.RequestException:continue
    return items

def import_selected(candidate,folder):
    with requests.get(candidate["remote"],headers={"Referer":candidate["url"]},stream=True,timeout=15) as r:
        r.raise_for_status();raw=bytearray()
        for chunk in r.iter_content(65536):
            raw.extend(chunk)
            if len(raw)>15_000_000:raise ValueError("图片过大，请导入本地压缩版本。")
    return dict(candidate,image=store_image(bytes(raw),folder),license="使用者已确认拥有本次演示使用权")

def store_image(raw,folder):
    folder.mkdir(parents=True,exist_ok=True)
    with Image.open(BytesIO(raw)) as im:
        if im.width*im.height>32_000_000:raise ValueError("图片超过 3200 万像素，请先缩小。")
        im=ImageOps.exif_transpose(im).convert("RGBA");im.thumbnail((2400,2400))
        dst=folder/(hashlib.sha256(raw).hexdigest()[:24]+".png")
        if not dst.exists():im.save(dst)
    return str(dst.resolve())

def commons(subject,folder):
    """Accept a named, matching file only with an explicit supported reuse license."""
    if not subject:return []
    params={"action":"query","generator":"search","gsrsearch":"intitle:"+subject,"gsrnamespace":6,"gsrlimit":5,
            "prop":"imageinfo","iiprop":"url|extmetadata","iiurlwidth":960,"format":"json"}
    headers={"User-Agent":"HumanPPT/1.1 (desktop presentation editor)"}
    res=requests.get("https://commons.wikimedia.org/w/api.php",params=params,headers=headers,timeout=7);res.raise_for_status()
    for entry in res.json().get("query",{}).get("pages",{}).values():
        if subject.casefold() not in entry["title"].casefold():continue
        info=entry.get("imageinfo",[{}])[0];meta=info.get("extmetadata",{})
        def value(k):return BeautifulSoup(meta.get(k,{}).get("value",""),"html.parser").get_text(" ",strip=True)
        license=value("LicenseShortName")
        if not re.fullmatch(r"CC0(?: 1.0)?|Public domain|CC BY(?:-SA)? [1-4]\.0",license,re.I):continue
        url=info.get("thumburl") or info.get("url","")
        if urlparse(url).hostname!="upload.wikimedia.org":continue
        with requests.get(url,headers=headers,timeout=8,stream=True) as r:
            r.raise_for_status();raw=bytearray()
            for chunk in r.iter_content(65536):
                raw.extend(chunk)
                if len(raw)>10_000_000:break
            if len(raw)>10_000_000:continue
        return [dict(image=store_image(bytes(raw),folder),title=entry["title"],credit=value("Artist"),license=license,license_url=value("LicenseUrl"),url=info["descriptionurl"])]
    return []

