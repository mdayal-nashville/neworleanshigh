#!/usr/bin/env python3
"""Download the freely licensed photos listed in data/photos.json.

Every photo comes from Wikimedia Commons. For each one this script asks the
Commons API for the file's current license and author, refuses anything that
isn't public domain, CC0, CC BY or CC BY-SA, downloads a 960-pixel-wide copy
into static/photos/, and writes data/photos_meta.json with the credit line the
templates show under each photo.

It runs in GitHub Actions before the build (build.py calls it there), so the
repository never stores the image files. If Commons can't be reached, or a
file's license is not on the list, that photo is skipped and the page falls
back to its illustration.

Usage: python3 scripts/fetch_photos.py
"""
import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "photos.json"
META = ROOT / "data" / "photos_meta.json"
OUT = ROOT / "static" / "photos"
API = "https://commons.wikimedia.org/w/api.php"
WIDTH = 960  # one of Wikimedia's standard thumbnail sizes
# Wikimedia asks every automated client to identify itself.
UA = "HighSitesPhotoFetcher/1.0 (https://neworleanshigh.com; hello@neworleanshigh.com)"

ALLOWED = re.compile(r"^(public domain|pd\b.*|cc0( 1\.0)?|cc by(-sa)? [1-4]\.0)$", re.I)
LICENSE_URLS = {
    "cc0": "https://creativecommons.org/publicdomain/zero/1.0/",
}


def get(url, tries=3):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001 - network hiccups are retried
            if i == tries - 1:
                raise
            print(f"  retrying after {e}", file=sys.stderr)
            time.sleep(2 * (i + 1))


def clean_artist(value):
    text = re.sub(r"<[^>]+>", " ", value or "")
    text = html.unescape(text)
    text = re.sub(r"\S+@\S+", "", text)          # email addresses
    text = re.sub(r"\(talk\)", "", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"\s+", " ", text).strip(" /,;")
    return text[:80] or "Unknown photographer"


def license_url(short, given):
    if given:
        return given
    s = short.lower()
    if s in LICENSE_URLS:
        return LICENSE_URLS[s]
    m = re.match(r"cc (by(?:-sa)?) ([1-4]\.0)", s)
    if m:
        return f"https://creativecommons.org/licenses/{m.group(1)}/{m.group(2)}/"
    return None


def main():
    wanted = json.loads(SRC.read_text())
    entries = [(group, slug, spec) for group, items in wanted.items() if not group.startswith("_")
               for slug, spec in items.items()]
    titles = sorted({spec["file"] for _, _, spec in entries})
    info = {}
    for i in range(0, len(titles), 40):
        chunk = titles[i:i + 40]
        q = urllib.parse.urlencode({
            "action": "query", "format": "json", "formatversion": "2",
            "prop": "imageinfo", "iiprop": "url|size|extmetadata", "iiurlwidth": str(WIDTH),
            "iiextmetadatafilter": "LicenseShortName|LicenseUrl|Artist|DateTimeOriginal",
            "titles": "|".join(chunk),
        })
        data = json.loads(get(f"{API}?{q}"))
        norm = {n["to"]: n["from"] for n in data["query"].get("normalized", [])}
        for page in data["query"]["pages"]:
            info[norm.get(page["title"], page["title"])] = page

    OUT.mkdir(parents=True, exist_ok=True)
    meta = {}
    for group, slug, spec in entries:
        page = info.get(spec["file"])
        if not page or "imageinfo" not in page:
            print(f"skip {group}/{slug}: {spec['file']} not found on Commons", file=sys.stderr)
            continue
        ii = page["imageinfo"][0]
        em = ii.get("extmetadata", {})
        short = (em.get("LicenseShortName") or {}).get("value", "").strip()
        if not ALLOWED.match(short):
            print(f"skip {group}/{slug}: license {short!r} is not on the allowed list", file=sys.stderr)
            continue
        src = ii.get("thumburl") or ii["url"]
        ext = Path(urllib.parse.urlparse(src).path).suffix.lower() or ".jpg"
        name = f"{group}-{slug}{ext}"
        try:
            (OUT / name).write_bytes(get(src))
        except Exception as e:  # noqa: BLE001
            print(f"skip {group}/{slug}: download failed ({e})", file=sys.stderr)
            continue
        public = short.lower().startswith(("public domain", "pd", "cc0"))
        meta.setdefault(group, {})[slug] = {
            "src": f"/static/photos/{name}",
            "width": ii.get("thumbwidth") or ii.get("width"),
            "height": ii.get("thumbheight") or ii.get("height"),
            "alt": spec["alt"],
            "credit": spec.get("credit") or clean_artist((em.get("Artist") or {}).get("value")),
            "license": "Public domain" if public and not short.lower().startswith("cc0") else short,
            "license_url": license_url(short, (em.get("LicenseUrl") or {}).get("value")),
            "source": ii.get("descriptionurl"),
            "year": ((em.get("DateTimeOriginal") or {}).get("value") or "")[:4] if re.match(
                r"^\d{4}", (em.get("DateTimeOriginal") or {}).get("value") or "") else None,
        }
        print(f"ok   {group}/{slug}: {short}, {meta[group][slug]['credit']}")
    META.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    count = sum(len(v) for v in meta.values())
    print(f"{count} of {len(entries)} photos ready")


if __name__ == "__main__":
    main()
