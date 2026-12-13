"""Collect all unique image URLs referenced anywhere in archive/json -> archive/image_urls.txt"""
import json, glob, re, pathlib, html
ROOT = pathlib.Path(__file__).resolve().parent.parent
urls = set()
pat = re.compile(r'https?://images\.squarespace-cdn\.com/[^"\'\s<>)\\]+', re.I)
def norm(u):
    u = html.unescape(u).split('?')[0]
    return u
for f in glob.glob(str(ROOT / 'archive/json/*.json')):
    txt = open(f, encoding='utf-8').read()
    # JSON-escaped slashes
    txt = txt.replace('\\/', '/')
    for m in pat.findall(txt):
        urls.add(norm(m))
# sitemap too
sm = ROOT / 'archive' / 'sitemap.xml'
if sm.exists():
    for m in pat.findall(sm.read_text()):
        urls.add(norm(m))
urls = {u for u in urls if re.search(r'\.(jpe?g|png|gif|webp|heic|bmp|tiff?)$', u, re.I) or '/content/v1/' in u}
(ROOT / 'archive' / 'image_urls.txt').write_text('\n'.join(sorted(urls)) + '\n')
print(len(urls), 'unique image URLs')
