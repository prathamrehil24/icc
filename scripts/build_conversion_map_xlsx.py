"""
Build the comprehensive Gen 1 → Gen 2 ICC XML Conversion Reference workbook.
"""

from __future__ import annotations
from pathlib import Path
import re
from html import unescape
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

try:
    from bs4 import BeautifulSoup
except ImportError:  # pragma: no cover - workbook still builds without HTML extraction.
    BeautifulSoup = None

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
GROUP_FILL = PatternFill("solid", fgColor="D9E1F2")
GROUP_FONT = Font(bold=True, color="1F4E78", size=11)

BORDER = Border(
    left=Side(style="thin", color="BFBFBF"),
    right=Side(style="thin", color="BFBFBF"),
    top=Side(style="thin", color="BFBFBF"),
    bottom=Side(style="thin", color="BFBFBF"),
)

STATUS_FILL = {
    "Implemented (verified)":   "C6EFCE",
    "Implemented":              "DDEBF7",
    "Partial Automation":       "FFEB9C",
    "Mapped / Needs Automation":"FCE4D6",
    "Manual / Source-side fix": "F4CCCC",
    "Discard":                  "EEEEEE",
    "N/A":                      "EEEEEE",
}

def write_header(ws, headers):
    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        cell.border = BORDER
    ws.row_dimensions[1].height = 28
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}1"

def write_rows(ws, rows, status_col=None, ncols=None):
    if ncols is None:
        ncols = max((len(r) for r in rows if r), default=1)
    out_row = 2
    for row in rows:
        if isinstance(row, str):
            row = (row,)
        first = str(row[0]) if row else ""
        if len(row) == 1 or first.startswith("== "):
            label = first[3:].strip() if first.startswith("== ") else first
            ws.cell(row=out_row, column=1, value=label)
            ws.merge_cells(start_row=out_row, start_column=1, end_row=out_row, end_column=ncols)
            grp_cell = ws.cell(row=out_row, column=1)
            grp_cell.fill = GROUP_FILL
            grp_cell.font = GROUP_FONT
            grp_cell.alignment = Alignment(horizontal="left", vertical="center")
            grp_cell.border = BORDER
            out_row += 1
            continue
        for col_idx, value in enumerate(row, start=1):
            cell = ws.cell(row=out_row, column=col_idx, value=value)
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = BORDER
        if status_col is not None and len(row) >= status_col:
            status = row[status_col - 1]
            fill_color = STATUS_FILL.get(status)
            if fill_color:
                ws.cell(row=out_row, column=status_col).fill = PatternFill("solid", fgColor=fill_color)
        out_row += 1

def set_widths(ws, widths):
    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width

def without_duplicate_header(rows, headers):
    return [row for row in rows if tuple(row) != tuple(headers)]

def normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", unescape(value)).strip()

def parse_markdown_sections(path: Path):
    sections = []
    lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    heading_re = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
    for idx, line in enumerate(lines):
        match = heading_re.match(line)
        if not match:
            continue
        level = len(match.group(1))
        heading = normalize_text(re.sub(r"`([^`]+)`", r"\1", match.group(2)))
        body = []
        for next_line in lines[idx + 1 :]:
            if heading_re.match(next_line):
                break
            stripped = next_line.strip()
            if (
                not stripped
                or stripped in {"---", "```", "```xml"}
                or stripped.startswith("|---")
                or stripped.startswith("|----")
            ):
                continue
            body.append(normalize_text(stripped.strip("|").replace("|", " | ")))
            if len(" ".join(body)) > 700:
                break
        summary = normalize_text(" ".join(body))[:900]
        sections.append((path.as_posix(), idx + 1, level, heading, summary))
    return sections

def parse_markdown_tables(path: Path):
    rows = []
    lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    current_heading = ""
    table_no = 0
    heading_re = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        heading = heading_re.match(line)
        if heading:
            current_heading = normalize_text(re.sub(r"`([^`]+)`", r"\1", heading.group(2)))
            idx += 1
            continue
        if line.strip().startswith("|") and idx + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{3,}", lines[idx + 1]):
            table_no += 1
            header = [normalize_text(cell) for cell in line.strip().strip("|").split("|")]
            idx += 2
            while idx < len(lines) and lines[idx].strip().startswith("|"):
                cells = [normalize_text(cell) for cell in lines[idx].strip().strip("|").split("|")]
                while len(cells) < len(header):
                    cells.append("")
                record = [path.as_posix(), current_heading, table_no]
                for col_name, cell in zip(header, cells):
                    record.extend([col_name, cell])
                rows.append(record)
                idx += 1
            continue
        idx += 1
    return rows

def parse_html_sections(path: Path):
    if BeautifulSoup is None:
        return []
    soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="ignore"), "html.parser")
    rows = []
    for tag in soup.find_all(["h1", "h2", "h3", "h4"]):
        body = []
        for sibling in tag.find_next_siblings():
            if sibling.name in ["h1", "h2", "h3", "h4"]:
                break
            if sibling.name in ["p", "div", "ul", "ol"]:
                text = normalize_text(sibling.get_text(" ", strip=True))
                if text:
                    body.append(text)
            if len(" ".join(body)) > 700:
                break
        rows.append((path.as_posix(), None, int(tag.name[1]), normalize_text(tag.get_text(" ", strip=True)), normalize_text(" ".join(body))[:900]))
    return rows

def parse_html_tables(path: Path):
    if BeautifulSoup is None:
        return []
    soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="ignore"), "html.parser")
    rows = []
    for table_no, table in enumerate(soup.find_all("table"), start=1):
        heading = ""
        prior = table.find_previous(["h1", "h2", "h3"])
        if prior:
            heading = normalize_text(prior.get_text(" ", strip=True))
        trs = table.find_all("tr")
        if not trs:
            continue
        headers = [normalize_text(cell.get_text(" ", strip=True)) for cell in trs[0].find_all(["th", "td"])]
        for tr in trs[1:]:
            cells = [normalize_text(cell.get_text(" ", strip=True)) for cell in tr.find_all(["th", "td"])]
            record = [path.as_posix(), heading, table_no]
            for col_name, cell in zip(headers, cells):
                record.extend([col_name, cell])
            rows.append(record)
    return rows

def add_source_rule_index(wb: Workbook, project_root: Path) -> None:
    headers = ["Source", "Line", "Heading Level", "Rule / Section", "Verbatim-Derived Summary"]
    sources = [
        project_root / "docs" / "ICC_XML2_Agent_Standard.md",
        project_root / "docs" / "ICC_XML_V1_to_V2_Conversion.md",
    ]
    rows = []
    for source in sources:
        rows.extend(parse_markdown_sections(source.relative_to(project_root)))
    rows.extend(parse_html_sections(Path("ICC_XML2_Standards_Final.html")))
    ws = wb.create_sheet("10. Source Rule Index")
    write_header(ws, headers)
    write_rows(ws, rows, ncols=len(headers))
    set_widths(ws, [42, 10, 14, 42, 120])

def add_source_tables(wb: Workbook, project_root: Path) -> None:
    headers = ["Source", "Nearest Section", "Table #", "Column 1", "Value 1", "Column 2", "Value 2", "Column 3", "Value 3", "Column 4", "Value 4", "Column 5", "Value 5"]
    rows = []
    for source in [
        project_root / "docs" / "ICC_XML2_Agent_Standard.md",
        project_root / "docs" / "ICC_XML_V1_to_V2_Conversion.md",
    ]:
        rows.extend(parse_markdown_tables(source.relative_to(project_root)))
    rows.extend(parse_html_tables(Path("ICC_XML2_Standards_Final.html")))
    normalized = []
    for row in rows:
        row = row[: len(headers)]
        normalized.append(row + [""] * (len(headers) - len(row)))
    ws = wb.create_sheet("11. Source Tables")
    write_header(ws, headers)
    write_rows(ws, normalized, ncols=len(headers))
    set_widths(ws, [42, 42, 10, 24, 55, 24, 55, 24, 55, 24, 55, 24, 55])

def add_audit_summary(wb: Workbook, project_root: Path) -> None:
    md_agent = project_root / "docs" / "ICC_XML2_Agent_Standard.md"
    md_playbook = project_root / "docs" / "ICC_XML_V1_to_V2_Conversion.md"
    html_standard = project_root / "ICC_XML2_Standards_Final.html"
    agent_headings = parse_markdown_sections(md_agent.relative_to(project_root))
    playbook_headings = parse_markdown_sections(md_playbook.relative_to(project_root))
    html_headings = parse_html_sections(html_standard.relative_to(project_root))
    source_tables = (
        parse_markdown_tables(md_agent.relative_to(project_root))
        + parse_markdown_tables(md_playbook.relative_to(project_root))
        + parse_html_tables(html_standard.relative_to(project_root))
    )

    ws = wb.create_sheet("0. Audit Summary", 0)
    headers = ["Item", "Value"]
    write_header(ws, headers)
    rows = [
        ("Workbook purpose", "Source-backed ICC XML 1.0 to XML 2.0 conversion map and audit index."),
        ("No-invention rule", "Rows in source-derived sheets are extracted from the referenced standards; unresolved cases are marked for escalation/human review instead of guessed."),
        ("Agent Standard Markdown headings indexed", len(agent_headings)),
        ("Conversion Playbook headings indexed", len(playbook_headings)),
        ("Standards HTML headings indexed", len(html_headings)),
        ("Total source headings indexed", len(agent_headings) + len(playbook_headings) + len(html_headings)),
        ("Source table rows indexed", len(source_tables)),
        ("PDF reference", "ICC_XML2_Agent_Standard.md 1.pdf is listed as the PDF rendering of the Agent Processing Standard."),
        ("Primary standards used", "docs/ICC_XML2_Agent_Standard.md; docs/ICC_XML_V1_to_V2_Conversion.md; ICC_XML2_Standards_Final.html; ICC_XML2_Agent_Standard.md 1.pdf"),
    ]
    write_rows(ws, rows, ncols=2)
    set_widths(ws, [42, 130])

# 1. TAG MAPPING
TAG_HEADERS = [
    "Concept / Element",
    "Gen 1 (XML 1.0)",
    "Gen 2 (XML 2.0)",
    "Decision / Notes",
    "Status",
    "Source Reference",
    "Automation / Gap Reason",
]

