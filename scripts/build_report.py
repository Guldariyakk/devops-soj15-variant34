#!/usr/bin/env python3
"""Техникалық есепті (.docx) docs/report/report_content.md мазмұнынан жинау.

Рәсімдеу: A4, Times New Roman, негізгі мәтін 14 pt, жоларалық интервал 1.5, беттерді нөмірлеу,
сурет/кесте атаулары, Word мазмұны (TOC өрісі), титул бетінде өңделетін өрістер (content controls).
Қосымша ретінде бет санын бағалау үшін HTML/PDF алдын ала көрінісі жасалады (--preview).

Қолдану:
  .venv/bin/python scripts/build_report.py            # docs/report/CourseCheck_SOZh15_technical_report.docx
  .venv/bin/python scripts/build_report.py --preview  # + docs/report/preview.pdf (Chrome арқылы)
"""
import html
import json
import re
import subprocess
import sys
from pathlib import Path

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
REPORT_DIR = ROOT / "docs" / "report"
CONTENT = REPORT_DIR / "report_content.md"
FACTS = REPORT_DIR / "report_facts.json"
OUT = REPORT_DIR / "CourseCheck_SOZh15_technical_report.docx"
FONT = "Times New Roman"
MONO = "Courier New"
INLINE = re.compile(r"(\*\*.+?\*\*|`.+?`)")
FACT = re.compile(r"\{(\w+)\}")
NUMBERED = re.compile(r"^\d+\. ")


def substitute(text, facts):
    """Тек белгілі {кілт} орнына мән қою (мәтіндегі ${VAR:?} сияқты жақшаларға тимейді)."""
    return FACT.sub(lambda m: str(facts.get(m.group(1), m.group(0))), text)


# ----------------------------------------------------------------- мазмұнды талдау
LIST_MARKERS = (("bullets", re.compile(r"^- ")), ("numbered", NUMBERED))


def list_kind(line):
    """Жол тізім элементі болса (түрі, маркер regex) қайтарады, әйтпесе None."""
    return next(((kind, rx) for kind, rx in LIST_MARKERS if rx.match(line)), None)


def parse(text):
    """Жеңіл белгілеу тілін блоктар тізіміне айналдыру."""
    blocks, lines, i = [], text.splitlines(), 0
    while i < len(lines):
        line = lines[i].rstrip()
        if not line.strip() or line.startswith("<!--"):
            i += 1
            continue
        if line.startswith("@"):
            cmd, _, arg = line[1:].partition(" ")
            if cmd == "table":
                rows, widths = [], None
                i += 1
                while i < len(lines) and (lines[i].startswith("|") or lines[i].startswith("@widths")):
                    if lines[i].startswith("@widths"):
                        widths = [float(x) for x in lines[i].split(None, 1)[1].split(",")]
                    else:
                        rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                    i += 1
                blocks.append(("table", arg.strip(), rows, widths))
                continue
            parts = [p.strip() for p in arg.split("|")] if arg else []
            blocks.append((cmd, *parts))
            i += 1
            continue
        if line.startswith("## "):
            blocks.append(("h2", line[3:].strip()))
        elif line.startswith("# "):
            blocks.append(("h1", line[2:].strip()))
        elif list_kind(line):
            kind, marker = list_kind(line)
            items = []
            while i < len(lines) and marker.match(lines[i]):
                items.append(marker.sub("", lines[i]).strip())
                i += 1
            blocks.append((kind, items))
            continue
        else:
            para = [line.strip()]
            i += 1
            while i < len(lines) and lines[i].strip() and not lines[i].startswith(("@", "#", "- ", "|")):
                para.append(lines[i].strip())
                i += 1
            blocks.append(("p", " ".join(para)))
            continue
        i += 1
    return blocks


# ----------------------------------------------------------------- DOCX көмекші функциялары
def set_run_font(run, name=FONT, size=None, bold=None, italic=None, color=None):
    run.font.name = name
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(attr), name)
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if italic is not None:
        run.font.italic = italic
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def style_fonts(style, name, size, bold=False):
    style.font.name = name
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.italic = False
    style.font.color.rgb = RGBColor(0, 0, 0)
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in list(rfonts.attrib):
        if attr.endswith("Theme"):
            del rfonts.attrib[attr]  # тақырып қаріптері TNR-ді басып кетпеуі үшін
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(attr), name)


