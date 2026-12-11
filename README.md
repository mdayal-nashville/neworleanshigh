# neworleanshigh.com

A guide to New Orleans from above: rooftop bars, pools and observation decks,
free river and skyline views, and the city's tallest towers. Plain static site, hosted free on
GitHub Pages, maintained weekly by agents (see PLAYBOOK.md).

## How it's put together

```
data/*.json          the facts (every record has sources and a last_verified date)
content/guides/*.md  guides; they pull live lists from data via shortcodes
content/pages/*.md   about, disclosure, privacy, advertise
templates/           page layouts (Jinja2)
static/              CSS, JS, favicon, social image
site.yaml            settings: analytics, ad network, affiliate links, sponsors
build.py             builds the site into docs/  (--preview builds into preview/)
scripts/check.py     validates data and links; --stale N lists what to re-check
PLAYBOOK.md          the standing brief for the weekly agent
```

GitHub Actions (.github/workflows/site.yml) builds every pull request and
publishes main to GitHub Pages, so the repository holds only source text:
fonts are downloaded from npm and the sharing image is drawn at build time.

Build and check locally:

```
pip install -r requirements.txt
bash scripts/fetch_fonts.sh && python3 scripts/make_og.py
python3 build.py && python3 scripts/check.py
```

## Launch (not done yet)

The site is built but not public. The launch steps are listed under "Status"
in PLAYBOOK.md: GitHub repo and Pages, GoDaddy DNS for neworleanshigh.com,
hello@ forwarding, a GA4 property, Search Console, and adding the domain to
the Stay22 and GetYourGuide dashboards.

## Each week (your hour)

- Review and merge the agent's "Weekly update" pull request (10-20 min).
- Do the to-dos it lists, at most three, each under 10 minutes: an affiliate
  application, an email to send, a number to paste into ops/metrics.md.
- First week of the month: paste last month's GA4 sessions into ops/metrics.md.

## Turning on revenue

Everything is off until you fill it in, so the site never shows a dead link.

| What | Where in site.yaml | Apply when |
|---|---|---|
| Tours (GetYourGuide, Viator) | `affiliate.tours`, `affiliate.tours_alt` | Now |
| Hotels (Stay22 or Expedia Group) | `affiliate.hotels` | Now |
| Pool day passes (ResortPass) | `affiliate.pool_passes` | Now |
| Display ads (Journey by Mediavine) | `ad_head_snippet` | ~1,000 sessions/month |
| Sponsors | `sponsors.rooftops`, `sponsors.high_rises` | ~2,000 sessions/month |

Each affiliate field takes a link template with `{q}` where the search term
goes, for example `https://www.getyourguide.com/s/?q={q}&partner_id=YOURID`.
