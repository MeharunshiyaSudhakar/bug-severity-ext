#!/usr/bin/env bash
# Render docs/diagrams/*.mmd to PNG (2x) and SVG with mermaid-cli. Needs Node; uses an installed Chrome.
#   npm install -g @mermaid-js/mermaid-cli   (or set MMDC to its path)   then   scripts/render_diagrams.sh
set -euo pipefail
cd "$(dirname "$0")/../docs/diagrams"
MMDC="${MMDC:-mmdc}"
CHROME="${CHROME:-$(command -v google-chrome || command -v chromium || true)}"
CONF="$(mktemp -d)"
echo "{\"executablePath\":\"$CHROME\",\"args\":[\"--no-sandbox\"]}" > "$CONF/p.json"
cat > "$CONF/c.json" <<'JSON'
{"theme": "neutral", "themeVariables": {"fontFamily": "Arial, Helvetica, sans-serif", "fontSize": "15px"},
 "flowchart": {"htmlLabels": true, "curve": "basis", "wrappingWidth": 340, "nodeSpacing": 40, "rankSpacing": 55},
 "er": {"layoutDirection": "TB"}, "sequence": {"wrap": true, "width": 180}}
JSON
for f in *.mmd; do
  n="${f%.mmd}"
  "$MMDC" -p "$CONF/p.json" -c "$CONF/c.json" -i "$f" -o "$n.png" -b white -s 2 -q
  "$MMDC" -p "$CONF/p.json" -c "$CONF/c.json" -i "$f" -o "$n.svg" -b white -q
  echo "rendered $n"
done