GAP_REASONS = {
    "ISBN element": "Partial automation: single ISBN lines and common roles are handled, but multi-ISBN paragraphs can still need business confirmation for role assignment.",
    "Buried title/number in <emphasis>": "Partial automation: title inline preservation exists, but all buried-heading recovery patterns are not verified across the corpus.",
    "Committee designation": "Partial automation: titlegroup supports committee-desig, but heading extraction is not verified for every bracketed-code variant.",
    "Figure with notes but no number": "Mapped by standard; transformer support for ancestor-number fallback and same-level position suffix is not verified.",
    "Equation with no number/label": "Partial automation: informal equations are supported, but all ancestor-number fallback cases are not verified.",
    "xref role hint": "Mapped by standard as optional Schematron hint; transformer intentionally does not auto-generate optional xref role values today.",
    "ICC publication reference": "Partial automation: links are routed to xref/url/publication-ref, but current code does not yet emit the exact ICC-publication-ref element named by the standard for every ICC-pub case.",
    "Committee desig on def-item": "Mapped by standard; definition-list builder does not yet extract bracketed committee designations into def-item children.",
    "Empty <term/> recovery": "Mapped by standard; transformer does not yet recover empty term text from def-item ID suffix.",
    "Commentary on def-item": "Mapped by standard; definition commentary placement after def and before def-item close is not yet automated.",
    "Standard commentary (inline)": "Partial automation: generic commentary mapping exists in the standard/map, but position-sensitive commentary placement is not fully verified in transformer output.",
    "Prefatory commentary": "Mapped by standard; position-sensitive conversion to prefatory-commentary before body is not yet automated.",
    "Closing commentary": "Mapped by standard; position-sensitive conversion to closing-commentary after child levels is not yet automated.",
    "Figure commentary": "Mapped by standard; commentary-specific figure wrapper is not yet automated.",
    "Table commentary": "Mapped by standard; commentary-specific table wrapper is not yet automated.",
    "Bibliography (closing commentary)": "Mapped by standard; bibliography-in-closing-commentary construction is not yet automated.",
    "Block insert (figure/equation)": "Utility support exists in change_tracker, but transformer integration for wrapping changed mediaobject output is not verified.",
    "Block delete (figure/equation)": "Utility support exists in change_tracker, but transformer integration for wrapping deleted mediaobject output is not verified.",
    "I-Code deletion (DROP)": "Mapped by standard; inline deletion markers are handled, but full I-Code-only del/deleted_ICC drop behavior is not verified.",
    "Relocated origin marker": "Mapped by standard; relocated-to conversion from source anchors is not yet automated in transformer.",
    "Relocated destination marker": "Mapped by standard; relocated-from conversion from source anchors is not yet automated in transformer.",
    "Broken relocated pair (no link info)": "Mapped by standard; fallback IDs for broken relocation pairs are documented but not automated.",
    "section-number-type=\"relocated\"": "Mapped by standard as an ignore rule; explicit automated handling is not verified.",
    "Relocated in def-item context": "Mapped by standard; def-item-specific relocated pair handling is not automated.",
    "User notes block": "Mapped by standard; current transformer uses user_note for copyright extraction, not full objectives/note conversion.",
    "User note: About this chapter": "Mapped by standard; objectives subsection conversion is not yet automated.",
    "User note: Code development": "Mapped by standard; objectives subsection conversion is not yet automated.",
    "User note: QR Code Use": "Mapped by standard; objectives subsection conversion is not yet automated.",
    "Empty <ref> handling": "Mapped by standard; dropping empty references or marking mixed empty refs is not yet automated.",
    "History element (errata context)": "Mapped by standard; history wrapper creation for errata changelog URLs is not yet automated.",
    "History element (appendix adoption)": "Mapped by standard; history wrapper creation for appendix adoption text is not yet automated.",
}

def prepare_tag_rows(rows):
    prepared = []
    for row in without_duplicate_header(rows, TAG_HEADERS[:6]):
        if isinstance(row, str):
            prepared.append(row)
            continue
        row = list(row)
        if len(row) >= 5:
            if row[4] == "Pending":
                row[4] = "Mapped / Needs Automation"
            elif row[4] == "Partial":
                row[4] = "Partial Automation"
        if len(row) >= 1 and not str(row[0]).startswith("== "):
            while len(row) < 7:
                row.append("")
            row[6] = GAP_REASONS.get(row[0], row[6])
        prepared.append(tuple(row))
    return prepared
