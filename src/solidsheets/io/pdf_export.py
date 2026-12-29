"""PDF export (QPdfWriter), paginated QImage preview rendering, and QPrinter support."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QPageLayout,
    QPageSize,
    QPainter,
    QPdfWriter,
    QPen,
)

from solidsheets.core.formatting import resolve_alignment
from solidsheets.core.selection import col_to_letters
from solidsheets.core.sheet import Sheet
from solidsheets.ui.theme import LIGHT, ThemeTokens

if TYPE_CHECKING:
    from PySide6.QtPrintSupport import QPrinter

_PAPER_INCH_DIMS: dict[str, tuple[float, float]] = {
    "A4": (8.27, 11.69),
    "Letter": (8.5, 11.0),
}


def _page_metrics(
    sheet: Sheet,
    usable_w: int,
    usable_h: int,
    scale: float,
    *,
    title: str,
    show_headers: bool,
) -> tuple[int, int, int, int, int, int, int, list[int], list[tuple[int, int]], int, int]:
    used_r, used_c = sheet.used_bounds()
    rows = max(1, used_r)
    cols = max(1, used_c)

    row_h = round(26 * scale)
    header_h = round(28 * scale) if show_headers else 0
    title_h = round((34 if title else 12) * scale)
    footer_h = round(24 * scale)
    gutter_w = round(40 * scale) if show_headers else 0
    pad_x = round(5 * scale)
    body_h = max(row_h, usable_h - title_h - header_h - footer_h)
    rows_per_page = max(1, body_h // row_h)

    col_widths = [
        round(max(64, min(220, sheet.col_widths.get(c, 100))) * scale) for c in range(cols)
    ]
    col_pages: list[tuple[int, int]] = []
    c_start = 0
    while c_start < cols:
        acc = gutter_w
        c_end = c_start
        while c_end < cols and (c_end == c_start or acc + col_widths[c_end] <= usable_w):
            acc += col_widths[c_end]
            c_end += 1
        col_pages.append((c_start, c_end))
        c_start = c_end
    return (rows, cols, row_h, header_h, title_h, footer_h, gutter_w, col_widths, col_pages, rows_per_page, pad_x)


def _draw_single_page(
    painter: QPainter,
    device,
    sheet: Sheet,
    *,
    tokens: ThemeTokens,
    title: str,
    margin: int,
    usable_w: int,
    usable_h: int,
    scale: float,
    row_h: int,
    header_h: int,
    title_h: int,
    footer_h: int,
    gutter_w: int,
    pad_x: int,
    col_widths: list[int],
    r_start: int,
    r_end: int,
    c_start: int,
    c_end: int,
    page_num: int,
    total_pages: int,
    show_gridlines: bool,
    show_headers: bool,
) -> None:
    paper_bg = LIGHT.base if tokens.is_dark else tokens.base
    hdr_bg = LIGHT.header_bg if tokens.is_dark else tokens.header_bg
    hdr_fg = LIGHT.header_text if tokens.is_dark else tokens.header_text
    ink = LIGHT.text if tokens.is_dark else tokens.text
    sub = LIGHT.subtext if tokens.is_dark else tokens.subtext
    grid_col = LIGHT.border if tokens.is_dark else tokens.border
    err_col = LIGHT.error_text if tokens.is_dark else tokens.error_text

    base_font = QFont("Sans Serif", 9)
    bold_font = QFont("Sans Serif", 9)
    bold_font.setBold(True)
    title_font = QFont("Sans Serif", 12)
    title_font.setBold(True)
    border_pen = QPen(QColor(grid_col), max(1.0, scale * 0.8))

    y = margin
    if title:
        painter.setFont(title_font)
        painter.setPen(QColor(ink))
        painter.drawText(
            QRectF(margin, y, usable_w, title_h),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"{title} \u2014 {sheet.name}",
        )
    y += title_h

    if show_headers:
        x = margin
        painter.setFont(bold_font)
        painter.fillRect(QRectF(x, y, gutter_w, header_h), QColor(hdr_bg))
        painter.setPen(border_pen)
        painter.drawRect(QRectF(x, y, gutter_w, header_h))
        x += gutter_w
        for c in range(c_start, c_end):
            w = col_widths[c]
            painter.fillRect(QRectF(x, y, w, header_h), QColor(hdr_bg))
            painter.setPen(border_pen)
            painter.drawRect(QRectF(x, y, w, header_h))
            painter.setPen(QColor(hdr_fg))
            painter.drawText(
                QRectF(x + pad_x, y, w - 2 * pad_x, header_h),
                Qt.AlignmentFlag.AlignCenter,
                col_to_letters(c),
            )
            x += w
        y += header_h

    merged_lookup: dict[tuple[int, int], tuple[int, int, int, int]] = {}
    for mr in getattr(sheet, "merged_ranges", ()):
        nm = mr.normalized()
        for rr in range(nm.top, nm.bottom + 1):
            for cc in range(nm.left, nm.right + 1):
                merged_lookup[(rr, cc)] = (nm.top, nm.left, nm.bottom, nm.right)
    hidden_rows = getattr(sheet, "hidden_rows", set())
    hidden_cols = getattr(sheet, "hidden_cols", set())

    for r in range(r_start, r_end):
        if r in hidden_rows:
            continue
        cur_row_h = max(row_h, int(sheet.row_heights.get(r, row_h))) if getattr(sheet, "row_heights", None) else row_h
        x = margin
        if show_headers:
            painter.setFont(bold_font)
            painter.fillRect(QRectF(x, y, gutter_w, cur_row_h), QColor(hdr_bg))
            painter.setPen(border_pen)
            painter.drawRect(QRectF(x, y, gutter_w, cur_row_h))
            painter.setPen(QColor(hdr_fg))
            painter.drawText(
                QRectF(x + pad_x // 2, y, gutter_w - pad_x, cur_row_h),
                Qt.AlignmentFlag.AlignCenter,
                str(r + 1),
            )
            x += gutter_w

        for c in range(c_start, c_end):
            w = col_widths[c]
            if c in hidden_cols:
                continue
            span_info = merged_lookup.get((r, c))
            if span_info is not None and (span_info[0] != r or span_info[1] != c):
                x += w
                continue
            cell_w = float(w)
            cell_h = float(cur_row_h)
            if span_info is not None:
                m_top, m_left, m_bot, m_right = span_info
                cell_w = float(sum(col_widths[cc] for cc in range(m_left, min(c_end, m_right + 1)) if cc not in hidden_cols))
                cell_h = float(
                    sum(
                        max(row_h, int(sheet.row_heights.get(rr, row_h))) if getattr(sheet, "row_heights", None) else row_h
                        for rr in range(m_top, min(r_end, m_bot + 1))
                        if rr not in hidden_rows
                    )
                )
            fmt = sheet.format_at(r, c)
            bg = QColor(fmt.bg_color) if fmt.bg_color else QColor(paper_bg)
            painter.fillRect(QRectF(x, y, cell_w, cell_h), bg)
            if show_gridlines:
                painter.setPen(border_pen)
                painter.drawRect(QRectF(x, y, cell_w, cell_h))

            text = sheet.display_at(r, c)
            if text:
                font = QFont(fmt.font_family or base_font.family())
                if fmt.font_size:
                    font.setPointSizeF(max(6.0, float(fmt.font_size) * 0.85))
                else:
                    font.setPointSizeF(base_font.pointSizeF())
                font.setBold(fmt.bold)
                font.setItalic(fmt.italic)
                font.setUnderline(fmt.underline)
                font.setStrikeOut(getattr(fmt, "strikethrough", False))
                painter.setFont(font)
                fg = QColor(err_col) if sheet.error_at(r, c) else QColor(fmt.fg_color or ink)
                painter.setPen(fg)
                align_name = resolve_alignment(sheet.value_at(r, c), fmt)
                qt_align = (
                    Qt.AlignmentFlag.AlignRight
                    if align_name == "right"
                    else Qt.AlignmentFlag.AlignHCenter
                    if align_name == "center"
                    else Qt.AlignmentFlag.AlignLeft
                ) | Qt.AlignmentFlag.AlignVCenter
                if fmt.wrap_text:
                    painter.drawText(
                        QRectF(x + pad_x, y, max(10.0, cell_w - 2 * pad_x), cell_h),
                        qt_align | Qt.TextFlag.TextWordWrap,
                        text,
                    )
                else:
                    elided = QFontMetricsF(font, device).elidedText(
                        text, Qt.TextElideMode.ElideRight, max(10.0, cell_w - 2 * pad_x)
                    )
                    painter.drawText(QRectF(x + pad_x, y, cell_w - 2 * pad_x, cell_h), qt_align, elided)
            x += w
        y += cur_row_h

    painter.setFont(base_font)
    painter.setPen(QColor(sub))
    painter.drawText(
        QRectF(margin, margin + usable_h - footer_h, usable_w, footer_h),
        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        f"{page_num} / {total_pages}",
    )


def render_sheet_to_device(
    device,
    sheet: Sheet,
    tokens: ThemeTokens = LIGHT,
    title: str = "",
    *,
    show_gridlines: bool = True,
    show_headers: bool = True,
    progress_cb: Callable[[int, int], None] | None = None,
) -> None:
    """Render a Sheet onto a QPrinter or QPdfWriter with DPI-scaled geometry."""
    painter = QPainter(device)
    if not painter.isActive():
        raise RuntimeError("Unable to initialize painter for export/print")
    try:
        dpi = max(96.0, float(device.logicalDpiX()))
        scale = dpi / 96.0
        page_rect = painter.viewport()
        margin = round(36 * scale)
        usable_w = max(round(200 * scale), page_rect.width() - 2 * margin)
        usable_h = max(round(200 * scale), page_rect.height() - 2 * margin)

        rows, _cols, row_h, header_h, title_h, footer_h, gutter_w, col_widths, col_pages, rows_per_page, pad_x = _page_metrics(
            sheet, usable_w, usable_h, scale, title=title, show_headers=show_headers
        )
        total_pages = ((rows + rows_per_page - 1) // rows_per_page) * max(1, len(col_pages))
        page_num = 1
        first_page = True
        for r_start in range(0, rows, rows_per_page):
            r_end = min(rows, r_start + rows_per_page)
            for c_start, c_end in col_pages:
                if not first_page:
                    device.newPage()
                first_page = False
                _draw_single_page(
                    painter,
                    device,
                    sheet,
                    tokens=tokens,
                    title=title,
                    margin=margin,
                    usable_w=usable_w,
                    usable_h=usable_h,
                    scale=scale,
                    row_h=row_h,
                    header_h=header_h,
                    title_h=title_h,
                    footer_h=footer_h,
                    gutter_w=gutter_w,
                    pad_x=pad_x,
                    col_widths=col_widths,
                    r_start=r_start,
                    r_end=r_end,
                    c_start=c_start,
                    c_end=c_end,
                    page_num=page_num,
                    total_pages=total_pages,
                    show_gridlines=show_gridlines,
                    show_headers=show_headers,
                )
                if progress_cb is not None:
                    progress_cb(page_num, total_pages)
                page_num += 1
    finally:
        painter.end()


def render_sheet_pages_to_images(
    sheet: Sheet,
    *,
    orientation: str = "landscape",
    paper_size: str = "A4",
    show_gridlines: bool = True,
    show_headers: bool = True,
    title: str = "SolidSheets",
    dpi: int = 96,
    max_pages: int = 24,
) -> list[QImage]:
    """Render paginated sheet preview pages directly onto white QImages (Android-safe)."""
    in_w, in_h = _PAPER_INCH_DIMS.get(paper_size, _PAPER_INCH_DIMS["A4"])
    if orientation == "landscape":
        in_w, in_h = in_h, in_w
    px_w = max(320, round(in_w * dpi))
    px_h = max(320, round(in_h * dpi))
    scale = max(1.0, float(dpi) / 96.0)
    margin = round(32 * scale)
    usable_w = max(200, px_w - 2 * margin)
    usable_h = max(200, px_h - 2 * margin)

    rows, _cols, row_h, header_h, title_h, footer_h, gutter_w, col_widths, col_pages, rows_per_page, pad_x = _page_metrics(
        sheet, usable_w, usable_h, scale, title=title, show_headers=show_headers
    )
    total_pages = ((rows + rows_per_page - 1) // rows_per_page) * max(1, len(col_pages))
    images: list[QImage] = []
    page_num = 1
    for r_start in range(0, rows, rows_per_page):
        r_end = min(rows, r_start + rows_per_page)
        for c_start, c_end in col_pages:
            if len(images) >= max_pages:
                return images
            img = QImage(px_w, px_h, QImage.Format.Format_ARGB32)
            img.fill(QColor(255, 255, 255))
            img.setDotsPerMeterX(round(dpi / 0.0254))
            img.setDotsPerMeterY(round(dpi / 0.0254))
            p = QPainter(img)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
            try:
                _draw_single_page(
                    p,
                    img,
                    sheet,
                    tokens=LIGHT,
                    title=title,
                    margin=margin,
                    usable_w=usable_w,
                    usable_h=usable_h,
                    scale=scale,
                    row_h=row_h,
                    header_h=header_h,
                    title_h=title_h,
                    footer_h=footer_h,
                    gutter_w=gutter_w,
                    pad_x=pad_x,
                    col_widths=col_widths,
                    r_start=r_start,
                    r_end=r_end,
                    c_start=c_start,
                    c_end=c_end,
                    page_num=page_num,
                    total_pages=total_pages,
                    show_gridlines=show_gridlines,
                    show_headers=show_headers,
                )
            finally:
                p.end()
            images.append(img)
            page_num += 1
    return images


def _page_size_id(paper_size: str) -> QPageSize.PageSizeId:
    return QPageSize.PageSizeId.Letter if paper_size == "Letter" else QPageSize.PageSizeId.A4


def export_pdf(
    path: str,
    sheet: Sheet,
    tokens: ThemeTokens = LIGHT,
    title: str = "SolidSheets",
    *,
    orientation: str = "landscape",
    paper_size: str = "A4",
    show_gridlines: bool = True,
    show_headers: bool = True,
    progress_cb: Callable[[int, int], None] | None = None,
) -> None:
    """Export a Sheet directly to a paginated PDF file using QPdfWriter."""
    writer = QPdfWriter(path)
    writer.setPageSize(QPageSize(_page_size_id(paper_size)))
    writer.setPageOrientation(
        QPageLayout.Orientation.Portrait if orientation == "portrait" else QPageLayout.Orientation.Landscape
    )
    writer.setResolution(150)
    render_sheet_to_device(
        writer,
        sheet,
        tokens=tokens,
        title=title,
        show_gridlines=show_gridlines,
        show_headers=show_headers,
        progress_cb=progress_cb,
    )


def print_sheet_to_printer(
    printer: QPrinter,
    sheet: Sheet,
    tokens: ThemeTokens = LIGHT,
    title: str = "SolidSheets",
    *,
    orientation: str = "landscape",
    paper_size: str = "A4",
    show_gridlines: bool = True,
    show_headers: bool = True,
) -> None:
    """Render a Sheet onto a QPrinter with user-chosen layout options."""
    printer.setPageSize(QPageSize(_page_size_id(paper_size)))
    printer.setPageOrientation(
        QPageLayout.Orientation.Portrait if orientation == "portrait" else QPageLayout.Orientation.Landscape
    )
    render_sheet_to_device(
        printer,
        sheet,
        tokens=tokens,
        title=title,
        show_gridlines=show_gridlines,
        show_headers=show_headers,
    )
