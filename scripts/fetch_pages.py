"""Download every page of the Squarespace site as raw JSON into archive/json/."""
import json, re, sys, time, urllib.request, urllib.parse, pathlib
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "archive" / "json"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://www.fatchickenmeal.com"
UA = {"User-Agent": "Mozilla/5.0"}

def get(url, tries=6):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            return urllib.request.urlopen(req, timeout=60).read()
        except Exception as e:
            time.sleep(3 * (i + 1))
            if i == tries - 1:
                print("FAILED", url, e, file=sys.stderr)
                return None

sitemap = get(BASE + "/sitemap.xml").decode()
paths = sorted(set(re.findall(r"<loc>https?://www\.fatchickenmeal\.com([^<]*)</loc>", sitemap)))
print(len(paths), "pages")

def fetch(path):
    name = path.strip("/").replace("/", "__") or "root"
    f = OUT / (name + ".json")
    if f.exists():
        return
    data = get(BASE + path + "?format=json")
    if data:
        f.write_bytes(data)

with ThreadPoolExecutor(3) as ex:
    list(ex.map(fetch, paths))
print("done:", len(list(OUT.glob("*.json"))), "files")