def add_inline(par, text, size=None, mono_size=None):
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            set_run_font(par.add_run(part[2:-2]), size=size, bold=True)
        elif part.startswith("`") and part.endswith("`"):
            set_run_font(par.add_run(part[1:-1]), name=MONO, size=mono_size or (size or 14) - 2)
        else:
            set_run_font(par.add_run(part), size=size)


def fmt(par, align=None, indent=True, spacing=1.5, before=0, after=0, keep_next=False):
    pf = par.paragraph_format
    pf.line_spacing = spacing
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.first_line_indent = Cm(1.25) if indent else Cm(0)
    pf.keep_with_next = keep_next
    if align is not None:
        par.alignment = align


# OOXML схемасы бойынша w:shd-тен КЕЙІН келетін элементтер (дұрыс ретпен кірістіру үшін)
AFTER_SHD = {
    "pPr": ("tabs", "suppressAutoHyphens", "kinsoku", "wordWrap", "overflowPunct", "topLinePunct", "autoSpaceDE",
            "autoSpaceDN", "bidi", "adjustRightInd", "snapToGrid", "spacing", "ind", "contextualSpacing",
            "mirrorIndents", "suppressOverlap", "jc", "textDirection", "textAlignment", "textboxTightWrap",
            "outlineLvl", "divId", "cnfStyle", "rPr", "sectPr", "pPrChange"),
    "tcPr": ("noWrap", "tcMar", "textDirection", "tcFitText", "vAlign", "hideMark"),
}
AFTER_UPDATE_FIELDS = ("hdrShapeDefaults", "footnotePr", "endnotePr", "compat", "docVars", "rsids", "mathPr",
                       "attachedSchema", "themeFontLang", "clrSchemeMapping", "doNotIncludeSubdocsInStats",
                       "doNotAutoCompressPictures", "forceUpgrade", "captions", "readModeInkLockDown",
                       "smartTagType", "schemaLibrary", "shapeDefaults", "doNotEmbedSmartTags", "decimalSymbol",
                       "listSeparator")


def insert_ordered(parent, child, after_names):
    """child элементін схемадағы ретке сай, after_names тізіміндегі алғашқы элементтің алдына қою."""
    for el in parent:
        if el.tag.split("}")[-1] in after_names:
            el.addprevious(child)
            return
    parent.append(child)


def shade(element, fill):
    is_cell = element.tag.endswith("}tc")
    pr = element.get_or_add_tcPr() if is_cell else element.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    insert_ordered(pr, shd, AFTER_SHD["tcPr" if is_cell else "pPr"])


def add_field(par, instr, placeholder="", size=None):
    """Күрделі Word өрісі (PAGE, TOC т.б.)."""
    def fld(kind):
        el = OxmlElement("w:fldChar")
        el.set(qn("w:fldCharType"), kind)
        return el
    r1 = par.add_run()
    r1._element.append(fld("begin"))
    r2 = par.add_run()
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = f" {instr} "
    r2._element.append(it)
    r3 = par.add_run()
    r3._element.append(fld("separate"))
    r4 = par.add_run(placeholder)
    set_run_font(r4, size=size)
    r5 = par.add_run()
    r5._element.append(fld("end"))
    for r in (r1, r2, r3, r5):
        set_run_font(r, size=size)


def add_sdt(par, tag, label, placeholder, size=14, bold=False):
    """Титул бетіндегі өңделетін өріс (Plain Text content control)."""
    sdt = OxmlElement("w:sdt")
    pr = OxmlElement("w:sdtPr")
    alias = OxmlElement("w:alias")
    alias.set(qn("w:val"), label)
    tg = OxmlElement("w:tag")
    tg.set(qn("w:val"), tag)
    pr.extend([alias, tg, OxmlElement("w:text")])
    content = OxmlElement("w:sdtContent")
    tmp = par.add_run(placeholder)
    set_run_font(tmp, size=size, bold=bold)
    hl = OxmlElement("w:highlight")
    hl.set(qn("w:val"), "yellow")
    tmp._element.get_or_add_rPr().append(hl)
    run_el = tmp._element
    par._p.remove(run_el)
    content.append(run_el)
    sdt.extend([pr, content])
    par._p.append(sdt)


