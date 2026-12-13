"""Download all images listed in archive/image_urls.txt into images/<id>-<filename>."""
import urllib.request, urllib.parse, pathlib, sys, time, re
from concurrent.futures import ThreadPoolExecutor
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "images"; OUT.mkdir(exist_ok=True)

def local_name(url):
    # .../content/v1/<site>/<ts-ID>/<filename>
    parts = url.split('/content/v1/')[1].split('/')
    ident, fname = parts[1], urllib.parse.unquote_plus('/'.join(parts[2:]))
    fname = re.sub(r'[^\w.\-() ]+', '_', fname).strip().replace(' ', '_')
    return f"{ident}-{fname}"

def fetch(url):
    dest = OUT / local_name(url)
    if dest.exists() and dest.stat().st_size > 0:
        return True
    for i in range(6):
        try:
            data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=90).read()
            dest.write_bytes(data); return True
        except Exception as e:
            time.sleep(3 * (i + 1))
    print("FAILED", url, file=sys.stderr); return False

if __name__ == "__main__":
    urls = open(ROOT / "archive/image_urls.txt").read().split()
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(fetch, urls))
    print(sum(res), "ok,", len(res) - sum(res), "failed")
