"""Local gallery: browse everything in output/ (videos, images, captions) in the browser.

    python gallery.py            # http://localhost:8000
    python gallery.py --port 8080
"""
import argparse
import html
import http.server
import socketserver
import webbrowser
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
VIDEO = {".mp4", ".mov", ".webm"}
IMAGE = {".png", ".jpg", ".jpeg", ".webp"}

PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Quran Reels: output</title>
<style>
  :root {{ --bg:#0b1f17; --card:#12302a; --gold:#d4af5f; --text:#e9efe9; --muted:#9fb3a8; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:-apple-system,system-ui,sans-serif; background:var(--bg); color:var(--text); }}
  header {{ padding:24px 32px; border-bottom:1px solid #1f4339; display:flex; align-items:baseline; gap:16px; flex-wrap:wrap; }}
  h1 {{ margin:0; font-size:22px; color:var(--gold); font-weight:600; }}
  header span {{ color:var(--muted); font-size:14px; }}
  .filters {{ margin-left:auto; display:flex; gap:8px; }}
  .filters button {{ background:transparent; color:var(--text); border:1px solid #2c5a4c; border-radius:999px; padding:6px 14px; cursor:pointer; font-size:13px; }}
  .filters button.on {{ background:var(--gold); color:#1a1a1a; border-color:var(--gold); }}
  h2 {{ font-size:15px; color:var(--muted); font-weight:500; margin:28px 32px 12px; text-transform:uppercase; letter-spacing:.06em; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(280px,1fr)); gap:20px; padding:0 32px 32px; }}
  .card {{ background:var(--card); border-radius:12px; overflow:hidden; display:flex; flex-direction:column; }}
  .card video, .card img {{ width:100%; display:block; background:#000; max-height:500px; object-fit:contain; }}
  .card.wide {{ grid-column:span 2; }}
  .pair {{ display:grid; grid-template-columns:1fr 1fr; gap:2px; background:#000; }}
  .pair figure {{ margin:0; display:flex; flex-direction:column; }}
  .pair figcaption {{ background:#0e2620; color:var(--muted); font-size:12px; padding:6px 10px; }}
  .pair figcaption a {{ color:var(--gold); text-decoration:none; }}
  .pair video, .pair img {{ max-height:640px; }}
  @media (max-width:640px) {{ .card.wide {{ grid-column:span 1; }} .pair {{ grid-template-columns:1fr; }} }}
  .meta {{ padding:12px 14px; display:flex; flex-direction:column; gap:8px; }}
  .name {{ font-weight:600; font-size:14px; display:flex; justify-content:space-between; gap:8px; }}
  .name a {{ color:var(--gold); font-weight:400; font-size:12px; text-decoration:none; }}
  .info {{ color:var(--muted); font-size:12px; }}
  details summary {{ cursor:pointer; color:var(--muted); font-size:12px; }}
  pre {{ white-space:pre-wrap; font-family:inherit; font-size:12px; color:var(--text); margin:8px 0 0; max-height:220px; overflow:auto; }}
  .empty {{ padding:48px 32px; color:var(--muted); }}
</style></head><body>
<header><h1>Quran Reels: output</h1><span>{count} files in output/. Refresh to see new ones.</span>
<div class="filters"><button class="on" data-f="all">All</button><button data-f="video">Videos</button><button data-f="image">Images</button></div></header>
{body}
<script>
document.querySelectorAll('.filters button').forEach(b => b.onclick = () => {{
  document.querySelectorAll('.filters button').forEach(x => x.classList.toggle('on', x === b));
  document.querySelectorAll('.card').forEach(c => c.hidden = b.dataset.f !== 'all' && c.dataset.kind !== b.dataset.f);
}});
</script></body></html>"""


def card(path: Path) -> str:
    rel = path.relative_to(OUT).as_posix()
    url = "/files/" + quote(rel)
    kind = "video" if path.suffix.lower() in VIDEO else "image"
    wide = ""
    if kind == "video":
        thumb = path.with_name(path.stem + "_thumb.jpg")
        media = f'<video src="{url}" controls preload="metadata" playsinline></video>'
        if thumb.exists():
            turl = "/files/" + quote(thumb.relative_to(OUT).as_posix())
            wide = " wide"
            media = (f'<div class="pair"><figure><figcaption>Video</figcaption>{media}</figure>'
                     f'<figure><figcaption>Thumbnail · <a href="{turl}" download>Download</a></figcaption>'
                     f'<a href="{turl}" target="_blank"><img src="{turl}" alt="Thumbnail"></a></figure></div>')
    else:
        media = f'<a href="{url}" target="_blank"><img src="{url}" loading="lazy" alt=""></a>'
    caption = path.with_suffix(".txt")
    cap = ""
    if caption.exists():
        cap = f"<details><summary>Caption</summary><pre>{html.escape(caption.read_text(encoding='utf-8'))}</pre></details>"
    size = path.stat().st_size / 1024
    size_s = f"{size / 1024:.1f} MB" if size > 1024 else f"{size:.0f} KB"
    return (f'<div class="card{wide}" data-kind="{kind}">{media}<div class="meta">'
            f'<div class="name">{html.escape(path.name)}<a href="{url}" download>Download</a></div>'
            f'<div class="info">{size_s}</div>{cap}</div></div>')


def render() -> str:
    files = [p for p in OUT.rglob("*") if p.is_file() and p.suffix.lower() in VIDEO | IMAGE
             and not p.stem.endswith("_thumb")] if OUT.exists() else []
    if not files:
        return PAGE.format(count=0, body='<div class="empty">Nothing in output/ yet. Make a video or image first.</div>')
    groups: dict[str, list[Path]] = {}
    for p in files:
        folder = p.parent.relative_to(OUT).as_posix()
        groups.setdefault("output/" if folder == "." else f"output/{folder}/", []).append(p)
    body = ""
    for name in sorted(groups):
        items = sorted(groups[name], key=lambda p: p.stat().st_mtime, reverse=True)
        body += f"<h2>{html.escape(name)}</h2><div class=\"grid\">{''.join(card(p) for p in items)}</div>"
    return PAGE.format(count=len(files), body=body)


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(OUT), **kw)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            data = render().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if self.path.startswith("/files/"):
            self.path = self.path[len("/files"):]
            rng = self.headers.get("Range")
            if rng and rng.startswith("bytes="):
                return self.send_range(rng)
            return super().do_GET()
        self.send_error(404)

    def send_range(self, rng: str):
        # Byte ranges, so Safari can play and seek the videos.
        path = Path(self.translate_path(self.path))
        if not path.is_file():
            return self.send_error(404)
        size = path.stat().st_size
        start_s, _, end_s = rng[len("bytes="):].split(",")[0].partition("-")
        try:
            if start_s:
                start, end = int(start_s), int(end_s) if end_s else size - 1
            else:
                start, end = max(0, size - int(end_s)), size - 1
        except ValueError:
            return self.send_error(400)
        end = min(end, size - 1)
        if start > end:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            return
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(str(path)))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        with path.open("rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = f.read(min(65536, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)

    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-open", action="store_true", help="don't open the browser")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("127.0.0.1", args.port), Handler) as srv:
        url = f"http://localhost:{args.port}"
        print(f"Gallery running at {url}  (Ctrl+C to stop)")
        if not args.no_open:
            webbrowser.open(url)
        srv.serve_forever()


if __name__ == "__main__":
    main()