TAG_ROWS = [
    ('Concept / Element', 'Gen 1 (XML 1.0)', 'Gen 2 (XML 2.0)', 'Decision / Notes', 'Status', 'Source Reference'),
    ('Document Shell & Root'),
    ('XML declaration', '<?xml version="1.0" encoding="us-ascii"?>', '(REMOVED)', 'Strip entirely.', 'Implemented (verified)', 'Agent §6.1.'),
    ('DOCTYPE declaration', '<!DOCTYPE iccxml SYSTEM "iccxml.dtd">', '(REMOVED)', 'Strip entirely — XSD replaces DTD.', 'Implemented (verified)', 'Agent §6.1.'),
    ('Root element', '<iccxml xmlns="http://www.w3.org/1999/xhtml">', '<publication xmlns="https://schema.iccsafe.org/book/schema/1.0">', 'Replace root element and namespace.', 'Implemented (verified)', 'Standards §1, Agent §6.1.'),
    ('xmlns:epub namespace', 'xmlns:epub="http://www.idpf.org/2007/ops"', '(REMOVED)', 'Remove entirely — not used in Gen 2.', 'Implemented (verified)', 'Agent §6.1.'),
    ('xmlns:m namespace', 'xmlns:m="http://www.w3.org/1998/Math/MathML"', 'xmlns:m="http://www.w3.org/1998/Math/MathML"', 'Keep only if source already has MathML (which is then replaced by image).', 'Implemented (verified)', 'Standards §2.'),
    ('schema-version attribute', '(none in Gen 1)', 'schema-version="1.29.04"', 'Must match Content Hub at upload time.', 'Implemented (verified)', 'Standards §2, Agent §2.'),
    ('schematron-version attribute', '(none in Gen 1)', 'schematron-version="BC01.00.07"', 'BC-prefix required for back conversion.', 'Implemented (verified)', 'Standards §2, Agent §2.'),
    ('xsi:schemaLocation attribute', '(none in Gen 1)', 'xsi:schemaLocation="…icc-schema.xsd"', 'Mandatory on <publication>.', 'Implemented (verified)', 'Standards §2.'),
    ('epub:type attributes (all)', 'epub:type="chapter|title|label|ordinal|…"', '(REMOVED)', 'Strip all epub:type attributes globally.', 'Implemented (verified)', 'Agent §6.1.'),
    ('Volume'),
    ('Volume element', '(none — flat structure)', '<volume id="{PUB_ID}_Vo1">', 'First child of <publication>. Multi-volume = _Vo2, _Vo3.', 'Implemented (verified)', 'Agent §3.'),
    ('Metadata'),
    ('Metadata block', '<head><title>…</title></head>', '<metadata>…</metadata>', 'First child of <volume>.', 'Implemented (verified)', 'Standards §4, Agent §5.'),
    ('meta: schematron-ruleset', '(none)', '<meta name="schematron-ruleset">I-Code</meta>', 'MUST BE FIRST meta tag. Values: I-Code | Custom State | Custom Local | Commentary | Standards | Resource.', 'Implemented (verified)', 'Standards §4, Agent §5.2.'),
    ('meta: title', '<head><title>…</title></head>', '<meta name="title">…</meta>', 'From source XML 1.0 ONLY. Never from Excel/Jira.', 'Implemented (verified)', 'Standards §4, Agent §5.1.'),
    ('meta: edition', '(derived from source)', '<meta name="edition">2021 Edition</meta>', 'From source XML 1.0 only.', 'Implemented (verified)', 'Standards §4, Agent §5.1.'),
    ('meta: parent-document', '(derived)', '<meta name="parent-document">{ABBREV}{YEAR}V1.0</meta>', 'Always V1.0 regardless of current version.', 'Implemented (verified)', 'Standards §4, Agent §5.1.'),
    ('meta: publication-id', '(derived)', '<meta name="publication-id">{PUB_ID}</meta>', 'Current file version ID.', 'Implemented (verified)', 'Standards §4, Agent §5.1.'),
    ('meta: publication-abbrev', '(derived)', '<meta name="publication-abbrev">IMC</meta>', 'Publication abbreviation.', 'Implemented (verified)', 'Standards §4, Agent §5.1.'),
    ('meta: year', '(derived)', '<meta name="year">2021</meta>', 'From source.', 'Implemented (verified)', 'Standards §4, Agent §5.1.'),
    ('meta: version', '(derived)', '<meta name="version">Version 1.0</meta>', None, 'Implemented (verified)', 'Agent §5.1.'),
    ('meta: output-type', '(none)', '<meta name="output-type">DCP/Evolve</meta>', 'Optional.', 'Implemented (verified)', 'Agent §3.'),
    ('meta: origin', '(none)', '<meta name="origin">[VENDOR NAME]</meta>', None, 'Implemented (verified)', 'Standards §4, Agent §5.1.'),
    ('meta: date-origin', '(none)', '<meta name="date-origin">YYYY-MM-DD</meta>', 'Date XML was composed.', 'Implemented (verified)', 'Standards §4, Agent §5.1.'),
    ('meta: modified-by', '(none)', '<meta name="modified-by">ICC</meta>', 'Optional. Added on subsequent updates.', 'Implemented', 'Agent §3.'),
    ('meta: date-updated', '(none)', '<meta name="date-updated">YYYY-MM-DD</meta>', 'Optional. Date of last update.', 'Implemented', 'Agent §3.'),
    ('Volume titlegroup', '(title from <head>)', '<titlegroup><title>{PUB_TITLE}</title></titlegroup>', 'From source XML 1.0 ONLY. Never from Jira/Excel.', 'Implemented (verified)', 'Standards §4, Agent §3.'),
    ('Frontmatter'),
    ('Frontmatter wrapper', '<body> (before chapters)', '<frontmatter>', 'Contains copyright-page and frontmatter sections.', 'Implemented (verified)', 'Agent §3, §7.'),
    ('TOC (Table of Contents)', '<nav class="table_of_contents">…</nav>', '(DISCARD ENTIRELY)', 'TOC is auto-generated in XML 2.0 downstream.', 'Implemented (verified)', 'Standards §5, Agent §7.1.'),
    ('Copyright page', '(copyright section content)', '<copyright-page>…</copyright-page>', 'Inside <frontmatter>.', 'Implemented (verified)', 'Standards §5, Agent §7.2.'),
    ('ISBN element', '(text within copyright section)', '<isbn role="soft-cover|loose-leaf|pdf-download">…</isbn>', 'Role restricted to 3 values. Multiple ISBNs allowed.', 'Partial', 'Standards §5, Agent §7.2.'),
    ('Legal notice', '<p class="rights_statement_ICC">', '<legalnotice><p role="rights-icc">…</p></legalnotice>', None, 'Implemented (verified)', 'Standards §5, Agent §7.2.'),
    ('Frontmatter sections', '<section class="preface">', '<section disp-level="1|2">…<body>…</body></section>', 'ALL CAPS title → disp-level="1"; Title Case → disp-level="2". DO NOT change title casing.', 'Implemented (verified)', 'Standards §5, Agent §7.3.'),
    ('Frontmatter section unwrap', '<section> with no label/number/title and no nested children', '(UNWRAP — merge into parent)', 'Merge content into preceding section or parent body.', 'Implemented (verified)', 'Standards §5, Agent §7.4.'),
    ('frontmattercontent → preface', '<section class="frontmattercontent"> or epub:type="preface"', '<section disp-level="…"> inside <frontmatter>', 'Stay inside <frontmatter>. Do NOT promote to <level-1>.', 'Implemented (verified)', 'Session 38.'),
    ('Frontmatter routing (Pattern A)', 'SINGLE <section class="frontmatter"> at volume level', 'Use _process_frontmatter (Pattern A)', 'Most files use this pattern.', 'Implemented (verified)', 'KB §8.'),
    ('Frontmatter routing (Pattern B)', 'MULTIPLE sibling <section class="frontmatter"> (IBC pattern)', 'Use _process_frontmatter_flat (Pattern B)', 'IBC and similar files.', 'Implemented (verified)', 'KB §8 / Session 33.'),
    ('Main Body Structure'),
    ('Body wrapper', '<body> (implicit)', '<body>', 'Required child of <volume>, wraps all chapters.', 'Implemented (verified)', 'Agent §3.'),
    ('Chapter', '<section class="chapter" epub:type="chapter">', '<level-1 role="chapter" id="…_Ch{NN}">', 'Top-level body division.', 'Implemented (verified)', 'Standards §6, Agent §6.2.'),
    ('Section level 1', '<section class="level1">', '<level-2 role="legis-section">', 'First section level — role="legis-section" required. Can be on any level.', 'Implemented (verified)', 'Standards §6, Agent §6.2.'),
    ('Section level 2', '<section class="level2">', '<level-3>', 'Subsection — NO role attribute.', 'Implemented (verified)', 'Standards §6, Agent §6.2.'),
    ('Section level 3', '<section class="level3">', '<level-4>', 'Subsection — NO role attribute.', 'Implemented (verified)', 'Standards §6.'),
    ('Section level 4', '<section class="level4">', '<level-5>', 'Subsection — NO role attribute. Max level-7 cap.', 'Implemented (verified)', 'Standards §6.'),
    ('Improperly nested levels', 'h1→h2→h1→h2 (restart)', 'level-1→level-2→level-3→level-4 (sequential)', 'NEVER restart level numbering.', 'Implemented (verified)', 'Standards §6, Agent §6.2.'),
    ('Part (sibling of Chapter)', '<section class="part">', '<level-1 role="part" tocautoadd="yes">', 'Same level as sibling chapters.', 'Implemented (verified)', 'Standards §6, Agent §6.3.'),
    ('Part I/II in Chapter 1 (I-Code)', 'Chapter 1 > Part I > Section', 'level-1 → level-2 → level-3', 'DROP Part as structural level. No longer supported.', 'Implemented (verified)', 'Standards §6, Agent §6.3.'),
    ('Part (descendant, sub-part)', 'Part nested below chapter (not Ch1)', '<level-N role="part">', 'Retain and assign corresponding numbered level.', 'Implemented', 'Agent §6.3.'),
    ('Appendix', '<section class="appendix">', '<appendix>', 'Use <appendix> element — NOT a level with role="appendix".', 'Implemented (verified)', 'Standards §6, Agent §6.2.'),
    ('Empty / no-title level', '<section> with empty titlegroup', '(UNWRAP)', 'Merge content into parent body. Subsequent levels renumber.', 'Implemented (verified)', 'Standards §6, Agent §6.2.'),
    ('Buried title/number in <emphasis>', 'Section with no title but <emphasis> at body start', 'Extract <number>/<title> into <titlegroup>', 'Number may contain xref to avoid breaking it.', 'Partial', 'Standards §19b, Agent §19.1.'),
    ('tocautoadd attribute', '(none)', 'tocautoadd="yes"', 'Force inclusion in auto-generated TOC. Used on parts, some levels.', 'Implemented', 'Standards §6.'),
    ('indexnum attribute', '(none)', 'indexnum="Ch 1"', 'Index numbering attribute on levels where applicable.', 'Implemented', 'Standards §6.'),
    ('Titlegroup Construction'),
    ('Header/heading wrapper', '<header><h1 class="chapter">…</h1></header>', '<titlegroup>…</titlegroup>', 'Every structural element with a title uses <titlegroup>.', 'Implemented (verified)', 'Standards §7, Agent §6.4.'),
    ('Label extraction', '<span class="label">CHAPTER</span>', '<label>CHAPTER</label>', 'Preserve source casing exactly.', 'Implemented (verified)', 'Standards §7, Agent §6.4.'),
    ('Number extraction', '<span class="section_number|chapter_number">', '<number>…</number>', 'From epub:type="ordinal" or class="section_number".', 'Implemented (verified)', 'Standards §7, Agent §6.4.'),
    ('Title extraction', '<span class="chapter_title|level2_title">', '<title>…</title>', 'From epub:type="title" or class pattern. NEVER change casing.', 'Implemented (verified)', 'Standards §7, Agent §6.4.'),
    ('Committee designation', '<span class="label">[CE]</span>', '<committee-desig>[CE]</committee-desig>', 'Bracketed committee codes extracted from heading.', 'Partial', 'Standards §7, Agent §6.4.'),
    ('Correlated content', 'Dual-numbered: "412.3.6 [F] TABLE 412.3.6"', '<number>412.3.6</number><correlated>[F] TABLE 412.3.6</correlated>', 'First number in <number>, remainder in <correlated>.', 'Implemented (verified)', 'Standards §7, Agent §6.5.'),
    ('<br> in title', '<br> inside Gen 1 heading', '(STRIP)', 'Never use <br> inside <title>. Strip them.', 'Implemented (verified)', 'Standards §7, Agent §6.4.'),
    ('<body> after titlegroup', '(implicit)', '<body>…</body>', 'REQUIRED after every <titlegroup> in levels, sections, etc.', 'Implemented (verified)', 'Standards §6, Agent §6.2.'),
    ('Tables'),
    ('Formal table (numbered)', '<table class="code"> with number', '<table role="code" frame="all" id="…_Tbl{N}">', 'Has number → <table>. role="code" required.', 'Implemented (verified)', 'Standards §8, Agent §8.1.'),
    ('Informal table (no number)', '<table> without number', '<informal-table>', 'No number → <informal-table>. MAY have role="code".', 'Implemented (verified)', 'Standards §8, Agent §8.1.'),
    ('Table → CALS: <tr>', '<tr>', '<row>', None, 'Implemented (verified)', 'Agent §8.2.'),
    ('Table → CALS: <td>/<th>', '<td>/<th>', '<entry>', None, 'Implemented (verified)', 'Agent §8.2.'),
    ('Table → CALS: <thead>/<tbody>', '<thead>/<tbody>', '<thead>/<tbody> (retained)', None, 'Implemented (verified)', 'Agent §8.2.'),
    ('Table → CALS: tgroup + colspec', '(none)', '<tgroup cols="N"><colspec colname="col1"/>…</tgroup>', 'Count columns → set cols="N". Generate colspec per column.', 'Implemented (verified)', 'Agent §8.2.'),
    ('Table entry align', 'class="center|left|right" or align=""', 'align="center|left|right"', 'Priority: explicit align > class > default "left".', 'Implemented (verified)', 'Standards §8, Agent §8.3.'),
    ('Table entry valign', '(none)', 'valign="middle"', 'ALL entries get valign="middle".', 'Implemented (verified)', 'Agent §8.3.'),
    ('Table entry style (shading)', 'style="…" on <td>', 'style="…" on <entry>', 'Persist shading/style attributes to result.', 'Implemented (verified)', 'Standards §8, Agent §8.3.'),
    ('Table marked as figure in Gen 1', '<figure> containing <figcaption class="table_number"> + <table>', '<table role="code"> with id prefix changed from Fig→Tbl, CommFig→Com_Tbl', 'Detect by figcaption class. Replace outer <figure> with <table>.', 'Implemented (verified)', 'Standards §8, Agent §8.4.'),
    ('Table titlegroup', '<figcaption><p class="table_number">…</p><p class="table_title">…</p></figcaption>', '<titlegroup><label>TABLE</label><number>…</number><title>…</title></titlegroup>', 'Label/title casing follows source. Do NOT change casing (BC01.03).', 'Implemented (verified)', 'Standards §8, Agent §8.5.'),
    ('Table notes', '(notes below table)', '<table-notes><table-note>…</table-note></table-notes>', 'Only ONE <table-note> under <table-notes>. Do NOT separate list into another table-note.', 'Implemented (verified)', 'Standards §11, Agent §11.3.'),
    ('Cell <br/> to <p>', '<br/> inside <td>', 'Split into multiple <p> inside <entry>', None, 'Implemented (verified)', 'Session 37.'),
    ('Colspan/rowspan', 'colspan="N" / rowspan="N" on <td>/<th>', 'namest/nameend or morerows on <entry>', 'Convert HTML spanning to CALS spanning attributes.', 'Implemented', 'Agent §8.2.'),
    ('Figures & Images'),
    ('Formal figure (numbered)', '<figure class="figure" id="…"><figcaption>…</figcaption><img>…</img></figure>', '<figure id="…"><titlegroup>…</titlegroup><mediaobject><img …/></mediaobject></figure>', 'Has number → <figure>. figcaption → titlegroup.', 'Implemented (verified)', 'Standards §9, Agent §9.1.'),
    ('Informal figure (no number)', '<figure> with no number/special content', '<informal-figure>', 'No number and no special content → <informal-figure>.', 'Implemented (verified)', 'Standards §9, Agent §9.1.'),
    ('Figure with notes but no number', '<figure> with figure-notes but no number', '<figure><titlegroup><label>FIGURE</label><number>{ancestor level number}</number>…</titlegroup>', 'Use closest ancestor level number. Multiple in same level → append position: 123.4.5(3).', 'Pending', 'Standards §9, Agent §9.1.'),
    ('Figure titlegroup', '<figcaption><p class="figure_number">…</p><p class="figure_title">…</p></figcaption>', '<titlegroup><label>FIGURE</label><number>…</number><title>…</title></titlegroup>', 'Label/title casing follows source (BC01.03).', 'Implemented (verified)', 'Standards §9, Agent §9.4.'),
    ('<img> attributes', '<img src="Images/…" alt="…"/>', '<img mime-type="image/jpg|png|svg+xml" src="Images/…" rendition="parent-image" alt="…"/>', 'mime-type + rendition="parent-image" required. .jpg→image/jpg, .png→image/png, .svg→image/svg+xml.', 'Implemented (verified)', 'Standards §9, Agent §9.2.'),
    ('<img> → <mediaobject> wrap', '<img src="…"/> (direct)', '<mediaobject><img …/></mediaobject>', 'All images wrapped in <mediaobject>.', 'Implemented (verified)', 'Standards §9, Agent §9.2.'),
    ('Image folder rule', 'Images/ in source', 'Images/ in output', 'Only referenced images in folder. Filenames match figure id + extension.', 'Implemented (verified)', 'Standards §9, Agent §9.3.'),
    ('Missing image', '(file referenced but absent)', '(ESCALATE TO ICC)', 'Do not create substitutes or edit images.', 'N/A', 'Escalation Matrix.'),
    ('Figure notes', '(notes below figure)', '<figure-notes>…</figure-notes>', None, 'Implemented', 'Standards §9.'),
    ('Equations'),
    ('<where-list>', None, '<where-list>', 'Wrapper for equation variable definitions.', 'Implemented (verified)', 'Agent §10.3 / Standards §10'),
    ('<var-def>', None, '<var-def><p>where:</p></var-def>', 'Holds the introductory "where:" label.', 'Implemented (verified)', 'Agent §10.3 / Standards §10'),
    ('<var-entries>', None, '<var-entries>', 'Container for all variable definition entries.', 'Implemented (verified)', 'Agent §10.3 / Standards §10'),
    ('<var-entry>', None, '<var-entry>', 'A single variable definition entry.', 'Implemented (verified)', 'Agent §10.3 / Standards §10'),
    ('<varname>', None, '<varname>', 'The name/symbol of the variable (e.g. <emphasis>R</emphasis> =).', 'Implemented (verified)', 'Agent §10.3 / Standards §10'),
    ('<vardesc>', None, '<vardesc>', 'The description of the variable.', 'Implemented (verified)', 'Agent §10.3 / Standards §10'),
    ('<mediaobject-group>', None, '<mediaobject-group>', 'Wrapper for one or more equation images.', 'Implemented (verified)', 'Agent §10.3 / Standards §10'),
    ('<mediaobject>', None, '<mediaobject>', 'Wrapper for a single image (img).', 'Implemented (verified)', 'Agent §9.2 / Standards §9'),
    ('Formal equation (numbered)', '<figure class="equation"> or equation content with number', '<equation id="…"><label>Equation</label><number>…</number><mediaobject-group>…</mediaobject-group></equation>', 'Has number/label → <equation>. Label casing follows source (BC01.03).', 'Implemented (verified)', 'Standards §10, Agent §10.1.'),
    ('Informal equation (no number)', 'Equation content without number/label', '<informal-equation><mediaobject-group>…</mediaobject-group></informal-equation>', 'No number, no label, block context → <informal-equation>. No id.', 'Implemented (verified)', 'Standards §10, Agent §10.1.'),
    ('Inline equation', 'Equation within running text/table cell', '<inline-equation><mediaobject><img …/></mediaobject></inline-equation>', 'No titlegroup, no where-list, no id.', 'Implemented (verified)', 'Standards §10, Agent §10.1.'),
    ('MathML policy', 'MathML in source', '(DISCARD — use image file)', 'ABSOLUTE RULE: Never create MathML. Image+MathML→image. MathML-only→ESCALATE.', 'Implemented (verified)', 'Standards §10, Agent §10.2.'),
    ('Where-list', '(variable definitions after equation)', '<where-list><var-def><p>where:</p></var-def><var-entries><var-entry>…</var-entry></var-entries></where-list>', '<var-def> REQUIRED before <var-entries>.', 'Implemented (verified)', 'Standards §10, Agent §10.3.'),
    ('Equation with no number/label', 'Equation missing number', 'Use nearest ancestor level number, or convert to <informal-equation>', 'Step 1: ancestor number. Step 2: if unavailable → informal, drop id.', 'Partial', 'Standards §10, Agent §10.4.'),
    ('Stacked equations', 'Multiple formal equations under one number', 'Single <equation> with multiple <mediaobject> in <mediaobject-group>', 'Share same <label> and <number>.', 'Implemented (verified)', 'Standards §10, Agent §10.5.'),
    ('Fractions in running text', '(fraction text)', '<no-break>1 1/2</no-break>', 'New conversions: <no-break>. In-flight: &#160;. NEVER use <sup>/<sub> for fractions.', 'Implemented', 'Standards §10, Agent §10.7.'),
    ('Lists'),
    ('Ordered list', '<ol>…</ol>', '<ol type="custom">…</ol>', 'ALL <ol> use type="custom". Every <li> must begin with <label>.', 'Implemented (verified)', 'Standards §11, Agent §11.1.'),
    ('Ordered list item', '<li><span class="label">1.</span>…</li>', '<li><label>1.</label><p>…</p></li>', 'Label carries explicit position. All <li>s under one <ol>.', 'Implemented (verified)', 'Standards §11, Agent §11.1.'),
    ('Unordered list (bullet)', '<ul> with <span class="label">•</span>', '<ul type="custom"><li><label>•</label>…</li></ul>', 'Type determined by CHILD content, not parent class.', 'Implemented (verified)', 'Standards §11, Agent §11.2.'),
    ('Unordered list (custom marker)', '<ul> with <span class="label">[X]</span>', '<ul type="custom"><li><label>[X]</label>…</li></ul>', None, 'Implemented (verified)', 'Standards §11, Agent §11.2.'),
    ('Unordered list (no marker)', '<ul> with no <span> or no class="label"', '<ul type="none">', None, 'Implemented (verified)', 'Standards §11, Agent §11.2.'),
    ('Unordered list (default)', '<ul> (default)', '<ul type="disc">', 'Default when no other condition matches.', 'Implemented (verified)', 'Standards §11, Agent §11.2.'),
    ('class="no_mark" handling', '<ol class="no_mark"> or <ul class="no_mark">', '(class NOT carried to Gen 2)', 'Determine type from child content. no_mark is a Gen 1 class.', 'Implemented (verified)', 'Standards §11, Agent §11.2.'),
    ('Lists in table notes', '(list inside table notes)', 'Keep within single <table-note>', 'Do NOT create separate <table-note> for list.', 'Implemented (verified)', 'Standards §11, Agent §11.3.'),
    ('Inline Elements'),
    ('Italic / emphasis', '<span class="italic">', '<emphasis>', None, 'Implemented (verified)', 'Standards §12, Agent §12.1.'),
    ('Bold emphasis', '<span class="bold">', '<emphasis type="bold">', None, 'Implemented (verified)', 'Standards §12, Agent §12.1.'),
    ('Keyterm / formal usage', '<span class="formal_usage">', '<phrase role="keyterm">', None, 'Implemented (verified)', 'Standards §12, Agent §12.1.'),
    ('Committee designation (inline)', '<span class="label">[BG]</span> (committee code)', '<committee-desig>[BG]</committee-desig>', 'Bracketed committee codes.', 'Implemented (verified)', 'Standards §12, Agent §12.1.'),
    ('Superscript', '<sup>', '<sup> (retained)', None, 'Implemented (verified)', 'Standards §12, Agent §12.1.'),
    ('Subscript', '<sub>', '<sub> (retained)', None, 'Implemented (verified)', 'Standards §12, Agent §12.1.'),
    ('No-break', '(none in Gen 1)', '<no-break>', 'New element for fractions in running text.', 'Implemented', 'Standards §12, Agent §10.7.'),
    ('Aside / footnote', '<aside class="footnote" epub:type="footnote"><p><span class="footnote_number">*</span>Text</p></aside>', '<aside>*Text</aside>', 'Strip class/epub:type/id. Drop <p> wrapper and <span>. Keep footnote symbol as plain text.', 'Implemented (verified)', 'Standards §12, Agent §12.1.'),
    ('Cross-References & Links'),
    ('Internal cross-reference', '<a class="section_reference" href="#id">', '<xref rid="{V_NOTATION_ID}">', 'rid MUST correspond to existing id. rid uses V-notation. rid NOT refreshed by Content Hub.', 'Implemented (verified)', 'Standards §13, Agent §12.4.'),
    ('xref role hint', '(none in Gen 1)', '<xref role="section-reference|table-reference|…">', 'Optional role values recognised by Schematron.', 'Pending', 'Standards §13.'),
    ('External URL', '<a href="http(s)://…">', '<url href="…">', 'ICCsafe.org links must be live.', 'Implemented (verified)', 'Standards §13, Agent §12.2.'),
    ('Email link', '<a href="mailto:…">', '<url href="mailto:…">', None, 'Implemented (verified)', 'Standards §13, Agent §12.2.'),
    ('ICC publication reference', '<span class="iccpub"> | <a class="book_reference iccpub">', '<ICC-publication-ref publication-id="…" internal-id="…">', 'Extract pub abbrev from href, convert P→V notation. internal-id for section links.', 'Partial', 'Standards §13, Agent §12.3.'),
    ('Non-ICC publication reference', '<span class="non_iccpub">', '<publication-ref> (no attributes)', 'Different element from <ICC-publication-ref>.', 'Implemented (verified)', 'Standards §13, Agent §12.1.'),
    ('Referenced-standard anchor', '<a class="section_reference_standard" href="#…">', '<url href="#…">', 'Overrides default xref for non-host promulgator Ch.9 listings.', 'Implemented (verified)', 'KB §15 Step 2a.'),
    ('Cross-publication anchor', '<a href="#OTHERPUB_…"> (target prefix differs)', '<url href="#OTHERPUB_…V1.0_…">', '_is_external_pub_ref comparison.', 'Implemented (verified)', 'KB §15 Step 2b.'),
    ('Definitions'),
    ('<def-list>', None, '<def-list>', 'Wrapper element for definition lists.', 'Implemented (verified)', 'Agent §18 / Standards §18'),
    ('<def-item>', '<p class="main_term">', '<def-item id="...">', 'Represents a single term and definition item. Takes a unique ID.', 'Implemented (verified)', 'Agent §18 / Standards §18'),
    ('<term>', '<span class="term">', '<term>', 'Contains the term being defined. Casing follows source.', 'Implemented (verified)', 'Agent §18 / Standards §18'),
    ('<def>', '<span class="definition">', '<def><p>…</p></def>', 'Contains the definition paragraphs. Wrapped in <p>.', 'Implemented (verified)', 'Agent §18 / Standards §18'),
    ('Term group', '<div class="term_group">', '<def-list>', 'Holds one or more <def-item>.', 'Implemented (verified)', 'Standards §19, Agent §18.'),
    ('Main term & definition', '<p class="main_term"><span class="term">TERM.</span><span class="definition">…</span></p>', '<def-item id="…"><term>TERM.</term><def><p>…</p></def></def-item>', 'Italics in term preserved as <emphasis>.', 'Implemented (verified)', 'Standards §19, Agent §18.'),
    ('Committee desig on def-item', '<span class="label">[BG]</span> at start of main_term', '<committee-desig>[BG]</committee-desig> child of <def-item>', None, 'Pending', 'Agent §18, §14.3.'),
    ('Empty <term/> recovery', '<def-item id="…DefROOF_RECOVER"> with empty term', '<term><delete role="deletion-marker" …>ROOF RECOVER</delete></term><def><p/></def>', 'Extract term text from id suffix after "Def".', 'Pending', 'Standards §19b, Agent §18.1.'),
    ('Commentary on def-item', '(commentary block following definition)', '<commentary> placed after </def> and before </def-item>', 'Group-level commentary may appear between def-items.', 'Pending', 'Standards §15, Agent §14.3.'),
    ('Commentary'),
    ('Standard commentary (inline)', '<div class="commentary"> after code content within section', '<commentary id="…_ComSec{N}"> child of the numbered level', 'Position decides element type. After code → <commentary>.', 'Partial', 'Standards §15, Agent §14.'),
    ('Prefatory commentary', '<div class="commentary"> at start of chapter, before sections', '<prefatory-commentary id="…_ComGENERALCOMMENTS"><titlegroup>…</titlegroup>…</prefatory-commentary>', 'Has own titlegroup. Placed before <body> in level-1.', 'Pending', 'Standards §15, Agent §14.1.'),
    ('Closing commentary', '<div class="commentary"> after all child sections', '<closing-commentary id="…_Com">', 'Last child of parent level. Often contains <bibliography>.', 'Pending', 'Standards §15, Agent §14.1.'),
    ('Figure commentary', '<div class="commentary"> wrapping a commentary-specific figure', '<figure-commentary>', None, 'Pending', 'Standards §15, Agent §14.1.'),
    ('Table commentary', '<div class="commentary"> wrapping a commentary-specific table', '<table-commentary>', None, 'Pending', 'Standards §15, Agent §14.1.'),
    ('Bibliography (closing commentary)', '(bibliography section at end of chapter)', '<closing-commentary><bibliography><titlegroup><title>Bibliography</title></titlegroup>…</bibliography></closing-commentary>', None, 'Pending', 'Agent §14.1.'),
    ('Change Tracking'),
    ('Insert (inline)', '<ins data-changed="changed_levelN">', '<insert data-changed="changed_levelN" data-changed-in="{PUB_ID}">', 'Never merge adjacent <insert>. data-changed-in P→V.', 'Implemented (verified)', 'Standards §14, Agent §13.2.'),
    ('class="changed_ICC" handling', '<section data-changed="…"><h1><span class="bold"><ins>TEXT</ins></span></h1></section>', 'Each non-whitespace text node descendant → individual <insert>', 'Each <mediaobject> descendant → wrap with <block-insert>.', 'Implemented (verified)', 'Standards §14, Agent §13.2.'),
    ('Block insert (figure/equation)', 'data-changed on <figure>/<section> wrapping media', '<block-insert data-changed=… data-changed-in=…> wraps <mediaobject>', 'Only inside equation/figure elements.', 'Pending', 'Standards §14, Agent §13.6.'),
    ('Delete (inline — 5 classes)', '<span class="deletion_marker|deletion_marker_paragraph|deletion_marker_nonICC|deletion_marker_nonICC_{locale}|deletion_marker_nonICC_para">', '<p><delete role="deletion-marker" data-changed="…" data-changed-in="…"/></p>', 'All 5 Gen 1 classes → same output. Both attrs required.', 'Implemented (verified)', 'Standards §14, Agent §13.3.'),
    ('Block delete (figure/equation)', '<del> wrapping <figure>/<equation>', '<block-delete data-changed=… data-changed-in=…> wraps <mediaobject>', None, 'Pending', 'Standards §14, Agent §13.6.'),
    ('I-Code deletion (DROP)', '<del> or class="deleted_ICC" inside any I-Code', '(REMOVE ENTIRELY — do not convert)', 'I-Codes ONLY. Other publication types convert normally.', 'Pending', 'Standards §14, Agent §13.4.'),
    ('Changed level values', 'data-changed="changed_level0|1|2"', 'data-changed="changed_level0|1|2"', '0=I-Code/Standard (blue) · 1=Custom State (red) · 2=Custom Local (fuchsia).', 'Implemented (verified)', 'Standards §14, Agent §13.1.'),
    ('data-changed-in scope', '(on <ins>)', 'data-changed-in on <insert> and <block-insert> only', 'On deletion markers it indicates the publication in which deletion occurred.', 'Implemented', 'Standards §14, Agent §13.5.'),
    ('Relocated Content'),
    ('Relocated origin marker', '<a class="relocated_to" href="#…_Relocated_From" id="…_Relocated_To">', '<relocated-to rid="{NEW_LOCATION_ID}" id="{ORIG_ID}_original">', 'id REQUIRED. rid points to new location.', 'Pending', 'Standards §16, Agent §16.1.'),
    ('Relocated destination marker', '<a class="new_location" href="#…_Relocated_To" id="…_Relocated_From">', '<relocated-from rid="{ORIG_ID}_original">', 'NO id. Placed inside level, after opening tag, before <titlegroup>.', 'Pending', 'Standards §16, Agent §16.1.'),
    ('Broken relocated pair (no link info)', 'Missing rid/id between pair', 'id="{PUB_ID}_relocated-to-{N}" (running counter), rid="{PUB_ID}"', 'Monotonic fallback IDs. Never create content to force linking.', 'Pending', 'Standards §16, Agent §16.3.'),
    ('section-number-type="relocated"', 'section-number-type="relocated" attribute in Gen 1', '(IGNORE — does NOT trigger relocated markup)', None, 'Pending', 'Standards §16, Agent §16.4.'),
    ('Relocated in def-item context', 'Relocated pairs within definition lists', 'Same rules — <def-item> acts as numbered level', None, 'Pending', 'Agent §16.3.'),
    ('User Notes / Objectives'),
    ('User notes block', '<aside class="user_note"> or div.user_note', '<objectives><titlegroup><title>User notes:</title></titlegroup><body><note>…</note></body></objectives>', 'Each subsection gets its own <note> with <titlegroup>. Chapter refs use <xref>.', 'Pending', 'Standards §15a, Agent §15.'),
    ('User note: About this chapter', '(subsection text)', '<note><titlegroup><title>About this chapter:</title></titlegroup><p><emphasis>…</emphasis></p></note>', None, 'Pending', 'Standards §15a.'),
    ('User note: Code development', '(subsection text)', '<note><titlegroup><title>Code development reminder:</title></titlegroup>…</note>', None, 'Pending', 'Standards §15a.'),
    ('User note: QR Code Use', '(subsection text)', '<note><titlegroup><title>QR Code Use:</title></titlegroup>…</note>', None, 'Pending', 'Standards §15a.'),
    ('Promulgators & Referenced Standards'),
    ('Promulgator section', '<section class="promulgator">', '<promulgator><acronym/><address>…</address><references>…</references></promulgator>', 'Session 38 (IGCC Ch11 — 66 verified).', 'Implemented (verified)', 'Session 38.'),
    ('Promulgator acronym (with URL)', '<p class="promulgator_acronym"> or <a> inside', '<acronym><url href="http://…">ACR</url></acronym>', None, 'Implemented (verified)', 'Session 38.'),
    ('Promulgator contact info', '(address fields in source)', '<address><orgname/><street/><city/><state/><postalcode/></address>', None, 'Implemented (verified)', 'Session 38.'),
    ('Reference standard entry', '<div class="referenced_standards"> + <p class="reference_standard">', '<ref id="…"><titlegroup><label/><title/></titlegroup><nav-pointer-group>…</nav-pointer-group></ref>', '218 refs verified in IGCC.', 'Implemented (verified)', 'Session 38.'),
    ('Ch.9 promulgator (legacy pattern)', '<section class="level1" id="…_PromORGNAME">', '<level-2 role="legis-section"> with intentionally empty <title/>', 'Empty title is correct per established pattern.', 'Implemented (verified)', 'KB §5, §12b.'),
    ('Empty <ref> handling', 'Single <ref> empty', 'DROP entire <references>', 'Mixed populated + empty: mark empty with <delete role="deletion-marker">.', 'Pending', 'Standards §19b, Agent §19.3.'),
    ('Backmatter'),
    ('<index-entry>', None, '<index-entry>', 'Wrapper for primary, secondary, and tertiary index entries.', 'Implemented (verified)', 'Agent §17.3 / Standards §17'),
    ('<primaryie>', None, '<primaryie id="...">', 'Primary index entry. Requires unique ID.', 'Implemented (verified)', 'Agent §17.3 / Standards §17'),
    ('<secondaryie>', None, '<secondaryie>', 'Secondary index entry. No ID.', 'Implemented (verified)', 'Agent §17.3 / Standards §17'),
    ('<tertiaryie>', None, '<tertiaryie>', 'Tertiary index entry. No ID.', 'Implemented (verified)', 'Agent §17.3 / Standards §17'),
    ('<nav-pointer>', None, '<nav-pointer rid="...">', 'Pointer to referenced sections. rid from source (omit if absent).', 'Implemented (verified)', 'Agent §17.3 / Standards §17'),
    ('Backmatter wrapper', '(end-of-book sections)', '<backmatter>', 'Contains errata, index, references.', 'Implemented (verified)', 'Agent §3.'),
    ('Editorial changes / Errata', '<section class="editorial_changes" epub:type="editorial_changes">', '<level-1 role="errata" id="…_ContentUpdates">', 'Each update entry in own <p>. Title casing follows source.', 'Implemented (verified)', 'Standards §18, Agent §17.1.'),
    ('History element (errata context)', '(changelog URL text)', '<history>…<url href="https://www.iccsafe.org/contentupdates/">…</url></history>', 'Used inside errata to wrap update history URL.', 'Pending', 'Standards §18, Agent §17.2.'),
    ('History element (appendix adoption)', '(adoption notice text)', '<history>The provisions contained in this appendix…</history>', 'Used inside appendices to wrap adoption text.', 'Pending', 'Standards §18, Agent §17.2.'),
    ('Index', '(index section)', '<index><titlegroup><title>INDEX</title></titlegroup><index-entry>…</index-entry></index>', 'Title casing follows source.', 'Implemented (verified)', 'Standards §17, Agent §17.3.'),
    ('Index reference anchor', '<a class="index_ref">', '<index-entry><primaryie><secondaryie><tertiaryie>…</tertiaryie></secondaryie></primaryie></index-entry>', 'Convert index reference anchors into semantic index entry hierarchy.', 'Implemented (verified)', 'HTML Master Map; Agent §17.3.'),
    ('Primary index entry', '(primary entry)', '<primaryie id="…"><term>…</term><nav-pointer-group>…</nav-pointer-group></primaryie>', 'Takes id. nav-pointer rid from source (omit if absent).', 'Implemented (verified)', 'Standards §17, Agent §17.3.'),
    ('Secondary index entry', '(secondary entry)', '<secondaryie><term>…</term>…</secondaryie>', 'NO id. Same nav-pointer rules.', 'Implemented (verified)', 'Standards §17, Agent §17.3.'),
    ('Tertiary index entry', '(tertiary entry)', '<tertiaryie><term>…</term></tertiaryie>', 'NO id.', 'Implemented (verified)', 'Standards §17, Agent §17.3.'),
    ('Nav-pointer', '(link in index entry)', '<nav-pointer rid="…">808</nav-pointer>', 'rid from source. Omit rid if not present. Convert P→V notation.', 'Implemented (verified)', 'Standards §17, Agent §17.3.'),
    ('Misc Structural'),
    ('Exception block', '<div class="exception">', '<exception>', 'Session 38 — ~73 in IGCC2018P2.', 'Implemented (verified)', 'Session 38.'),
    ('References element', '(referenced-standards section)', '<references>…</references>', 'Contains <ref> entries under promulgator.', 'Implemented (verified)', 'Session 38.'),
    ('P-notation → V-notation in all IDs', 'IBC2024P1 → IBC2024V1.0', 'All id and rid attributes', 'P1→V1.0, P2→V2.0, etc. Critical for rid (not auto-refreshed).', 'Implemented (verified)', 'Standards §3, Agent §4.'),
    ('class attributes (global strip)', 'class="chapter|level1|code|…"', '(REMOVED)', 'All Gen 1 CSS class attributes stripped from output.', 'Implemented (verified)', 'Agent §6.1.'),
    ('<header> element', '<header>…</header>', '(REMOVED — content goes into titlegroup)', 'Gen 1 header wrapper not carried over.', 'Implemented (verified)', 'Agent §6.1.'),
    ('<h1>/<h2> headings', '<h1 class="chapter|level1…">…</h1>', '(REMOVED — content extracted into titlegroup children)', 'Heading elements replaced by titlegroup structure.', 'Implemented (verified)', 'Agent §6.4.'),
    ('<div> elements', '<div class="commentary|term_group|…">', 'Converted to semantic elements', 'All Gen 1 <div> replaced with semantic Gen 2 equivalents.', 'Implemented (verified)', 'Agent §6.1.'),
    ('<figcaption> element', '<figcaption>…</figcaption>', '(REMOVED — content goes into titlegroup)', 'figcaption content extracted into <label>/<number>/<title>.', 'Implemented (verified)', 'Agent §9.'),
    ('<span> elements (various)', '<span class="italic|bold|label|…">', 'Converted to semantic elements (<emphasis>, <label>, etc.)', 'All class-based spans replaced with semantic Gen 2 elements.', 'Implemented (verified)', 'Agent §12.1.'),
]

