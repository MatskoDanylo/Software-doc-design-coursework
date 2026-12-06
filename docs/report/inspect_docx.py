"""Inspect the structure of the generated report.

Prints sections and page setup, the heading tree, figure / listing / table captions with numbering checks,
embedded images, missing-image markers, {{placeholders}} and a rough page estimate.

Usage (from docs/report):
    .venv/Scripts/python inspect_docx.py [Kursova_Matsko.docx]
"""

from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Emu

HERE = Path(__file__).resolve().parent
CAPTION_RE = re.compile(r"^(Рисунок|Лістинг|Таблиця) (\d+)\.(\d+) – (.+)$")
PLACEHOLDER_RE = re.compile(r"\{\{[^}]+\}\}")

# Rough layout model for the page estimate (A4, margins 25/10/20/20 mm, TNR 14, spacing 1.5).
TEXT_HEIGHT_CM = 25.7
BODY_LINE_CM = 0.85
BODY_CHARS_PER_LINE = 72
CODE_LINE_CM = 0.42
TABLE_ROW_CM = 1.0


def cm(value: int) -> float:
    return Emu(value).cm


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "Kursova_Matsko.docx"
    document = Document(str(path))
    print(f"Файл: {path} ({path.stat().st_size / 1024 / 1024:.1f} МБ)")

    print("\n== Секції і поля сторінки ==")
    for index, section in enumerate(document.sections, 1):
        orientation = "альбомна" if section.page_width > section.page_height else "книжкова"
        print(
            f"{index:2d}. {orientation} {cm(section.page_width):.1f}×{cm(section.page_height):.1f} см; поля "
            f"л {cm(section.left_margin):.1f} п {cm(section.right_margin):.1f} "
            f"в {cm(section.top_margin):.1f} н {cm(section.bottom_margin):.1f}; "
            f"окрема перша сторінка: {section.different_first_page_header_footer}"
        )
    header_xml = document.sections[0].header._element.xml
    print(f"Номер сторінки в колонтитулі: {'так' if 'PAGE' in header_xml else 'НІ'}")
    body_xml = document.element.body.xml
    print(f"Поле автоматичного змісту (TOC): {'так' if 'TOC \\\\o' in body_xml or 'TOC \\o' in body_xml else 'НІ'}")
    normal = document.styles["Normal"]
    pf = normal.paragraph_format
    print(
        f"Normal: {normal.font.name} {normal.font.size.pt:.0f} пт, міжрядковий {pf.line_spacing_rule}, "
        f"відступ {pf.first_line_indent.cm:.2f} см, вирівнювання {pf.alignment}"
    )

    print("\n== Структура розділів ==")
    headings = Counter()
    for paragraph in document.paragraphs:
        name = paragraph.style.name
        if name.startswith("Heading"):
            level = int(name.split()[-1])
            headings[level] += 1
            print(f"{'   ' * (level - 1)}{paragraph.text}")
    print(f"Заголовків: рівень 1 — {headings[1]}, рівень 2 — {headings[2]}, рівень 3 — {headings[3]}")

    print("\n== Підписи ==")
    captions: dict[str, list[tuple[int, int, str]]] = defaultdict(list)
    for paragraph in document.paragraphs:
        match = CAPTION_RE.match(paragraph.text.strip())
        if match:
            captions[match.group(1)].append((int(match.group(2)), int(match.group(3)), match.group(4)))
    for kind in ("Рисунок", "Лістинг", "Таблиця"):
        items = captions[kind]
        per_chapter = Counter(chapter for chapter, _, _ in items)
        problems = []
        expected: dict[int, int] = defaultdict(int)
        for chapter, number, _ in items:
            expected[chapter] += 1
            if number != expected[chapter]:
                problems.append(f"{chapter}.{number}")
        summary = ", ".join(f"розд. {c}: {n}" for c, n in sorted(per_chapter.items()))
        status = "нумерація послідовна" if not problems else "ПОРУШЕНО: " + ", ".join(problems)
        print(f"{kind}: {len(items)} ({summary}); {status}")

    print("\n== Зображення ==")
    blips = document.element.body.findall(".//" + qn("a:blip"))
    broken = []
    sizes = []
    for blip in blips:
        rel_id = blip.get(qn("r:embed"))
        part = document.part.related_parts.get(rel_id)
        if part is None or not part.blob:
            broken.append(rel_id)
    for extent in document.element.body.findall(".//" + qn("wp:extent")):
        sizes.append((cm(int(extent.get("cx"))), cm(int(extent.get("cy")))))
    missing = [p.text for p in document.paragraphs if p.text.startswith("[Відсутнє зображення")]
    print(f"Вбудованих зображень: {len(blips)}; битих посилань: {len(broken)}")
    print(f"Маркерів відсутніх зображень: {len(missing)}")
    for text in missing:
        print(f"  - {text}")

    print("\n== Плейсхолдери для ручного заповнення ==")
    found = Counter()
    for paragraph in document.paragraphs:
        found.update(PLACEHOLDER_RE.findall(paragraph.text))
    for section in document.sections:
        for paragraph in section.first_page_footer.paragraphs:
            found.update(PLACEHOLDER_RE.findall(paragraph.text))
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                found.update(PLACEHOLDER_RE.findall(cell.text))
    for placeholder, count in sorted(found.items()):
        print(f"  {placeholder} ×{count}")
    if not found:
        print("  немає")

    print("\n== Орієнтовний обсяг ==")
    body_lines = code_lines = 0
    for paragraph in document.paragraphs:
        style = paragraph.style.name
        if style == "Code Listing":
            code_lines += 1
        elif paragraph.text.strip():
            body_lines += max(1, -(-len(paragraph.text) // BODY_CHARS_PER_LINE))
    table_rows = sum(len(t.rows) for t in document.tables)
    image_cm = sum(h + 1.6 for _, h in sizes)  # + caption and spacing
    total_cm = body_lines * BODY_LINE_CM + code_lines * CODE_LINE_CM + table_rows * TABLE_ROW_CM + image_cm
    pages = total_cm / TEXT_HEIGHT_CM
    print(
        f"Рядків тексту ≈ {body_lines}, рядків коду {code_lines}, рядків таблиць {table_rows}, "
        f"рисунки ≈ {image_cm:.0f} см по висоті"
    )
    print(f"Усього ≈ {pages:.0f} сторінок суцільного заповнення (реально більше через переходи розділів і рисунків)")


if __name__ == "__main__":
    main()
