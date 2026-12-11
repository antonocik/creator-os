from __future__ import annotations

import html
import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

STAGES = (
    ("research", "Riset"),
    ("strategy", "Strategi"),
    ("copy", "Copywriting"),
    ("humanize", "Humanize"),
    ("video", "Video"),
    ("publish", "Publish"),
    ("analyze", "Analisis"),
)

CSS = """
:root {
  --bg: #0b0b0f;
  --panel: #131318;
  --panel-2: #17171d;
  --line: #26262e;
  --ink: #f4f4f5;
  --muted: #a1a1aa;
  --accent: #a3e635;
  --danger: #f87171;
  --warn: #fbbf24;
  --radius: 14px;
  --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0; background: var(--bg); color: var(--ink);
  font: 16px/1.6 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  -webkit-font-smoothing: antialiased;
}
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
.wrap { max-width: 1080px; margin: 0 auto; padding: 0 24px; }
header.site {
  border-bottom: 1px solid var(--line); position: sticky; top: 0;
  background: rgba(11,11,15,.85); backdrop-filter: blur(8px); z-index: 10;
}
header.site .wrap { display: flex; align-items: center; gap: 16px; height: 64px; }
.brand { font-weight: 700; letter-spacing: .18em; font-size: 13px; text-transform: uppercase; }
.brand span { color: var(--accent); }
header.site nav { margin-left: auto; display: flex; gap: 18px; font-size: 14px; }
header.site nav a { color: var(--muted); }
header.site nav a:hover { color: var(--ink); text-decoration: none; }
.hero { padding: 72px 0 40px; }
.eyebrow { color: var(--accent); font-size: 13px; letter-spacing: .22em; text-transform: uppercase; }
h1 { font-size: clamp(38px, 6vw, 62px); line-height: 1.02; letter-spacing: -.035em; margin: 18px 0 20px; }
h1 em { font-style: normal; color: var(--accent); }
.lede { color: var(--muted); font-size: 19px; max-width: 720px; }
.pipeline { display: flex; flex-wrap: wrap; gap: 8px; margin: 36px 0 8px; }
.pipeline span {
  border: 1px solid var(--line); border-radius: 999px; padding: 7px 14px;
  font-size: 13px; color: var(--muted); background: var(--panel);
}
.pipeline span b { color: var(--ink); font-weight: 600; }
h2 { font-size: 26px; letter-spacing: -.02em; margin: 56px 0 16px; }
h3 { font-size: 18px; margin: 0 0 10px; }
.grid { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); }
.card {
  background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius);
  padding: 22px;
}
.card.feature { border-color: #3f4a1f; background: linear-gradient(180deg, #171a12, #131318); }
.meta { color: var(--muted); font-size: 14px; }
.mono { font-family: var(--mono); font-size: 13px; }
.pill {
  display: inline-block; border-radius: 999px; padding: 3px 10px;
  font-size: 12px; letter-spacing: .06em; text-transform: uppercase;
  border: 1px solid var(--line); color: var(--muted);
}
.pill.done { color: #0b0b0f; background: var(--accent); border-color: var(--accent); }
.pill.cached { color: var(--accent); border-color: #3f4a1f; }
.pill.failed { color: var(--danger); border-color: #4a1f1f; }
.pill.skipped { color: var(--muted); }
.pill.running { color: var(--warn); border-color: #4a3d1f; }
table { width: 100%; border-collapse: collapse; font-size: 14px; }
th, td { text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--line); vertical-align: top; }
th { color: var(--muted); font-weight: 500; font-size: 12px; letter-spacing: .1em; text-transform: uppercase; }
tr:last-child td { border-bottom: 0; }
pre.copy {
  white-space: pre-wrap; word-wrap: break-word; font-family: var(--mono);
  font-size: 14px; line-height: 1.55; background: var(--panel-2);
  border: 1px solid var(--line); border-radius: 10px; padding: 14px; margin: 10px 0 0;
}
pre.shell { background: #0f0f13; border: 1px solid var(--line); border-radius: 10px; padding: 16px; overflow-x: auto; }
pre.shell .c { color: var(--muted); }
video {
  width: 100%; max-width: 340px; aspect-ratio: 9 / 16; object-fit: cover;
  border-radius: var(--radius); border: 1px solid var(--line); background: #000; display: block;
}
ul.clean { margin: 8px 0 0; padding-left: 20px; color: var(--muted); }
ul.clean li { margin: 6px 0; }
ul.clean li strong { color: var(--ink); font-weight: 600; }
.trend { border-bottom: 1px solid var(--line); padding: 14px 0; }
.trend:last-child { border-bottom: 0; }
.trend .src { color: var(--accent); font-size: 12px; letter-spacing: .08em; text-transform: uppercase; }
.trend p { margin: 6px 0 0; color: var(--muted); font-size: 14px; }
.warn { border-left: 3px solid var(--warn); padding: 10px 14px; background: #1b170c; border-radius: 0 8px 8px 0; color: #fde68a; margin: 12px 0; }
.back { display: inline-block; margin: 28px 0 0; color: var(--muted); font-size: 14px; }
footer.site { border-top: 1px solid var(--line); margin-top: 72px; padding: 28px 0 48px; color: var(--muted); font-size: 14px; }
footer.site .wrap { display: flex; flex-wrap: wrap; gap: 12px; justify-content: space-between; }
@media (max-width: 640px) {
  .hero { padding: 44px 0 24px; }
  header.site nav { gap: 12px; font-size: 13px; }
  .card { padding: 18px; }
}
"""


