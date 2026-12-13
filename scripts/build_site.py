"""Build the static site in docs/ from the archived Squarespace JSON.

Run:  python3 scripts/build_site.py      (needs: pip install beautifulsoup4 lxml)

Inputs : archive/json/*.json, archive/comments/*.json, docs/images/*
Output : docs/**/index.html + docs/assets/style.css
All internal links are relative, so the site works under any base path
(GitHub Pages project URL, custom domain, Cloudflare Pages, or a local server).
"""
import html as htmllib
import json, os, re, shutil, sys, glob, posixpath, collections
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import unquote_plus, quote, urlparse

from bs4 import BeautifulSoup

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "archive", "json")
CMT = os.path.join(ROOT, "archive", "comments")
OUT = os.path.join(ROOT, "docs")
IMG = os.path.join(OUT, "images")

SITE_TITLE = "Fat Chicken Meal"
TAGLINE = "Family · Travel · Photography · Fun"
TZ = ZoneInfo("Asia/Singapore")

NAV = [
    ("/our-story", "About Nils & Simona"),
    ("/home", "Our Stories"),
    ("/mama-simonas-journal", "Mama Simona's Journal"),
    ("/photography", "Photography"),
    ("/new-gallery", "Photo Gallery"),
    ("/contact", "Contact Us"),
]
BLOG_COLLECTIONS = ["home", "mama-simonas-journal", "photography"]
SOCIAL = [
    ("Instagram", "http://instagram.com/fatchickenmeal"),
    ("Facebook", "https://www.facebook.com/Fat-Chicken-Meal-1390081044353135/"),
    ("YouTube", "https://www.youtube.com/channel/UCRYoYkBoHUwIkcuO72IOw-Q"),
]

warnings = collections.Counter()
warn_examples = collections.defaultdict(list)


def warn(kind, detail=""):
    warnings[kind] += 1
    if len(warn_examples[kind]) < 5:
        warn_examples[kind].append(detail)


# ---------------------------------------------------------------- helpers
def local_name(url):
    parts = url.split("/content/v1/")[1].split("/")
    ident, fname = parts[1], unquote_plus("/".join(parts[2:]))
    fname = re.sub(r"[^\w.\-() ]+", "_", fname).strip().replace(" ", "_")
    return f"{ident}-{fname}"


def esc(s):
    return htmllib.escape(s or "", quote=True)


def rel(from_path, to_path):
    """Relative URL from page `from_path` (e.g. /home/2016/x) to site path `to_path`.
    Pages live at <path>/index.html, so relative links are computed from the directory."""
    from_dir = from_path.rstrip("/") or "/"
    to = to_path
    frag = ""
    if "#" in to:
        to, frag = to.split("#", 1)
        frag = "#" + frag
    if to.startswith("/images/") or to.startswith("/assets/") or re.search(r"\.\w{2,4}$", to):
        target = to
    else:
        target = to.rstrip("/") + "/" if to != "/" else "/"
    r = posixpath.relpath(target, from_dir if from_dir != "/" else "/")
    if target.endswith("/") and not r.endswith("/"):
        r = r + "/" if r != "." else "./"
    return r + frag


def fmt_date(ms):
    return datetime.fromtimestamp(int(ms) / 1000, TZ)


def slugify_tag(t):
    return quote(t, safe="")


# ---------------------------------------------------------------- load data
def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


posts = []  # dicts
for f in sorted(glob.glob(os.path.join(SRC, "*.json"))):
    d = load_json(f)
    if "item" in d:
        it = d["item"]
        it["_collection"] = it["fullUrl"].split("/")[1]
        posts.append(it)

comments_by_url = {}
for f in glob.glob(os.path.join(CMT, "*.json")):
    key = "/" + os.path.basename(f)[:-5].replace("__", "/")
    comments_by_url[key] = load_json(f).get("comments", [])

page_paths = set()  # every site path we generate
for p in posts:
    page_paths.add(p["fullUrl"].rstrip("/"))

