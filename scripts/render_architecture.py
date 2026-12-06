#!/usr/bin/env python3
"""Архитектура сызбасын PNG-ге экспорттау: docs/architecture.png.

Сыртқы JavaScript қолданылмайды: сызба docs/architecture.html (HTML/CSS/SVG) арқылы салынып,
Playwright (жүйедегі Google Chrome) көмегімен суретке түсіріледі.
Мазмұны docs/architecture.mmd (Mermaid) сызбасына сәйкес келеді.

Қолдану: .venv/bin/python scripts/render_architecture.py
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "architecture.png"

SRC = ROOT / "docs" / "architecture.html"


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1500, "height": 900}, device_scale_factor=2)
        page.set_content(SRC.read_text(encoding="utf-8"))
        page.locator("#d").screenshot(path=str(OUT))
        browser.close()
    print(f"✔ {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
