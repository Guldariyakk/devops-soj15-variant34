#!/usr/bin/env python3
"""docs/evidence/*.txt файлдарындағы НАҚТЫ терминал шығыстарын PNG суретке айналдыру (есепке қосу үшін).

Мәтін өзгертілмейді: файлдың мазмұны (немесе көрсетілген жолдар аралығы) сол күйінде көрсетіледі,
суреттің тақырыбында бастапқы файлдың аты жазылады.

Қолдану:
  .venv/bin/python scripts/render_evidence.py <evidence.txt>:<нәтиже.png>[:бастапқы_жол:соңғы_жол] ...
"""
import html
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
ANSI = re.compile(r"\x1b\[[0-9;]*m")

PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
body{{margin:0;background:#e9ecf3;font-family:Menlo,Monaco,'Courier New',monospace}}
.win{{display:inline-block;margin:16px;border-radius:10px;overflow:hidden;box-shadow:0 6px 24px rgba(0,0,0,.25);
min-width:900px;max-width:1500px;background:#1e1f29}}
.bar{{background:#2b2d3a;color:#c9cbd6;font:13px -apple-system,Arial,sans-serif;padding:9px 14px;
display:flex;gap:8px;align-items:center}}
.dot{{width:12px;height:12px;border-radius:50%;display:inline-block}}
.title{{margin-left:10px}}
pre{{margin:0;padding:14px 18px;color:#e6e6e6;font-size:13px;line-height:1.45;white-space:pre-wrap;
word-break:break-word}}
.ok{{color:#5fd38d}}.fail{{color:#ff6b6b}}.warn{{color:#ffd166}}.sec{{color:#7cc4ff;font-weight:bold}}
.cmd{{color:#c792ea}}
</style></head><body><div class="win"><div class="bar"><span class="dot" style="background:#ff5f56"></span>
<span class="dot" style="background:#ffbd2e"></span><span class="dot" style="background:#27c93f"></span>
<span class="title">{title}</span></div><pre>{body}</pre></div></body></html>"""


def colorize(line):
    esc = html.escape(line)
    if re.search(r"\[ ?OK ?\]|PASS|passed|healthy\b", line):
        return f'<span class="ok">{esc}</span>'
    if re.search(r"\[FAIL\]|FAIL:|ERROR|error|unhealthy|failed", line):
        return f'<span class="fail">{esc}</span>'
    if re.search(r"\[WARN\]|WARN", line):
        return f'<span class="warn">{esc}</span>'
    if line.startswith("====") or line.startswith("# "):
        return f'<span class="sec">{esc}</span>'
    if line.startswith("$ "):
        return f'<span class="cmd">{esc}</span>'
    return esc


def build_page(src, start=None, end=None):
    lines = ANSI.sub("", src.read_text(encoding="utf-8", errors="replace")).splitlines()
    start = start or 1
    end = end or len(lines)
    chunk = lines[start - 1:end]
    rel = src.resolve().relative_to(ROOT) if src.resolve().is_relative_to(ROOT) else src
    title = f"Нақты шығыс: {rel}" + (f"  (жолдар {start}–{end})" if (start, end) != (1, len(lines)) else "")
    body = "\n".join(colorize(x) for x in chunk)
    return PAGE.format(title=html.escape(title), body=body)


def main():
    """Аргументтер: <evidence.txt>:<нәтиже.png>[:бастапқы_жол:соңғы_жол] ... (бір браузер сессиясында)."""
    specs = sys.argv[1:]
    if not specs:
        sys.exit(__doc__)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1560, "height": 800}, device_scale_factor=1.5)
        for spec in specs:
            parts = spec.split(":")
            src, out = Path(parts[0]), Path(parts[1])
            rng = [int(x) for x in parts[2:4]] if len(parts) >= 4 else [None, None]
            page.set_content(build_page(src, *rng))
            page.locator(".win").screenshot(path=str(out))
            print(f"✔ {out}")
        browser.close()


if __name__ == "__main__":
    main()
