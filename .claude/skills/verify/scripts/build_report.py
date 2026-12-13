#!/usr/bin/env python3

from __future__ import annotations

import html
import sys
from pathlib import Path

VIDEO = {".webm", ".mp4", ".mov"}
IMAGE = {".png", ".jpg", ".jpeg", ".gif"}
TEXT = {".txt", ".log", ".json", ".md"}
MAX_TEXT_BYTES = 200_000

CSS = """
body{font:14px/1.5 -apple-system,system-ui,sans-serif;margin:0 auto;max-width:1200px;padding:16px;
background:#fff;color:#1a1a1a}
@media (prefers-color-scheme:dark){body{background:#151515;color:#e8e8e8}pre{background:#222!important}}
h1{font-size:20px}h2{font-size:16px;margin-top:32px;border-bottom:1px solid #8884}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media (max-width:700px){.pair{grid-template-columns:1fr}}
figure{margin:0 0 16px}figcaption{font-weight:600;margin-bottom:4px}
video,img{max-width:100%;border:1px solid #8884;border-radius:6px}
pre{background:#f4f4f4;padding:12px;border-radius:6px;overflow:auto;max-height:480px;white-space:pre-wrap}
details{margin-bottom:8px}summary{cursor:pointer;font-weight:600}
"""


def make_media(path: Path, root: Path) -> str:
    rel = html.escape(str(path.relative_to(root)))
    if path.suffix.lower() in VIDEO:
        tag = f'<video src="{rel}" controls preload="metadata"></video>'
    else:
        tag = f'<img src="{rel}" alt="{rel}" loading="lazy">'
    return f"<figure><figcaption>{rel}</figcaption>{tag}</figure>"


def read_text(path: Path) -> str:
    data = path.read_bytes()[:MAX_TEXT_BYTES]
    return html.escape(data.decode("utf-8", errors="replace"))


def build_recordings(videos: list[Path], root: Path) -> str:
    parts: list[str] = []
    used: set[Path] = set()
    for before in sorted(v for v in videos if v.stem.endswith("-before")):
        stem = before.stem[: -len("-before")]
        after = next((v for v in videos if v.stem == f"{stem}-after"), None)
        if after:
            parts.append(f'<div class="pair">{make_media(before, root)}{make_media(after, root)}</div>')
            used |= {before, after}
    parts += [make_media(v, root) for v in sorted(videos) if v not in used]
    return "".join(parts)


def build_page(root: Path) -> str:
    files = sorted(
        p for p in root.rglob("*")
        if p.is_file() and p.name != "index.html" and "base" not in p.relative_to(root).parts[:1]
    )
    videos = [p for p in files if p.suffix.lower() in VIDEO or (p.suffix.lower() == ".gif")]
    images = [p for p in files if p.suffix.lower() in IMAGE and p not in videos]
    texts = [p for p in files if p.suffix.lower() in TEXT and p.name != "results.md"]
    results = root / "results.md"

    body = [f"<h1>Verify evidence: {html.escape(root.name)}</h1>"]
    if results.exists():
        body.append(f"<h2>Results</h2><pre>{read_text(results)}</pre>")
    if videos:
        body.append("<h2>Recordings</h2>" + build_recordings(videos, root))
    if images:
        body.append("<h2>Screenshots</h2>" + "".join(make_media(p, root) for p in images))
    if texts:
        body.append("<h2>Test output, logs, console, network</h2>")
        body += [
            f"<details><summary>{html.escape(str(p.relative_to(root)))}</summary><pre>{read_text(p)}</pre></details>"
            for p in texts
        ]
    return (
        '<!doctype html><html><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>Verify evidence</title><style>{CSS}</style></head><body>{''.join(body)}</body></html>"
    )


def run() -> None:
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_dir():
        sys.exit("usage: build_report.py <evidence-dir>")
    root = Path(sys.argv[1]).resolve()
    (root / "index.html").write_text(build_page(root), encoding="utf-8")
    sys.stdout.write(f"{root / 'index.html'}\n")


if __name__ == "__main__":
    run()
