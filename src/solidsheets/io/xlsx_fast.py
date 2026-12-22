"""Streaming sparse OOXML (.xlsx) writer for large sheets (> 4,000 rows)."""

from __future__ import annotations

import threading
import zipfile
from collections import defaultdict
from xml.sax.saxutils import escape

from solidsheets.core.document import Document
from solidsheets.core.selection import col_to_letters
from solidsheets.core.sheet import _COL_MASK, _COL_SHIFT
from solidsheets.io.csv_io import CancelledError, ProgressCallback

_RELS_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
    'Target="xl/workbook.xml"/>'
    "</Relationships>"
)

_STYLES_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="2"><fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    "</styleSheet>"
)


def write_xlsx_fast(
    path: str,
    doc: Document,
    cancel_event: threading.Event | None = None,
    progress_cb: ProgressCallback | None = None,
    chunk_size: int = 2000,
) -> None:
    """Stream sparse sheets directly into OOXML ZIP chunks without dense matrix allocation."""
    n_sheets = max(1, len(doc.sheets))
    col_letters = [col_to_letters(c) for c in range(256)]
    step = max(250, chunk_size)

    def _col(c: int) -> str:
        return col_letters[c] if c < 256 else col_to_letters(c)

    content_overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(n_sheets)
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        f"{content_overrides}</Types>"
    )

    wb_sheets = "".join(
        f'<sheet name="{escape(s.name[:31] or f"Sheet{i + 1}")}" sheetId="{i + 1}" r:id="rId{i + 1}"/>'
        for i, s in enumerate(doc.sheets)
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets>{wb_sheets}</sheets></workbook>"
    )

    wb_rels = "".join(
        f'<Relationship Id="rId{i + 1}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        f'Target="worksheets/sheet{i + 1}.xml"/>'
        for i in range(n_sheets)
    )
    wb_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f"{wb_rels}"
        f'<Relationship Id="rId{n_sheets + 1}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/></Relationships>'
    )

    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", _RELS_XML)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels_xml)
        zf.writestr("xl/styles.xml", _STYLES_XML)

        for s_idx, sheet in enumerate(doc.sheets):
            by_row: dict[int, list[tuple[int, str]]] = defaultdict(list)
            for key, raw in sheet._raw.items():
                if raw:
                    by_row[key >> _COL_SHIFT].append((key & _COL_MASK, raw))
            sorted_rows = sorted(by_row.keys())
            total_r = max(1, len(sorted_rows))

            with zf.open(f"xl/worksheets/sheet{s_idx + 1}.xml", "w") as out:
                out.write(
                    b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    b'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                    b'<sheetViews><sheetView workbookViewId="0">'
                    b'<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
                    b"</sheetView></sheetViews><sheetData>"
                )
                buf: list[str] = []
                for idx, r_idx in enumerate(sorted_rows):
                    if idx % step == 0:
                        if cancel_event is not None and cancel_event.is_set():
                            raise CancelledError("Cancelled")
                        if progress_cb is not None:
                            pct = int(((s_idx + idx / total_r) / n_sheets) * 95)
                            progress_cb(min(95, pct), "")
                        if buf:
                            out.write("".join(buf).encode("utf-8"))
                            buf.clear()
                    r_num = r_idx + 1
                    style_attr = ' s="1"' if r_idx == 0 else ""
                    cols = by_row[r_idx]
                    cols.sort(key=lambda item: item[0])
                    cells_xml: list[str] = []
                    for c_idx, text in cols:
                        ref = f"{_col(c_idx)}{r_num}"
                        if text.startswith("="):
                            cells_xml.append(f'<c r="{ref}"{style_attr}><f>{escape(text[1:])}</f></c>')
                        else:
                            cells_xml.append(
                                f'<c r="{ref}" t="inlineStr"{style_attr}><is><t>{escape(text)}</t></is></c>'
                            )
                    buf.append(f'<row r="{r_num}">{"".join(cells_xml)}</row>')
                if buf:
                    out.write("".join(buf).encode("utf-8"))
                out.write(b"</sheetData></worksheet>")

    if progress_cb is not None:
        progress_cb(100, "")
