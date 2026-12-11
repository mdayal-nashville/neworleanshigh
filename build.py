#!/usr/bin/env python3
"""Build the site from data/*.json, content/**/*.md and templates/.

Usage:
  python3 build.py            # production build into docs/ (GitHub Pages)
  python3 build.py --preview  # relative links ending in index.html, into preview/

The site is plain static HTML. Agents edit data/*.json and content/*.md,
run this script, run scripts/check.py, and commit.
"""
import datetime as dt
import os
import subprocess
import html
import json
import posixpath
import re
import shutil
import sys
import urllib.parse
from pathlib import Path

import markdown
import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

import art

ROOT = Path(__file__).resolve().parent
PREVIEW = "--preview" in sys.argv
OUT = ROOT / ("preview" if PREVIEW else "docs")
TODAY = dt.date.today()

LISTED_STATUSES = {"open", "seasonal", "temporarily_closed", "opening"}

# Freely licensed photos (data/photos.json) are downloaded from Wikimedia
# Commons at build time in GitHub Actions, or locally with --photos. Without
# them every page falls back to its illustration.
if (os.environ.get("GITHUB_ACTIONS") == "true" or "--photos" in sys.argv) and not PREVIEW:
    subprocess.run([sys.executable, str(ROOT / "scripts" / "fetch_photos.py")], check=False)


# ---------------------------------------------------------------- loading
def load_json(name, default):
    p = ROOT / "data" / f"{name}.json"
    if not p.exists():
        return default
    return json.loads(p.read_text())


def parse_front_matter(text):
    if text.startswith("---"):
        _, fm, body = text.split("---", 2)
        return yaml.safe_load(fm) or {}, body.strip()
    return {}, text


PHOTOS = {}


def photo(group, slug):
    """Photo record for a listing ({src, alt, credit, license, ...}) or None."""
    return PHOTOS.get(group, {}).get(slug)


def floor_number(value):
    if not value:
        return None
    m = re.search(r"(\d+)(?:st|nd|rd|th)?[\s-]*(?:floor|fl\b|story|stories)", str(value), re.I)
    if m:
        return int(m.group(1))
    m = re.search(r"level\s*(\d+)", str(value), re.I)
    return int(m.group(1)) if m else None


def area(hood):
    return (config.get("areas") or {}).get(hood, hood)


def _words(name):
    stop = {"the", "new", "orleans", "hotel", "a", "by", "at", "luxury", "collection", "of", "and"}
    return {w for w in re.findall(r"[a-z0-9]+", (name or "").lower()) if w not in stop}


def same_place(hotel_name, building):
    """True when a hotel record and a rooftop's host building are the same place."""
    a, b = _words(hotel_name), _words(building)
    return bool(a) and bool(b) and (a <= b or b <= a)


def fmt_date(value):
    if not value:
        return ""
    d = dt.date.fromisoformat(str(value)[:10])
    return d.strftime("%B %-d, %Y")


def source_label(url):
    host = urllib.parse.urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


config = yaml.safe_load((ROOT / "site.yaml").read_text())
CITY = config["city"]["name"]
STATE = config["city"]["state"]
rooftops_all = load_json("rooftops", [])
towers_all = load_json("towers", [])
viewpoints = load_json("viewpoints", [])
experiences = load_json("experiences", [])
hotels = load_json("hotels", [])
seasonal = load_json("seasonal", {})

for r in rooftops_all:
    r["floor"] = floor_number(r.get("floor_or_height"))
rooftops = [r for r in rooftops_all if r.get("status") in LISTED_STATUSES]
rooftops.sort(key=lambda r: (-(r["floor"] or 0), r["name"].lower()))
towers = [t for t in towers_all if t.get("status") in {"completed", "under construction", "proposed"}]
towers.sort(key=lambda t: (-(t.get("floors") or 0), -(t.get("height_ft") or 0), t["name"].lower()))

guides = []
for p in sorted((ROOT / "content" / "guides").glob("*.md")):
    fm, body = parse_front_matter(p.read_text())
    if fm.get("draft"):
        continue
    fm.setdefault("slug", p.stem)
    fm.setdefault("featured", False)
    fm["body_src"] = body
    guides.append(fm)
