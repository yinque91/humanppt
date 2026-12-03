"""Collect an openly licensed visual/design corpus for HumanPPT.

Only public-domain or clearly licensed images are downloaded.  Hot internet
characters are recorded as references/URLs, not silently copied into a
redistributable model corpus.  Users can drop their own licensed images into
assets/visual_corpus/user/.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from io import BytesIO
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from PIL import Image

from models import ASSETS, save

HEADERS = {"User-Agent": "HumanPPT/1.0 (local classroom presentation tool)"}
ROOT = ASSETS / "visual_corpus"
INDEX = ASSETS / "aesthetic_index.json"
ART_LIMIT = 160
CHAR_LIMIT = 48


def _get(url, **kw):
    kw.setdefault("timeout", 18)
    kw.setdefault("headers", HEADERS)
    r = requests.get(url, **kw)
    r.raise_for_status()
    return r


def _download(url, folder, ident):
    if urlparse(url).scheme != "https":
        return None
    folder.mkdir(parents=True, exist_ok=True)
    suffix = Path(urlparse(url).path).suffix.lower()
    if suffix not in (".jpg", ".jpeg", ".png", ".webp"):
        suffix = ".jpg"
    dst = folder / (hashlib.sha256((url + ident).encode()).hexdigest()[:20] + suffix)
    if dst.exists():
        return dst
    try:
        r = _get(url, stream=True, timeout=20)
        data = bytearray()
        for chunk in r.iter_content(65536):
            data.extend(chunk)
            if len(data) > 16_000_000:
                return None
        with Image.open(BytesIO(bytes(data))) as im:
            im = im.convert("RGB")
            im.thumbnail((1600, 1600))
            im.save(dst, quality=88)
        return dst
    except Exception:
        return None


def _record(records, path, kind, title, creator, date, license_name, source):
    records.append({
        "id": hashlib.sha256(str(path).encode()).hexdigest()[:16] if path else "",
        "kind": kind,
        "image": str(Path(path).resolve()) if path else "",
        "title": title[:240],
        "creator": creator[:240],
        "date": str(date or ""),
        "license": license_name,
        "source": source,
        "collected_at": time.strftime("%Y-%m-%d"),
    })


def met(records):
    for query in ("cat", "landscape", "portrait", "poster", "illustration",
                  "japanese print", "still life", "mythology", "architecture",
                  "abstract", "flowers", "birds"):
        try:
            r = _get("https://collectionapi.metmuseum.org/public/collection/v1.1/search",
                     params={"hasImages": "true", "isPublicDomain": "true", "q": query, "limit": 30})
            ids = r.json().get("objectIDs") or []
        except Exception:
            continue
        for oid in ids[:18]:
            if len([x for x in records if x["kind"] == "art"]) >= ART_LIMIT:
                return
            try:
                o = _get(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{oid}").json()
                if not o.get("isPublicDomain") or not o.get("primaryImageSmall"):
                    continue
                path = _download(o["primaryImageSmall"], ROOT / "art" / "met", str(oid))
                if path:
                    _record(records, path, "art", o.get("title", ""),
                            o.get("artistDisplayName", ""), o.get("objectDate", ""),
                            "Public Domain (The Met Open Access)",
                            o.get("objectURL", ""))
            except Exception:
                continue


def artic(records):
    for query in ("cat", "landscape", "portrait", "poster", "illustration",
                  "still life", "abstract", "pattern", "garden", "architecture"):
        try:
            r = _get("https://api.artic.edu/api/v1/artworks/search",
                     params={"q": query, "limit": 20,
                             "fields": "id,title,image_id,is_public_domain,artist_display,date_display,classification_title"})
            rows = r.json().get("data") or []
        except Exception:
            continue
        for row in rows:
            if len([x for x in records if x["kind"] == "art"]) >= ART_LIMIT:
                return
            if not row.get("is_public_domain") or not row.get("image_id"):
                continue
            url = f"https://www.artic.edu/iiif/2/{row['image_id']}/full/1200,/0/default.jpg"
            path = _download(url, ROOT / "art" / "artic", str(row["id"]))
            if path:
                _record(records, path, "art", row.get("title", ""),
                        row.get("artist_display", ""), row.get("date_display", ""),
                        "Public Domain (Art Institute of Chicago)",
                        f"https://www.artic.edu/artworks/{row['id']}")


def commons(records, query, kind, limit):
    """Collect PD/CC Wikimedia images with license metadata."""
    try:
        r = _get("https://commons.wikimedia.org/w/api.php", params={
            "action": "query", "generator": "search",
            "gsrsearch": query + " filetype:bitmap", "gsrnamespace": 6,
            "gsrlimit": 30, "prop": "imageinfo",
            "iiprop": "url|extmetadata", "iiurlwidth": 1000, "format": "json"})
        pages = (r.json().get("query") or {}).get("pages") or {}
    except Exception:
        return
    for entry in pages.values():
        if len([x for x in records if x["kind"] == kind]) >= limit:
            return
        info = (entry.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        lic = str((meta.get("LicenseShortName") or {}).get("value") or "")
        if not re.search(r"Public domain|CC0|CC BY(?:-SA)? [1-4]", lic, re.I):
            continue
        url = info.get("thumburl") or info.get("url") or ""
        path = _download(url, ROOT / kind / "commons", entry.get("pageid", ""))
        if not path:
            continue
        title = str((meta.get("ObjectName") or {}).get("value") or entry.get("title", ""))
        creator = str((meta.get("Artist") or {}).get("value") or "")
        date = str((meta.get("DateTimeOriginal") or {}).get("value") or "")
        _record(records, path, kind, re.sub("<[^>]+>", "", title),
                re.sub("<[^>]+>", "", creator), date, lic,
                info.get("descriptionurl", ""))


def ppt_layouts():
    """Record the human-authored layout corpus already used by the adapter."""
    source = ASSETS / "design_dataset.json"
    if not source.exists():
        return []
    rows = json.loads(source.read_text("utf-8"))
    out = []
    for r in rows:
        out.append({
            "deck": r.get("deck"), "page": r.get("page"),
            "layout": r.get("layout"), "chars": r.get("chars"),
            "unoccupied_fraction": r.get("unoccupied_fraction"),
            "source": r.get("source"),
            "license": "CC BY 4.0 (Open Science Training Initiative)",
        })
    save(ASSETS / "ppt_layout_index.json", out)
    return out


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    records = []
    met(records)
    artic(records)
    commons(records, "cat mascot", "character", CHAR_LIMIT)
    commons(records, "anime illustration", "character", CHAR_LIMIT)
    commons(records, "mascot costume", "character", CHAR_LIMIT)
    # Hot internet characters are provided by the user, if they have permission.
    user_dir = ROOT / "user"
    if user_dir.exists():
        for p in sorted(user_dir.glob("*")):
            if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                _record(records, p, "character", p.stem, "user-provided", "",
                        "User-provided; verify permission before redistribution", str(p))
    # Reference URLs are metadata only; the copyrighted originals are not copied.
    refs = [
        {"name": "呆猫八条", "url": "https://www.sina.cn/media/7950264034",
         "use": "visual reference only; do not redistribute the original artwork"},
        {"name": "呆猫八条 作品索引", "url": "https://www.sina.cn/news/detail/5247082525098717.html",
         "use": "visual reference only"},
    ]
    layouts = ppt_layouts()
    save(INDEX, {
        "version": 1,
        "art_count": sum(x["kind"] == "art" for x in records),
        "character_count": sum(x["kind"] == "character" for x in records),
        "records": records,
        "references": refs,
        "ppt_layouts": len(layouts),
        "license_policy": "Only PD/CC images are downloaded; copyrighted characters remain URLs/reference metadata unless user supplies them.",
    })
    print(json.dumps({"art": sum(x["kind"] == "art" for x in records),
                      "character": sum(x["kind"] == "character" for x in records),
                      "ppt_layouts": len(layouts),
                      "index": str(INDEX), "root": str(ROOT)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