# ---------------------------------------------------------------- link/image rewriting
def map_image(url):
    u = htmllib.unescape(url).split("?")[0]
    if u.startswith("//"):
        u = "https:" + u
    if "images.squarespace-cdn.com/content/v1/" not in u:
        return None
    name = local_name(u)
    if os.path.exists(os.path.join(IMG, name)):
        return "/images/" + name
    warn("missing-image-file", u)
    return None


def rewrite_href(href, cur):
    h = htmllib.unescape(href)
    if h.startswith(("mailto:", "tel:", "#")):
        return href
    if "images.squarespace-cdn.com/content/v1/" in h:
        m = map_image(h)
        return rel(cur, m) if m else h
    u = urlparse(h if "//" in h or h.startswith("/") else "//x/" + h)
    if h.startswith("/") or (u.netloc.lower() in ("www.fatchickenmeal.com", "fatchickenmeal.com") and u.scheme in ("http", "https", "")):
        path = u.path.rstrip("/") or "/"
        q = u.query
        if q.startswith("category="):
            return rel(cur, f"/{path.strip('/') or 'home'}/category/{q[len('category='):]}")
        if path == "/":
            return rel(cur, "/home")
        if path in page_paths or path in {p for p, _ in NAV} | {"/home"}:
            return rel(cur, path)
        if re.match(r"^/(home|mama-simonas-journal|photography)/(tag|category)/", path):
            return rel(cur, path)
        warn("unresolved-internal-link", h)
        return h
    return h


def fix_fragment(soup, cur):
    """Rewrite img/a/iframe URLs inside a BeautifulSoup fragment."""
    for img in soup.find_all("img"):
        src = img.get("data-src") or img.get("data-image") or img.get("src") or ""
        m = map_image(src)
        for a in ("srcset", "sizes", "data-src", "data-image", "data-image-dimensions", "data-image-focal-point",
                  "data-load", "data-loader", "data-image-component", "data-licensed-asset-preview",
                  "elementtiming", "style", "data-stretch", "data-sqsp-image-classic-block-image", "data-image-id",
                  "data-type", "data-mce-src", "data-mce-style"):
            if a in img.attrs:
                del img.attrs[a]
        if m:
            img["src"] = rel(cur, m)
        elif src:
            img["src"] = src
        img["loading"] = "lazy"
    for a in soup.find_all("a"):
        if a.get("href"):
            a["href"] = rewrite_href(a["href"], cur)
        for k in list(a.attrs):
            if k.startswith("data-") or k in ("style",) and False:
                del a.attrs[k]
        if a.get("href", "").startswith("http") and "fatchickenmeal.com" not in a["href"]:
            a["rel"] = "noopener"
            a["target"] = "_blank"
    for t in soup.find_all(True):
        for k in list(t.attrs):
            if k.startswith("data-"):
                del t.attrs[k]
    return soup


# ---------------------------------------------------------------- body conversion
def inner_html(el):
    return "".join(str(c) for c in el.children)