guides.sort(key=lambda g: str(g.get("updated") or g.get("date")), reverse=True)

pages = []
for p in sorted((ROOT / "content" / "pages").glob("*.md")):
    fm, body = parse_front_matter(p.read_text())
    fm.setdefault("slug", p.stem)
    fm["body_src"] = body
    pages.append(fm)


# ---------------------------------------------------------------- urls
class Site:
    current = "/"


def url(target):
    """Link from the page being rendered to `target` (a root-relative path)."""
    if target.startswith(("http://", "https://", "mailto:", "#")):
        return target
    if not PREVIEW:
        return target
    path, _, frag = target.partition("#")
    if path.endswith("/"):
        path += "index.html"
    here = Site.current if Site.current.endswith("/") else posixpath.dirname(Site.current) + "/"
    rel = posixpath.relpath(path, here)
    return rel + ("#" + frag if frag else "")


def abs_url(path):
    return config["base_url"].rstrip("/") + path


def page_tag():
    """Short label for the page being rendered, e.g. guides_helicopter_tours.

    Affiliate templates put it in their campaign parameter ({page}), so each
    program's reports show which page a click or booking came from.
    """
    tag = re.sub(r"[^a-z0-9]+", "_", Site.current.lower()).strip("_")
    tag = tag.replace("_index_html", "").replace("_html", "")
    return ((config.get("campaign_prefix") or "") + (tag or "home"))[:50]


def affiliate(kind, query, fallback=None):
    tpl = (config.get("affiliate") or {}).get(kind) or ""
    if not tpl:
        return fallback
    return tpl.replace("{q}", urllib.parse.quote_plus(query)).replace("{page}", page_tag())


def maps_link(name, address):
    q = ", ".join(x for x in [name, address or f"{CITY}, {STATE}"] if x)
    return "https://www.google.com/maps/search/?api=1&query=" + urllib.parse.quote_plus(q)


PHOTOS.update(load_json("photos_meta", {}))

# ---------------------------------------------------------------- jinja
env = Environment(
    loader=FileSystemLoader(ROOT / "templates"),
    autoescape=select_autoescape(["html", "xml"]),
    trim_blocks=True,
    lstrip_blocks=True,
)
env.filters["cap"] = lambda v: (str(v)[:1].upper() + str(v)[1:]) if v else v  # keeps proper nouns
env.globals.update(
    url=url,
    abs_url=abs_url,
    config=config,
    affiliate=affiliate,
    maps_link=maps_link,
    fmt_date=fmt_date,
    source_label=source_label,
    today=TODAY,
    rooftops=rooftops,
    towers=towers,
    guides=guides,
    viewpoints=viewpoints,
    experiences=experiences,
    hotels=hotels,
    seasonal=seasonal,
    max_floor=max([r["floor"] or 0 for r in rooftops] + [1]),
)


def rooftop_list(**filters):
    """Shortcode for guides: {{ rooftop_list(winter=["enclosed/heated"]) }}."""
    items = rooftops
    for key, allowed in filters.items():
        if key == "slugs":
            order = {s: i for i, s in enumerate(allowed)}
            items = sorted([r for r in items if r["slug"] in order], key=lambda r: order[r["slug"]])
            continue
        allowed = allowed if isinstance(allowed, (list, tuple)) else [allowed]
        def ok(r, key=key, allowed=allowed):
            v = r.get(key)
            if isinstance(v, list):
                return any(a in v for a in allowed)
            return v in allowed
        items = [r for r in items if ok(r)]
    return Markup(env.get_template("_rooftop_rows.html").render(items=items, compact=False))


def tower_list(**filters):
    items = towers
    for key, allowed in filters.items():
        allowed = allowed if isinstance(allowed, (list, tuple)) else [allowed]
        items = [t for t in items if t.get(key) in allowed]
    return Markup(env.get_template("_tower_rows.html").render(items=items))


def experience_list(types=None):
    items = [e for e in experiences if not types or e.get("type") in types]
    return Markup(env.get_template("_experience_rows.html").render(items=items))