# 2. DOCUMENT SKELETON
SKELETON_HEADERS = ["Element Hierarchy", "Status", "Rule / Notes"]
SKELETON_ROWS = [
    ("== XML 2.0 Document Structure (Canonical Skeleton)",),
    ('<publication>', 'Required', 'Root element. Declares xmlns, schema-version, schematron-version, and xsi:schemaLocation.'),
    ('<volume>', 'Required', 'Represents a single volume in the publication. Container for metadata, frontmatter, body, and backmatter.'),
    ('<metadata>', 'Required', 'Metadata block. MUST be first child of <volume>.'),
    ('<meta name="schematron-ruleset">', 'Required', 'MUST be first meta tag. Allowed values: I-Code | Custom State | Custom Local | Commentary | Standards | Resource.'),
    ('<meta name="title">', 'Required', 'Title of publication. Verbatim from source.'),
    ('<meta name="edition">', 'Required', 'Edition of publication. Verbatim from source.'),
    ('<meta name="parent-document">', 'Required', 'Base version ID, format: [ABBREV][YEAR]V1.0.'),
    ('<meta name="publication-id">', 'Required', 'Current file version ID, format: [ABBREV][YEAR]V[CURRENT].'),
    ('<meta name="publication-abbrev">', 'Required', 'Abbreviation (e.g. IBC).'),
    ('<meta name="year">', 'Required', 'Publication year.'),
    ('<meta name="version">', 'Required', 'Version name (e.g. Version 1.0).'),
    ('<meta name="output-type">', 'Optional', 'DCP/Evolve.'),
    ('<meta name="origin">', 'Required', 'Vendor name.'),
    ('<meta name="date-origin">', 'Required', 'Compose date in YYYY-MM-DD.'),
    ('<meta name="modified-by">', 'Optional', 'Last update modifier.'),
    ('<meta name="date-updated">', 'Optional', 'Date of last update.'),
    ('<titlegroup>', 'Required', 'Volume title container.'),
    ('<title>', 'Required', 'Volume title text. Derived from source XML 1.0 only.'),
    ('<frontmatter>', 'Required', 'Wrapper for frontmatter content.'),
    ('<copyright-page>', 'Required', 'Copyright page.'),
    ('<isbn>', 'Required', 'At least one ISBN (role="soft-cover|loose-leaf|pdf-download").'),
    ('<legalnotice>', 'Required', 'Legal notice container.'),
    ('<p role="rights-icc">', 'Required', 'ALL RIGHTS RESERVED copyright notice.'),
    ('<section disp-level="1|2">', 'Conditional', 'Frontmatter section (preface, title page, etc.).'),
    ('<titlegroup>', 'Required', 'Section title (disp-level=1 if ALL CAPS; 2 if Title Case).'),
    ('<body>', 'Required', 'Section body content.'),
    ('<body>', 'Required', 'Main body wrapper. Contains chapters.'),
    ('<level-1 role="chapter|part">', 'Required per chapter', 'Top-level chapter level. Appendices use <appendix>.'),
    ('<titlegroup>', 'Required', 'Chapter titlegroup (label, number, committee-designation, title).'),
    ('<objectives>', 'Conditional', 'Objectives / User notes block.'),
    ('<titlegroup><title>', 'Required', 'Title of objectives block.'),
    ('<body>', 'Required', 'Objectives body.'),
    ('<note>', 'Required per note', 'Individually wrapped user note with its own titlegroup.'),
    ('<prefatory-commentary>', 'Conditional', 'Introductory commentary at start of chapter before body.'),
    ('<body>', 'Required', 'Main chapter level body. Contains legis sections.'),
    ('<level-2 role="legis-section">', 'Required', 'First section level. legis-section role required.'),
    ('<level-3> to <level-7>', 'Conditional', 'Subsection levels (no role attributes).'),
    ('<closing-commentary>', 'Conditional', 'Commentary at end of chapter.'),
    ('<backmatter>', 'Conditional', 'Backmatter wrapper.'),
    ('<appendix>', 'Conditional', 'Appendix level. Never level-N with role="appendix".'),
    ('<level-1 role="errata">', 'Conditional', 'Editorial changes / errata.'),
    ('<index>', 'Conditional', 'Index container. Shell only.'),
]