def convert_body(body_html, cur, ctx):
    """Turn Squarespace block markup into simple semantic HTML."""
    s = BeautifulSoup(body_html, "lxml")
    out = []
    for b in s.select(".sqs-block"):
        kind = b.get("data-sqsp-block")
        classes = b.get("class") or []
        if kind == "text" or "html-block" in classes:
            c = b.select_one(".sqs-html-content")
            if c:
                frag = BeautifulSoup(inner_html(c), "lxml")
                fix_fragment(frag, cur)
                out.append('<div class="text">' + inner_html(frag.body) + "</div>")
        elif kind == "image-classic" or "image-block" in classes:
            img = b.find("img")
            if not img:
                warn("image-block-without-img", ctx)
                continue
            src = img.get("data-image") or img.get("data-src") or img.get("src")
            loc = map_image(src)
            alt = img.get("alt", "")
            cap = b.select_one(".image-caption")
            link = None
            for a in b.find_all("a"):
                if a.get("href"):
                    link = rewrite_href(a["href"], cur)
                    break
            if loc:
                srcurl = rel(cur, loc)
                tag = f'<img src="{esc(srcurl)}" alt="{esc(alt)}" loading="lazy">'
                href = link or srcurl
                fig = f'<figure class="image"><a href="{esc(href)}">{tag}</a>'
            else:
                fig = f'<figure class="image"><img src="{esc(src)}" alt="{esc(alt)}" loading="lazy">'
            if cap and cap.get_text(strip=True):
                capfrag = BeautifulSoup(inner_html(cap), "lxml")
                fix_fragment(capfrag, cur)
                fig += "<figcaption>" + inner_html(capfrag.body) + "</figcaption>"
            out.append(fig + "</figure>")
        elif kind == "video" or "video-block" in classes:
            w = b.select_one(".sqs-video-wrapper")
            if not w:
                warn("video-without-wrapper", ctx)
                continue
            data = w.get("data-html", "")
            m = re.search(r'src="([^"]+)"', data)
            if not m:
                warn("video-without-src", ctx)
                continue
            src = m.group(1)
            if src.startswith("//"):
                src = "https:" + src
            cap = b.select_one(".video-caption, .caption")
            vid = w.get("data-provider-name", "")
            out.append(
                f'<figure class="video"><div class="ratio"><iframe src="{esc(src)}" allowfullscreen loading="lazy" '
                f'title="{esc(vid or "Video")}"></iframe></div>'
                + (f"<figcaption>{esc(cap.get_text(' ', strip=True))}</figcaption>" if cap and cap.get_text(strip=True) else "")
                + "</figure>"
            )
        elif kind == "gallery" or "gallery-block" in classes:
            # grid galleries use .slide, stacked galleries use .image-wrapper followed by a .meta caption
            items = []
            for ch in b.select(".sqs-gallery > *"):
                cl = ch.get("class") or []
                img = ch.find("img", class_="thumb-image") or ch.find("img") if ("slide" in cl or "image-wrapper" in cl) else None
                if img is not None:
                    src = img.get("data-image") or img.get("data-src") or img.get("src")
                    loc = map_image(src)
                    if not loc:
                        continue
                    inner_meta = ch.select_one(".meta")
                    items.append({"url": rel(cur, loc), "alt": img.get("alt", ""),
                                  "cap": inner_meta.get_text(" ", strip=True) if inner_meta else ""})
                elif "meta" in cl and items and not items[-1]["cap"]:
                    items[-1]["cap"] = ch.get_text(" ", strip=True)
            if not items:
                warn("gallery-empty", ctx)
                continue
            stacked = any(i["cap"] for i in items)
            if stacked:
                out.append("".join(
                    f'<figure class="image"><a href="{esc(i["url"])}"><img src="{esc(i["url"])}" alt="{esc(i["alt"])}" loading="lazy"></a>'
                    + (f'<figcaption>{esc(i["cap"])}</figcaption>' if i["cap"] else "") + "</figure>" for i in items))
            else:
                out.append('<div class="gallery">' + "".join(
                    f'<a href="{esc(i["url"])}"><img src="{esc(i["url"])}" alt="{esc(i["alt"])}" loading="lazy"></a>' for i in items) + "</div>")
        elif kind == "embed" or "embed-block" in classes:
            ifr = b.find("iframe")
            if ifr and ifr.get("src"):
                src = ifr["src"]
                if src.startswith("//"):
                    src = "https:" + src
                w, h = ifr.get("width", "640"), ifr.get("height", "360")
                out.append(
                    f'<figure class="video"><iframe src="{esc(src)}" width="{esc(w)}" height="{esc(h)}" '
                    f'allowfullscreen loading="lazy" title="Embedded video"></iframe></figure>'
                )
            else:
                warn("embed-without-iframe", ctx)
        elif "spacer-block" in classes:
            continue
        else:
            txt = b.get_text(" ", strip=True)
            if txt:
                warn("unhandled-block-with-text", f"{ctx}: {kind} {classes} {txt[:60]}")
            else:
                warn("unhandled-block-empty", f"{ctx}: {kind} {classes}")
    return "\n".join(out)


