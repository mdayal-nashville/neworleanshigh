#!/usr/bin/env bash
# Download the site's web fonts (SIL Open Font License) from the npm registry
# into static/fonts/. The repo stays text-only; CI runs this before building.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p static/fonts
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
( cd "$tmp" && npm pack --silent @fontsource/big-shoulders-display@5 @fontsource/figtree@5 @fontsource/yellowtail@5 >/dev/null )
for t in "$tmp"/*.tgz; do mkdir -p "${t%.tgz}" && tar xzf "$t" -C "${t%.tgz}" --strip-components=1; done
for f in big-shoulders-display-latin-800-normal big-shoulders-display-latin-900-normal \
         figtree-latin-400-normal figtree-latin-600-normal figtree-latin-700-normal figtree-latin-800-normal \
         yellowtail-latin-400-normal; do
  src=$(ls "$tmp"/*/files/$f.woff2 | head -1)
  cp "$src" static/fonts/
  cp "${src%.woff2}.woff" static/fonts/   # .woff is used to draw the social image
done
echo "Fonts ready in static/fonts/"
