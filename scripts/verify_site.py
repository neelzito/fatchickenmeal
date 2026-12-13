"""Sanity-check the built site against the archive: text/image parity + broken links."""
import json, glob, os, re, sys, posixpath
from urllib.parse import unquote
from bs4 import BeautifulSoup
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
norm = lambda t: re.sub(r"\s+", " ", t).strip()

bad = 0
src_imgs = out_imgs = src_txt = 0
for f in sorted(glob.glob(os.path.join(ROOT, "archive/json/*.json"))):
    d = json.load(open(f))
    if "item" in d:
        it = d["item"]; body = it["body"]; path = it["fullUrl"].rstrip("/")
    elif "mainContent" in d:
        body = d["mainContent"]; path = "/" + os.path.basename(f)[:-5]
    else:
        continue
    s = BeautifulSoup(body, "lxml")
    out = BeautifulSoup(open(os.path.join(DOCS, path.strip("/"), "index.html"), encoding="utf-8").read(), "lxml")
    main = out.select_one("main")
    out_text = norm(main.get_text(" "))
    # every text block must appear
    for c in s.select(".sqs-html-content"):
        t = norm(c.get_text(" "))
        if t and t not in out_text:
            # tolerate whitespace differences between tags
            if norm(t.replace(" ", "")) not in out_text.replace(" ", ""):
                print("TEXT MISSING", path, t[:80]); bad += 1
        src_txt += 1
    for c in s.select(".image-caption"):
        t = norm(c.get_text(" "))
        if t and t.replace(" ", "") not in out_text.replace(" ", ""):
            print("CAPTION MISSING", path, t[:80]); bad += 1
    # images: unique source images (image blocks + gallery + inline) vs output
    si = set()
    for img in s.find_all("img"):
        u = (img.get("data-image") or img.get("data-src") or img.get("src") or "").split("?")[0]
        if "squarespace-cdn" in u: si.add(u)
    oi = {os.path.basename(i["src"]) for i in main.find_all("img")}
    src_imgs += len(si); out_imgs += len(oi)
    if "item" in d:
        oi = oi  # banner counted too
    # videos / iframes
    sv = len(s.select(".sqs-video-wrapper")) + len(s.find_all("iframe"))
    ov = len(main.find_all("iframe"))
    if sv != ov: print("VIDEO COUNT", path, sv, ov); bad += 1
    # comments
    if "item" in d and it["commentCount"]:
        if "Comments (" not in out_text: print("COMMENTS MISSING", path); bad += 1
print("text blocks checked:", src_txt, "| source images:", src_imgs, "| output images (unique per page):", out_imgs)

# broken relative links / images
broken = 0
pages = 0
for h in glob.glob(os.path.join(DOCS, "**/*.html"), recursive=True):
    if h.endswith("404.html"): continue
    pages += 1
    here = os.path.dirname(h)
    s = BeautifulSoup(open(h, encoding="utf-8").read(), "lxml")
    for tag, attr in (("a", "href"), ("img", "src"), ("link", "href")):
        for e in s.find_all(tag):
            v = e.get(attr)
            if not v or re.match(r"^(https?:|mailto:|//|#)", v): continue
            v = unquote(v.split("#")[0].split("?")[0])
            target = os.path.normpath(os.path.join(here, v))
            if os.path.isdir(target): target = os.path.join(target, "index.html")
            if not os.path.exists(target):
                broken += 1
                if broken < 15: print("BROKEN", os.path.relpath(h, DOCS), attr, v)
print("pages:", pages, "| broken links:", broken, "| content problems:", bad)