def _e(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _run_date(run_id: str) -> str:
    try:
        moment = datetime.strptime(run_id[:15], "%Y%m%d-%H%M%S")
    except ValueError:
        return ""
    return moment.strftime("%d %b %Y, %H:%M UTC")


def _load(path: Path) -> dict[str, Any] | None:
    try:
        payload = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _collect(runs_dir: Path) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    if not runs_dir.exists():
        return runs
    for directory in sorted(runs_dir.iterdir(), reverse=True):
        if not directory.is_dir():
            continue
        state = _load(directory / "run.json")
        if state is None:
            continue
        runs.append(
            {
                "id": directory.name,
                "dir": directory,
                "state": state,
                "topic": state.get("topic") or directory.name,
                "date": _run_date(directory.name),
                "stages": state.get("stages") or {},
                "warnings": state.get("warnings") or [],
            }
        )
    return runs


def _stage_row(name: str, label: str, stages: dict[str, Any]) -> str:
    item = stages.get(name) or {}
    status = str(item.get("status") or "skipped")
    return (
        f"<tr><td>{_e(label)}</td>"
        f'<td><span class="pill {_e(status)}">{_e(status)}</span></td>'
        f'<td class="mono">{_e(item.get("artifact") or "")}</td></tr>'
    )


def _stage_strip(stages: dict[str, Any]) -> str:
    chips = []
    for name, label in STAGES:
        status = str((stages.get(name) or {}).get("status") or "skipped")
        chips.append(f'<span class="pill {_e(status)}">{_e(label)}</span>')
    return "".join(chips)


def _page(title: str, body: str, base: str) -> str:
    return f"""<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(title)}</title>
<link rel="stylesheet" href="{base}assets/style.css">
</head>
<body>
<header class="site"><div class="wrap">
  <a class="brand" href="{base}index.html">CREATOR<span>OS</span></a>
  <nav>
    <a href="https://github.com/antonocik/creator-os">Repo</a>
    <a href="https://github.com/antonocik/creator-os#readme">Docs</a>
  </nav>
</div></header>
{body}
<footer class="site"><div class="wrap">
  <span>Creator OS &mdash; riset &rarr; strategi &rarr; copy &rarr; humanize &rarr; video &rarr; publish &rarr; analisis</span>
  <span><a href="https://github.com/antonocik/creator-os">antonocik/creator-os</a></span>
</div></footer>
</body>
</html>
"""


def _index_body(runs: list[dict[str, Any]], base: str = "") -> str:
    latest = runs[0] if runs else None
    feature = ""
    if latest is not None:
        feature = f"""
<section class="card feature">
  <div class="meta">Run terbaru &middot; {_e(latest["date"])}</div>
  <h3 style="margin-top:8px">{_e(latest["topic"])}</h3>
  <div class="pipeline">{_stage_strip(latest["stages"])}</div>
  <p class="meta mono">{_e(latest["id"])}</p>
  <p><a href="{base}runs/{_e(latest["id"])}.html">Buka run &rarr;</a></p>
</section>"""

    rows = "".join(
        f'<tr><td><a href="{base}runs/{_e(run["id"])}.html">{_e(run["topic"])}</a></td>'
        f'<td class="meta">{_e(run["date"])}</td>'
        f'<td><span class="pill {_e(run["state"].get("status") or "partial")}">'
        f'{_e(run["state"].get("status") or "partial")}</span></td></tr>'
        for run in runs
    )
    table = (
        f"<table><thead><tr><th>Topik</th><th>Waktu</th><th>Status</th></tr></thead><tbody>{rows}</tbody></table>"
        if rows
        else '<p class="meta">Belum ada run. Jalankan <code>creator-os run</code> lalu build ulang situs.</p>'
    )

    return f"""
<main class="wrap">
  <section class="hero">
    <div class="eyebrow">Content pipeline</div>
    <h1>Satu agent. Tujuh tahap.<br><em>Konten siap terbit.</em></h1>
    <p class="lede">Creator OS menyambungkan riset sosial, strategi, copywriting,
    humanizer, video HTML, dan penjadwalan ke 34 platform menjadi satu alur yang
    bisa diulang. Halaman ini dibangun dari artefak run yang sebenarnya.</p>
    <div class="pipeline">
      <span><b>1</b> Riset</span><span><b>2</b> Strategi</span><span><b>3</b> Copy</span>
      <span><b>4</b> Humanize</span><span><b>5</b> Video</span><span><b>6</b> Publish</span>
      <span><b>7</b> Analisis</span>
    </div>
  </section>
  {feature}
  <h2>Semua run</h2>
  <div class="card">{table}</div>
  <h2>Jalankan sendiri</h2>
  <div class="card">
<pre class="shell"><span class="c"># tanpa API key: fixture + aturan deterministik</span>
creator-os run --topic "AI agents for solo founders" --offline --dry-run

<span class="c"># produksi</span>
creator-os run --topic "AI agents for solo founders" --until publish
creator-os site --out docs</pre>
    <p class="meta">Repo: <a href="https://github.com/antonocik/creator-os">github.com/antonocik/creator-os</a></p>
  </div>
</main>
"""


def _copy_cards(humanized: dict[str, Any] | None, limits: dict[str, Any]) -> str:
    copies = (humanized or {}).get("copies") or {}
    if not copies:
        return '<p class="meta">Belum ada copy.</p>'
    cards = []
    for platform, item in copies.items():
        content = str(item.get("content") or "")
        limit = limits.get(platform)
        counter = f"{len(content)} karakter"
        if limit:
            counter += f" / {limit}"
        cards.append(
            f'<div class="card"><h3>{_e(platform)}</h3>'
            f'<div class="meta">{_e(counter)}</div>'
            f'<pre class="copy">{_e(content)}</pre></div>'
        )
    return f'<div class="grid">{"".join(cards)}</div>'


def _brief_card(brief: dict[str, Any] | None) -> str:
    if not brief:
        return '<p class="meta">Belum ada brief.</p>'
    points = "".join(f"<li>{_e(point)}</li>" for point in brief.get("key_points") or [])
    proof = "".join(
        f'<li><a href="{_e(url)}">{_e(url)}</a></li>'
        for url in brief.get("proof") or []
        if str(url).startswith(("http://", "https://"))
    )
    return f"""
<div class="grid">
  <div class="card">
    <h3>Angle</h3><p>{_e(brief.get("angle", ""))}</p>
    <h3 style="margin-top:18px">Janji</h3><p>{_e(brief.get("promise", ""))}</p>
    <p class="meta">Audiens: {_e(brief.get("audience", ""))}</p>
  </div>
  <div class="card"><h3>Poin kunci</h3><ul class="clean">{points or "<li>-</li>"}</ul></div>
  <div class="card"><h3>Sumber</h3><ul class="clean">{proof or "<li>-</li>"}</ul></div>
</div>"""


def _research_card(research: dict[str, Any] | None) -> str:
    trends = (research or {}).get("trends") or []
    if not trends:
        return '<p class="meta">Belum ada riset.</p>'
    rows = []
    for trend in trends:
        url = str(trend.get("url") or "")
        title = _e(trend.get("title", ""))
        if url.startswith(("http://", "https://")):
            title = f'<a href="{_e(url)}">{title}</a>'
        score = trend.get("score")
        rows.append(
            f'<div class="trend"><div class="src">{_e(trend.get("source", ""))}'
            f' &middot; skor {_e(round(float(score or 0)))}</div>'
            f'<strong>{title}</strong>'
            f'<p>{_e(trend.get("summary", ""))}</p></div>'
        )
    return f'<div class="card">{"".join(rows)}</div>'


def _schedule_card(schedule: dict[str, Any] | None) -> str:
    results = (schedule or {}).get("results") or []
    if not results:
        return '<p class="meta">Belum ada jadwal.</p>'
    rows = "".join(
        f'<tr><td>{_e(item.get("platform", ""))}</td>'
        f'<td><span class="pill {_e(item.get("status", ""))}">{_e(item.get("status", ""))}</span></td>'
        f'<td class="mono">{_e(item.get("post_id") or "-")}</td>'
        f'<td class="mono">{_e(item.get("scheduled_for") or "-")}</td></tr>'
        for item in results
    )
    kind = _e((schedule or {}).get("type") or "draft")
    return (
        f'<div class="card"><p class="meta">Mode: {kind}</p>'
        "<table><thead><tr><th>Platform</th><th>Status</th><th>Post</th><th>Jadwal</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></div>"
    )


def _video_section(run: dict[str, Any], base: str) -> str:
    video = _load(run["dir"] / "video.json") or {}
    if run.get("has_video"):
        return (
            f'<video controls preload="metadata" playsinline src="{base}assets/{_e(run["id"])}.mp4"></video>'
            f'<p class="meta">Durasi {_e(video.get("duration_s") or "?")} detik &middot; '
            f'{_e(video.get("output") or "")}</p>'
        )
    prompt = video.get("prompt")
    if prompt:
        return (
            '<div class="card"><p class="meta">Video belum dirender. Brief produksi:</p>'
            f'<pre class="copy">{_e(prompt)}</pre></div>'
        )
    return '<p class="meta">Belum ada video.</p>'


def _run_body(run: dict[str, Any], limits: dict[str, Any]) -> str:
    stages = run["stages"]
    rows = "".join(_stage_row(name, label, stages) for name, label in STAGES)
    warnings = "".join(f'<div class="warn">{_e(text)}</div>' for text in run["warnings"])
    humanized = _load(run["dir"] / "humanized.json")
    brief = _load(run["dir"] / "brief.json")
    research = _load(run["dir"] / "research.json")
    schedule = _load(run["dir"] / "schedule.json")
    analytics = _load(run["dir"] / "analytics.json") or {}
    platforms = analytics.get("platforms") or {}
    analytics_html = (
        f'<pre class="copy">{_e(json.dumps(platforms, indent=2, ensure_ascii=False))}</pre>'
        if platforms
        else '<p class="meta">Belum ada analytics. Publish dulu, lalu jalankan stage analyze.</p>'
    )

    return f"""
<main class="wrap">
  <a class="back" href="../index.html">&larr; Semua run</a>
  <section class="hero" style="padding-bottom:8px">
    <div class="eyebrow">{_e(run["date"])} &middot; {_e(run["state"].get("status") or "")}</div>
    <h1 style="font-size:clamp(30px,4.5vw,46px)">{_e(run["topic"])}</h1>
    <p class="meta mono">{_e(run["id"])}</p>
    {warnings}
  </section>

  <h2>Status tahap</h2>
  <div class="card"><table><thead><tr><th>Tahap</th><th>Status</th><th>Artefak</th></tr></thead><tbody>{rows}</tbody></table></div>

  <h2>Video</h2>
  {_video_section(run, "../")}

  <h2>Copy per platform</h2>
  {_copy_cards(humanized, limits)}

  <h2>Brief</h2>
  {_brief_card(brief)}

  <h2>Riset</h2>
  {_research_card(research)}

  <h2>Jadwal publish</h2>
  {_schedule_card(schedule)}

  <h2>Analytics</h2>
  <div class="card">{analytics_html}</div>
</main>
"""


def _poster(video: Path, target: Path) -> bool:
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-ss", "1", "-i", str(video), "-frames:v", "1", "-q:v", "3", str(target)],
            check=True,
            capture_output=True,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return target.exists()


def build_site(
    runs_dir: Path | str,
    out_dir: Path | str,
    *,
    limits: dict[str, Any] | None = None,
    run_ids: Iterable[str] | None = None,
    root_shim: bool = True,
) -> int:
    runs_dir = Path(runs_dir)
    out = Path(out_dir)
    limits = {str(key): value for key, value in (limits or {}).items()}
    runs = _collect(runs_dir)
    if run_ids is not None:
        wanted = set(run_ids)
        runs = [run for run in runs if run["id"] in wanted]
    if not runs:
        raise FileNotFoundError(f"no runs found in {runs_dir}")

    assets = out / "assets"
    pages = out / "runs"
    assets.mkdir(parents=True, exist_ok=True)
    pages.mkdir(parents=True, exist_ok=True)
    (assets / "style.css").write_text(CSS)
    (out / ".nojekyll").write_text("")

    for stale in pages.glob("*.html"):
        stale.unlink()
    for stale in (*assets.glob("*.mp4"), *assets.glob("*.jpg")):
        stale.unlink()

    root = runs_dir.parent
    for run in runs:
        video = _load(run["dir"] / "video.json") or {}
        output = video.get("output")
        run["has_video"] = False
        if video.get("status") == "rendered" and output:
            source = Path(output)
            if not source.is_absolute():
                source = root / source
            if source.exists():
                target = assets / f"{run['id']}.mp4"
                shutil.copy2(source, target)
                run["has_video"] = True
                run["has_poster"] = _poster(target, assets / f"{run['id']}.jpg")

    for run in runs:
        page = _page(f"{run['topic']} · Creator OS", _run_body(run, limits), "../")
        (pages / f"{run['id']}.html").write_text(page)

    latest = runs[0]
    (out / "index.html").write_text(_page("Creator OS", _index_body(runs), ""))
    if root_shim and out.name == "docs":
        (out.parent / "index.html").write_text(
            _page("Creator OS", _index_body(runs, base="docs/"), "docs/")
        )
        (out.parent / ".nojekyll").write_text("")
    (out / "latest.html").write_text(
        '<!doctype html><html lang="id"><head><meta charset="utf-8">'
        f'<meta http-equiv="refresh" content="0; url=runs/{latest["id"]}.html">'
        f'<title>Run terbaru</title></head><body><a href="runs/{latest["id"]}.html">run terbaru</a></body></html>'
    )
    return len(runs)