def plain_excerpt(body_html, n=220):
    s = BeautifulSoup(body_html, "lxml")
    for c in s.select(".sqs-html-content"):
        t = c.get_text(" ", strip=True)
        if t:
            return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"
    return ""


# ---------------------------------------------------------------- page chrome
def layout(cur, title, content, body_class="", description=""):
    nav = "".join(
        f'<a href="{esc(rel(cur, href))}"{" class=active" if cur.rstrip("/") == href or (href == "/home" and cur.startswith("/home")) or (href != "/home" and cur.startswith(href + "/")) else ""}>{esc(label)}</a>'
        for href, label in NAV
    )
    css = rel(cur, "/assets/style.css")
    home = rel(cur, "/home")
    soc = " · ".join(f'<a href="{esc(u)}" rel="noopener" target="_blank">{n}</a>' for n, u in SOCIAL)
    cats = " · ".join(f'<a href="{esc(rel(cur, "/home/category/" + c))}">{c}</a>' for c in HOME_CATEGORIES)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}{'' if title == SITE_TITLE else ' — ' + SITE_TITLE}</title>
<meta name="description" content="{esc(description or 'A private website that shares travel experiences, tips and tricks.')}">
<link rel="stylesheet" href="{esc(css)}">
</head>
<body class="{body_class}">
<header class="site-header">
  <a class="brand" href="{esc(home)}"><span class="brand-name">{SITE_TITLE}</span><span class="brand-tag">{TAGLINE}</span></a>
  <nav>{nav}</nav>
</header>
<main>
{content}
</main>
<footer class="site-footer">
  <p>Questions? Email <a href="mailto:ns.buehler@outlook.com">ns.buehler@outlook.com</a> or message us on Instagram <a href="http://www.instagram.com/fatchickenmeal" target="_blank" rel="noopener">@fatchickenmeal</a>.</p>
  <p>{soc}</p>
  <p>{cats} · <a href="{esc(rel(cur, '/mama-simonas-journal'))}">Mama Simona</a></p>
  <p class="small">This site is an archive of our stories and memories.</p>
