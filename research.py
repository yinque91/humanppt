import datetime as dt
import re
import zipfile
from pathlib import Path
from urllib.parse import urlparse
from xml.etree import ElementTree as ET
import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader
from subjects import canonical,identify,creator_sources

def local_source(filename):
    p=Path(filename)
    if p.suffix.lower()==".pdf":
        text="\n".join(page.extract_text() or "" for page in PdfReader(p).pages[:100])
    elif p.suffix.lower()==".docx":
        with zipfile.ZipFile(p) as z:
            xml=ET.fromstring(z.read("word/document.xml"))
            text="\n".join(x.text or "" for x in xml.iter() if x.tag.endswith("}t"))
    else:
        try: text=p.read_text("utf-8-sig")
        except UnicodeDecodeError: text=p.read_text("gb18030")
    if not text.strip(): raise ValueError(p.name+" 没有可提取文字")
    return dict(title=p.name,url=p.as_uri(),date="",access=str(dt.date.today()),text=text[:24000])

def research(topic, provider,log):
    topic=canonical(topic)
    entity=identify(topic)
    if entity=="呆猫八条":return creator_sources(True,log)
    headers={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) HumanPPT/1.0"}
    # A sentence such as “以呆毛八条为元素的竞选班干部 PPT” must search the
    # named subject, not the first character “以”.  Keep the full sentence for
    # relevance, but use the proper phrase for the provider query.
    match=re.search(r"以(.{2,24}?)(?:为|作为).*?(?:元素|主题)",topic)
    search_topic=match.group(1).strip() if match else topic.split("，")[0].split(",")[0].strip()
    if entity:search_topic=entity
    if not search_topic:
        search_topic=topic
    # Strip task words so “帮我生成一个介绍中国文化的英语ppt” searches
    # “中国文化”, not the whole instruction sentence.
    cleaned=re.sub(r"帮我|请|生成|制作|做一个|做一份|一个|一份|介绍|关于|的|英语|英文|中文|ppt|PPT|演示|文稿|幻灯片|网页|报告", " ", search_topic)
    cleaned=re.sub(r"\s+", " ", cleaned).strip(" ，,。.;；")
    if cleaned:
        search_topic=cleaned
    snippets={}
    if provider.startswith("https://") or provider.startswith("http://127.0.0.1"):
        r=requests.get(provider.rstrip("/")+"/search",params={"q":search_topic,"format":"json"},timeout=18)
        r.raise_for_status()
        rows=r.json()["results"][:12]
        links=[v["url"] for v in rows]
        snippets={v["url"]:v.get("content","") for v in rows}
    else:
        try:
            r=requests.get("https://www.bing.com/search",params={"q":search_topic,"format":"rss"},headers=headers,timeout=18)
            r.raise_for_status()
            root=ET.fromstring(r.content)
            items=root.findall(".//item")
            links=[n.text for n in root.findall(".//item/link") if n.text]
            for item in items:
                link=(item.findtext("link") or "").strip()
                if link:
                    snippets[link]=(item.findtext("title") or "")+"。 "+(item.findtext("description") or "")
        except (requests.RequestException,ET.ParseError):
            links=[]
    if not links or (snippets and not any(search_topic.casefold() in s.casefold() for s in snippets.values())):
        try:
            r=requests.get("https://html.duckduckgo.com/html/",params={"q":search_topic},headers=headers,timeout=18)
            r.raise_for_status()
            soup=BeautifulSoup(r.content,"html.parser")
            for a in soup.select("a.result__a"):
                link=a.get("href","")
                from urllib.parse import parse_qs
                link=parse_qs(urlparse(link).query).get("uddg",[link])[0]
                if link.startswith(("https://","http://")):
                    links.append(link)
                    snippets[link]=a.get_text(" ",strip=True)
        except requests.RequestException:
            pass
    # Official statistical bulletins are linked from a stable index; their URLs change monthly.
    if any(w in topic for w in ("软件业","软件行业","信息技术服务")):
        index="https://wap.miit.gov.cn/gxsj/tjfx/rjy/index.html"
        from urllib.parse import urljoin
        try:
            index_page=requests.get(index,timeout=12,headers=headers)
            tree=BeautifulSoup(index_page.content,"html.parser")
            bulletins=[(a.get_text(strip=True),urljoin(index,a["href"])) for a in tree.select("a[href]") if "软件业" in a.get_text(strip=True)]
            years=re.findall(r"20\d\d",topic)
            bulletins.sort(key=lambda a:(not any(y in a[0] for y in years),"月" in a[0]))
            links=[u for _,u in bulletins[:5]]+links
        except requests.RequestException:pass
    def rank(link): return not any(x in (urlparse(link).hostname or "") for x in (".gov.",".edu.",".ac.","who.int","un.org","doi.org"))
    key_terms=set(re.findall(r"[a-zA-Z]{3,}",search_topic.lower()))
    for piece in re.findall(r"[\u4e00-\u9fff]+",search_topic):
        key_terms.update(piece[i:i+2] for i in range(len(piece)-1))
    def relevant(title,body):
        if not key_terms:return True
        hay=(title+" "+body[:4000]).lower()
        score=sum(term in hay for term in key_terms)/len(key_terms)
        return score>=.55 and (any(term in title.lower() for term in key_terms) or score>=.8)
    sources=[]
    for url in sorted(set(links),key=lambda u:(rank(u),links.index(u)))[:8]:
        try:
            with requests.get(url,headers=headers,stream=True,timeout=8) as r:
                r.raise_for_status()
                if "html" not in r.headers.get("content-type",""): continue
                chunks=bytearray()
                for c in r.iter_content(32768):
                    chunks.extend(c)
                    if len(chunks)>1200000: break
                soup=BeautifulSoup(bytes(chunks),"html.parser")
            for tag in soup(["script","style","header","footer","nav"]): tag.decompose()
            body=" ".join(x.get_text(" ",strip=True) for x in soup.select("article p, main p, p"))
            title=soup.title.get_text(strip=True) if soup.title else url
            if len(body)<120 or not relevant(title,body): continue
            stamp=soup.find("meta",property="article:published_time") or soup.find("time")
            date=(stamp.get("content") or stamp.get("datetime") or stamp.get_text(strip=True)) if stamp else ""
            if not date:
                found=re.search(r"(?:发布时间|发布日期|时间)\s*[:：]?\s*(20\d\d[-年/]\d{1,2}[-月/]\d{1,2})",soup.get_text(" ",strip=True))
                if found:date=found.group(1)
            sources.append(dict(title=title,url=url,date=date,access=str(dt.date.today()),text=body[:6000]))
            if len(sources)==4: break
        except (requests.RequestException,ValueError): continue
    if not sources:
        # Search snippets are real search results, but they are not full-text
        # verification. Keep the label explicit so the deck cannot pretend
        # that a snippet was an independently checked page.
        for url in links[:8]:
            snippet=str(snippets.get(url) or "").strip()
            if len(snippet)>=36:
                title=(snippet.split("。",1)[0] or url)[:160]
                if search_topic and search_topic not in (title+" "+snippet) and not relevant(title,snippet):
                    continue
                sources.append(dict(
                    title=title,
                    url=url, date="", access=str(dt.date.today()),
                    text=snippet[:3000],
                    provider="搜索摘要 · 未核验全文"))
        if sources:
            log("正文抓取受限，使用搜索引擎返回的摘要并标注未核验全文")
    if not sources:
        try:
            res=requests.get("https://api.crossref.org/works",params={"query.bibliographic":search_topic,"rows":8,"filter":"has-abstract:true"},timeout=18)
            res.raise_for_status()
            for item in res.json()["message"]["items"]:
                title=" ".join(item.get("title",[]));abstract=BeautifulSoup(item.get("abstract",""),"html.parser").get_text(" ",strip=True)
                if len(abstract)<100 or not relevant(title,abstract):continue
                date="-".join(map(str,item.get("published",{}).get("date-parts",[[]])[0]))
                sources.append(dict(title=title,url=item["URL"],date=date,access=str(dt.date.today()),text=abstract[:5500],provider="Crossref · 作者摘要"))
                if len(sources)>=3:break
        except requests.RequestException:pass
    if not sources:
        from models import ASSETS
        import json
        for src in json.loads((ASSETS/"example.json").read_text("utf-8"))["sources"]:
            overlap=sum(t in (src["title"]+src["text"]).lower() for t in key_terms)
            if overlap>=3:sources.append(dict(src,provider="本地已核验资料库"))
        if sources:log("在线原文受限，使用带访问日期的本地已核验来源")
    log(f"取得 {len(sources)} 份资料")
    if not sources: raise ValueError("搜索未取得可核验原文。可切换搜索服务、关闭联网或导入资料。")
    return sources

