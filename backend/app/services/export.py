"""Turn a toolkit draft (plain text with '# ', '## ', '### ' headings and '- ' bullets) into DOCX or PDF."""
import html
import io
import re

import pymupdf
from docx import Document
from docx.shared import Pt

SAFE_NAME = re.compile(r"[^A-Za-z0-9 ._-]+")


def filename(title: str, ext: str) -> str:
    base = " ".join(SAFE_NAME.sub(" ", title).split())[:80] or "greenhire-draft"
    return f"{base}.{ext}"


def blocks(text: str) -> list[tuple[str, str]]:
    out = []
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            out.append(("blank", ""))
        elif m := re.match(r"^(#{1,3}) (.+)$", line):
            out.append((f"h{len(m.group(1))}", m.group(2).strip()))
        elif m := re.match(r"^\s*[-*] (.+)$", line):
            out.append(("bullet", m.group(1).strip()))
        else:
            out.append(("p", line.strip()))
    return out


def to_docx(title: str, text: str) -> bytes:
    doc = Document()
    doc.core_properties.title = title
    style = doc.styles["Normal"]
    style.font.name, style.font.size = "Calibri", Pt(11)
    for kind, value in blocks(text):
        if kind == "blank":
            continue
        if kind.startswith("h"):
            doc.add_heading(value, level=int(kind[1]) - 1)
        elif kind == "bullet":
            doc.add_paragraph(value, style="List Bullet")
        else:
            doc.add_paragraph(value)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


CSS = """
body { font-family: sans-serif; font-size: 10.5pt; line-height: 1.4; color: #111; }
h1 { font-size: 18pt; margin: 0 0 4pt 0; }
h2 { font-size: 12.5pt; margin: 12pt 0 4pt 0; border-bottom: 1px solid #999; }
h3 { font-size: 11pt; margin: 8pt 0 2pt 0; }
p { margin: 0 0 6pt 0; }
ul { margin: 0 0 6pt 0; }
"""


def _html(text: str) -> str:
    parts, in_list = [], False
    for kind, value in blocks(text):
        v = html.escape(value)
        if kind == "bullet":
            if not in_list:
                parts.append("<ul>")
                in_list = True
            parts.append(f"<li>{v}</li>")
            continue
        if in_list:
            parts.append("</ul>")
            in_list = False
        if kind.startswith("h"):
            parts.append(f"<{kind}>{v}</{kind}>")
        elif kind == "p":
            parts.append(f"<p>{v}</p>")
    if in_list:
        parts.append("</ul>")
    return "".join(parts)


def to_pdf(title: str, text: str) -> bytes:
    story = pymupdf.Story(html=_html(text), user_css=CSS)
    buf = io.BytesIO()
    writer = pymupdf.DocumentWriter(buf)
    page = pymupdf.paper_rect("a4")
    where = page + (54, 54, -54, -54)
    more = True
    while more:
        dev = writer.begin_page(page)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()
    doc = pymupdf.open(stream=buf.getvalue(), filetype="pdf")
    doc.set_metadata({"title": title, "creator": "GreenHire"})
    return doc.tobytes()
