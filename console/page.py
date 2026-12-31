import json
from base64 import b64encode
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def data(file, mime):
    return f"data:{mime};base64," + b64encode(file.read_bytes()).decode()


def font(file, family, weight):
    source = data(WEB / "fonts" / (file + ".woff2"), "font/woff2")
    return f"@font-face{{font-family:{family};font-weight:{weight};src:url({source}) format('woff2')}}"


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def render_page(report, sample=False):
    fonts = font("atelier", "Atelier", "200 900")
    for weight in (400, 500, 600):
        fonts += font(f"inter-latin-{weight}-normal", "Inter", weight)
    images = {p.stem: data(p, "image/svg+xml") for p in sorted((WEB / "svg").glob("*.svg"))}
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" href="{images['mark']}">
<title>L’entrepôt · VersionSkewBench</title>
<style>{fonts}
{(WEB / 'style.css').read_text(encoding='utf8')}</style></head>
<body><div id="app"></div><dialog></dialog>
<script type="text/plain" id="licenses">{(WEB / 'fonts/OFL.txt').read_text(encoding='utf8')}</script>
<script>
const art={encode(images)}
const sample={encode(sample)}
window.replay={encode(report)}
{(WEB / 'diagnosis.js').read_text(encoding='utf8')}
{(WEB / 'app.js').read_text(encoding='utf8')}
</script></body></html>"""


if __name__ == "__main__":
    recording = json.loads((ROOT / "results/traces.json").read_text(encoding="utf8"))
    (WEB / "interfaces.html").write_text(render_page(recording, sample=True), encoding="utf8")