</footer>
</body>
</html>
"""


def write(path, content):
    p = os.path.join(OUT, path.strip("/"), "index.html") if path != "/" else os.path.join(OUT, "index.html")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(content)


# ---------------------------------------------------------------- listing pages
def card(p, cur):
    img = map_image(p.get("assetUrl", "")) if p.get("assetUrl") else None
    href = rel(cur, p["fullUrl"])
    d = fmt_date(p["publishOn"])
    ex = BeautifulSoup(p.get("excerpt") or "", "lxml").get_text(" ", strip=True) or plain_excerpt(p["body"])
    cats = "".join(
        f'<span class="chip">{esc(c)}</span>' for c in (p.get("categories") or [])
    )
    im = f'<a class="thumb" href="{esc(href)}"><img src="{esc(rel(cur, img))}" alt="" loading="lazy"></a>' if img else ""
    return f"""<article class="card">
{im}
<div class="card-body">
<time datetime="{d:%Y-%m-%d}">{d:%b} {d.day}, {d:%Y}</time>
<h2><a href="{esc(href)}">{esc(p['title'])}</a></h2>
<p>{esc(ex)}</p>
<div class="chips">{cats}</div>
</div>
</article>"""


def sorted_posts(coll):
    return sorted([p for p in posts if p["_collection"] == coll], key=lambda p: -int(p["publishOn"]))


HOME_CATEGORIES = sorted({c for p in posts if p["_collection"] == "home" for c in (p.get("categories") or [])})
COLL_TITLES = {}
for coll in BLOG_COLLECTIONS:
    d = load_json(os.path.join(SRC, coll + ".json"))
    COLL_TITLES[coll] = d["collection"]["title"]


def listing(coll, cur, items, heading, intro=""):
    cards = "\n".join(card(p, cur) for p in items)
    return layout(cur, heading, f'<h1 class="page-title">{esc(heading)}</h1>{intro}<div class="grid">\n{cards}\n</div>', "list")


def build_listings():
    for coll in BLOG_COLLECTIONS:
        items = sorted_posts(coll)
        cur = "/" + coll
        write(cur, listing(coll, cur, items, COLL_TITLES[coll]))
        # categories & tags
        cats, tags = collections.defaultdict(list), collections.defaultdict(list)
        for p in items:
            for c in p.get("categories") or []:
                cats[c].append(p)
            for t in p.get("tags") or []:
                tags[t].append(p)
        for c, ps in cats.items():
            cur2 = f"/{coll}/category/{c}"
            write(cur2, listing(coll, cur2, ps, f"{COLL_TITLES[coll]}: {c}"))
        for t, ps in tags.items():
            cur2 = f"/{coll}/tag/{t}"
            write(cur2, listing(coll, cur2, ps, f"{COLL_TITLES[coll]}: tagged “{t}”"))
    # site root = Our Stories
    cur = "/"
    items = sorted_posts("home")
    write("/", layout("/", SITE_TITLE, f'<h1 class="page-title">Our Stories</h1><div class="grid">\n' + "\n".join(card(p, "/") for p in items) + "\n</div>", "list"))


# ---------------------------------------------------------------- post pages
def build_post(p):
    cur = p["fullUrl"].rstrip("/")
    d = fmt_date(p["publishOn"])
    body = convert_body(p["body"], cur, cur)
    banner = ""
    bi = map_image(p["assetUrl"]) if p.get("assetUrl") else None
    if bi:
        banner = f'<figure class="banner"><img src="{esc(rel(cur, bi))}" alt="{esc(p["title"])}"></figure>'
    coll = p["_collection"]
    chips = "".join(
        f'<a class="chip" href="{esc(rel(cur, f"/{coll}/category/{c}"))}">{esc(c)}</a>' for c in (p.get("categories") or [])
    ) + "".join(
        f'<a class="chip tag" href="{esc(rel(cur, f"/{coll}/tag/{t}"))}">#{esc(t)}</a>' for t in (p.get("tags") or [])
    )
    author = (p.get("author") or {}).get("displayName", "")
    cmts = comments_by_url.get(cur) or comments_by_url.get(p["fullUrl"]) or []
    ch = ""
    if cmts:
        items = []
        for c in cmts:
            cd = fmt_date(c["addedOn"])
            items.append(
                f'<li class="comment depth{c.get("depth", 0)}"><strong>{esc(c.get("authorName") or "Anonymous")}</strong> '
                f'<time>{cd:%b} {cd.day}, {cd:%Y}</time>{c.get("body", "")}</li>'
            )
        ch = f'<section class="comments"><h2>Comments ({len(cmts)})</h2><ul>{"".join(items)}</ul></section>'
    elif p.get("commentCount"):
        warn("comments-missing", cur)
    # prev/next within collection
    lst = sorted_posts(coll)
    idx = next(i for i, x in enumerate(lst) if x["id"] == p["id"])
    nav = ""
    if idx + 1 < len(lst):
        n = lst[idx + 1]
        nav += f'<a class="prev" href="{esc(rel(cur, n["fullUrl"]))}">← {esc(n["title"])}</a>'
    if idx > 0:
        n = lst[idx - 1]
        nav += f'<a class="next" href="{esc(rel(cur, n["fullUrl"]))}">{esc(n["title"])} →</a>'
    content = f"""<article class="post">