class DocxWriter:
    def __init__(self, facts):
        self.facts = facts
        self.doc = Document()
        self.fig = 0
        self.tab = 0
        self.in_appendix = False
        self._setup()

    def _setup(self):
        d = self.doc
        sec = d.sections[0]
        sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
        sec.left_margin, sec.right_margin = Cm(3.0), Cm(1.5)
        sec.top_margin, sec.bottom_margin = Cm(2.0), Cm(2.0)
        sec.footer_distance = Cm(1.0)
        sec.different_first_page_header_footer = True
        normal = d.styles["Normal"]
        style_fonts(normal, FONT, 14)
        normal.paragraph_format.line_spacing = 1.5
        normal.paragraph_format.space_after = Pt(0)
        for name, size in (("Heading 1", 14), ("Heading 2", 14), ("Heading 3", 14)):
            st = d.styles[name]
            style_fonts(st, FONT, size, bold=True)
            pf = st.paragraph_format
            pf.space_before, pf.space_after = Pt(12), Pt(6)
            pf.keep_with_next = True
            pf.line_spacing = 1.5
            pf.first_line_indent = Cm(1.25)
            pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
        lb = d.styles["List Bullet"]
        style_fonts(lb, FONT, 14)
        lb.paragraph_format.line_spacing = 1.5
        core = d.core_properties
        core.title = "CourseCheck — Антиплагиат жүйесі: СӨЖ №15 техникалық есебі"
        core.subject = "DevOps қолданбалы аспектілері, нұсқа №34"
        core.author = "СӨЖ №15"
        core.keywords = "DevOps, Docker, CI/CD, Flask, PostgreSQL"
        # Құжат ашылғанда мазмұн мен өрістерді жаңарту
        settings = d.settings.element
        upd = OxmlElement("w:updateFields")
        upd.set(qn("w:val"), "true")
        insert_ordered(settings, upd, AFTER_UPDATE_FIELDS)
        zoom = settings.find(qn("w:zoom"))
        if zoom is not None and zoom.get(qn("w:percent")) is None:
            zoom.set(qn("w:percent"), "100")
        # Мазмұн (TOC) стильдері: дара интервал, мазмұн бір бетке сыйсын
        for level, indent in (("toc 1", 0.0), ("toc 2", 0.6)):
            st = d.styles.add_style(level, WD_STYLE_TYPE.PARAGRAPH)
            st.base_style = normal
            st.hidden = False
            style_fonts(st, FONT, 14)
            st.paragraph_format.line_spacing = 1.15
            st.paragraph_format.space_after = Pt(2)
            st.paragraph_format.first_line_indent = Cm(0)
            st.paragraph_format.left_indent = Cm(indent)
        # Бет нөмірі (титул бетінен басқа)
        fp = sec.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_field(fp, "PAGE", "2", size=12)

    def sub(self, text):
        return substitute(text, self.facts)

    # --- блоктар
    def title(self):
        d = self.doc

        def line(text=None, size=14, bold=False, before=0, after=0, sdt=None, align=WD_ALIGN_PARAGRAPH.CENTER):
            p = d.add_paragraph()
            fmt(p, align=align, indent=False, spacing=1.15, before=before, after=after)
            if sdt:
                if text:
                    set_run_font(p.add_run(text), size=size, bold=bold)
                add_sdt(p, sdt[0], sdt[1], sdt[2], size=size, bold=bold)
            elif text:
                set_run_font(p.add_run(text), size=size, bold=bold)
            return p
        line("ҚАЗАҚСТАН РЕСПУБЛИКАСЫ ҒЫЛЫМ ЖӘНЕ ЖОҒАРЫ БІЛІМ МИНИСТРЛІГІ", 12, True)
        line(None, 14, True, before=6, sdt=("university", "Университет", "[Университеттің толық атауы]"))
        line(None, 14, False, before=2, sdt=("department", "Кафедра", "[Кафедра атауы]"))
        line("ТЕХНИКАЛЫҚ ЕСЕП", 20, True, before=110)
        line("Студенттің өзіндік жұмысы (СӨЖ) №15", 14, True, before=10)
        line("Пән: «DevOps қолданбалы аспектілері»", 14, False, before=4)
        line("Тақырып: «Курстық жұмыстардың электрондық шлюзі (Антиплагиат)»", 14, False, before=4)
        line("Жеке нұсқа №34", 14, False, before=4)
        line("CourseCheck — Антиплагиат жүйесі", 16, True, before=18)
        right = WD_ALIGN_PARAGRAPH.LEFT
        p = line("Орындаған: ", 14, False, before=110, align=right,
                 sdt=("student", "Студенттің аты-жөні", "[Студенттің аты-жөні]"))
        p.paragraph_format.left_indent = Cm(8.5)
        p = line("Тобы: ", 14, False, before=4, align=right, sdt=("group", "Оқу тобы", "[Оқу тобы]"))
        p.paragraph_format.left_indent = Cm(8.5)
        p = line("Тексерген: ", 14, False, before=4, align=right,
                 sdt=("teacher", "Оқытушы", "[Оқытушының аты-жөні, лауазымы]"))
        p.paragraph_format.left_indent = Cm(8.5)
        p = line(None, 14, False, before=120, sdt=("city", "Қала", "[Қала]"))
        set_run_font(p.add_run(f", {self.facts['year']}"), size=14)
        self.pagebreak()

    def toc(self):
        p = self.doc.add_paragraph()
        fmt(p, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, after=12)
        set_run_font(p.add_run("МАЗМҰНЫ"), size=14, bold=True)
        p = self.doc.add_paragraph()
        fmt(p, indent=False)
        add_field(p, 'TOC \\o "1-2" \\h \\z \\u',
                  "Мазмұнды жаңарту үшін осы жерді тінтуірдің оң жағымен басып, «Обновить поле» "
                  "(Update Field) таңдаңыз немесе F9 басыңыз.", size=14)
        self.pagebreak()

    def pagebreak(self):
        p = self.doc.add_paragraph()
        fmt(p, indent=False, spacing=1.0)
        p.add_run().add_break(WD_BREAK.PAGE)

    def h1(self, text):
        text = self.sub(text)
        centered = text.isupper() and not text[0].isdigit()
        p = self.doc.add_paragraph(style="Heading 1")
        if centered or self.in_appendix:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.first_line_indent = Cm(0)
        set_run_font(p.add_run(text), size=14, bold=True)

    def h2(self, text):
        p = self.doc.add_paragraph(style="Heading 2")
        set_run_font(p.add_run(self.sub(text)), size=14, bold=True)

    def p(self, text):
        par = self.doc.add_paragraph()
        fmt(par, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
        add_inline(par, self.sub(text), size=14)

    def bullets(self, items):
        for it in items:
            par = self.doc.add_paragraph(style="List Bullet")
            fmt(par, align=WD_ALIGN_PARAGRAPH.JUSTIFY, indent=False)
            par.paragraph_format.left_indent = Cm(1.9)
            par.paragraph_format.first_line_indent = Cm(-0.63)
            add_inline(par, self.sub(it), size=14)

    def numbered(self, items):
        """Әдебиеттер тізімі: «1. …» түріндегі нөмірлер, солға тураланған, асылмалы шегініс."""
        for n, it in enumerate(items, 1):
            par = self.doc.add_paragraph()
            fmt(par, align=WD_ALIGN_PARAGRAPH.LEFT, indent=False)
            par.paragraph_format.left_indent = Cm(1.25)
            par.paragraph_format.first_line_indent = Cm(-1.25)
            add_inline(par, f"{n}.\t" + self.sub(it), size=14)

    def figure(self, path, caption, width="15"):
        self.fig += 1
        par = self.doc.add_paragraph()
        fmt(par, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, spacing=1.0, before=6, keep_next=True)
        par.add_run().add_picture(str(ROOT / path), width=Cm(float(width)))
        cap = self.doc.add_paragraph()
        fmt(cap, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, spacing=1.0, before=4, after=10)
        set_run_font(cap.add_run(f"Сурет {self.fig} – {self.sub(caption)}"), size=12)

    def table(self, caption, rows, widths=None):
        self.tab += 1
        cap = self.doc.add_paragraph()
        fmt(cap, indent=False, spacing=1.0, before=6, after=4, keep_next=True)
        set_run_font(cap.add_run(f"Кесте {self.tab} – {self.sub(caption)}"), size=12)
        ncols = len(rows[0])
        widths = widths or [16.5 / ncols] * ncols
        t = self.doc.add_table(rows=len(rows), cols=ncols)
        t.style = self.doc.styles["Table Grid"]
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        for ri, row in enumerate(rows):
            for ci, val in enumerate(row):
                cell = t.cell(ri, ci)
                cell.width = Cm(widths[ci])
                par = cell.paragraphs[0]
                fmt(par, indent=False, spacing=1.0, before=1, after=1)
                add_inline(par, self.sub(val), size=12, mono_size=10.5)
                if ri == 0:
                    for r in par.runs:
                        r.font.bold = True
                    shade(cell._tc, "D9E2F3")
        for ci, w in enumerate(widths):
            t.columns[ci].width = Cm(w)
        trpr = t.rows[0]._tr.get_or_add_trPr()
        hdr = OxmlElement("w:tblHeader")
        hdr.set(qn("w:val"), "true")
        trpr.append(hdr)
        spacer = self.doc.add_paragraph()
        fmt(spacer, indent=False, spacing=1.0, after=4)

    def code(self, path, caption="", rng=""):
        lines = (ROOT / path).read_text(encoding="utf-8").splitlines()
        if rng:
            a, b = (int(x) for x in rng.split("-"))
            lines = lines[a - 1:b]
        if caption:
            cap = self.doc.add_paragraph()
            fmt(cap, indent=False, spacing=1.0, before=6, after=4, keep_next=True)
            set_run_font(cap.add_run(self.sub(caption)), size=12, bold=True)
        for ln in lines:
            par = self.doc.add_paragraph()
            fmt(par, align=WD_ALIGN_PARAGRAPH.LEFT, indent=False, spacing=1.0)
            set_run_font(par.add_run(ln.replace("\t", "    ") or " "), name=MONO, size=8.5)
            shade(par._p, "F3F4F6")
        spacer = self.doc.add_paragraph()
        fmt(spacer, indent=False, spacing=1.0, after=4)

    def appendix(self, *_):
        self.in_appendix = True

    def save(self, path):
        self.doc.save(str(path))


# ----------------------------------------------------------------- HTML алдын ала көрінісі (бет санын бағалау)
class HtmlWriter:
    CSS = """@page{size:A4;margin:2cm 1.5cm 2cm 3cm}
body{font-family:'Times New Roman',serif;font-size:14pt;line-height:1.72;margin:0}
p{margin:0;text-indent:1.25cm;text-align:justify}h1,h2{font-size:14pt;margin:12pt 0 6pt;text-indent:1.25cm}
h1.c{text-align:center;text-indent:0}.pb{break-after:page}.fig{text-align:center;margin:6pt 0 0}
.cap{text-align:center;font-size:12pt;line-height:1.15;margin:4pt 0 10pt;text-indent:0}
.tcap{font-size:12pt;line-height:1.15;margin:6pt 0 4pt;text-indent:0}
table{border-collapse:collapse;margin:0 auto 6pt;font-size:12pt;line-height:1.15}
td,th{border:1px solid #000;padding:1pt 4pt;vertical-align:top}th{background:#D9E2F3}
ul{margin:0;padding-left:1.9cm}li{text-align:justify}ol.lit{margin:0;padding-left:1.25cm}ol.lit li{text-align:left}
pre{font-family:'Courier New';font-size:8.5pt;line-height:1.15;background:#F3F4F6;margin:0 0 6pt;white-space:pre-wrap}
code{font-family:'Courier New';font-size:12pt}.title p{text-align:center;text-indent:0}"""

    def __init__(self, facts):
        self.facts = facts
        self.out = []
        self.fig = 0
        self.tab = 0
        self.in_appendix = False

    def sub(self, t):
        return substitute(t, self.facts)

    def inl(self, text):
        res = []
        for part in INLINE.split(self.sub(text)):
            if part.startswith("**") and part.endswith("**"):
                res.append(f"<b>{html.escape(part[2:-2])}</b>")
            elif part.startswith("`") and part.endswith("`"):
                res.append(f"<code>{html.escape(part[1:-1])}</code>")
            else:
                res.append(html.escape(part))
        return "".join(res)

    def title(self):
        self.out.append('<div class="title" style="height:25cm"><p>ТИТУЛДЫҚ БЕТ</p></div><div class="pb"></div>')

    def toc(self):
        self.out.append('<h1 class="c">МАЗМҰНЫ</h1>' + "<p>.</p>" * 26 + '<div class="pb"></div>')

    def pagebreak(self):
        self.out.append('<div class="pb"></div>')

    def h1(self, t):
        t = self.sub(t)
        cls = ' class="c"' if (t.isupper() and not t[0].isdigit()) or self.in_appendix else ""
        self.out.append(f"<h1{cls}>{html.escape(t)}</h1>")

    def h2(self, t):
        self.out.append(f"<h2>{html.escape(self.sub(t))}</h2>")

    def p(self, t):
        self.out.append(f"<p>{self.inl(t)}</p>")

    def bullets(self, items):
        self.out.append("<ul>" + "".join(f"<li>{self.inl(i)}</li>" for i in items) + "</ul>")

    def numbered(self, items):
        self.out.append('<ol class="lit">' + "".join(f"<li>{self.inl(i)}</li>" for i in items) + "</ol>")

    def figure(self, path, caption, width="15"):
        self.fig += 1
        src = (ROOT / path).as_uri()
        self.out.append(f'<div class="fig"><img src="{src}" style="width:{width}cm"></div>'
                        f'<p class="cap">Сурет {self.fig} – {html.escape(self.sub(caption))}</p>')

    def table(self, caption, rows, widths=None):
        self.tab += 1
        body = "".join("<tr>" + "".join(f"<{'th' if i == 0 else 'td'}>{self.inl(c)}</{'th' if i == 0 else 'td'}>"
                                        for c in r) + "</tr>" for i, r in enumerate(rows))
        self.out.append(f'<p class="tcap">Кесте {self.tab} – {html.escape(self.sub(caption))}</p>'
                        f'<table style="width:16.5cm">{body}</table>')

    def code(self, path, caption="", rng=""):
        lines = (ROOT / path).read_text(encoding="utf-8").splitlines()
        if rng:
            a, b = (int(x) for x in rng.split("-"))
            lines = lines[a - 1:b]
        cap = f'<p class="tcap"><b>{html.escape(self.sub(caption))}</b></p>' if caption else ""
        self.out.append(cap + "<pre>" + html.escape("\n".join(lines)) + "</pre>")

    def appendix(self, *_):
        self.in_appendix = True

    def save(self, path):
        path.write_text(f"<!DOCTYPE html><html><head><meta charset='utf-8'><style>{self.CSS}</style></head>"
                        f"<body>{''.join(self.out)}</body></html>", encoding="utf-8")


def render(writer, blocks):
    for b in blocks:
        kind, args = b[0], b[1:]
        if kind == "table":
            caption, rows, widths = args
            writer.table(caption, rows, widths)
        elif kind in ("title", "toc", "pagebreak", "appendix"):
            getattr(writer, kind)()
        elif kind == "figure":
            writer.figure(*args)
        elif kind == "code":
            writer.code(*args)
        else:
            getattr(writer, kind)(*args)


def git_facts():
    """Тармақ және коммит санын жинау сәтіндегі нақты Git күйінен алу (қолмен жазылмайды)."""
    def run(*args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    branches = [b for b in run("branch", "--list", "--format=%(refname:short)").splitlines() if b.strip()]
    return {"branches": str(len(branches)), "commits": run("rev-list", "--count", "--all").strip()}


def main():
    facts = json.loads(FACTS.read_text(encoding="utf-8"))
    facts.update(git_facts())
    blocks = parse(CONTENT.read_text(encoding="utf-8"))
    w = DocxWriter(facts)
    render(w, blocks)
    w.save(OUT)
    print(f"✔ {OUT.relative_to(ROOT)}  (сурет: {w.fig}, кесте: {w.tab})")
    if "--preview" in sys.argv:
        from playwright.sync_api import sync_playwright
        hw = HtmlWriter(facts)
        render(hw, blocks)
        prev = REPORT_DIR / "preview.html"
        hw.save(prev)
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page()
            page.goto(prev.as_uri())
            page.pdf(path=str(REPORT_DIR / "preview.pdf"), format="A4", prefer_css_page_size=True)
            # Негізгі бөлімнің беттерін есептеу үшін «ҚОСЫМШАЛАР» тақырыбына дейінгі биіктік
            browser.close()
        print(f"✔ {(REPORT_DIR / 'preview.pdf').relative_to(ROOT)} (бет санын бағалау үшін)")


if __name__ == "__main__":
    main()
