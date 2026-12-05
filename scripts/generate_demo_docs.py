#!/usr/bin/env python3
"""Демонстрациялық курстық жұмыстарды (PDF/DOCX/TXT) жасау.

Барлық студенттер мен мәтіндер ОЙДАН ШЫҒАРЫЛҒАН — нақты жеке деректер қолданылмайды.
Ұқсастық деңгейлері алгоритмді тексеруге арналып әдейі әртүрлі жасалған:
  * бірдей көшірме (I ← A), ішінара көшірме (J ← B), өзгертілген нұсқа (K ← C);
  * мәтіндік қабаты жоқ «сканерленген» PDF (L).

Мәтіндер: demo_data/sources/*.txt. Қолдану (бір рет, нәтижесі Git-ке қосылады):
  .venv/bin/python scripts/generate_demo_docs.py
"""
import json
import sys
from pathlib import Path

from docx import Document
from fpdf import FPDF

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "demo_data" / "documents"
FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

SOURCES = ROOT / "demo_data" / "sources"


def load_texts() -> dict:
    """Бастапқы мәтіндер demo_data/sources/*.txt файлдарында; I, J туынды мәтіндер кодта құрылады."""
    texts = {p.stem: p.read_text(encoding="utf-8").strip() for p in sorted(SOURCES.glob("*.txt"))}
    texts["I"] = texts["A"]  # A жұмысының толық көшірмесі (басқа студент)
    b = texts["B"].split("\n\n")
    texts["J"] = "\n\n".join([  # B жұмысының жартысы көшірілген + жаңа абзацтар
        "GitLab CI және GitHub Actions арқылы автоматтандырылған жинақтау",
        b[1], b[2], b[3],
        "GitLab CI жүйесінде конвейер .gitlab-ci.yml файлында сипатталып, stages кілті арқылы кезеңдер реті "
        "анықталады. Runner агенттері тапсырмаларды жеке серверде немесе бұлтта орындайды.",
        "Екі платформаны салыстырғанда, GitHub Actions дайын әрекеттер нарығымен ерекшеленеді, ал GitLab CI "
        "репозиторий, тапсырмалар трекері және тіркеу орны біріктірілген бір жүйені ұсынады.",
    ])
    return texts


