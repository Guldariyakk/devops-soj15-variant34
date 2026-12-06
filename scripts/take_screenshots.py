#!/usr/bin/env python3
"""Веб-интерфейстің нақты скриншоттарын түсіру (Playwright + жүйедегі Google Chrome).

Қолдану:
  .venv/bin/python scripts/take_screenshots.py web        # негізгі беттер + жүктеу сценарийі
  .venv/bin/python scripts/take_screenshots.py monitoring  # мониторинг беті (ағымдағы күй)
  .venv/bin/python scripts/take_screenshots.py grafana     # Grafana дашборды (--profile monitoring)
  .venv/bin/python scripts/take_screenshots.py url <URL> <файл.png> [ені] [биіктігі] [--full]
Скриншоттар docs/screenshots/ папкасына сақталады.
"""
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "screenshots"
BASE = "http://localhost:8085"
UPLOAD_FILE = ROOT / "demo_data" / "ui_upload_example.docx"


def browser_context(p, width=1600, height=1000, scale=1.5, mobile=False):
    browser = p.chromium.launch(channel="chrome", headless=True)
    ctx = browser.new_context(
        viewport={"width": width, "height": height},
        device_scale_factor=scale,
        locale="kk-KZ",
        is_mobile=mobile,
        has_touch=mobile,
    )
    return browser, ctx


def shot(page, name, full=False):
    page.wait_for_load_state("networkidle")
    time.sleep(0.6)  # графиктер мен анимациялардың аяқталуы
    path = OUT / name
    page.screenshot(path=str(path), full_page=full)
    print(f"✔ {path.relative_to(ROOT)}")


def web():
    with sync_playwright() as p:
        browser, ctx = browser_context(p)
        page = ctx.new_page()
        page.goto(f"{BASE}/")
        shot(page, "02-dashboard.png")
        shot(page, "02-dashboard-full.png", full=True)

        # Курстық жұмысты UI арқылы жүктеу (drag-and-drop аймағындағы file input)
        page.goto(f"{BASE}/upload")
        page.fill("#student_name", "Қалиев Бекзат Ержанұлы")
        page.fill("#group_name", "ЕТ-21-1")
        page.fill("#topic", "Бұлттағы контейнерлік платформаларды салыстыру")
        page.fill("#discipline", "Бұлттық технологиялар")
        page.set_input_files("#file", str(UPLOAD_FILE))
        shot(page, "03-upload-form.png")
        page.click("#submit-btn")
        page.wait_for_url("**/works/*")
        shot(page, "03-upload-result.png")
        shot(page, "04-work-detail-full.png", full=True)

        page.goto(f"{BASE}/results")
        shot(page, "04-check-results.png", full=True)
        page.goto(f"{BASE}/works?q=Серікбаев")
        page.click("a.cell-title")
        shot(page, "04-work-detail-copy-low.png")

        page.goto(f"{BASE}/works")
        shot(page, "05-works-table.png", full=True)
        page.goto(f"{BASE}/works?group=АЖ-22-1&status=accepted")
        shot(page, "05-works-filter.png")
        page.goto(f"{BASE}/works?q=Docker")
        shot(page, "05-works-search.png")
        page.goto(f"{BASE}/works")
        page.locator("form[data-confirm] button").first.click()
        page.wait_for_selector("#confirm-modal:not([hidden])")
        shot(page, "05-delete-confirm-modal.png")
        page.click("[data-modal-cancel]")

        page.goto(f"{BASE}/statistics")
        shot(page, "06-statistics.png", full=True)
        page.goto(f"{BASE}/monitoring")
        shot(page, "16-monitoring-page.png", full=True)
        page.goto(f"{BASE}/works/99999")
        shot(page, "error-404.png")
        browser.close()

        # Адаптивтілік: планшет және смартфон
        for name, w, h in (("responsive-tablet.png", 820, 1180), ("responsive-mobile.png", 390, 844)):
            browser, ctx = browser_context(p, w, h, scale=2, mobile=True)
            page = ctx.new_page()
            page.goto(f"{BASE}/")
            shot(page, name)
            browser.close()
        browser, ctx = browser_context(p, 390, 844, scale=2, mobile=True)
        page = ctx.new_page()
        page.goto(f"{BASE}/works")
        page.click("#menu-toggle")
        shot(page, "responsive-mobile-menu.png")
        browser.close()


def monitoring(name):
    with sync_playwright() as p:
        browser, ctx = browser_context(p)
        page = ctx.new_page()
        page.goto(f"{BASE}/monitoring")
        page.wait_for_function("document.getElementById('http-code').textContent.trim() !== ''")
        time.sleep(2.5)
        shot(page, name, full=True)
        browser.close()


def env_value(key):
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit(f"{key} .env файлында жоқ")


def grafana(name="17-grafana-dashboard.png"):
    """Grafana дашборды (логин/пароль .env-тен оқылады, экранға шығарылмайды)."""
    base = f"http://127.0.0.1:{env_value('GRAFANA_PORT') or 3000}"
    with sync_playwright() as p:
        browser, ctx = browser_context(p, 1600, 1000)
        page = ctx.new_page()
        page.goto(f"{base}/login", timeout=120000)
        page.fill("input[name='user']", env_value("GRAFANA_ADMIN_USER"))
        page.fill("input[name='password']", env_value("GRAFANA_ADMIN_PASSWORD"))
        page.click("button[type='submit']")
        page.wait_for_url(lambda u: "/login" not in u, timeout=180000)
        page.goto(f"{base}/d/coursecheck-main?orgId=1&from=now-1h&to=now", timeout=180000)
        try:
            page.get_by_text("Жүктеулер нәтижесі").first.wait_for(timeout=300000)
        except Exception:
            page.screenshot(path=str(OUT / "debug-grafana.png"))
            raise
        time.sleep(20)  # панельдердің деректерді жүктеуі
        page.screenshot(path=str(OUT / name))
        print(f"✔ docs/screenshots/{name}")
        browser.close()


def url(target, name, width=1600, height=1000, full=False):
    with sync_playwright() as p:
        browser, ctx = browser_context(p, int(width), int(height))
        page = ctx.new_page()
        page.goto(target, wait_until="load", timeout=180000)
        time.sleep(8)  # SPA беттерінің (Prometheus UI) деректерді жүктеуі
        page.screenshot(path=str(OUT / name), full_page=full)
        print(f"✔ docs/screenshots/{name}")
        browser.close()


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    mode = sys.argv[1] if len(sys.argv) > 1 else "web"
    if mode == "web":
        web()
    elif mode == "monitoring":
        monitoring(sys.argv[2] if len(sys.argv) > 2 else "16-monitoring-page.png")
    elif mode == "grafana":
        grafana()
    elif mode == "url":
        args = [a for a in sys.argv[2:] if a != "--full"]
        url(*args, full="--full" in sys.argv)
    else:
        sys.exit(__doc__)