<p class="crumb"><a href="{esc(rel(cur, '/' + coll))}">← {esc(COLL_TITLES[coll])}</a></p>
<h1>{esc(p['title'])}</h1>
<p class="meta"><time datetime="{d:%Y-%m-%d}">{d:%B} {d.day}, {d:%Y}</time>{(' · by ' + esc(author)) if author else ''}</p>
<div class="chips">{chips}</div>
{banner}
{body}
</article>
{ch}
<nav class="pager">{nav}</nav>"""
    write(cur, layout(cur, p["title"], content, "post", plain_excerpt(p["body"], 160)))


# ---------------------------------------------------------------- static pages
def build_static(name):
    d = load_json(os.path.join(SRC, name + ".json"))
    cur = "/" + name
    title = d["collection"]["title"]
    s = BeautifulSoup(d["mainContent"], "lxml")
    body = convert_body(d["mainContent"], cur, cur)
    if name == "our-story":
        # the original "Buy our photos here" link text lost its URL in block conversion? keep as-is
        pass
    write(cur, layout(cur, title, f'<article class="post page">{body}</article>', "page"))


def build_gallery():
    d = load_json(os.path.join(SRC, "new-gallery.json"))
    cur = "/new-gallery"
    figs = []
    for it in sorted(d["items"], key=lambda x: x.get("displayIndex", 0)):
        loc = map_image(it["assetUrl"])
        if not loc:
            continue
        u = rel(cur, loc)
        cap = BeautifulSoup(it.get("body") or "", "lxml").get_text(" ", strip=True)
        title = it.get("title") or ""
        c = " — ".join(x for x in (title.strip(), cap) if x)
        figs.append(f'<figure><a href="{esc(u)}"><img src="{esc(u)}" alt="{esc(c)}" loading="lazy"></a>' + (f"<figcaption>{esc(c)}</figcaption>" if c else "") + "</figure>")
    write(cur, layout(cur, d["collection"]["title"], f'<h1 class="page-title">{esc(d["collection"]["title"])}</h1><div class="gallery big">{"".join(figs)}</div>', "gallery"))


def build_404():
    cur = "/"
    html = layout("/", "Page not found", '<article class="post page"><h1>Page not found</h1><p>Sorry — that page doesn\'t exist. Try the <a href="/home/">Our Stories</a> list.</p></article>')
    with open(os.path.join(OUT, "404.html"), "w", encoding="utf-8") as f:
        f.write(html.replace('href="./"', 'href="/"').replace('href="home/"', 'href="/home/"').replace('href="assets/style.css"', 'href="/assets/style.css"'))


CSS = """
:root{--ink:#2b2b2b;--muted:#767676;--line:#e6e2da;--bg:#fbfaf7;--accent:#b4572d}
*{box-sizing:border-box}
body{margin:0;font:17px/1.65 Georgia,'Times New Roman',serif;color:var(--ink);background:var(--bg)}
a{color:var(--accent)}
img{max-width:100%;height:auto}
.site-header{display:flex;flex-wrap:wrap;gap:12px 32px;align-items:center;justify-content:space-between;padding:18px 28px;border-bottom:1px solid var(--line);background:#fff}
.brand{text-decoration:none;color:var(--ink);display:flex;flex-direction:column}
.brand-name{font-size:28px;letter-spacing:.02em;font-weight:bold}
.brand-tag{font:11px/1.4 -apple-system,Helvetica,Arial,sans-serif;letter-spacing:.2em;text-transform:uppercase;color:var(--muted)}
nav a{font:14px -apple-system,Helvetica,Arial,sans-serif;margin:0 10px 0 0;color:var(--ink);text-decoration:none;padding:4px 2px;border-bottom:2px solid transparent;white-space:nowrap}
nav a:hover,nav a.active{border-bottom-color:var(--accent)}
main{max-width:1100px;margin:0 auto;padding:28px 20px 60px}
.page-title{text-align:center;font-weight:normal;font-size:34px;margin:10px 0 28px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:26px}
.card{background:#fff;border:1px solid var(--line);display:flex;flex-direction:column}
.card .thumb{display:block;aspect-ratio:3/2;overflow:hidden;background:#eee}
.card .thumb img{width:100%;height:100%;object-fit:cover;display:block}
.card-body{padding:16px 18px 18px}
.card h2{font-size:21px;line-height:1.3;margin:4px 0 8px}
.card h2 a{color:var(--ink);text-decoration:none}
.card h2 a:hover{color:var(--accent)}
.card p{margin:0 0 10px;color:#555;font-size:15px}
time{font:12px -apple-system,Helvetica,Arial,sans-serif;letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{font:12px -apple-system,Helvetica,Arial,sans-serif;border:1px solid var(--line);padding:2px 9px;border-radius:99px;color:var(--muted);text-decoration:none;background:#fff}
a.chip:hover{border-color:var(--accent);color:var(--accent)}
.post{max-width:760px;margin:0 auto}
.post h1{font-weight:normal;font-size:36px;line-height:1.25;margin:.2em 0 .3em}
.crumb{font:14px -apple-system,Helvetica,Arial,sans-serif}
.meta{margin:0 0 10px;color:var(--muted)}
.banner{margin:22px 0}
.text p{margin:0 0 1em}
.text h1,.text h2,.text h3{font-weight:normal;line-height:1.3}
figure{margin:24px 0}
figure img{display:block;margin:0 auto}
figcaption{font-size:14px;color:var(--muted);text-align:center;margin-top:8px}
figcaption p{margin:0}
.video .ratio{position:relative;padding-bottom:56.25%;height:0}
.video .ratio iframe,.video>iframe{position:absolute;inset:0;width:100%;height:100%;border:0}
.video>iframe{position:static;height:405px;max-width:100%}
.gallery{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:10px;margin:24px 0}
.gallery img{width:100%;aspect-ratio:1;object-fit:cover;display:block}
.gallery.big{grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:16px}
.gallery.big figure{margin:0}
.gallery.big img{aspect-ratio:auto;object-fit:contain}
.comments{max-width:760px;margin:40px auto 0;border-top:1px solid var(--line);padding-top:10px}
.comments h2{font-weight:normal;font-size:22px}
.comments ul{list-style:none;padding:0}
.comment{border-left:3px solid var(--line);padding:2px 0 2px 14px;margin:0 0 16px}
.comment p{margin:.3em 0}
.comment.depth1{margin-left:28px}.comment.depth2{margin-left:56px}
.comment time{margin-left:8px}
.pager{max-width:760px;margin:40px auto 0;display:flex;justify-content:space-between;gap:20px;font:14px -apple-system,Helvetica,Arial,sans-serif}
.pager a{text-decoration:none;max-width:48%}
.pager .next{margin-left:auto;text-align:right}
.site-footer{border-top:1px solid var(--line);background:#fff;text-align:center;padding:26px 20px;font:14px/1.7 -apple-system,Helvetica,Arial,sans-serif;color:var(--muted)}
.site-footer p{margin:4px 0}.small{font-size:12px}
@media(max-width:600px){.site-header{padding:14px}.post h1{font-size:28px}body{font-size:16px}}
"""


def main():
    # clean generated html only (keep docs/images)
    for entry in os.listdir(OUT):
        if entry == "images":
            continue
        pth = os.path.join(OUT, entry)
        shutil.rmtree(pth) if os.path.isdir(pth) else os.remove(pth)
    os.makedirs(os.path.join(OUT, "assets"), exist_ok=True)
    with open(os.path.join(OUT, "assets", "style.css"), "w") as f:
        f.write(CSS.strip() + "\n")
    open(os.path.join(OUT, ".nojekyll"), "w").close()
    build_listings()
    for p in posts:
        build_post(p)
    build_static("our-story")
    build_static("contact")
    build_gallery()
    build_404()
    print(f"built {len(posts)} posts")
    for k, v in warnings.items():
        print("WARN", k, v, warn_examples[k])


if __name__ == "__main__":
    main()