# 3. ATTRIBUTES & VALUES
ATTR_HEADERS = ["Attribute / Concept", "Allowed Values", "Where Used", "Rule"]
ATTR_ROWS = [
    ('Attribute / Concept', 'Allowed Values', 'Where Used', 'Rule'),
    ('Schema attributes on <publication>'),
    ('xmlns', 'https://schema.iccsafe.org/book/schema/1.0', '<publication>', 'Mandatory.'),
    ('xmlns:xsi', 'http://www.w3.org/2001/XMLSchema-instance', '<publication>', 'Mandatory.'),
    ('xmlns:m', 'http://www.w3.org/1998/Math/MathML', '<publication>', 'Include only when source already has MathML (which must be replaced by image; escalate if no image).'),
    ('schema-version', 'Current schema version on Content Hub (e.g. 1.29.04)', '<publication>', 'Must match Content Hub at upload time.'),
    ('schematron-version', 'BC-prefixed (e.g. BC01.00.07)', '<publication>', 'Back-conversion deliveries always use BC prefix.'),
    ('xsi:schemaLocation', 'https://schema.iccsafe.org/book/schema/1.0 …/icc-schema.xsd', '<publication>', 'Mandatory.'),
    ('Schematron ruleset values'),
    ('schematron-ruleset', 'I-Code', '<meta name="schematron-ruleset">', 'All I-Codes (IBC, IMC, IRC, IPC, IFGC, IWUIC, IPSDC, ISPSC, IFC, IgCC, IEBC, IECC, IPMC, IZC) + Spanish I-Codes.'),
    ('schematron-ruleset', 'Custom State', 'same', 'State codes + non-US country codes.'),
    ('schematron-ruleset', 'Custom Local', 'same', 'City codes.'),
    ('schematron-ruleset', 'Commentary', 'same', 'All Commentary publications.'),
    ('schematron-ruleset', 'Standards', 'same', 'All Standards.'),
    ('schematron-ruleset', 'Resource', 'same', 'All resource documents.'),
    ('ISBN role values'),
    ('role', 'soft-cover', '<isbn>', 'Printed soft-cover edition.'),
    ('role', 'loose-leaf', '<isbn>', 'Loose-leaf binding.'),
    ('role', 'pdf-download', '<isbn>', 'PDF download edition.'),
    ('Level role values'),
    ('role', 'chapter', '<level-1>', 'Required on top-level chapter levels.'),
    ('role', 'part', '<level-1>', 'Part-as-sibling-of-chapter; add tocautoadd="yes".'),
    ('role', 'legis-section', 'first section level (typically <level-2>)', 'Applies to the FIRST section level only; not on deeper subsections.'),
    ('role', 'errata', '<level-1> inside <backmatter>', 'Editorial-changes chapter.'),
    ('role', '(none)', '<level-3>…<level-7>', 'Deeper subsections carry no role.'),
    ('Frontmatter section disp-level'),
    ('disp-level', '1', '<section> inside <frontmatter>', 'Use when title is ALL CAPS.'),
    ('disp-level', '2', '<section> inside <frontmatter>', 'Use when title is Title Case. Do NOT change source casing.'),
    ('Image mime-type'),
    ('mime-type', 'image/jpg', '<img> for .jpg/.jpeg'),
    ('mime-type', 'image/png', '<img> for .png'),
    ('mime-type', 'image/svg+xml', '<img> for .svg'),
    ('rendition', 'parent-image', '<img>', 'Always.'),
    ('Cell attributes'),
    ('align', 'left | center | right', '<entry>', 'Priority: explicit align > class > default left.'),
    ('valign', 'middle', '<entry>', 'Always.'),
    ('Change tracking attributes'),
    ('data-changed', 'changed_level0', '<insert>/<delete>/<block-insert>/<block-delete>', 'I-Code / Standard (blue rendering).'),
    ('data-changed', 'changed_level1', 'same', 'Custom State (red rendering).'),
    ('data-changed', 'changed_level2', 'same', 'Custom Local (fuchsia rendering).'),
    ('data-changed-in', '[PUB-ID] in V notation', '<insert>/<block-insert>/<delete>/<block-delete>', 'Required on insert and block-insert (indicates publication of the change). Also required on delete and block-delete (indicates publication in which the deletion occurred). P→V conversion applied.'),
    ('role', 'deletion-marker', '<delete>', 'Always for inline/paragraph deletions.'),
    ('revision-by', 'ICC', '<delete>', 'Optional — flags ICC-originated deletion.'),
    ('ICC publication reference'),
    ('publication-id', '[ABBREV][YEAR]V[VERSION]', '<ICC-publication-ref>', 'Required.'),
    ('internal-id', '[PUB_ID]_…_Sec…', '<ICC-publication-ref>', 'Optional — when linking to a section inside another ICC publication.'),
    ('xref role hints'),
    ('role', 'section-reference | table-reference | figure-reference | equation-reference', '<xref>', 'Optional Schematron hint; not generated automatically today.'),
    ('Ordered list type'),
    ('type', 'custom', '<ol>', 'Always — every <li> has its own <label>.'),
    ('Unordered list type (derived from child content)'),
    ('type', 'custom', '<ul>', 'Child <li> contains <span class="label"> (bullet or [X]).'),
    ('type', 'none', '<ul>', 'Child <li> has no label span at all.'),
    ('type', 'disc', '<ul>', 'Default (everything else).'),
    ('Semantic backmatter / chapter intro'),
    ('(elements)', '<appendix>, <history>, <objectives>, <note>', 'backmatter / frontmatter / chapter intro', 'Use semantic elements — never role-attribute on <level-N>.'),
    ('modified-by', '[VENDOR] or "ICC"', '<meta name="modified-by">', 'Optional. Added on subsequent updates.'),
    ('date-updated', 'YYYY-MM-DD', '<meta name="date-updated">', 'Optional. Date of last update.'),
    ('internal-id', '{PUB_ID}_Ch{NN}_Sec{NNN}', '<ICC-publication-ref>', 'Links to specific section within another ICC publication.'),
    ('revision-by', '"ICC" or [VENDOR]', '<delete>', 'Optional attribute on delete for attribution.'),
    ('frame', '"all" | "box"', '<table>', 'Table frame style. Typically "all".'),
    ('rules', '"all"', '<table>', 'Table rules style (Gen 1 attribute carried forward).'),
    ('rendition', '"parent-image"', '<img>', 'ALL images get rendition="parent-image".'),
    ('mime-type', '"image/jpg" | "image/png" | "image/svg+xml"', '<img>', 'Required on all <img> elements. Mapped from file extension.'),
    ('alt', 'descriptive alt text', '<img>', 'Required on all image elements. Mapped from source alt text.'),
    ('src', 'exact filename in Images/', '<img>', 'Required on all image elements. Must match file in Images/ folder.'),
]

