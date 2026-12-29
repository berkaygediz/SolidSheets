"""Pure QPainter 4-quadrant spreadsheet canvas renderer with unified selection glide."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPolygonF

from solidsheets.core.formatting import CellFormat, resolve_alignment
from solidsheets.core.selection import Rect, col_to_letters
from solidsheets.model.sheet_model import SheetModel
from solidsheets.ui.cell_visuals import ColorScaleRule, DataBarRule, IconSetRule, SparklineSpec
from solidsheets.ui.grid_engine import fill_handle_rect
from solidsheets.ui.sheet_geo import SheetGeo
from solidsheets.ui.theme import ThemeTokens


@dataclass(slots=True)
class PaintState:
    """Snapshot of view state needed to paint a single canvas frame."""

    scroll_x: int
    scroll_y: int
    active_cell: tuple[int, int]
    primary_range: Rect
    extra_ranges: list[Rect]
    glided_box: QRectF | None
    fill_preview: QRectF | None
    move_preview: QRectF | None
    copy_ants: QRectF | None
    ants_phase: float
    formula_ref_boxes: list[QRectF]
    is_editing: bool
    show_gridlines: bool
    alternating_rows: bool
    filter_col: int | None
    base_font: QFont


def _border_pen(style: str, color: QColor) -> QPen:
    width = 1.0
    qt_style = Qt.PenStyle.SolidLine
    if style == "medium":
        width = 2.0
    elif style == "thick":
        width = 2.5
    elif style == "dashed":
        qt_style = Qt.PenStyle.DashLine
    elif style == "dotted":
        qt_style = Qt.PenStyle.DotLine
    return QPen(color, width, qt_style)


def _cell_font(base_font: QFont, fmt: CellFormat, zoom: float) -> QFont:
    font = QFont(base_font)
    if fmt.font_family:
        font.setFamily(fmt.font_family)
    if fmt.font_size and fmt.font_size > 0:
        font.setPointSizeF(max(5.5, fmt.font_size * zoom))
    font.setBold(fmt.bold)
    font.setItalic(fmt.italic)
    font.setUnderline(fmt.underline)
    font.setStrikeOut(fmt.strikethrough)
    return font


def _paint_cell_visual(
    painter: QPainter,
    rect: QRectF,
    visual: object,
    num: float | None,
    tokens: ThemeTokens,
) -> None:
    if isinstance(visual, DataBarRule) and num is not None:
        span = max(1e-9, visual.max_val - visual.min_val)
        frac = max(0.0, min(1.0, (num - visual.min_val) / span))
        bar_col = QColor(tokens.accent)
        bar_col.setAlpha(65)
        painter.fillRect(
            QRectF(rect.left() + 2, rect.top() + 3, max(2.0, (rect.width() - 4) * frac), rect.height() - 6),
            bar_col,
        )
    elif isinstance(visual, ColorScaleRule) and num is not None:
        span = max(1e-9, visual.max_val - visual.min_val)
        frac = max(0.0, min(1.0, (num - visual.min_val) / span))
        lo = QColor(tokens.danger)
        hi = QColor(tokens.success)
        blended = QColor(
            round(lo.red() + (hi.red() - lo.red()) * frac),
            round(lo.green() + (hi.green() - lo.green()) * frac),
            round(lo.blue() + (hi.blue() - lo.blue()) * frac),
            55,
        )
        painter.fillRect(rect, blended)
    elif isinstance(visual, IconSetRule) and num is not None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        cx = rect.left() + 9.0
        cy = rect.center().y()
        arrow = QPainterPath()
        if num >= visual.high_threshold:
            painter.setBrush(QColor(tokens.success))
            arrow.moveTo(cx, cy - 4.5)
            arrow.lineTo(cx + 4.2, cy + 3.5)
            arrow.lineTo(cx - 4.2, cy + 3.5)
            arrow.closeSubpath()
        elif num >= visual.low_threshold:
            painter.setBrush(QColor(tokens.warning))
            arrow.moveTo(cx + 4.5, cy)
            arrow.lineTo(cx - 3.5, cy - 4.0)
            arrow.lineTo(cx - 3.5, cy + 4.0)
            arrow.closeSubpath()
        else:
            painter.setBrush(QColor(tokens.danger))
            arrow.moveTo(cx, cy + 4.5)
            arrow.lineTo(cx + 4.2, cy - 3.5)
            arrow.lineTo(cx - 4.2, cy - 3.5)
            arrow.closeSubpath()
        painter.drawPath(arrow)
        painter.restore()
    elif isinstance(visual, SparklineSpec) and visual.values:
        vals = visual.values
        lo, hi = min(vals), max(vals)
        span = max(1e-9, hi - lo)
        pad_x, pad_y = 4.0, 4.0
        w = max(2.0, rect.width() - 2 * pad_x)
        h = max(2.0, rect.height() - 2 * pad_y)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if visual.kind == "winloss":
            mid_y = rect.top() + pad_y + h * 0.5
            painter.setPen(QPen(QColor(tokens.border), 1.0))
            painter.drawLine(QPointF(rect.left() + pad_x, mid_y), QPointF(rect.right() - pad_x, mid_y))
            bw = max(1.5, w / max(1, len(vals)) - 1.2)
            bar_h = max(2.0, h * 0.44)
            pos_col = QColor(tokens.success)
            neg_col = QColor(tokens.danger)
            for i, v in enumerate(vals):
                if v == 0:
                    continue
                x = rect.left() + pad_x + i * (w / max(1, len(vals)))
                if v > 0:
                    painter.fillRect(QRectF(x, mid_y - bar_h, bw, bar_h), pos_col)
                else:
                    painter.fillRect(QRectF(x, mid_y + 0.5, bw, bar_h), neg_col)
        elif visual.kind == "column":
            bw = max(1.5, w / max(1, len(vals)) - 1.0)
            col = QColor(tokens.accent)
            neg_col = QColor(tokens.danger)
            for i, v in enumerate(vals):
                bh = max(1.0, ((v - lo) / span) * h)
                x = rect.left() + pad_x + i * (w / max(1, len(vals)))
                painter.fillRect(QRectF(x, rect.bottom() - pad_y - bh, bw, bh), neg_col if v < 0 else col)
        else:
            path = QPainterPath()
            step = w / max(1, len(vals) - 1) if len(vals) > 1 else 0.0
            for i, v in enumerate(vals):
                x = rect.left() + pad_x + i * step
                y = rect.bottom() - pad_y - ((v - lo) / span) * h
                if i == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            painter.setPen(QPen(QColor(tokens.accent), 1.4))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
        painter.restore()


def _paint_quadrant_cells(
    painter: QPainter,
    clip_rect: QRectF,
    rows: list[int],
    cols: list[int],
    geo: SheetGeo,
    model: SheetModel,
    tokens: ThemeTokens,
    chrome_tokens: ThemeTokens,
    state: PaintState,
) -> None:
    if not rows or not cols or clip_rect.width() <= 0 or clip_rect.height() <= 0:
        return
    sheet = model.sheet
    painter.save()
    painter.setClipRect(clip_rect)
    painter.fillRect(clip_rect, QColor(tokens.base))

    alt_color = QColor(tokens.alt_base)
    grid_pen = QPen(QColor(tokens.border), 1.0)
    text_default = QColor(tokens.text)
    err_color = QColor(tokens.error_text)
    match_color = QColor(tokens.match_bg)
    match_cur_color = QColor(tokens.match_current_bg)
    border_ink = QColor(tokens.text)

    # Track merged anchors already painted in this quadrant pass
    painted_merges: set[tuple[int, int]] = set()

    # 1. Alternating rows & Gridlines
    if state.alternating_rows:
        for r in rows:
            if r % 2 == 1:
                ry = geo.cell_screen_y(r, state.scroll_y)
                rh = geo.row_h(r)
                painter.fillRect(QRectF(clip_rect.left(), ry, clip_rect.width(), float(rh)), alt_color)

    if state.show_gridlines:
        painter.setPen(grid_pen)
        x_start = clip_rect.left()
        x_end = clip_rect.right()
        y_start = clip_rect.top()
        y_end = clip_rect.bottom()
        for r in rows:
            y = geo.cell_screen_y(r, state.scroll_y) + geo.row_h(r) - 0.5
            painter.drawLine(QPointF(x_start, y), QPointF(x_end, y))
        for c in cols:
            x = geo.cell_screen_x(c, state.scroll_x) + geo.col_w(c) - 0.5
            painter.drawLine(QPointF(x, y_start), QPointF(x, y_end))

    # 2. Cells: fills, visuals, explicit borders, text (with smart overflow!)
    visuals = model._cell_visuals
    matches = model._matches
    cur_match = model._current_match
    zoom = geo.zoom

    for r in rows:
        for c in cols:
            mr = sheet.merge_at(r, c)
            if mr is not None:
                anchor = (mr.top, mr.left)
                if anchor in painted_merges:
                    continue
                painted_merges.add(anchor)
                tr, tc = anchor
                cell_box = geo.range_rect(mr, state.scroll_x, state.scroll_y)
            else:
                tr, tc = r, c
                cell_box = geo.raw_cell_rect(r, c, state.scroll_x, state.scroll_y)

            fmt = sheet.format_at(tr, tc)
            # Fill background (merged cells always repaint base to cover internal gridlines)
            if (tr, tc) == cur_match:
                painter.fillRect(cell_box, match_cur_color)
            elif (tr, tc) in matches:
                painter.fillRect(cell_box, match_color)
            elif fmt.bg_color:
                painter.fillRect(cell_box, QColor(fmt.bg_color))
            elif mr is not None:
                painter.fillRect(cell_box, alt_color if (tr % 2 == 1 and state.alternating_rows) else QColor(tokens.base))

            # Conditional formatting / Sparklines
            if visuals and (tr, tc) in visuals:
                val = sheet.value_at(tr, tc)
                num = float(val) if isinstance(val, (int, float)) and not isinstance(val, bool) else None
                _paint_cell_visual(painter, cell_box, visuals[(tr, tc)], num, tokens)

            # Explicit OOXML borders
            if fmt.has_borders():
                if fmt.border_top:
                    painter.setPen(_border_pen(fmt.border_top, border_ink))
                    painter.drawLine(cell_box.topLeft(), cell_box.topRight())
                if fmt.border_bottom:
                    painter.setPen(_border_pen(fmt.border_bottom, border_ink))
                    painter.drawLine(cell_box.bottomLeft(), cell_box.bottomRight())
                if fmt.border_left:
                    painter.setPen(_border_pen(fmt.border_left, border_ink))
                    painter.drawLine(cell_box.topLeft(), cell_box.bottomLeft())
                if fmt.border_right:
                    painter.setPen(_border_pen(fmt.border_right, border_ink))
                    painter.drawLine(cell_box.topRight(), cell_box.bottomRight())

            # Cell note / comment indicator triangle (top-right corner)
            if sheet.cell_comments and (tr, tc) in sheet.cell_comments:
                tri = QPainterPath()
                tri.moveTo(cell_box.right() - 6.0, cell_box.top() + 0.5)
                tri.lineTo(cell_box.right() - 0.5, cell_box.top() + 0.5)
                tri.lineTo(cell_box.right() - 0.5, cell_box.top() + 6.0)
                tri.closeSubpath()
                painter.fillPath(tri, QColor(tokens.danger))

            # Display text (skip active cell when live in-cell editor covers it)
            if state.is_editing and (tr, tc) == state.active_cell:
                continue
            text = str(model.data(model.index(tr, tc), Qt.ItemDataRole.DisplayRole) or "")
            if not text:
                continue
            font = _cell_font(state.base_font, fmt, zoom)
            painter.setFont(font)
            err = sheet.error_at(tr, tc)
            painter.setPen(err_color if err else (QColor(fmt.fg_color) if fmt.fg_color else text_default))

            h_align = resolve_alignment(sheet.value_at(tr, tc), fmt)
            qt_h = (
                Qt.AlignmentFlag.AlignRight
                if h_align == "right"
                else (Qt.AlignmentFlag.AlignHCenter if h_align == "center" else Qt.AlignmentFlag.AlignLeft)
            )
            qt_v = (
                Qt.AlignmentFlag.AlignTop
                if fmt.v_align == "top"
                else (Qt.AlignmentFlag.AlignBottom if fmt.v_align == "bottom" else Qt.AlignmentFlag.AlignVCenter)
            )
            pad_l = 16.0 if (visuals and isinstance(visuals.get((tr, tc)), IconSetRule)) else 5.0
            draw_box = cell_box.adjusted(pad_l, 1.0, -5.0, -1.0)
            flags = int(qt_h | qt_v)
            if fmt.wrap_text:
                flags |= int(Qt.TextFlag.TextWordWrap)
                painter.drawText(draw_box, flags, text)
            else:
                # Smart horizontal text overflow into empty right-hand neighbor cells
                fm = QFontMetricsF(font)
                adv = fm.horizontalAdvance(text)
                if h_align == "left" and adv > draw_box.width() and mr is None:
                    extra_w = 0.0
                    nc = tc + 1
                    while nc < sheet.col_count and extra_w + draw_box.width() < adv + 8.0:
                        if sheet.raw_at(tr, nc) or sheet.merge_at(tr, nc) is not None:
                            break
                        extra_w += geo.col_w(nc)
                        nc += 1
                    if extra_w > 0.0:
                        draw_box = QRectF(draw_box.left(), draw_box.top(), draw_box.width() + extra_w, draw_box.height())
                elided = fm.elidedText(text, Qt.TextElideMode.ElideRight, max(4.0, draw_box.width()))
                painter.drawText(draw_box, flags, elided)

    # 3. Unified Selection Fill (extra Ctrl+Click ranges + primary glided rect) with Active Cell Cutout!
    sel_fill = QColor(chrome_tokens.selection_bg)
    sel_fill.setAlpha(72 if not tokens.is_dark else 96)
    active_box = geo.cell_rect(state.active_cell[0], state.active_cell[1], state.scroll_x, state.scroll_y)

    # Extra Ctrl+Click multi-ranges
    for er in state.extra_ranges:
        ebox = geo.range_rect(er, state.scroll_x, state.scroll_y)
        if not ebox.isNull():
            painter.fillRect(ebox, sel_fill)
            painter.setPen(QPen(QColor(chrome_tokens.sel_border), 1.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(ebox.adjusted(0.5, 0.5, -0.5, -0.5))

    # Primary selection fill driven by the SAME glided box as the border!
    if state.glided_box is not None and not state.glided_box.isNull():
        is_multi = (
            state.primary_range.top != state.primary_range.bottom
            or state.primary_range.left != state.primary_range.right
            or bool(state.extra_ranges)
        )
        if is_multi:
            path = QPainterPath()
            path.addRect(state.glided_box)
            if not active_box.isNull():
                cutout = QPainterPath()
                cutout.addRect(active_box)
                path = path.subtracted(cutout)
            painter.fillPath(path, sel_fill)

    # 4. Formula ref colored outlines
    if state.formula_ref_boxes:
        pal = chrome_tokens.ref_palette
        for idx, rbox in enumerate(state.formula_ref_boxes):
            if rbox.isNull():
                continue
            col = QColor(pal[idx % len(pal)])
            fcol = QColor(col)
            fcol.setAlpha(28)
            painter.fillRect(rbox, fcol)
            painter.setPen(QPen(col, 1.8, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(rbox.adjusted(0.5, 0.5, -0.5, -0.5))

    # 5. Marching ants copy/cut range
    if state.copy_ants is not None and not state.copy_ants.isNull():
        ants_pen = QPen(QColor(chrome_tokens.sel_border), 2.0)
        ants_pen.setDashPattern([4.0, 3.0])
        ants_pen.setDashOffset(state.ants_phase)
        painter.setPen(ants_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(state.copy_ants.adjusted(1.0, 1.0, -1.0, -1.0))

    # 6. Primary selection crisp 2px border + 6x6 bottom-right Fill Handle
    if state.glided_box is not None and not state.glided_box.isNull():
        border_col = QColor(chrome_tokens.sel_border)
        box = state.glided_box.adjusted(1.0, 1.0, -1.0, -1.0)
        painter.setPen(QPen(border_col, 2.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(box)
        if not state.is_editing:
            fh = fill_handle_rect(box)
            painter.setPen(QPen(QColor(tokens.base), 1.0))
            painter.setBrush(border_col)
            painter.drawRect(fh)

    # 7. Fill / Move drag dashed preview
    for preview in (state.fill_preview, state.move_preview):
        if preview is not None and not preview.isNull():
            tint = QColor(chrome_tokens.selection_bg)
            tint.setAlpha(48)
            painter.fillRect(preview, tint)
            painter.setPen(QPen(QColor(chrome_tokens.sel_border), 2.0, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(preview.adjusted(1.0, 1.0, -1.0, -1.0))

    painter.restore()


def paint_sheet_canvas(
    painter: QPainter,
    vp_rect: QRectF,
    geo: SheetGeo,
    model: SheetModel,
    tokens: ThemeTokens,
    chrome_tokens: ThemeTokens,
    state: PaintState,
) -> None:
    """Paint the complete 4-quadrant spreadsheet canvas, headers, freeze dividers, and overlays."""
    vp_w = int(vp_rect.width())
    vp_h = int(vp_rect.height())
    f_cols, s_cols = geo.visible_cols(state.scroll_x, vp_w)
    f_rows, s_rows = geo.visible_rows(state.scroll_y, vp_h)

    hdr_w = float(geo.row_hdr_w)
    hdr_h = float(geo.col_hdr_h)
    fw = float(geo.frozen_width())
    fh = float(geo.frozen_height())
    body_x = hdr_w + fw
    body_y = hdr_h + fh

    # 1. Paint 4 Body Quadrants (strictly clipped)
    br_clip = QRectF(body_x, body_y, max(0.0, vp_w - body_x), max(0.0, vp_h - body_y))
    _paint_quadrant_cells(painter, br_clip, s_rows, s_cols, geo, model, tokens, chrome_tokens, state)

    if f_rows:
        tr_clip = QRectF(body_x, hdr_h, max(0.0, vp_w - body_x), fh)
        _paint_quadrant_cells(painter, tr_clip, f_rows, s_cols, geo, model, tokens, chrome_tokens, state)
    if f_cols:
        bl_clip = QRectF(hdr_w, body_y, fw, max(0.0, vp_h - body_y))
        _paint_quadrant_cells(painter, bl_clip, s_rows, f_cols, geo, model, tokens, chrome_tokens, state)
    if f_rows and f_cols:
        tl_clip = QRectF(hdr_w, hdr_h, fw, fh)
        _paint_quadrant_cells(painter, tl_clip, f_rows, f_cols, geo, model, tokens, chrome_tokens, state)

    # 2. Freeze Pane Divider Lines
    if fw > 0 or fh > 0:
        painter.save()
        painter.setPen(QPen(QColor(chrome_tokens.border_strong), 1.5))
        if fh > 0:
            painter.drawLine(QPointF(0.0, body_y), QPointF(float(vp_w), body_y))
        if fw > 0:
            painter.drawLine(QPointF(body_x, 0.0), QPointF(body_x, float(vp_h)))
        painter.restore()

    # Compute highlighted header ranges from primary + extra ranges
    all_ranges = [state.primary_range, *state.extra_ranges]
    active_cols: set[int] = set()
    active_rows: set[int] = set()
    for rng in all_ranges:
        n = rng.normalized()
        for c in f_cols + s_cols:
            if n.left <= c <= n.right:
                active_cols.add(c)
        for r in f_rows + s_rows:
            if n.top <= r <= n.bottom:
                active_rows.add(r)

    hdr_bg = QColor(chrome_tokens.header_bg)
    hdr_fg = QColor(chrome_tokens.header_text)
    hdr_sel_bg = QColor(chrome_tokens.header_sel_bg)
    hdr_sel_fg = QColor(chrome_tokens.header_sel_text)
    hdr_border = QColor(chrome_tokens.border)
    accent = QColor(chrome_tokens.accent)

    # 3. Column Header Strip (scrolled first, then frozen on top)
    hdr_font = QFont(state.base_font)
    hdr_font.setPointSize(9)
    hdr_bold = QFont(hdr_font)
    hdr_bold.setBold(True)

    def _draw_col_headers(col_list: list[int], clip: QRectF) -> None:
        if not col_list or clip.width() <= 0:
            return
        painter.save()
        painter.setClipRect(clip)
        painter.fillRect(clip, hdr_bg)
        for c in col_list:
            cx = geo.cell_screen_x(c, state.scroll_x)
            cw = float(geo.col_w(c))
            rect = QRectF(cx, 0.0, cw, hdr_h)
            active = c in active_cols
            painter.fillRect(rect, hdr_sel_bg if active else hdr_bg)
            painter.setPen(hdr_border)
            painter.drawLine(QPointF(rect.right() - 0.5, 0.0), QPointF(rect.right() - 0.5, hdr_h))
            painter.drawLine(QPointF(rect.left(), hdr_h - 0.5), QPointF(rect.right(), hdr_h - 0.5))
            if active:
                painter.fillRect(QRectF(rect.left(), hdr_h - 2.0, cw, 2.0), accent)
            painter.setFont(hdr_bold if active else hdr_font)
            painter.setPen(hdr_sel_fg if active else hdr_fg)
            painter.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), col_to_letters(c))
            if state.filter_col == c:
                # Subtle filter triangle badge on right side of filtered column header
                tri = QPolygonF([
                    QPointF(rect.right() - 12.0, hdr_h / 2.0 - 2.5),
                    QPointF(rect.right() - 5.0, hdr_h / 2.0 - 2.5),
                    QPointF(rect.right() - 8.5, hdr_h / 2.0 + 3.0),
                ])
                painter.setBrush(accent)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawPolygon(tri)
        painter.restore()

    _draw_col_headers(s_cols, QRectF(body_x, 0.0, max(0.0, vp_w - body_x), hdr_h))
    if f_cols:
        _draw_col_headers(f_cols, QRectF(hdr_w, 0.0, fw, hdr_h))

    # 4. Row Header Strip (scrolled first, then frozen on top)
    def _draw_row_headers(row_list: list[int], clip: QRectF) -> None:
        if not row_list or clip.height() <= 0:
            return
        painter.save()
        painter.setClipRect(clip)
        painter.fillRect(clip, hdr_bg)
        for r in row_list:
            ry = geo.cell_screen_y(r, state.scroll_y)
            rh = float(geo.row_h(r))
            rect = QRectF(0.0, ry, hdr_w, rh)
            active = r in active_rows
            painter.fillRect(rect, hdr_sel_bg if active else hdr_bg)
            painter.setPen(hdr_border)
            painter.drawLine(QPointF(0.0, rect.bottom() - 0.5), QPointF(hdr_w, rect.bottom() - 0.5))
            painter.drawLine(QPointF(hdr_w - 0.5, rect.top()), QPointF(hdr_w - 0.5, rect.bottom()))
            if active:
                painter.fillRect(QRectF(hdr_w - 2.0, rect.top(), 2.0, rh), accent)
            painter.setFont(hdr_bold if active else hdr_font)
            painter.setPen(hdr_sel_fg if active else hdr_fg)
            painter.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), str(r + 1))
        painter.restore()

    _draw_row_headers(s_rows, QRectF(0.0, body_y, hdr_w, max(0.0, vp_h - body_y)))
    if f_rows:
        _draw_row_headers(f_rows, QRectF(0.0, hdr_h, hdr_w, fh))

    # 5. Top-Left Select-All Corner Button
    corner = QRectF(0.0, 0.0, hdr_w, hdr_h)
    painter.save()
    painter.fillRect(corner, hdr_bg)
    painter.setPen(hdr_border)
    painter.drawLine(QPointF(hdr_w - 0.5, 0.0), QPointF(hdr_w - 0.5, hdr_h))
    painter.drawLine(QPointF(0.0, hdr_h - 0.5), QPointF(hdr_w, hdr_h - 0.5))
    tri = QPolygonF([
        QPointF(hdr_w - 4.0, hdr_h - 4.0),
        QPointF(hdr_w - 13.0, hdr_h - 4.0),
        QPointF(hdr_w - 4.0, hdr_h - 13.0),
    ])
    painter.setBrush(QColor(chrome_tokens.border_strong))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawPolygon(tri)
    painter.restore()
