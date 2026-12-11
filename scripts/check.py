#!/usr/bin/env python3
"""Validate data and the built site.

  python3 scripts/check.py            # errors fail (exit 1); warnings print
  python3 scripts/check.py --stale 8  # also list the 8 least recently checked listings

Run after build.py. The weekly agent uses --stale to choose what to re-verify.
"""
import datetime as dt
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
TODAY = dt.date.today()
errors, warnings = [], []

SPECS = {
    "rooftops": {"required": ["name", "slug", "status", "neighborhood", "sources", "last_verified"],
                 "status": {"open", "opening", "seasonal", "closed", "temporarily_closed", "unverified"}},
    "towers": {"required": ["name", "slug", "status", "neighborhood", "sources", "last_verified"],
               "status": {"completed", "under construction", "proposed", "unverified"}},
    "viewpoints": {"required": ["name", "slug", "neighborhood", "sources", "last_verified"]},
    "experiences": {"required": ["name", "slug", "type", "sources", "last_verified"]},
    "hotels": {"required": ["name", "slug", "neighborhood", "sources", "last_verified"]},
}


def load(name):
    p = ROOT / "data" / f"{name}.json"
    if not p.exists():
        warnings.append(f"data/{name}.json missing")
        return []
    try:
        return json.loads(p.read_text())
    except json.JSONDecodeError as e:
        errors.append(f"data/{name}.json is not valid JSON: {e}")
        return []


all_items = []
for name, spec in SPECS.items():
    items = load(name)
    seen = set()
    for i, it in enumerate(items):
        label = f"{name}[{i}] {it.get('name', '?')}"
        for k in spec["required"]:
            if it.get(k) in (None, "", []):
                (errors if k in ("name", "slug", "last_verified") else warnings).append(f"{label}: missing {k}")
        slug = it.get("slug", "")
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug or "x"):
            errors.append(f"{label}: bad slug '{slug}'")
        if slug in seen:
            errors.append(f"{label}: duplicate slug '{slug}'")
        seen.add(slug)
        if "status" in spec and it.get("status") not in spec["status"]:
            errors.append(f"{label}: unknown status '{it.get('status')}'")
        for s in it.get("sources") or []:
            if not str(s).startswith("https://") and not str(s).startswith("http://"):
                errors.append(f"{label}: source is not a URL: {s}")
        for k in ("website",):
            if it.get(k) and not str(it[k]).startswith("http"):
                errors.append(f"{label}: {k} is not a URL")
        try:
            d = dt.date.fromisoformat(str(it.get("last_verified"))[:10])
            age = (TODAY - d).days
            if age > 45 and it.get("status") not in ("closed",):
                warnings.append(f"{label}: last checked {age} days ago")
            all_items.append((not it.get("needs_review"), d, name, it.get("name"), slug))
        except ValueError:
            errors.append(f"{label}: last_verified is not a date")


# ---- built-site link check
class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        for k, v in attrs:
            if k in ("href", "src") and v:
                self.hrefs.append(v)


if DOCS.exists():
    pages = list(DOCS.rglob("*.html"))
    for page in pages:
        parser = Links()
        parser.feed(page.read_text())
        for h in parser.hrefs:
            if h.startswith(("http", "mailto:", "#", "data:")):
                continue
            path = h.split("#")[0].split("?")[0]
            if not path:
                continue
            target = DOCS / path.lstrip("/")
            if path.endswith("/"):
                target = target / "index.html"
            if not target.exists():
                errors.append(f"broken link in {page.relative_to(DOCS)}: {h}")
    print(f"Checked links in {len(pages)} built pages.")
else:
    warnings.append("docs/ not built yet; run python3 build.py")

for w in warnings:
    print("WARN ", w)
for e in errors:
    print("ERROR", e)

if "--stale" in sys.argv:
    n = int(sys.argv[sys.argv.index("--stale") + 1])
    print(f"\nRe-check next ({n}; flagged needs_review first, then oldest):")
    for ok, d, kind, name, slug in sorted(all_items)[:n]:
        flag = "" if ok else "  [needs_review]"
        print(f"  {d}  {kind:<11} {slug}  ({name}){flag}")
    print("Clear needs_review (delete the key) once a listing has two solid sources.")

print(f"\n{len(errors)} errors, {len(warnings)} warnings")
sys.exit(1 if errors else 0)