# 4. ID FORMAT RULES
ID_HEADERS = ["Scope", "Pattern", "Example", "Notes"]
ID_ROWS = [
    ('Scope', 'Pattern', 'Example', 'Notes'),
    ('Publication ID', '[ABBREVIATION][YEAR]V[VERSION]', 'IBC2024V2.0  |  IMC2021V1.0  |  IPC2018V5.0', 'Always V notation. P1/P2 (Gen 1 printing) NEVER appear in v2 IDs.'),
    ('Parent document', '[ABBREVIATION][YEAR]V1.0', 'IBC2024V1.0', 'Always V1.0 regardless of current version.'),
    ('Volume ID', '[PUB-ID]_Vo[N]', 'IBC2024V1.0_Vo1  |  IBC2024V1.0_Vo2', 'Single-volume publications use _Vo1.'),
    ('Chapter ID', '[PUB-ID]_Vo[N]_Ch[NN]', 'IBC2024V2.0_Vo1_Ch08'),
    ('Section ID', '[PUB-ID]_Vo[N]_Ch[NN]_Sec[N.N.N]', 'IBC2024V2.0_Vo1_Ch08_Sec808.1.1'),
    ('Table ID', '[…]_Tbl[NUMBER]', 'IBC2024V2.0_Vo1_Ch23_Sec2308_Tbl2308.5', 'If source had _Fig or _CommFig prefix on a figure-wrapped table, change to _Tbl/_Com_Tbl.'),
    ('Figure ID', '[…]_Fig[NUMBER]', 'IRC2024V1.1_Pt03_Ch03_SecR301.2_FigR301.2_1'),
    ('Commentary figure', '[…]_Com_Fig[NUMBER]', 'IRC2024V1.1_Pt03_Ch03_SecR301.2_Com_FigR301.2_1'),
    ('Equation ID', '[…]_Eq[NUMBER]  (formal only)', 'CAAC2022V2.0_Vo1_Ch06_Sec2.4.2_Eqn2_1', 'Informal equations have NO id.'),
    ('Definition item', '[…]_Sec202_Def[TERM]', 'IBC2024V2.0_Vo1_Ch02_Sec202_DefROOF_RECOVER', 'Term text may be recovered from this suffix when <term/> is empty.'),
    ('Commentary section', '[…]_ComSec[N]', 'IBC2024V2.0_Vo1_Ch21_ComSec1702.1'),
    ('Relocated-to (fallback)', '[PUB_ID]_relocated-to-[N]', 'IBC2024V2.0_relocated-to-3', 'Used when source has no linking info between relocated-to/relocated-from pair.'),
    ('Refresh rules'),
    ('id attribute', '(refreshed on Content Hub load)', '—', 'Can be left as source values — Content Hub regenerates them.'),
    ('rid attribute', '(NEVER refreshed)', '—', 'Must be correct V-notation publication IDs at delivery. id_transformer.transform handles the P→V mapping.'),
]

