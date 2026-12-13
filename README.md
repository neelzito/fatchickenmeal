# Fat Chicken Meal

Static archive of **fatchickenmeal.com** (originally hosted on Squarespace): all stories, Mama Simona's Journal,
photography posts, the photo gallery, comments and every image.

## Layout

| Path | What |
|---|---|
| `docs/` | The website (plain HTML/CSS, no build step needed to host it). Same URLs as the old site, e.g. `/home/2019/12/12/...` |
| `docs/images/` | All 1,010 original-size images from the old site |
| `archive/json/` | Raw Squarespace JSON export of every page (full-fidelity backup of the text) |
| `archive/comments/` | Raw comments for the posts that had them |
| `scripts/` | `fetch_pages.py` → `collect_images.py` → `download_images.py` → `build_site.py` → `verify_site.py` |

## Hosting

* **GitHub Pages:** Settings → Pages → Deploy from branch `main`, folder `/docs`.
* **Cloudflare Pages (later):** connect the repo, no build command, output directory `docs`, then attach the domain.

All internal links are relative, so the site works under any base path.

## Rebuilding the HTML

```
python3 -m venv venv && venv/bin/pip install beautifulsoup4 lxml
venv/bin/python scripts/build_site.py && venv/bin/python scripts/verify_site.py
```