def hotel_list():
    return Markup(env.get_template("_hotel_rows.html").render(items=hotels))


def itemlist(name, items, base):
    return {
        "@context": "https://schema.org", "@type": "ItemList", "name": name,
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": it["name"],
             "url": abs_url(f"{base}{it['slug']}/")} for i, it in enumerate(items)
        ],
    }


def place_jsonld(r):
    kind = "Restaurant" if "restaurant" in (r.get("type") or "") else "BarOrPub"
    d = {"@context": "https://schema.org", "@type": kind, "name": r["name"]}
    if r.get("address"):
        d["address"] = {"@type": "PostalAddress", "streetAddress": r["address"].split(",")[0],
                        "addressLocality": CITY, "addressRegion": STATE, "addressCountry": "US"}
    if r.get("website"):
        d["url"] = r["website"]
    return d


def breadcrumbs(*pairs):
    return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": abs_url(p)} for i, (n, p) in enumerate(pairs)]}


MAX_TOWER_FLOORS = max([t.get("floors") or 0 for t in towers] + [1])


def rooftop_art(r, tall=False):
    sunset = any("sunset" in v.lower() for v in (r.get("views") or []) + (r.get("good_for") or []))
    label = f"{r['name']}, floor {r['floor']}" if r.get("floor") else f"{r['name']}, floor not confirmed"
    return Markup(art.building_svg(r["slug"], r.get("floor"), env.globals["max_floor"], sunset=sunset, label=label, tall=tall))


def tower_art(t, tall=False):
    label = f"{t['name']}, {t['floors']} floors" if t.get("floors") else t["name"]
    return Markup(art.building_svg("t-" + t["slug"], t.get("floors"), MAX_TOWER_FLOORS, label=label, tall=tall))


env.globals.update(rooftop_art=rooftop_art, tower_art=tower_art, photo=photo)

env.globals.update(rooftop_list=rooftop_list, tower_list=tower_list,
                   experience_list=experience_list, hotel_list=hotel_list,
                   itemlist=itemlist, place_jsonld=place_jsonld, breadcrumbs=breadcrumbs)

MD_EXT = ["extra", "sane_lists", "smarty", "toc"]


def render_markdown(src):
    expanded = env.from_string(src).render()
    md = markdown.Markdown(extensions=MD_EXT, extension_configs={"toc": {"permalink": False}})
    return Markup(md.convert(expanded))


# ---------------------------------------------------------------- writing
written = []  # (path, lastmod)


def write(path, template, lastmod=None, in_sitemap=True, **ctx):
    Site.current = path
    out_file = OUT / (path.lstrip("/") + ("index.html" if path.endswith("/") else ""))
    out_file.parent.mkdir(parents=True, exist_ok=True)
    html_out = env.get_template(template).render(page_path=path, **ctx)
    out_file.write_text(html_out)
    if in_sitemap:
        written.append((path, lastmod or TODAY.isoformat()))


def latest(items, key="last_verified"):
    vals = [str(i.get(key)) for i in items if i.get(key)]
    return max(vals) if vals else TODAY.isoformat()