# 5. DECISION LOGIC
DECISION_HEADERS = ["Decision", "Conditions", "Output", "Source"]
DECISION_ROWS = [
    ("== Agent Operating Boundaries",),
    ('Source fidelity over aesthetics', 'verbatim content', 'Never change casing or text of <title>, <label>, or <number>.', 'Agent §1.1, §1.2.'),
    ('No MathML creation', 'equations', 'Never create MathML. Discard if image present; escalate to ICC if MathML-only.', 'Agent §1.2, §10.2.'),
    ('No P-notation in IDs', 'id and rid attributes', 'All IDs must use version notation (V1.0/V2.0); P1/P2 is strictly Gen 1.', 'Agent §1.2, §4.'),
    ('No merging adjacent inserts', '<insert> elements', 'Keep adjacent inserts separate; never merge them.', 'Agent §1.2, §13.2.'),
    ('Relocated pair link integrity', '<relocated-to>/<relocated-from>', 'Never create dummy content to force linking in relocation pairs.', 'Agent §1.2.'),
    ('Volume titlegroup source', '<titlegroup><title>', 'Always take volume title from source XML 1.0; never from Jira/Excel.', 'Agent §1.2.'),
    ('Image file integrity', 'Images/ files', 'Never adjust, edit, or modify image files in Photoshop/Illustrator.', 'Agent §1.2, §9.3.'),
    ('Decision', 'Conditions', 'Output', 'Source'),
    ('Level creation & numbering', 'Source nesting structure', 'STEP 1: Check if section has label/number/title. If not, unwrap.\nSTEP 2: Level increments sequentially (level-1 to level-7), never restart counter.\nSTEP 3: First section level role="legis-section" required (level-2 to level-5). Sibling part role="part".\nSTEP 4: Create <body> after <titlegroup>.', 'Agent §6.2.'),
    ('First section level role', 'First section-level beneath chapter content.', 'Add role="legis-section". No role on deeper levels.', 'Agent §6.2 / Standards §6.'),
    ('Section unwrap', 'Section has NO label/number/title AND no nested <section> children.', 'Unwrap — merge content into preceding section or parent body.', 'Agent §7.4.'),
    ('Empty titlegroup', 'Level has empty titlegroup but has body content.', 'Unwrap.', 'Agent §6.2.'),
    ('Frontmatter routing', 'Source has SINGLE <section class="frontmatter"> at volume level (most files).', 'Use _process_frontmatter (Pattern A).', 'KB §8.'),
    ('Frontmatter routing (flat)', 'Source has MULTIPLE sibling <section class="frontmatter"> (IBC pattern).', 'Use _process_frontmatter_flat (Pattern B).', 'KB §8 / Session 33.'),
    ('frontmattercontent → preface', 'Source section has class="frontmattercontent" or epub:type="preface".', 'Stay inside <frontmatter> as <section disp-level="1">. Do NOT promote to <level-1>.', 'Session 38.'),
    ('Backmatter routing', 'Source has <section class="backmatter">.', 'Build <backmatter> child of <volume>; dispatch class="appendix" to <appendix> and class="index" to <index>.', 'Session 33.'),
    ('disp-level (frontmatter section)', 'Section title is ALL CAPS → disp-level="1". Title Case → disp-level="2".', 'Set attribute. Do NOT change the casing of the title text.', 'Standards §5, Agent §7.3.'),
    ('Subchapter flatten', 'Source <section class="subchapter">.', 'Transparent — children promoted to parent level (no extra <level-N>).', 'Session 38.'),
    ('No-id wrapper flatten', 'Source <section> with no id, not class="chapter"/"appendix".', 'Transparent — children promoted.', 'Session 38.'),
    ('Anchor → <xref> default', '<a href="#id">', '<xref rid="[transformed-id]">.', 'KB §15 Step 1.'),
    ('Anchor → <url> override (referenced standard)', 'Anchor has class="section_reference_standard".', '<url href="#…">.', 'KB §15 Step 2a.'),
    ('Anchor → <url> override (cross-publication)', 'Target rid prefix (alpha chars before first digit) differs from current pub prefix.', '<url href="#…">.', 'KB §15 Step 2b; _is_external_pub_ref.'),
    ('Table vs informal-table', 'Table has a number → role="code". No number → <informal-table>.', '<table role="code"> | <informal-table>', 'Agent §8.1.'),
    ('Figure type', 'Has number → <figure>. No number + has figure-notes → <figure> borrowing ancestor number. None → <informal-figure>.', '<figure> | <informal-figure>', 'Agent §9.1.'),
    ('Equation type', 'Has label or number → <equation>. None at block → <informal-equation>. Inside cell/text → <inline-equation>.', '<equation id=…> | <informal-equation> (no id) | <inline-equation> (no titlegroup/where-list)', 'Agent §10.1.'),
    ('MathML policy', 'Source has MathML AND image → image only. MathML only → ESCALATE. Neither → ESCALATE.', 'Drop MathML. Never create it.', 'Agent §10.2.'),
    ('Fractions', 'In running text or titles. NEVER use <sup>/<sub>.', '<no-break>1 1/2</no-break>  |  1&#160;1/2 for in-flight titles.', 'Agent §10.7.'),
    ('Titlegroup construction', 'Gen 1 heading elements', 'STEP 1: Extract label span (<label>), section/chapter number span (<number>), title span (<title>).\nSTEP 2: Build <titlegroup> with children in order: label, number, committee-desig, correlated, title.\nSTEP 3: Strip <br/> and preserve casing.', 'Agent §6.4.'),
    ('Paragraph <br/>', '<br/> inside <p>.', 'Replace with single space (no <br/> child of <p>).', 'KB §2b.'),
    ('Cell <br/>', '<br/> inside <td>.', 'Split into multiple <p> elements inside <entry>.', 'Session 37.'),
    ('Insert merging', 'Adjacent <insert> elements in source.', 'NEVER merge — keep each <insert> separate.', 'Agent §13.2.'),
    ('I-Code deletion drop', '<del> or class="deleted_ICC" inside an I-Code publication.', 'REMOVE ENTIRELY — do not emit any element.', 'Agent §13.4.'),
    ('Other-pub deletion', 'Same constructs inside non-I-Code publications.', 'Convert normally.'),
    ('Commentary placement', '<div class="commentary"> position in source decides target element.', 'Before code sections → <prefatory-commentary>; after code section → <commentary>; after all child levels → <closing-commentary>; around fig/table → <figure-commentary>/<table-commentary>.', 'Agent §14.1.'),
    ('Commentary on def-item', 'Commentary follows a definition.', 'Place <commentary> AFTER </def> and BEFORE </def-item>.', 'Agent §14.3.'),
    ('Relocated source markup', '<a class="relocated_to"> and <a class="new_location"> in source.', 'Convert in pairs to <relocated-to id=… rid=…> (origin) and <relocated-from rid=…> (destination, no id, placed before <titlegroup> of new level).', 'Agent §16.'),
    ('section-number-type="relocated"', 'Attribute appears in source.', 'IGNORE — does NOT trigger relocated markup on its own.', 'Agent §16.4.'),
    ('Empty term recovery', 'Converted term has no content', 'STEP 1: Extract term text from source ID suffix (e.g. DefROOF_RECOVER -> "ROOF RECOVER").\nSTEP 2: Place in <term> element.\nSTEP 3: Wrap with <delete> if it was a deletion.', 'Agent §18.1.'),
    ('Missing image', 'Image file referenced but not in source.', 'ESCALATE — never substitute.', 'Escalation Matrix.'),
    ('Stacked equations', 'Multiple display images share one <number>.', 'Single <equation> with multiple <mediaobject> children; share <label>/<number>.', 'Agent §10.5.'),
    ('TOC', 'Source <nav class="table_of_contents">.', 'DISCARD entirely — TOC is auto-generated downstream.', 'Standards §5, Agent §7.1.'),
    ('Figure type', 'Has number → <figure>. Figure-notes but no number → <figure> with ancestor number. No number, no special → <informal-figure>.', '<figure> | <informal-figure>', 'Agent §9.1, Standards §9.'),
    ('Equation type', 'Has number/label → <equation>. No number block → <informal-equation>. Running text/table → <inline-equation>.', '<equation> | <informal-equation> | <inline-equation>', 'Agent §10.1.'),
    ('MathML policy', 'Image+MathML → image only. Image only → image. MathML only → ESCALATE. Neither → ESCALATE.', 'Image file in <mediaobject>. Never create MathML.', 'Agent §10.2.'),
    ('Equation numbering fallback', 'Equation missing label/number', "STEP 1: Try using closest numbered level ancestor's number.\nSTEP 2: If none available, convert to <informal-equation> and drop id attribute.", 'Agent §10.4.'),
    ('Table type', 'Has number → <table role="code">. No number → <informal-table>.', '<table> | <informal-table>', 'Agent §8.1.'),
    ('Figure-as-table detection', 'Gen 1 <figure> containing figcaption with class="table_number" AND <table> child.', 'Convert to <table>. Fig→Tbl in id.', 'Agent §8.4.'),
    ('UL type determination', 'Check CHILD <li> for <span class="label">: bullet → custom, [X] → custom, no span → none, default → disc.', '<ul type="custom|none|disc">', 'Agent §11.2.'),
    ('Deleted content (I-Code)', '<del> or class="deleted_ICC" in I-Code publication → REMOVE. Other pub types → convert.', 'Remove or convert.', 'Agent §13.4.'),
    ('Relocated pair handling', 'class="relocated_to" → <relocated-to>. class="new_location" → <relocated-from>. Broken → fallback IDs.', '<relocated-to>/<relocated-from> pair.', 'Agent §16.'),
    ('History element context', 'Inside errata → wraps changelog URL. Inside appendix → wraps adoption text.', '<history>…</history>', 'Agent §17.2.'),
    ('User notes subsections', 'Each subsection (About Chapter/Code Dev/QR Code) → own <note> with <titlegroup>.', '<objectives><body><note>…</note></body></objectives>', 'Agent §15.'),
    ('Inline vs block equation', 'Within running text or table cell → <inline-equation>. Otherwise block.', '<inline-equation> vs <equation>/<informal-equation>', 'Agent §10.1.'),
    ('Table entry attributes', 'Source table cell td/th', 'STEP 1: Determine align (explicit align > class center/left/right > default left).\nSTEP 2: Set valign="middle" on all entries.\nSTEP 3: Persist style attributes (shading).', 'Agent §8.3.'),
    ('Frontmatter disp-level', 'ALL CAPS title → disp-level="1". Title Case → disp-level="2".', '<section disp-level="1|2">', 'Agent §7.3.'),
]

