"""Build the coursework report (.docx) from report.md.

The Markdown dialect is deliberately small (see README.md in this folder):
headings, paragraphs, lists, pipe tables, fenced code, images, plus
caption lines «Лістинг: …» / «Таблиця: …», labels {#fig:x} and references [@fig:x],
[[TOC]], \\newpage and a <!-- titlepage --> block.

Usage (from docs/report):
    .venv/Scripts/python build.py            # report.md -> Kursova_Matsko.docx
    .venv/Scripts/python build.py --out X.docx
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_COLOR_INDEX, WD_LINE_SPACING
from docx.image.image import Image
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "report.md"
OUTPUT = HERE / "Kursova_Matsko.docx"

FONT = "Times New Roman"
CODE_FONT = "Courier New"
BODY_PT = 14
TABLE_PT = 12
CODE_PT = 10
INDENT = Cm(1.25)
DASH = "–"  # en dash for captions and bullets

PAGE_W, PAGE_H = Cm(21.0), Cm(29.7)
MARGIN_LEFT, MARGIN_RIGHT = Cm(2.5), Cm(1.0)
MARGIN_TOP, MARGIN_BOTTOM = Cm(2.0), Cm(2.0)
PAGE_NUMBER_ALIGN = WD_ALIGN_PARAGRAPH.RIGHT  # ДСТУ 3008:2015 — праворуч угорі

PORTRAIT_MAX = (16.5, 19.5)  # cm: width, height available for a figure
LANDSCAPE_MAX = (25.5, 13.5)


# ---------------------------------------------------------------- document model


@dataclass
class Block:
    kind: str
    text: str = ""
    level: int = 0
    items: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    caption: str = ""
    label: str = ""
    path: str = ""
    opts: dict[str, str] = field(default_factory=dict)
    number: str = ""


LABEL_RE = re.compile(r"\s*\{#((?:fig|lst|tbl):[\w-]+)\}\s*$")
IMAGE_RE = re.compile(r"^!\[(?P<alt>[^\]]*)\]\((?P<path>[^)]+)\)(?:\{(?P<opts>[^}]*)\})?\s*$")
HEADING_RE = re.compile(r"^(#{1,3})\s+(.*)$")
BULLET_RE = re.compile(r"^[-*]\s+(.*)$")
NUMBERED_RE = re.compile(r"^(\d+)\.\s+(.*)$")
REF_RE = re.compile(r"\[@((?:fig|lst|tbl):[\w-]+)\]")


def split_label(text: str) -> tuple[str, str]:
    match = LABEL_RE.search(text)
    if not match:
        return text.strip(), ""
    return text[: match.start()].strip(), match.group(1)


def parse_opts(raw: str | None) -> dict[str, str]:
    opts: dict[str, str] = {}
    for part in (raw or "").split():
        if part.startswith("#"):
            opts["label"] = part[1:]
        elif "=" in part:
            key, value = part.split("=", 1)
            opts[key] = value
        else:
            opts[part] = "true"
    return opts


def parse(markdown: str) -> list[Block]:
    blocks: list[Block] = []
    lines = markdown.splitlines()
    i = 0
    paragraph: list[str] = []
    pending_caption: tuple[str, str, str] | None = None  # (kind, caption, label)

    def flush() -> None:
        if paragraph:
            blocks.append(Block("para", text=" ".join(s.strip() for s in paragraph)))
            paragraph.clear()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if stripped == "<!-- titlepage -->":
            flush()
            body = []
            i += 1
            while lines[i].strip() != "<!-- /titlepage -->":
                body.append(lines[i])
                i += 1
            blocks.append(Block("titlepage", lines=body))
            i += 1
            continue
        if stripped.startswith("<!--") and stripped.endswith("-->"):
            i += 1
            continue
        if stripped == "[[TOC]]":
            flush()
            blocks.append(Block("toc"))
            i += 1
            continue
        if stripped == "\\newpage":
            flush()
            blocks.append(Block("pagebreak"))
            i += 1
            continue
        if not stripped:
            flush()
            i += 1
            continue

        heading = HEADING_RE.match(stripped)
        if heading:
            flush()
            blocks.append(Block("heading", text=heading.group(2).strip(), level=len(heading.group(1))))
            i += 1
            continue

        caption_kind = {"Лістинг:": "lst", "Таблиця:": "tbl"}.get(stripped.split(" ", 1)[0])
        if caption_kind:
            flush()
            caption, label = split_label(stripped.split(" ", 1)[1])
            pending_caption = (caption_kind, caption, label)
            i += 1
            continue

        if stripped.startswith("```"):
            flush()
            code: list[str] = []
            i += 1
            while not lines[i].strip().startswith("```"):
                code.append(lines[i].rstrip())
                i += 1
            i += 1
            caption, label = ("", "")
            if pending_caption and pending_caption[0] == "lst":
                _, caption, label = pending_caption
                pending_caption = None
            blocks.append(Block("code", lines=code, caption=caption, label=label))
            continue

        image = IMAGE_RE.match(stripped)
        if image:
            flush()
            opts = parse_opts(image.group("opts"))
            blocks.append(
                Block(
                    "image",
                    caption=image.group("alt").strip(),
                    path=image.group("path").strip(),
                    label=opts.pop("label", ""),
                    opts=opts,
                )
            )
            i += 1
            continue

        if stripped.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                    rows.append([c.replace("\\vert", "|") for c in cells])
                i += 1
            caption, label = ("", "")
            if pending_caption and pending_caption[0] == "tbl":
                _, caption, label = pending_caption
                pending_caption = None
            blocks.append(Block("table", rows=rows, caption=caption, label=label))
            continue

        for regex, kind in ((BULLET_RE, "bullets"), (NUMBERED_RE, "numbered")):
            if regex.match(stripped) and not paragraph:
                items: list[str] = []
                while i < len(lines):
                    current = lines[i]
                    match = regex.match(current.strip())
                    if match and not current.startswith("  "):
                        items.append(match.group(1) if kind == "bullets" else f"{match.group(1)}. {match.group(2)}")
                    elif current.startswith("  ") and current.strip() and items:
                        items[-1] += " " + current.strip()
                    else:
                        break
                    i += 1
                blocks.append(Block(kind, items=items))
                break
        else:
            paragraph.append(line)
            i += 1
            continue
        continue

    flush()
    return blocks


def number_blocks(blocks: list[Block]) -> dict[str, str]:
    """Assign «chapter.index» numbers to figures, listings and tables."""
    chapter = 0
    counters = {"image": 0, "code": 0, "table": 0}
    labels: dict[str, str] = {}
    for block in blocks:
        if block.kind == "heading" and block.level == 1:
            match = re.match(r"(\d+)\s", block.text)
            if match:
                chapter = int(match.group(1))
                counters = dict.fromkeys(counters, 0)
        if block.kind in counters and (block.caption or block.kind == "image"):
            counters[block.kind] += 1
            block.number = f"{chapter}.{counters[block.kind]}"
            if block.label:
                labels[block.label] = block.number
    return labels


# ---------------------------------------------------------------- low-level XML helpers


def set_run_font(run_or_style, name: str, size: float | None = None) -> None:
    font = run_or_style.font
    font.name = name
    if size is not None:
        font.size = Pt(size)
    rpr = run_or_style.element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.insert(0, fonts)
    for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        fonts.attrib.pop(qn(attr), None)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        fonts.set(qn(attr), name)


def set_lang(style, lang: str = "uk-UA") -> None:
    rpr = style.element.get_or_add_rPr()
    el = rpr.find(qn("w:lang"))
    if el is None:
        el = OxmlElement("w:lang")
        rpr.append(el)
    for attr in ("w:val", "w:eastAsia", "w:bidi"):
        el.set(qn(attr), lang)


def add_field(paragraph, instruction: str, placeholder: str = "") -> None:
    def fld(kind: str):
        run = paragraph.add_run()
        el = OxmlElement("w:fldChar")
        el.set(qn("w:fldCharType"), kind)
        if kind == "begin":
            el.set(qn("w:dirty"), "true")
        run._r.append(el)
        return run

    fld("begin")
    instr_run = paragraph.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {instruction} "
    instr_run._r.append(instr)
    fld("separate")
    if placeholder:
        paragraph.add_run(placeholder)
    fld("end")


def paragraph_border(style_or_par, sides=("top", "left", "bottom", "right")) -> None:
    ppr = style_or_par.element.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    for side in sides:
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "4")
        el.set(qn("w:color"), "808080")
        borders.append(el)
    ppr.append(borders)


def keep_lines(style) -> None:
    style.paragraph_format.keep_together = True


def enable_update_fields(document) -> None:
    settings = document.settings.element
    el = settings.find(qn("w:updateFields"))
    if el is None:
        el = OxmlElement("w:updateFields")
        settings.append(el)
    el.set(qn("w:val"), "true")


# ---------------------------------------------------------------- styles


def setup_styles(document) -> None:
    styles = document.styles

    normal = styles["Normal"]
    set_run_font(normal, FONT, BODY_PT)
    set_lang(normal)
    pf = normal.paragraph_format
    pf.first_line_indent = INDENT
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.widow_control = True

    for level, (before, after) in {1: (0, 18), 2: (12, 6), 3: (12, 6)}.items():
        style = styles[f"Heading {level}"]
        set_run_font(style, FONT, BODY_PT)
        style.font.bold = True
        style.font.italic = False
        style.font.color.rgb = RGBColor(0, 0, 0)
        hpf = style.paragraph_format
        hpf.space_before = Pt(before)
        hpf.space_after = Pt(after)
        hpf.keep_with_next = True
        hpf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
        if level == 1:
            hpf.alignment = WD_ALIGN_PARAGRAPH.CENTER
            hpf.first_line_indent = Cm(0)
            hpf.page_break_before = True
        else:
            hpf.alignment = WD_ALIGN_PARAGRAPH.LEFT
            hpf.first_line_indent = INDENT

    def paragraph_style(name: str, base: str = "Normal"):
        try:
            return styles[name]
        except KeyError:
            style = styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
            style.base_style = styles[base]
            return style

    code = paragraph_style("Code Listing")
    set_run_font(code, CODE_FONT, CODE_PT)
    cpf = code.paragraph_format
    cpf.first_line_indent = Cm(0)
    cpf.left_indent = Cm(0.1)
    cpf.alignment = WD_ALIGN_PARAGRAPH.LEFT
    cpf.line_spacing_rule = WD_LINE_SPACING.SINGLE
    cpf.widow_control = False
    paragraph_border(code)

    figure = paragraph_style("Figure")
    fpf = figure.paragraph_format
    fpf.first_line_indent = Cm(0)
    fpf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fpf.line_spacing_rule = WD_LINE_SPACING.SINGLE
    fpf.space_before = Pt(6)
    fpf.keep_with_next = True

    fig_caption = paragraph_style("Figure Caption")
    fcpf = fig_caption.paragraph_format
    fcpf.first_line_indent = Cm(0)
    fcpf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fcpf.space_before = Pt(6)
    fcpf.space_after = Pt(12)
    fcpf.line_spacing_rule = WD_LINE_SPACING.SINGLE

    above = paragraph_style("Caption Above")
    apf = above.paragraph_format
    apf.first_line_indent = Cm(0)
    apf.alignment = WD_ALIGN_PARAGRAPH.LEFT
    apf.space_before = Pt(6)
    apf.space_after = Pt(3)
    apf.keep_with_next = True
    apf.line_spacing_rule = WD_LINE_SPACING.SINGLE

    cell = paragraph_style("Table Text")
    set_run_font(cell, FONT, TABLE_PT)
    tpf = cell.paragraph_format
    tpf.first_line_indent = Cm(0)
    tpf.alignment = WD_ALIGN_PARAGRAPH.LEFT
    tpf.line_spacing_rule = WD_LINE_SPACING.SINGLE

    plain = paragraph_style("Plain Centered")
    ppf = plain.paragraph_format
    ppf.first_line_indent = Cm(0)
    ppf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    ppf.line_spacing_rule = WD_LINE_SPACING.SINGLE

    # Built-in TOC styles (Word looks them up by the names «toc 1» … «toc 3»).
    for level in (1, 2, 3):
        style = styles.add_style(f"TOC{level}", WD_STYLE_TYPE.PARAGRAPH)
        style.element.name_val = f"toc {level}"
        style.base_style = styles["Normal"]
        style.paragraph_format.first_line_indent = Cm(0)
        style.paragraph_format.left_indent = Cm(0.5 * (level - 1))
        style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        style.paragraph_format.space_after = Pt(0)


def setup_page(section, landscape: bool = False) -> None:
    if landscape:
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width, section.page_height = PAGE_H, PAGE_W
    else:
        section.orientation = WD_ORIENT.PORTRAIT
        section.page_width, section.page_height = PAGE_W, PAGE_H
    section.left_margin = MARGIN_LEFT
    section.right_margin = MARGIN_RIGHT
    section.top_margin = MARGIN_TOP
    section.bottom_margin = MARGIN_BOTTOM
    section.header_distance = Cm(1.0)
    section.footer_distance = Cm(1.0)


# ---------------------------------------------------------------- writer


INLINE_RE = re.compile(r"(`[^`]+`|\*\*[^*]+\*\*|(?<![\w*])\*[^*\s][^*]*?\*(?![\w*]))")
PLACEHOLDER_RE = re.compile(r"(\{\{[^}]+\}\})")


class Writer:
    def __init__(self, source_dir: Path, labels: dict[str, str]) -> None:
        self.document = Document()
        self.source_dir = source_dir
        self.labels = labels
        self.missing_images: list[str] = []
        self.unresolved_refs: set[str] = set()
        self.landscape = False
        self.upcoming: list[Block] = []
        setup_styles(self.document)
        setup_page(self.document.sections[0])
        enable_update_fields(self.document)

    # inline text -------------------------------------------------------

    def resolve_refs(self, text: str) -> str:
        def repl(match: re.Match[str]) -> str:
            label = match.group(1)
            if label not in self.labels:
                self.unresolved_refs.add(label)
                return f"??{label}??"
            return self.labels[label]

        return REF_RE.sub(repl, text)

    def add_inline(self, paragraph, text: str, size: float | None = None, bold: bool = False) -> None:
        text = self.resolve_refs(text)
        for token in INLINE_RE.split(text):
            if not token:
                continue
            if token.startswith("`") and token.endswith("`") and len(token) > 1:
                run = paragraph.add_run(token[1:-1])
                set_run_font(run, CODE_FONT, (size or BODY_PT) - 2)
                run.bold = bold or None
                continue
            run_bold, run_italic, body = bold, False, token
            if token.startswith("**") and token.endswith("**") and len(token) > 4:
                run_bold, body = True, token[2:-2]
            elif token.startswith("*") and token.endswith("*") and len(token) > 2:
                run_italic, body = True, token[1:-1]
            for piece in PLACEHOLDER_RE.split(body):
                if not piece:
                    continue
                run = paragraph.add_run(piece.replace("\\*", "*"))
                run.bold = run_bold or None
                run.italic = run_italic or None
                if size is not None:
                    run.font.size = Pt(size)
                if PLACEHOLDER_RE.fullmatch(piece):
                    run.font.highlight_color = WD_COLOR_INDEX.YELLOW

    # blocks ------------------------------------------------------------

    def heading(self, block: Block) -> None:
        paragraph = self.document.add_paragraph(style=f"Heading {block.level}")
        self.add_inline(paragraph, block.text.upper() if block.level == 1 else block.text)

    def para(self, block: Block) -> None:
        paragraph = self.document.add_paragraph()
        self.add_inline(paragraph, block.text)

    def bullets(self, block: Block) -> None:
        for item in block.items:
            paragraph = self.document.add_paragraph()
            self.add_inline(paragraph, f"{DASH} {item}")

    def numbered(self, block: Block) -> None:
        for item in block.items:
            paragraph = self.document.add_paragraph()
            self.add_inline(paragraph, item)

    def caption_above(self, word: str, block: Block) -> None:
        paragraph = self.document.add_paragraph(style="Caption Above")
        self.add_inline(paragraph, f"{word} {block.number} {DASH} {block.caption}")

    def code(self, block: Block) -> None:
        if block.caption:
            self.caption_above("Лістинг", block)
        lines = block.lines
        for index, line in enumerate(lines):
            paragraph = self.document.add_paragraph(style="Code Listing")
            paragraph.paragraph_format.keep_with_next = index < len(lines) - 1 and len(lines) <= 30
            if line:
                run = paragraph.add_run(line)
                run.font.name = CODE_FONT
        self.document.add_paragraph(style="Table Text")

    def table(self, block: Block) -> None:
        if block.caption:
            self.caption_above("Таблиця", block)
        rows = block.rows
        columns = max(len(r) for r in rows)
        table = self.document.add_table(rows=len(rows), cols=columns)
        table.style = self.document.styles["Table Grid"]
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        text_width = 17.3 if not self.landscape else 26.0
        weights = []
        for c in range(columns):
            longest = max((len(r[c]) if c < len(r) else 0) for r in rows)
            weights.append(min(max(longest, 8), 55) + 4)
        total = sum(weights)
        widths = [Cm(text_width * w / total) for w in weights]
        for r, row in enumerate(rows):
            for c in range(columns):
                cell = table.cell(r, c)
                cell.width = widths[c]
                paragraph = cell.paragraphs[0]
                paragraph.style = self.document.styles["Table Text"]
                if r == 0:
                    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                self.add_inline(paragraph, row[c] if c < len(row) else "", size=TABLE_PT, bold=r == 0)
        header = table.rows[0]._tr
        trpr = header.get_or_add_trPr()
        repeat = OxmlElement("w:tblHeader")
        repeat.set(qn("w:val"), "true")
        trpr.append(repeat)
        self.document.add_paragraph().paragraph_format.space_after = Pt(0)

    def image(self, block: Block) -> None:
        landscape = "landscape" in block.opts
        continues_landscape = landscape and self.landscape
        if landscape and not self.landscape:
            self.new_section(landscape=True)
        path = (self.source_dir / block.path).resolve()
        max_w, max_h = LANDSCAPE_MAX if self.landscape else PORTRAIT_MAX
        if "width" in block.opts:
            max_w = min(max_w, float(block.opts["width"]))
        paragraph = self.document.add_paragraph(style="Figure")
        paragraph.paragraph_format.page_break_before = continues_landscape
        if path.is_file():
            info = Image.from_file(str(path))
            ratio = info.px_height / info.px_width
            width = min(max_w, max_h / ratio)
            paragraph.add_run().add_picture(str(path), width=Cm(width))
        else:
            self.missing_images.append(block.path)
            run = paragraph.add_run(f"[Відсутнє зображення: {block.path}]")
            run.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)
            run.font.highlight_color = WD_COLOR_INDEX.YELLOW
            paragraph.paragraph_format.space_before = Pt(36)
            paragraph.paragraph_format.space_after = Pt(36)
        caption = self.document.add_paragraph(style="Figure Caption")
        self.add_inline(caption, f"Рисунок {block.number} {DASH} {block.caption}")
        following = self.upcoming[0] if self.upcoming else None
        next_is_landscape = following is not None and following.kind == "image" and "landscape" in following.opts
        if landscape and not next_is_landscape:
            self.new_section(landscape=False)

    def new_section(self, landscape: bool) -> None:
        section = self.document.add_section(WD_SECTION.NEW_PAGE)
        setup_page(section, landscape)
        section.different_first_page_header_footer = False
        section.header.is_linked_to_previous = True
        section.footer.is_linked_to_previous = True
        self.landscape = landscape

    def pagebreak(self, _: Block) -> None:
        self.document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def toc(self, _: Block) -> None:
        title = self.document.add_paragraph(style="Plain Centered")
        run = title.add_run("ЗМІСТ")
        run.bold = True
        title.paragraph_format.space_after = Pt(18)
        paragraph = self.document.add_paragraph()
        paragraph.paragraph_format.first_line_indent = Cm(0)
        add_field(
            paragraph,
            'TOC \\o "1-3" \\h \\z \\u',
            "Зміст оновиться під час відкриття у Word (або: правою кнопкою на цьому полі → «Оновити поле»).",
        )

    def titlepage(self, block: Block) -> None:
        section = self.document.sections[0]
        section.different_first_page_header_footer = True
        bottom = None
        for raw in block.lines:
            line = raw.rstrip()
            if not line:
                continue
            gap = re.fullmatch(r"\[gap(?:\s+(\d+))?\]", line.strip())
            if gap:
                for _ in range(int(gap.group(1) or 1)):
                    self.document.add_paragraph(style="Plain Centered")
                continue
            match = re.match(r"\[(c|cb|r|rb|bottom)\](.*)", line.strip())
            mode, text = (match.group(1), match.group(2).strip()) if match else ("c", line.strip())
            if mode == "bottom":
                bottom = text
                continue
            paragraph = self.document.add_paragraph(style="Plain Centered")
            if mode.startswith("r"):
                paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
                paragraph.paragraph_format.left_indent = Cm(9.5)
            self.add_inline(paragraph, text, bold=mode.endswith("b"))
            if mode == "cb":
                for run in paragraph.runs:
                    run.font.size = Pt(16)
        if bottom:
            footer = section.first_page_footer.paragraphs[0]
            footer.style = self.document.styles["Plain Centered"]
            self.add_inline(footer, bottom)
        self.document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def page_numbers(self) -> None:
        section = self.document.sections[0]
        paragraph = section.header.paragraphs[0]
        paragraph.style = self.document.styles["Plain Centered"]
        paragraph.alignment = PAGE_NUMBER_ALIGN
        add_field(paragraph, "PAGE", "1")

    def write(self, blocks: list[Block]) -> None:
        for index, block in enumerate(blocks):
            self.upcoming = blocks[index + 1 :]
            getattr(self, block.kind)(block)
        self.page_numbers()
        self.drop_trailing_empty()

    def drop_trailing_empty(self) -> None:
        body = self.document.element.body
        paragraphs = body.findall(qn("w:p"))
        if paragraphs and not "".join(paragraphs[-1].itertext()).strip():
            last = paragraphs[-1]
            if last.find(qn("w:pPr")) is None or last.find(qn("w:pPr")).find(qn("w:sectPr")) is None:
                body.remove(last)


def build(source: Path, output: Path) -> int:
    blocks = parse(source.read_text(encoding="utf-8"))
    labels = number_blocks(blocks)
    writer = Writer(source.parent, labels)
    writer.write(blocks)
    writer.document.core_properties.title = "Курсова робота: Онлайн-кінотеатр (варіант 17)"
    writer.document.core_properties.author = "Мацко Д. Л."
    writer.document.core_properties.language = "uk-UA"
    writer.document.save(output)

    counts = {kind: sum(1 for b in blocks if b.kind == kind and b.number) for kind in ("image", "code", "table")}
    chapters = sum(1 for b in blocks if b.kind == "heading" and b.level == 1)
    print(f"Збережено: {output}")
    print(f"Розділів (рівень 1): {chapters}; рисунків: {counts['image']}; лістингів: {counts['code']}; "
          f"таблиць: {counts['table']}")
    if writer.missing_images:
        print(f"Відсутні зображення ({len(writer.missing_images)}):")
        for path in writer.missing_images:
            print(f"  - {path}")
    if writer.unresolved_refs:
        print("Невідомі посилання: " + ", ".join(sorted(writer.unresolved_refs)))
        return 1
    return 0


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--out", type=Path, default=OUTPUT)
    args = parser.parse_args()
    sys.exit(build(args.source.resolve(), args.out.resolve()))


if __name__ == "__main__":
    main()