def build():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    shutil.copytree(ROOT / "static", OUT / "static")
    (OUT / "static" / "art").mkdir(exist_ok=True)
    (OUT / "static" / "art" / "skyline.svg").write_text(art.skyline_svg())
    for theme in art.MOTIF_SKY:
        (OUT / "static" / "art" / f"{theme}.svg").write_text(art.motif_svg(theme))

    write("/", "home.html", lastmod=latest(rooftops), page_title=None,
          description=f"A verified guide to {CITY}'s rooftop bars, river and skyline viewpoints, and the towers behind them. Every listing shows the date it was last checked.")

    write("/rooftops/", "rooftops_index.html", lastmod=latest(rooftops),
          page_title=f"{CITY} rooftop bars and pools, sorted by height",
          description=f"All {len(rooftops)} {CITY} rooftop bars, restaurants, pools and decks we track, highest first, with access, reservation and age policies checked.")
    for r in rooftops:
        related = [x for x in rooftops if x["slug"] != r["slug"] and x.get("neighborhood") == r.get("neighborhood")][:4]
        host_hotel = next((h for h in hotels if same_place(h["name"], r.get("host_building"))), None)
        nearby_hotels = [h for h in hotels if area(h.get("neighborhood")) == area(r.get("neighborhood"))
                         and h is not host_hotel][:4]
        write(f"/rooftops/{r['slug']}/", "rooftop.html", lastmod=r.get("last_verified"), r=r,
              related=related, nearby_hotels=nearby_hotels, host_hotel=host_hotel,
              page_title=f"{r['name']}: {CITY} rooftop guide",
              description=(r.get("summary") or "")[:155])

    write("/high-rises/", "towers_index.html", lastmod=latest(towers),
          page_title=f"{CITY} high-rises: the skyline tower by tower",
          description=f"{CITY}'s tallest towers by floor count: offices, hotels and the ones people live in, with height and year built.")
    for t in towers:
        nearby = [x for x in towers if x["slug"] != t["slug"] and x.get("neighborhood") == t.get("neighborhood")][:4]
        write(f"/high-rises/{t['slug']}/", "tower.html", lastmod=t.get("last_verified"), t=t, nearby=nearby,
              page_title=f"{t['name']}, {CITY}: floors, height and facts",
              description=(t.get("summary") or "")[:155])

    write("/views/", "views.html", lastmod=latest(viewpoints),
          page_title=f"Free places to see the {CITY} skyline",
          description=f"Parks, levees and a ferry with the best free views of the {CITY} skyline, with access notes.")

    for g in guides:
        g["body"] = None
    for g in guides:
        Site.current = f"/guides/{g['slug']}/"
        g["body"] = render_markdown(g["body_src"])
        write(f"/guides/{g['slug']}/", "guide.html", lastmod=str(g.get("updated") or g.get("date")), g=g,
              page_title=g["title"], description=g.get("description", ""))
    write("/guides/", "guides_index.html", lastmod=latest(guides, "updated"),
          page_title="Guides", description=f"Seasonal and occasion guides to {CITY} rooftops and views.")

    credits = [(group, slug, p) for group, items in PHOTOS.items() for slug, p in items.items()]
    write("/photo-credits/", "credits.html", credits=credits, page_title="Photo credits",
          description="Where each photo on this site comes from, who took it and its license.", in_sitemap=False)

    for p in pages:
        Site.current = f"/{p['slug']}/"
        p["body"] = render_markdown(p["body_src"])
        write(f"/{p['slug']}/", "page.html", p=p, page_title=p["title"],
              description=p.get("description", ""), in_sitemap=not p.get("noindex"))

    # 404 lives at the root for GitHub Pages
    Site.current = "/404.html"
    (OUT / "404.html").write_text(env.get_template("404.html").render(page_path="/404.html",
                                  page_title="Page not found", description=""))

    if not PREVIEW:
        sm = ['<?xml version="1.0" encoding="UTF-8"?>',
              '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        for path, lastmod in written:
            sm.append(f"  <url><loc>{html.escape(abs_url(path))}</loc><lastmod>{lastmod[:10]}</lastmod></url>")
        sm.append("</urlset>")
        (OUT / "sitemap.xml").write_text("\n".join(sm) + "\n")
        (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {abs_url('/sitemap.xml')}\n")
        (OUT / "CNAME").write_text(config["domain"] + "\n")
        (OUT / ".nojekyll").write_text("")
        # Files that must sit at the site root, such as search engine
        # verification files. Copied as-is; never delete them.
        if (ROOT / "root").is_dir():
            for f in (ROOT / "root").iterdir():
                if f.is_file():
                    shutil.copy(f, OUT / f.name)
        feed = env.get_template("feed.xml").render(items=guides[:20], build_date=TODAY)
        (OUT / "feed.xml").write_text(feed)

    print(f"Built {len(written)} pages into {OUT.relative_to(ROOT)}/ "
          f"({len(rooftops)} rooftops listed of {len(rooftops_all)}, {len(towers)} towers, {len(guides)} guides)")


if __name__ == "__main__":
    build()