DOCS = [
    # key, student, group, topic, discipline, file
    ("A", "Сейітқали Айгерім Нұрланқызы", "АЖ-22-1", "Docker контейнерлері арқылы веб-қосымшаны өрістету",
     "DevOps қолданбалы аспектілері", "01_seitqali_docker.pdf"),
    ("B", "Нұрланов Арман Серікұлы", "АЖ-22-1", "GitHub Actions негізінде CI/CD конвейерін құру",
     "DevOps қолданбалы аспектілері", "02_nurlanov_cicd.docx"),
    ("C", "Омарова Динара Ерланқызы", "АҚ-21-2", "Веб-қосымшаларды SQL-инъекция шабуылдарынан қорғау әдістері",
     "Ақпараттық қауіпсіздік", "03_omarova_sqli.txt"),
    ("D", "Тоқтаров Ерлан Бауыржанұлы", "БҚ-22-3", "Python және Flask көмегімен REST API әзірлеу",
     "Веб-бағдарламалау", "04_toqtarov_restapi.pdf"),
    ("E", "Жұмабекова Әсел Маратқызы", "ЕТ-21-1", "Kubernetes кластерінде микросервистерді басқару",
     "Бұлттық технологиялар", "05_zhumabekova_k8s.docx"),
    ("F", "Қасымов Нұрсұлтан Асқарұлы", "АҚ-21-2", "Желілік трафикті талдау және шабуылдарды анықтау жүйелері",
     "Ақпараттық қауіпсіздік", "06_qasymov_ids.txt"),
    ("G", "Әбдірахманова Мадина Қайратқызы", "БҚ-22-3", "PostgreSQL деректер қорының өнімділігін оңтайландыру",
     "Деректер қоры", "07_abdirakhmanova_postgres.pdf"),
    ("H", "Бекболатов Дәулет Нұржанұлы", "ЕТ-21-1", "Машиналық оқыту әдістерімен спам хаттарды анықтау",
     "Жасанды интеллект негіздері", "08_bekbolatov_spam.docx"),
    ("I", "Серікбаев Алихан Төлегенұлы", "АЖ-22-2", "Контейнерлеу технологиясы арқылы қосымшаны жариялау",
     "DevOps қолданбалы аспектілері", "09_serikbaev_containers.docx"),
    ("J", "Ермекова Аружан Дәуренқызы", "АЖ-22-2", "GitLab CI және GitHub Actions арқылы автоматтандырылған жинақтау",
     "DevOps қолданбалы аспектілері", "10_ermekova_gitlab.txt"),
    ("K", "Мұхтаров Санжар Ғаниұлы", "АҚ-21-2", "Веб-қосымшалардағы инъекциялық осалдықтар және олардың алдын алу",
     "Ақпараттық қауіпсіздік", "11_mukhtarov_injection.pdf"),
    ("L", "Ахметжанова Томирис Болатқызы", "БҚ-22-3", "Ақпараттық жүйелерді жобалау: сканерленген нұсқа",
     "Ақпараттық жүйелерді жобалау", "12_akhmetzhanova_scan.pdf"),
]
EXPECTED = {
    "A": "no_reference (алғашқы жұмыс — салыстыру базасы жоқ)",
    "I": "low (A жұмысының толық көшірмесі)",
    "J": "review/low (B жұмысының жартысы көшірілген)",
    "K": "review/accepted (C жұмысының бірнеше сөйлемі қайталанған)",
    "L": "no_text (мәтіндік қабаты жоқ PDF)",
}


def find_font() -> str:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return path
    sys.exit("Кирилл (қазақ) әріптерін қолдайтын TTF қаріп табылмады")


def write_pdf(path: Path, text: str | None, font: str) -> None:
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(True, margin=18)
    pdf.add_page()
    if text is None:  # «сканерленген» бет: тек графика, мәтін қабаты жоқ
        pdf.set_fill_color(235, 235, 235)
        pdf.rect(20, 20, 170, 257, style="F")
        for i in range(30):
            pdf.set_fill_color(180, 180, 180)
            pdf.rect(30, 35 + i * 8, 150 - (i % 4) * 18, 3, style="F")
    else:
        pdf.add_font("Body", "", font)
        title, *paragraphs = text.split("\n\n")
        pdf.set_font("Body", size=15)
        pdf.multi_cell(0, 8, title)
        pdf.ln(4)
        pdf.set_font("Body", size=11.5)
        for para in paragraphs:
            pdf.multi_cell(0, 6.5, para)
            pdf.ln(2)
    pdf.output(str(path))


def write_docx(path: Path, text: str) -> None:
    doc = Document()
    title, *paragraphs = text.split("\n\n")
    doc.add_heading(title, level=1)
    for para in paragraphs:
        doc.add_paragraph(para)
    doc.save(str(path))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    font = find_font()
    texts = load_texts()
    manifest = []
    for key, student, group, topic, discipline, filename in DOCS:
        path = OUT / filename
        ext = filename.rsplit(".", 1)[1]
        text = None if key == "L" else texts[key]
        if ext == "pdf":
            write_pdf(path, text, font)
        elif ext == "docx":
            write_docx(path, text)
        else:
            path.write_text(text, encoding="utf-8")
        manifest.append({
            "key": key, "student_name": student, "group_name": group, "topic": topic,
            "discipline": discipline, "file": f"documents/{filename}",
            "expected": EXPECTED.get(key, "accepted (түпнұсқа жұмыс)"),
        })
        print(f"✔ {filename}")
    (OUT.parent / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"manifest.json: {len(manifest)} жұмыс")


if __name__ == "__main__":
    main()