# 6. VALIDATION CHECKLIST
CHECK_HEADERS = ["Group", "Check"]
CHECK_ROWS = [
    ('Group', 'Check'),
    ('Schema & Identity', '<publication> has schema-version matching Content Hub.'),
    ('Schema & Identity', '<publication> has schematron-version with BC prefix matching Content Hub.'),
    ('Schema & Identity', 'xmlns is https://schema.iccsafe.org/book/schema/1.0.'),
    ('Schema & Identity', 'Root element is <publication>, not <iccxml>.'),
    ('Schema & Identity', 'No xmlns:epub namespace present.'),
    ('Schema & Identity', 'Publication ID uses V notation, not P notation.'),
    ('Schema & Identity', 'All rid values use correct XML 2.0 publication IDs.'),
    ('Metadata', '<meta name="schematron-ruleset"> is the FIRST meta tag.'),
    ('Metadata', 'schematron-ruleset value is from the allowed list.'),
    ('Metadata', 'parent-document uses [ABBREV][YEAR]V1.0 format.'),
    ('Metadata', 'publication-id uses [ABBREV][YEAR]V[CURRENT] format.'),
    ('Metadata', 'title/edition/year are verbatim from source XML 1.0.'),
    ('Metadata', 'publication-abbrev present.'),
    ('Metadata', 'origin is [VENDOR NAME].'),
    ('Metadata', 'date-origin present in YYYY-MM-DD.'),
    ('Metadata', 'Volume <titlegroup><title> derived from source XML 1.0 ONLY.'),
    ('Structure', 'No Gen 1 elements remain (<h1>, <header>, <div class=...>).'),
    ('Structure', 'No epub:type attributes present.'),
    ('Structure', 'No <nav class="table_of_contents">.'),
    ('Structure', 'Every level and section has <body> after <titlegroup>.'),
    ('Structure', 'role="legis-section" appears on the FIRST section-level only.'),
    ('Structure', 'No role on subsection descendant levels.'),
    ('Structure', 'Appendices use <appendix>, not <level-N role="appendix">.'),
    ('Structure', 'Levels with empty titlegroup are unwrapped.'),
    ('Structure', 'No P1/P2 in any ID.'),
    ('Structure', 'Level numbering is sequential, never restarts.'),
    ('Tables', 'All formal <table> elements have role="code".'),
    ('Tables', 'Tables use CALS structure (<tgroup>/<row>/<entry>).'),
    ('Tables', 'All <entry> have align and valign="middle".'),
    ('Tables', 'Table <label>/<title> casing matches source.'),
    ('Tables', 'Gen 1 figure-wrapped tables converted to <table> with _Tbl id.'),
    ('Figures & Images', 'All images in Images/ folder.'),
    ('Figures & Images', 'No unreferenced images present.'),
    ('Figures & Images', 'Image filenames match figure id + extension.'),
    ('Figures & Images', '<img> has mime-type/src/rendition="parent-image"/alt.'),
    ('Figures & Images', 'Figure <label>/<title> casing matches source.'),
    ('Figures & Images', "Figures with notes but no number use ancestor level's number."),
    ('Equations', 'No MathML created (only source MathML retained, with escalation).'),
    ('Equations', 'All equations use image files in <mediaobject>.'),
    ('Equations', 'Formal equations have at least <label> or <number> with non-whitespace content.'),
    ('Equations', 'Informal equations have no id.'),
    ('Equations', 'where-list has <var-def> before <var-entries>.'),
    ('Equations', 'Equation <label> casing matches source.'),
    ('Change Tracking', 'No adjacent <insert> elements were merged.'),
    ('Change Tracking', '<insert> has data-changed and/or data-changed-in matching source.'),
    ('Change Tracking', 'All 5 deletion_marker classes converted to <delete role="deletion-marker">.'),
    ('Change Tracking', '<delete role="deletion-marker"> has data-changed and data-changed-in.'),
    ('Change Tracking', 'I-Code <del>/deleted_ICC content removed (not converted).'),
    ('Change Tracking', '<block-insert>/<block-delete> used only with equation/figure elements.'),
    ('Change Tracking', 'data-changed-in values use XML 2.0 publication IDs (not P1/P2).'),
    ('Cross-Refs & Links', 'All Gen 1 <a> converted to <xref> or <url>.'),
    ('Cross-Refs & Links', '<xref> rid values correspond to existing ids in same file.'),
    ('Cross-Refs & Links', 'ICC publications use <ICC-publication-ref>.'),
    ('Cross-Refs & Links', 'Non-ICC publications use <publication-ref> (no attributes).'),
    ('Cross-Refs & Links', 'ICCsafe.org URLs wrapped in <url>.'),
    ('Cross-Refs & Links', 'Email addresses use <url href="mailto:…">.'),
    ('Lists', 'All <ol> have type="custom" with <label> in each <li>.'),
    ('Lists', '<ul> type determined by child content (custom/none/disc).'),
    ('Lists', 'Gen 1 class="no_mark" not carried to Gen 2.'),
    ('Lists', 'Only one <table-note> under <table-notes>.'),
    ('Commentary', 'Commentary elements used instead of <div class="commentary">.'),
    ('Commentary', 'Correct commentary type based on position.'),
    ('Commentary', 'Commentary for def-item placed after </def>, before </def-item>.'),
    ('Relocated', '<relocated-to> has both id and rid.'),
    ('Relocated', '<relocated-from> has rid only (no id).'),
    ('Relocated', 'Broken pairs use monotonically increasing fallback IDs.'),
    ('Relocated', 'section-number-type="relocated" is ignored.'),
    ('Inline', '<span class="italic"> → <emphasis>.'),
    ('Inline', '<span class="bold"> → <emphasis type="bold">.'),
    ('Inline', '<span class="formal_usage"> → <phrase role="keyterm">.'),
    ('Inline', '<aside> simplified (p-wrapper and span dropped).'),
    ('Inline', 'Fractions use <no-break> (new) or &#160; (in-flight) — never <sup>/<sub>.'),
    ('Structure', 'Levels carrying tocautoadd="yes" (role="part") are present where applicable.'),
    ('Structure', 'indexnum attribute value matches source chapter/section display label where used.'),
    ('Structure', 'Sections with buried title/number in leading <emphasis> have titlegroup extracted correctly.'),
    ('Figures & Images', 'Multiple unnumbered figures in same level use parenthetical position in <number> (e.g. 123.4.5(3)).'),
    ('Figures & Images', 'No image files have been modified from source (no Photoshop/Illustrator edits).'),
    ('Change Tracking', '<delete> and <block-delete> have both data-changed and data-changed-in attributes.'),
    ('User Notes', 'Chapter references inside <objectives>/<note> text use <xref rid="…">.'),
    ('Definitions', 'Empty <term/> elements have text recovered from id suffix.'),
    ('Definitions', '<committee-desig> present on def-items with bracketed code.'),
    ('Definitions', 'Commentary on def-item placed after </def>, before </def-item>.'),
    ('Inline', '<no-break> used for fractions in running text (new conversions).'),
    ('Structure', 'No <header> elements remain in output.'),
    ('Structure', 'No <div> elements remain in output.'),
    ('Structure', 'No <figcaption> elements remain in output.'),
    ('Structure', 'No <h1>/<h2> heading elements remain in output.'),
    ('Structure', 'All Gen 1 class attributes stripped.'),
    ('Structure', '<body> element exists after titlegroup in frontmatter sections.'),
    ('Cross-Refs & Links', '<ICC-publication-ref> (not <publication-ref>) for ICC publications.'),
    ('Cross-Refs & Links', 'ICC publication-ref publication-id uses V-notation.'),
    ('Equations', '<inline-equation> has no titlegroup, no where-list, no id.'),
    ('Equations', 'Stacked equations share same <label>/<number> values.'),
    ('Tables', '<informal-table> used for tables without numbers.'),
    ('Tables', 'Table entry style attributes (shading) persisted from source.'),
    ('Relocated', 'Never create content to force linking in relocated pairs.'),
    ('Relocated', '<relocated-from> placed before <titlegroup> inside new level.'),
    ('Commentary', 'Prefatory commentary placed before <body> in chapter level.'),
    ('Commentary', 'Closing commentary is last child of parent level.'),
    ('Metadata', 'meta: output-type is DCP/Evolve (if present).'),
    ('Metadata', 'Volume titlegroup never sourced from Jira/Excel.'),
    ('Structure', 'Promulgator elements have correct acronym, address fields, and references.'),
    ('Equations', 'Every formal equation with variables has a following where-list.'),
    ('Structure', 'Italic and bold styles are preserved inside titles, cells, and definitions.'),
]

# 7. ESCALATION MATRIX
ESC_HEADERS = ["Situation", "Action"]
ESC_ROWS = [
    ('Situation', 'Action'),
    ('Equation has MathML only, no image file', 'ESCALATE TO ICC.'),
    ('Equation has neither MathML nor image', 'ESCALATE TO ICC.'),
    ('Image file missing from source', 'ESCALATE TO ICC. Do not substitute or edit.'),
    ('Rule not covered in this standard', 'FLAG FOR HUMAN REVIEW. Never guess.'),
    ('Ambiguous relocated-to/from with no link info', 'Apply broken-ID fallback rules (Agent §16.3).'),
    ('Schema/schematron version unknown', 'Check Content Hub (content-hub.iccsafe.org).'),
    ('Content casing unclear', 'FOLLOW SOURCE verbatim. Never change casing.'),
    ('Appendix mis-classed as chapter in source', 'Fix v1 source (class="chapter" → "appendix") then re-convert. Patch v2 only if re-conversion is impossible. (KB §12a)'),
    ('ISBN role ambiguous (multi-ISBN in one <p>)', 'Business confirmation required for role naming; do not guess if the source text is ambiguous (KB §3).'),
    ('Promulgator sections missing id attribute', 'v1 source defect — patch source then re-convert (KB §12b).'),
    ('Volume titlegroup conflicts with Jira / Excel', 'ALWAYS use source XML 1.0 value. Never take from external.'),
    ('Equation with no number AND no ancestor number available', 'Convert to <informal-equation> and DROP id. FLAG FOR HUMAN REVIEW.'),
    ('Multiple unnumbered figures in same level — ambiguous positioning', 'Apply parenthetical position numbering: 123.4.5(N). FLAG if ambiguous.'),
    ('Source title/casing contradicts standard guidance', 'FOLLOW SOURCE verbatim. Never change casing even if it appears wrong.'),
    ('Broken relocated pair in def-item context', 'Apply standard broken-ID fallback rules. <def-item> acts as numbered level.'),
    ('MathML exists without image — new conversion', 'ESCALATE TO ICC. Do not convert MathML to image.'),
    ('MathML only exists in source (no image file)', 'ESCALATE TO ICC.'),
    ('Neither MathML nor image file exists', 'ESCALATE TO ICC.'),
    ('Image file missing from Images/ folder', 'ESCALATE TO ICC.'),
]

# 8. LEGEND
LEGEND_HEADERS = ["Status", "Meaning"]
LEGEND_ROWS = [
    ("Implemented (verified)",   "Mapping present in transformer AND verified against converted output(s) in Review/."),
    ("Implemented",              "Mapping present in transformer; not yet cross-verified in converted corpus."),
    ("Partial Automation",       "Mapping is documented and partly handled by transformer; see Automation / Gap Reason for the unverified sub-pattern."),
    ("Mapped / Needs Automation","Mapping is present in the standard/conversion map, but current transformer automation is not verified or not implemented."),
    ("Manual / Source-side fix", "Cannot be fixed in transformer alone — requires correcting the v1 source XML."),
    ("Discard",                  "Source markup is intentionally dropped (auto-generated downstream)."),
    ("N/A",                      "Not applicable to current corpus / informational only."),
]

# 9. SOURCES
SRC_HEADERS = ["Reference", "Path"]
SRC_ROWS = [
    ("Transformer (production)",      "backend/app/pipeline/transformer.py"),
    ("Titlegroup builder",            "backend/app/pipeline/titlegroup_builder.py"),
    ("Table transformer",             "backend/app/pipeline/table_transformer.py"),
    ("Validator",                     "backend/app/pipeline/validator.py"),
    ("Cross-file knowledge base",     "docs/CONVERTED_FILES_KNOWLEDGE_BASE.md"),
    ("Agent Processing Standard",     "docs/ICC_XML2_Agent_Standard.md"),
    ("Conversion playbook (BC01.03)", "docs/ICC_XML_V1_to_V2_Conversion.md"),
    ("Agent Processing Standard PDF", "ICC_XML2_Agent_Standard.md 1.pdf"),
    ("Standards Reference HTML",      "ICC_XML2_Standards_Final.html"),
    ("XSD",                            "schemas/icc-schema.xsd"),
]

def build_workbook(output_path: Path) -> None:
    project_root = Path(__file__).resolve().parent.parent
    wb = Workbook()
    wb.remove(wb.active)

    add_audit_summary(wb, project_root)

    ws = wb.create_sheet("1. Tag Mapping")
    write_header(ws, TAG_HEADERS)
    write_rows(ws, prepare_tag_rows(TAG_ROWS), status_col=5, ncols=7)
    set_widths(ws, [30, 52, 56, 60, 28, 50, 76])

    ws = wb.create_sheet("2. Document Skeleton")
    write_header(ws, SKELETON_HEADERS)
    write_rows(ws, without_duplicate_header(SKELETON_ROWS, SKELETON_HEADERS), ncols=3)
    set_widths(ws, [38, 22, 100])

    ws = wb.create_sheet("3. Attributes & Values")
    write_header(ws, ATTR_HEADERS)
    write_rows(ws, without_duplicate_header(ATTR_ROWS, ATTR_HEADERS), ncols=4)
    set_widths(ws, [28, 50, 36, 70])

    ws = wb.create_sheet("4. ID Format Rules")
    write_header(ws, ID_HEADERS)
    write_rows(ws, without_duplicate_header(ID_ROWS, ID_HEADERS), ncols=4)
    set_widths(ws, [26, 50, 60, 70])

    ws = wb.create_sheet("5. Decision Logic")
    write_header(ws, DECISION_HEADERS)
    write_rows(ws, without_duplicate_header(DECISION_ROWS, DECISION_HEADERS), ncols=4)
    set_widths(ws, [34, 60, 60, 36])

    ws = wb.create_sheet("6. Validation Checklist")
    write_header(ws, CHECK_HEADERS)
    write_rows(ws, without_duplicate_header(CHECK_ROWS, CHECK_HEADERS), ncols=2)
    set_widths(ws, [22, 110])

    ws = wb.create_sheet("7. Escalation Matrix")
    write_header(ws, ESC_HEADERS)
    write_rows(ws, without_duplicate_header(ESC_ROWS, ESC_HEADERS), ncols=2)
    set_widths(ws, [60, 90])

    ws = wb.create_sheet("8. Legend")
    write_header(ws, LEGEND_HEADERS)
    for r, (status, meaning) in enumerate(LEGEND_ROWS, start=2):
        c = ws.cell(row=r, column=1, value=status)
        c.fill = PatternFill("solid", fgColor=STATUS_FILL[status])
        c.border = BORDER
        m = ws.cell(row=r, column=2, value=meaning)
        m.alignment = Alignment(wrap_text=True, vertical="top")
        m.border = BORDER
    set_widths(ws, [28, 100])

    ws = wb.create_sheet("9. Sources")
    write_header(ws, SRC_HEADERS)
    write_rows(ws, SRC_ROWS, ncols=2)
    set_widths(ws, [34, 70])

    add_source_rule_index(wb, project_root)
    add_source_tables(wb, project_root)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)

if __name__ == "__main__":
    project_root = Path(__file__).resolve().parent.parent
    out = project_root / "docs" / "ICC_XML_V1_to_V2_Conversion_Map.xlsx"
    build_workbook(out)
    print(f"Wrote {out}")
